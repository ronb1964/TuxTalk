"""Parakeet on the graphics chip: the helper process and its protocol.

The real helper (parakeet_gpu_worker.py) needs a graphics chip and the engine,
and was checked by hand on an RTX 4070 Super. These tests run a stand-in
helper that speaks the same protocol, so the start-up, transcription, crash,
processor fallback and return paths are all exercised through a real process
and real pipes.
"""
import hashlib
import io
import os
import sys
import textwrap
import threading
import time
import types

import numpy as np
import pytest

from tuxtalk.engines import parakeet_gpu
from tuxtalk import parakeet_gpu_worker as worker

# A stand-in helper. Behaviour is picked by its first argument; its last is the
# device it was started for, and on the processor ("cpu") die, chatty, half,
# deaf and full all work, as the card's trouble isn't the processor's:
#   ok      answers "<n> samples" for each request
#   digest  answers "<n>:<the samples' sha256>" for each request
#   refuse  reports an error instead of becoming ready
#   refuse_loud  prints the engine's reason to stderr, then reports an error
#   crash   exits with an engine error before becoming ready
#   die     becomes ready, then exits on the first request
#   chatty  becomes ready, writes to stderr, then exits on the first request
#   once    answers the first request, then exits
#   old     answers Your Words as a helper too old to take them would
#   broken  becomes ready, then exits on the first request, on either device
#   full    the card's memory is taken while the file after "full" exists: it
#           can't start, and one already running exits on its next request. With
#           "slow" in the file it only takes 2 s to start
#   nocpu   as full, and no helper starts on the processor
#   silent  never answers at all
#   half    becomes ready, then freezes halfway through its first reply
#   deaf    becomes ready, then stops reading its requests
FAKE_WORKER = textwrap.dedent("""
    import hashlib, json, os, struct, sys
    mode, device = sys.argv[1], sys.argv[-1]
    where = ""
    taken = sys.argv[2] if mode in ("full", "nocpu") else None
    if device == "cpu":
        if mode == "nocpu":
            sys.exit("no processor backend")
        where, taken = "processor: ", None
        if mode in ("die", "chatty", "half", "deaf", "full"):
            mode = "ok"
    out, inp = sys.stdout.buffer, sys.stdin.buffer
    def reply(obj):
        out.write((json.dumps(obj) + "\\n").encode()); out.flush()
    if mode == "silent":
        import time; time.sleep(60)
    if mode == "refuse":
        reply({"error": "no graphics chip"}); sys.exit(1)
    if mode == "refuse_loud":
        print("ggml_vulkan: ErrorOutOfDeviceMemory", file=sys.stderr); sys.stderr.flush()
        reply({"error": "the engine could not load model.bin"}); sys.exit(1)
    state = open(taken).read() if taken and os.path.exists(taken) else None
    if state == "":
        sys.exit("ggml_vulkan: ErrorOutOfDeviceMemory")
    if state:
        import time; time.sleep(2)
        taken = None
    if mode == "crash":
        sys.exit("ggml_vulkan: no device found")
    reply({"ready": True})
    if mode == "chatty":
        print("the dictated words", file=sys.stderr); sys.stderr.flush()
    if mode == "deaf":
        import time; time.sleep(60)
    answered = 0
    while True:
        head = inp.read(4)
        if len(head) < 4:
            break
        n = struct.unpack("<I", head)[0]
        if n == 0xFFFFFFFF:                       # Your Words (WORDS_REQUEST)
            size = struct.unpack("<I", inp.read(4))[0]
            words = json.loads(inp.read(size))
            reply({"words": None if mode == "old" else len(words)})
            continue
        if n == 0xFFFFFFFE:                       # alphabets to hold back (HOLD_REQUEST)
            size = struct.unpack("<I", inp.read(4))[0]
            alphabets = json.loads(inp.read(size))
            reply({"held": None if mode == "old" else 100 * len(alphabets)})
            continue
        samples = inp.read(n * 4)
        if mode == "digest":
            reply({"text": f" {n}:{hashlib.sha256(samples).hexdigest()} "})
            continue
        if mode == "half":
            out.write(b'{"text": "par'); out.flush()
            import time; time.sleep(60)
        if (mode in ("die", "chatty", "broken") or (mode == "once" and answered)
                or (taken and os.path.exists(taken))):
            sys.exit(3)
        reply({"text": f" {where}{n} samples "})
        answered += 1
""")


