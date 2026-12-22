"""Speech on the processor runs one thread per physical core
(engines/processor_cores.py): with every logical processor, the two threads of a
core fight over it and dictation is slower."""
from tuxtalk.engines import model_helper, processor_cores


def _topology(tmp_path, siblings, file="core_cpus_list"):
    """A /sys/devices/system/cpu where processor N's core holds siblings[N]."""
    for cpu, listed in enumerate(siblings):
        folder = tmp_path / f"cpu{cpu}" / "topology"
        folder.mkdir(parents=True)
        (folder / file).write_text(listed + "\n")
    return str(tmp_path / "cpu{}" / "topology" / "{}")


def test_two_threads_of_one_core_count_once(tmp_path, monkeypatch):
    monkeypatch.setattr(processor_cores.os, "sched_getaffinity", lambda pid: {0, 1, 2, 3})
    topology = _topology(tmp_path, ["0,2", "1,3", "0,2", "1,3"])
    assert processor_cores.physical_cores(topology) == 2


def test_a_processor_without_shared_cores_uses_them_all(tmp_path, monkeypatch):
    monkeypatch.setattr(processor_cores.os, "sched_getaffinity", lambda pid: {0, 1, 2, 3})
    topology = _topology(tmp_path, ["0", "1", "2", "3"])
    assert processor_cores.physical_cores(topology) == 4


def test_only_the_processors_tuxtalk_may_run_on_count(tmp_path, monkeypatch):
    """Started with taskset or in a limited container: the others are busy."""
    monkeypatch.setattr(processor_cores.os, "sched_getaffinity", lambda pid: {0, 2})
    topology = _topology(tmp_path, ["0,2", "1,3", "0,2", "1,3"])
    assert processor_cores.physical_cores(topology) == 1


def test_without_a_topology_every_processor_counts(tmp_path, monkeypatch):
    monkeypatch.setattr(processor_cores.os, "sched_getaffinity", lambda pid: {0, 1, 2})
    assert processor_cores.physical_cores(str(tmp_path / "cpu{}" / "{}")) == 3


def test_an_older_kernels_sibling_list_counts_too(tmp_path, monkeypatch):
    monkeypatch.setattr(processor_cores.os, "sched_getaffinity", lambda pid: {0, 1, 2, 3})
    topology = _topology(tmp_path, ["0,2", "1,3", "0,2", "1,3"], "thread_siblings_list")
    assert processor_cores.physical_cores(topology) == 2


def test_an_empty_topology_counts_every_processor(tmp_path, monkeypatch):
    """Not one core for all of them: the dictation would crawl."""
    monkeypatch.setattr(processor_cores.os, "sched_getaffinity", lambda pid: {0, 1, 2, 3})
    assert processor_cores.physical_cores(_topology(tmp_path, ["", "", "", ""])) == 4


def test_whisper_on_the_processor_runs_a_thread_per_core(monkeypatch):
    """Dictation and Transcribe a File both build Whisper here."""
    import faster_whisper
    asked = {}
    monkeypatch.setattr(faster_whisper, "WhisperModel", lambda name, **options: asked.update(options))
    monkeypatch.setattr(model_helper, "physical_cores", lambda: 6)
    model_helper.whisper_model("small", device="cpu", compute_type="int8")
    assert asked["cpu_threads"] == 6