@pytest.fixture
def fake(tmp_path):
    script = tmp_path / "fake_worker.py"
    script.write_text(FAKE_WORKER)
    return lambda *mode: [sys.executable, str(script), *mode]


def _audio(seconds=1.0):
    return np.zeros(int(16000 * seconds), dtype=np.float32)


@pytest.fixture
def card(tmp_path, fake):
    """A stand-in on a card whose memory a game can take (card.taken)."""
    class Card:
        taken = tmp_path / "game-running"
        command = fake("full", str(taken))
        without_processor = fake("nocpu", str(taken))
    return Card


def test_transcribes_through_the_helper(fake):
    model = parakeet_gpu.ParakeetGpuModel(0, command=fake("ok"))
    try:
        assert model.recognize(_audio(2)) == "32000 samples"
        assert model.recognize(_audio(3)) == "48000 samples"
    finally:
        model.close()


def test_very_short_audio_is_padded_to_a_second(fake):
    """A tap of the key can record almost nothing; the engine gets at least
    a second, padded with silence, rather than a near-empty buffer."""
    model = parakeet_gpu.ParakeetGpuModel(0, command=fake("ok"))
    try:
        assert model.recognize(_audio(0.1)) == "16000 samples"
    finally:
        model.close()


def test_a_long_dictation_reaches_the_helper_in_pieces_and_comes_back_whole(fake):
    """Parakeet's graphics memory grows with the recording: 5 minutes at
    once needed 3.8 GB. The helper is sent pieces no longer than its
    warm-up, cut at the quiet between two sentences, and every sample
    of the recording is in one of them, in order."""
    rng = np.random.default_rng(0)
    speech = (rng.standard_normal(16000 * 300) * 0.1).astype(np.float32)
    speech[16000 * 75:16000 * 76] = 0         # the pause after a sentence
    model = parakeet_gpu.ParakeetGpuModel(0, command=fake("digest"))
    try:
        text = model.recognize(speech)
    finally:
        model.close()
    sent = [(int(n), digest) for n, digest in (word.split(":") for word in text.split())]
    assert len(sent) > 1 and sum(n for n, _digest in sent) == len(speech)
    assert max(n for n, _digest in sent) <= parakeet_gpu.MAX_PIECE_S * 16000
    assert 75 * 16000 <= sent[0][0] <= 76 * 16000
    start = 0
    for n, digest in sent:
        assert hashlib.sha256(speech[start:start + n].astype("<f4").tobytes()).hexdigest() == digest
        start += n


def test_a_helper_that_cannot_start_says_why(fake):
    with pytest.raises(RuntimeError, match="no graphics chip"):
        parakeet_gpu.ParakeetGpuModel(0, command=fake("refuse"))


def test_a_helper_that_cannot_load_the_model_says_the_engines_reason(fake):
    """"Could not load" alone doesn't say whether the graphics card ran out
    of memory or lost its device; the engine's own last words do."""
    with pytest.raises(RuntimeError, match="could not load model.bin.*ErrorOutOfDeviceMemory"):
        parakeet_gpu.ParakeetGpuModel(0, command=fake("refuse_loud"))


def test_a_helper_that_dies_while_starting_says_what_it_printed(fake):
    with pytest.raises(RuntimeError, match="ggml_vulkan: no device found"):
        parakeet_gpu.ParakeetGpuModel(0, command=fake("crash"))


def test_what_a_ready_helper_prints_never_reaches_the_log(fake, caplog):
    """It dies during a dictation after printing: by then its messages could
    hold the words, so the log says only that it stopped."""
    import logging
    model = parakeet_gpu.ParakeetGpuModel(0, command=fake("chatty"))
    try:
        with caplog.at_level(logging.DEBUG):
            assert model.recognize(_audio()) == "processor: 16000 samples"
        assert "helper stopped" in caplog.text
        assert "dictated words" not in caplog.text
    finally:
        model.close()


def test_a_crashed_helper_is_started_again(fake):
    model = parakeet_gpu.ParakeetGpuModel(0, command=fake("once"))
    try:
        assert model.recognize(_audio()) == "16000 samples"
        # The helper exits on its second request; a fresh one answers it.
        assert model.recognize(_audio(2)) == "32000 samples"
    finally:
        model.close()


def test_a_helper_started_again_runs_the_engine_on_disk_now(fake, monkeypatch):
    """An engine update during the session (whisper_vulkan.update_in_background)
    removes the folder of the build the helper started from: a crashed
    helper must start from the new one, or it fails at every dictation."""
    from tuxtalk.engines import whisper_vulkan as wv
    started = []

    def launch(argv, env=None):
        started.append(argv[argv.index("tuxtalk.parakeet_gpu_worker") + 1])
        return fake("once"), env
    monkeypatch.setattr(parakeet_gpu.engine_process, "parent_death_command", launch)
    monkeypatch.setattr(wv, "model_path", lambda name: "/models/parakeet.bin")
    monkeypatch.setattr(wv, "engine_dir", lambda: "/engines/build-1")
    model = parakeet_gpu.ParakeetGpuModel(0)
    try:
        assert model.recognize(_audio()) == "16000 samples"
        monkeypatch.setattr(wv, "engine_dir", lambda: "/engines/build-2")
        assert model.recognize(_audio(2)) == "32000 samples"    # through a new helper
        assert started == ["/engines/build-1", "/engines/build-2"]
    finally:
        model.close()


def test_the_dictation_the_card_fails_on_is_transcribed_on_the_processor(card, monkeypatch):
    """From the same audio, with Your Words and the held-back alphabets, and
    the next ones go straight there without trying the card first."""
    model = parakeet_gpu.ParakeetGpuModel(0, command=card.command)
    model.set_words(["TuxTalk"])
    model.set_languages({"en"})
    started = []
    real_start = model._start_helper
    monkeypatch.setattr(model, "_start_helper",
                        lambda device: started.append(device) or real_start(device))
    try:
        assert model.recognize(_audio()) == "16000 samples"
        card.taken.touch()
        assert model.recognize(_audio(2)) == "processor: 32000 samples"
        assert model._helper.sent_words == ("TuxTalk",)
        assert model._helper.sent_held == {"CYRILLIC", "GREEK"}
        assert model.recognize(_audio(3)) == "processor: 48000 samples"
        assert started == [0, "cpu"]        # the card once more, then the processor
    finally:
        model.close()


def test_the_move_is_told_once_after_the_dictations_text_is_in_hand(fake):
    """Telling the menus is a D-Bus call to the tray: made first, inside the
    lock, it held up the dictation that found the fallback, and the next."""
    told = []
    model = parakeet_gpu.ParakeetGpuModel(
        0, command=fake("die"), on_move=lambda _: told.append(model._lock.locked()))
    try:
        model.recognize(_audio())
        model.recognize(_audio())
    finally:
        model.close()
    assert told == [False]


def test_a_card_full_when_the_model_loads_starts_it_on_the_processor(card):
    card.taken.touch()
    model = parakeet_gpu.ParakeetGpuModel(0, command=card.command)
    try:
        assert model.on_processor
        assert model.recognize(_audio()) == "processor: 16000 samples"
    finally:
        model.close()


def test_the_card_is_used_again_once_it_is_free(card, monkeypatch):
    """Tried on a timer, after a wait that grows while it stays full; the
    processor goes on serving meanwhile."""
    monkeypatch.setattr(parakeet_gpu, "CARD_RETRY_S", 0.05)
    monkeypatch.setattr(parakeet_gpu, "CARD_RETRY_MAX_S", 0.2)
    back = threading.Event()
    card.taken.touch()
    model = parakeet_gpu.ParakeetGpuModel(0, command=card.command, on_move=lambda _: back.set())
    try:
        assert not back.wait(0.5)
        assert model._retry_wait == 0.2
        assert model.recognize(_audio()) == "processor: 16000 samples"
        card.taken.unlink()
        assert back.wait(10)
        assert not model.on_processor
        assert model.recognize(_audio()) == "16000 samples"
        assert model._retry_wait == 0.05       # the card works: a short wait next time
    finally:
        model.close()


def test_a_closed_model_stops_trying_the_card(card, monkeypatch):
    """Power Saving lets go of the model; a try afterwards would take the
    graphics memory again."""
    monkeypatch.setattr(parakeet_gpu, "CARD_RETRY_S", 0.2)
    card.taken.touch()
    back = threading.Event()
    model = parakeet_gpu.ParakeetGpuModel(0, command=card.command, on_move=lambda _: back.set())
    model.close()
    card.taken.unlink()
    assert not back.wait(1)
    assert model._helper is None


def _wait_for_a_try(model, card, monkeypatch, state):
    """Leave the card in *state* and return once a try of it is starting."""
    trying = threading.Event()
    start = model._start_helper

    def started(device):
        if device != "cpu":
            trying.set()
        return start(device)
    monkeypatch.setattr(model, "_start_helper", started)
    card.taken.write_text(state)
    assert trying.wait(10)


def test_a_dictation_does_not_wait_for_a_try_of_the_card(card, monkeypatch):
    monkeypatch.setattr(parakeet_gpu, "CARD_RETRY_S", 0.2)
    card.taken.touch()
    back = threading.Event()
    model = parakeet_gpu.ParakeetGpuModel(0, command=card.command, on_move=lambda _: back.set())
    try:
        _wait_for_a_try(model, card, monkeypatch, "slow")
        assert model.recognize(_audio()) == "processor: 16000 samples"
        assert not back.is_set()            # the try was still running
        assert back.wait(10)
        assert model.recognize(_audio()) == "16000 samples"
    finally:
        model.close()


def test_closing_during_a_try_of_the_card_leaves_no_helper(card, monkeypatch):
    monkeypatch.setattr(parakeet_gpu, "CARD_RETRY_S", 0.2)
    helpers = []
    real_popen = parakeet_gpu.subprocess.Popen

    def popen(*args, **kwargs):
        helpers.append(real_popen(*args, **kwargs))
        return helpers[-1]
    monkeypatch.setattr(parakeet_gpu.subprocess, "Popen", popen)
    card.taken.touch()
    back = threading.Event()
    model = parakeet_gpu.ParakeetGpuModel(0, command=card.command, on_move=lambda _: back.set())
    _wait_for_a_try(model, card, monkeypatch, "slow")
    model.close()
    assert not back.wait(3)
    deadline = time.monotonic() + 5
    while any(helper.poll() is None for helper in helpers) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert all(helper.poll() is not None for helper in helpers)


def test_with_both_helpers_failing_the_next_dictation_tries_the_card_first(card):
    """The card may be free again by then; nothing said the processor had
    taken over, as it never did."""
    told = []
    model = parakeet_gpu.ParakeetGpuModel(0, command=card.without_processor,
                                          on_move=told.append)
    try:
        card.taken.touch()
        with pytest.raises(RuntimeError, match="graphics card.*Restart Service") as raised:
            model.recognize(_audio())
        assert len(str(raised.value)) <= 120          # the notice's limit (pipeline._shortened)
        assert not model.on_processor and model._retry is None
        card.taken.unlink()
        assert model.recognize(_audio()) == "16000 samples"
        assert told == []
    finally:
        model.close()


def test_a_processor_helper_that_dies_is_not_said_to_have_taken_over(fake):
    """It starts, then fails on the recording, as the card's did."""
    told = []
    model = parakeet_gpu.ParakeetGpuModel(0, command=fake("broken"),
                                          on_move=told.append)
    try:
        with pytest.raises(RuntimeError, match="Restart Service"):
            model.recognize(_audio())
        assert told == [] and not model.on_processor
    finally:
        model.close()


def test_the_card_is_still_tried_after_an_unexpected_error_on_the_processor(card, monkeypatch):
    """Out of memory, say: the work is on the processor by then, and without
    a try to come it would stay there."""
    model = parakeet_gpu.ParakeetGpuModel(0, command=card.command)
    real = model._recognize_in_helper

    def recognize_in_helper(audio):
        if model.on_processor:
            raise MemoryError
        return real(audio)
    monkeypatch.setattr(model, "_recognize_in_helper", recognize_in_helper)
    try:
        card.taken.touch()
        with pytest.raises(MemoryError):
            model.recognize(_audio())
        assert model.on_processor and model._retry is not None
    finally:
        model.close()


def test_a_card_that_works_after_the_processor_gave_up_is_told_to_the_menus(card):
    """They have said "processor" since the model loaded."""
    told = []
    card.taken.touch()
    model = parakeet_gpu.ParakeetGpuModel(0, command=card.command,
                                          on_move=lambda m: told.append(m.settled_on_processor))
    try:
        model._helper.stop()
        model._command = card.without_processor
        with pytest.raises(RuntimeError):
            model.recognize(_audio())
        card.taken.unlink()
        assert model.recognize(_audio()) == "16000 samples"
        assert told == [False]
    finally:
        model.close()


def test_a_try_with_the_model_file_gone_is_tried_again(card, monkeypatch):
    """An error that escaped would end the timer's thread, and the tries."""
    from tuxtalk.engines import whisper_vulkan as wv
    monkeypatch.setattr(wv, "model_path", lambda name: None)
    monkeypatch.setattr(parakeet_gpu, "CARD_RETRY_S", 0.2)
    card.taken.touch()
    model = parakeet_gpu.ParakeetGpuModel(0, command=card.command)
    try:
        model._command = None           # the next start looks for the real helper's files
        first = model._retry
        deadline = time.monotonic() + 10
        while model._retry is first and time.monotonic() < deadline:
            time.sleep(0.02)
        assert model._retry is not first
    finally:
        model.close()


def _moved_to(on_processor):
    return types.SimpleNamespace(settled_on_processor=on_processor)


def _wait_for_the_tray():
    for thread in threading.enumerate():
        if thread.name == "tell-tray-parakeet":
            thread.join(5)


@pytest.fixture
def service(monkeypatch):
    """The service with Parakeet on the card; .told is what the tray heard."""
    from tuxtalk.service import engine
    from tuxtalk.engines.parakeet_name import PARAKEET_MODEL
    monkeypatch.setattr(engine, "_running_engine", (PARAKEET_MODEL, "vulkan"))
    monkeypatch.setattr(engine, "model", object())
    monkeypatch.setattr(engine.notify_module, "notify", lambda title, body: None)
    engine.told = []
    monkeypatch.setattr(engine, "notify_tray", lambda: engine.told.append(engine.running()[1]))
    yield engine
    _wait_for_the_tray()
    del engine.told


def test_the_menus_and_live_text_follow_parakeet_to_the_processor(service, monkeypatch):
    """What runs changes at once; the tray is told without the dictation
    waiting for it."""
    tray_answers = threading.Event()

    def slow_tray():
        tray_answers.wait(5)
        service.told.append(service.running()[1])
    monkeypatch.setattr(service, "notify_tray", slow_tray)
    service.parakeet_moved(_moved_to(True))
    assert not service.on_graphics_card() and service.told == []
    tray_answers.set()
    _wait_for_the_tray()
    assert service.told == ["cpu"]


def test_a_card_that_takes_over_is_told_to_the_menus_and_live_text(service, monkeypatch):
    monkeypatch.setattr(service, "_running_engine", (service.running()[0], "cpu"))
    service.parakeet_moved(_moved_to(False))
    _wait_for_the_tray()
    assert service.on_graphics_card() and service.told == ["vulkan"]


def test_a_late_word_of_the_cards_return_does_not_undo_a_newer_move(card, service, monkeypatch):
    """The retry's thread can be overtaken between taking over and saying so,
    by a dictation that fails on the card again."""
    monkeypatch.setattr(parakeet_gpu, "CARD_RETRY_S", 0.2)
    monkeypatch.setattr(service, "_running_engine", (service.running()[0], "cpu"))
    returned, moved_again, said = (threading.Event() for _ in range(3))

    def on_move(model):
        late = threading.current_thread() is not threading.main_thread()
        if late:
            returned.set()
            moved_again.wait(10)
        service.parakeet_moved(model)
        if late:
            said.set()
    card.taken.touch()
    model = parakeet_gpu.ParakeetGpuModel(0, command=card.command, on_move=on_move)
    try:
        card.taken.unlink()
        assert returned.wait(10)
        card.taken.touch()
        assert model.recognize(_audio()) == "processor: 16000 samples"
        moved_again.set()
        assert said.wait(10)
        assert model.on_processor and service.running()[1] == "cpu"
    finally:
        moved_again.set()
        model.close()


def test_a_model_started_on_the_processor_says_so_in_the_menus_and_once(monkeypatch):
    from tuxtalk.service import engine
    from tuxtalk.engines import whisper_vulkan as wv
    from tuxtalk.engines.parakeet_name import PARAKEET_MODEL

    class OnProcessor:
        on_processor = True

        def __init__(self, device_index, **callbacks):
            pass

    notices = []
    monkeypatch.setattr(wv, "is_installed", lambda m: True)
    monkeypatch.setattr(wv, "find_device", lambda wanted: 0)
    monkeypatch.setattr(wv, "update_in_background", lambda: None)
    monkeypatch.setattr(parakeet_gpu, "ParakeetGpuModel", OnProcessor)
    monkeypatch.setattr(engine, "_running_engine", None)
    monkeypatch.setattr(engine.notify_module, "notify",
                        lambda title, body: notices.append(body))
    assert isinstance(engine._build_parakeet_gpu_model(engine.Settings()), OnProcessor)
    engine._build_parakeet_gpu_model(engine.Settings())     # as Power Saving does, waking
    assert engine.running() == (PARAKEET_MODEL, "cpu")
    assert len(notices) == 1 and "by itself" in notices[0]


# --- the helper's side of the protocol -------------------------------------------

def test_the_processors_helper_loads_only_the_best_processor_backend(monkeypatch, tmp_path):
    """Loading the Vulkan backend opens the graphics driver, which a full or
    broken card can take the helper down with. libgomp is told not to spin
    before the first library is opened, as that one already loads it."""
    scores = {"libggml-cpu-x64.so": 1, "libggml-cpu-haswell.so": 40,
              "libggml-cpu-zen4.so": 0, "libggml-vulkan.so": 99}
    for name in scores:
        (tmp_path / name).touch()
    opened, loaded = [], []

    class Function:
        def __init__(self, call):
            self.call = call

        def __call__(self, *args):
            return self.call(*args)

    def library(path, **kwargs):
        name = path.rsplit("/", 1)[1]
        opened.append((name, os.environ.get("OMP_WAIT_POLICY")))
        if name == "libparakeet.so":
            raise OSError("far enough")
        return types.SimpleNamespace(
            ggml_backend_score=Function(lambda: scores[name]),
            ggml_backend_load=Function(
                lambda backend: loaded.append(backend.decode().rsplit("/", 1)[1])))
    monkeypatch.setattr(worker.C, "CDLL", library)
    monkeypatch.setenv("OMP_WAIT_POLICY", "")       # so it's put back afterwards
    monkeypatch.delenv("OMP_WAIT_POLICY")
    with pytest.raises(OSError, match="far enough"):
        worker.load_engine(str(tmp_path), "model.bin", worker.PROCESSOR, 4)
    assert opened[0] == ("libggml-base.so", "passive")
    assert loaded == ["libggml-cpu-haswell.so"]


def test_worker_reads_one_request_at_a_time_and_stops_at_the_end():
    samples = np.arange(5, dtype=np.float32)
    stream = io.BytesIO(worker.encode_request(samples) + worker.encode_request(samples[:2]))
    assert np.frombuffer(worker.read_request(stream), np.float32).tolist() == [0, 1, 2, 3, 4]
    assert np.frombuffer(worker.read_request(stream), np.float32).tolist() == [0, 1]
    assert worker.read_request(stream) is None


def test_worker_replies_are_single_json_lines():
    out = io.BytesIO()
    worker.write_reply(out, {"text": "two\nlines"})
    assert out.getvalue().count(b"\n") == 1


def test_segments_are_joined_into_one_line_of_text():
    assert worker.join_segments([" And so,", " my fellow", "Americans. "]) == \
        "And so, my fellow Americans."
    assert worker.join_segments([]) == ""


def test_a_restart_on_a_short_lived_thread_outlives_that_thread(fake):
    """The helper dies with the thread that started it. A restart from a
    dictation thread that then ends must leave a helper that keeps working."""
    import threading
    model = parakeet_gpu.ParakeetGpuModel(0, command=fake("once"))
    try:
        model.recognize(_audio())
        results = []
        t = threading.Thread(target=lambda: results.append(model.recognize(_audio(2))))
        t.start()
        t.join(30)                                # restarted the helper, then ended
        assert not t.is_alive()
        assert results == ["32000 samples"]
        assert model._helper.alive()              # still running
        assert model.recognize(_audio(3)) == "48000 samples"
    finally:
        model.close()


def test_a_helper_that_never_answers_is_stopped(fake, monkeypatch):
    """A helper that times out while starting must not keep running, holding
    graphics memory, for the rest of the session."""
    monkeypatch.setattr(parakeet_gpu, "START_TIMEOUT", 0.5)
    started = []
    real_popen = parakeet_gpu.subprocess.Popen

    def recording_popen(*a, **k):
        started.append(real_popen(*a, **k))
        return started[-1]
    monkeypatch.setattr(parakeet_gpu.subprocess, "Popen", recording_popen)
    with pytest.raises(RuntimeError):
        parakeet_gpu.ParakeetGpuModel(0, command=fake("silent"))
    assert started and started[0].poll() is not None


@pytest.mark.parametrize("mode", ["half", "deaf"])
def test_a_helper_frozen_mid_request_gives_way_to_the_processor(fake, monkeypatch, mode):
    """A helper that hangs halfway through a reply, or stops reading the
    recording, must not hang dictation until a restart: each try ends at
    its deadline and the recording goes to the processor."""
    monkeypatch.setattr(parakeet_gpu, "REPLY_TIMEOUT", 0.5)
    monkeypatch.setattr(parakeet_gpu, "REPLY_PER_AUDIO_S", 0)
    model = parakeet_gpu.ParakeetGpuModel(0, command=fake(mode))
    try:
        # Three seconds of audio is more than a pipe holds, so a helper
        # that stops reading blocks the write, not only the reply.
        assert model.recognize(_audio(3)) == "processor: 48000 samples"
    finally:
        model.close()


def test_your_words_reach_the_helper_once_per_change(fake, caplog):
    import logging
    caplog.set_level(logging.INFO, logger="tuxtalk.engines.parakeet_gpu")
    model = parakeet_gpu.ParakeetGpuModel(0, command=fake("ok"))
    try:
        assert model.recognize(_audio()) == "16000 samples"      # no words: nothing sent
        model.set_words(["TuxTalk", "ClaudeClaw"])
        assert model.recognize(_audio()) == "16000 samples"
        model.set_words(["TuxTalk", "ClaudeClaw"])
        assert model.recognize(_audio()) == "16000 samples"
        sent = [r.message for r in caplog.records if "Your Words" in r.message]
        assert len(sent) == 1 and "2 spellings of 2 words" in sent[0]
    finally:
        model.close()


def test_an_engine_without_the_patch_still_transcribes(fake, caplog):
    import logging
    caplog.set_level(logging.INFO, logger="tuxtalk.engines.parakeet_gpu")
    model = parakeet_gpu.ParakeetGpuModel(0, command=fake("old"))
    try:
        model.set_words(["TuxTalk"])
        assert model.recognize(_audio()) == "16000 samples"
        assert any("can't steer Parakeet" in r.message for r in caplog.records)
    finally:
        model.close()


def test_worker_reads_a_word_list_between_recordings():
    stream = io.BytesIO(worker.encode_words(["TuxTalk", "Ärger"])
                        + worker.encode_request(np.zeros(3, dtype=np.float32)))
    assert worker.read_request(stream) == ("words", ["TuxTalk", "Ärger"])
    assert len(worker.read_request(stream)) == 12
    assert worker.read_request(stream) is None


def test_worker_reads_the_alphabets_to_hold_back():
    stream = io.BytesIO(worker.encode_hold({"GREEK", "CYRILLIC"}))
    assert worker.read_request(stream) == ("held", ["CYRILLIC", "GREEK"])


def test_the_helper_is_told_the_alphabets_once_per_change(fake, caplog):
    model = parakeet_gpu.ParakeetGpuModel(0, command=fake("ok"))
    try:
        model.set_languages({"en"})
        with caplog.at_level("INFO", logger="tuxtalk.engines.parakeet_gpu"):
            model.recognize(_audio())
            model.recognize(_audio())
            model.set_languages({"en", "ru"})
            model.recognize(_audio())
        held = [r.getMessage() for r in caplog.records if "held from" in r.getMessage()]
        assert held == ["Parakeet's helper held from cyrillic and greek letters "
                        "(200 pieces)",
                        "Parakeet's helper held from greek letters (100 pieces)"]
    finally:
        model.close()


def test_an_engine_before_build_3_still_transcribes_without_the_hold(fake, caplog):
    model = parakeet_gpu.ParakeetGpuModel(0, command=fake("old"))
    try:
        model.set_languages({"en"})
        with caplog.at_level("INFO", logger="tuxtalk.engines.parakeet_gpu"):
            assert model.recognize(_audio()) == "16000 samples"
        assert any("can't hold Parakeet" in r.getMessage() for r in caplog.records)
    finally:
        model.close()


def test_speech_with_nothing_in_the_held_alphabets_is_run_again_without():
    """Russian from someone set up for English: held back, the engine writes
    nothing, so it runs again with nothing held, then holds them again."""
    calls = []

    def run(raw):
        calls.append(("run", tuple(state)))
        return "" if state else "Привет"
    state = [7, 8]

    def hold(pieces):
        calls.append(("hold", tuple(pieces)))
        state[:] = pieces
    assert worker.transcribe_held(run, hold, [7, 8], {"CYRILLIC"}, b"") == "Привет"
    assert calls == [("run", (7, 8)), ("hold", ()), ("run", ()), ("hold", (7, 8))]


def test_russian_held_to_a_few_stray_letters_is_run_again_without():
    """Three seconds held back to " w": too few letters for that much speech."""
    state = [7, 8]

    def hold(pieces):
        state[:] = pieces
    raw = bytes(3 * worker.SAMPLE_RATE * 4)
    text = worker.transcribe_held(lambda raw: " w" if state else "Да, это так.", hold, [7, 8],
                                  {"CYRILLIC"}, raw)
    assert text == "Да, это так." and state == [7, 8]


def test_english_held_back_is_run_once():
    calls = []
    raw = bytes(2 * worker.SAMPLE_RATE * 4)
    assert worker.transcribe_held(lambda raw: calls.append(raw) or "Hello there.", None, [7, 8],
                                  {"CYRILLIC"}, raw) == "Hello there."
    assert len(calls) == 1


def test_silence_with_nothing_held_is_run_once():
    calls = []
    assert worker.transcribe_held(lambda raw: calls.append(raw) or "", None, [], set(), b"") == ""
    assert len(calls) == 1


def test_the_real_helper_starts_through_the_engine_launcher(monkeypatch):
    """So it dies with the service (test_engine_parent_death)."""
    started = []

    def popen(command, **kwargs):
        started.append((command, kwargs))
        raise OSError("not starting anything in a test")
    from tuxtalk.engines import whisper_vulkan
    monkeypatch.setattr(whisper_vulkan, "model_path", lambda name: "/x/parakeet.bin")
    monkeypatch.setattr(whisper_vulkan, "_engine_dir", lambda: "/x")
    monkeypatch.setattr(parakeet_gpu.subprocess, "Popen", popen)
    with pytest.raises(OSError):
        parakeet_gpu.ParakeetGpuModel(0, threads=1)
    command, kwargs = started[0]
    assert command[1] == parakeet_gpu.engine_process.engine_launcher.__file__
    assert command[command.index("--") + 1:][1:3] == ["-m", "tuxtalk.parakeet_gpu_worker"]
    assert "preexec_fn" not in kwargs
