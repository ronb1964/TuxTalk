"""The local AI: self-corrections and voice editing (TuxTalk Labs).
RELEASE_CHECKLIST.md: "AI self-corrections", "Voice editing".

The AI engine and model are copied in from this computer (2.7 GB, the
pinned commit hub_pins names) rather than downloaded in each VM.
"""
import re
import subprocess
import time
from pathlib import Path

from harness import Abort, Outcome, check, heard_in
from vmlib import TOOLS

SECTION = "AI features"
LLAMA_TAG = "b11200"
MODEL_REPO_DIR = "models--unsloth--Qwen3.5-4B-GGUF"
MODEL_COMMIT = "e87f176479d0855a907a41277aca2f8ee7a09523"
MODEL_FILE = "Qwen3.5-4B-Q4_K_M.gguf"
LOCAL_ENGINE = Path.home() / ".local/share/TuxTalk-dev/ai-engine" / LLAMA_TAG
LOCAL_MODEL = (Path.home() / ".cache/huggingface/hub" / MODEL_REPO_DIR / "snapshots"
               / MODEL_COMMIT / MODEL_FILE)


def _put_ai(run):
    """The AI engine and model, where TuxTalk's own download leaves them."""
    if not (LOCAL_ENGINE.is_dir() and LOCAL_MODEL.exists()):
        raise Abort(f"no AI engine or model on this computer to copy ({LOCAL_ENGINE})")
    archive = TOOLS / "ai-engine.tar"
    if not archive.exists():
        subprocess.run(["tar", "-cf", str(archive), "-C", str(LOCAL_ENGINE.parent), LLAMA_TAG],
                       check=True)
    run.vm.ssh("mkdir -p ~/.local/share/TuxTalk/ai-engine")
    run.vm.put(archive, ".local/share/TuxTalk/ai-engine/engine.tar")
    run.vm.ssh("cd ~/.local/share/TuxTalk/ai-engine && tar -xf engine.tar && rm engine.tar")
    snap = f".cache/huggingface/hub/{MODEL_REPO_DIR}/snapshots/{MODEL_COMMIT}"
    run.vm.ssh(f"mkdir -p ~/{snap} ~/.cache/huggingface/hub/{MODEL_REPO_DIR}/refs && "
               f"printf %s {MODEL_COMMIT} > ~/.cache/huggingface/hub/{MODEL_REPO_DIR}/refs/main")
    run.vm.put(LOCAL_MODEL.resolve(), f"{snap}/{MODEL_FILE}")


def _no_room(run):
    """Why this VM can't take the AI model (2.7 GB, and its engine), or None."""
    free_kb = run.vm.ssh("df --output=avail -k ~ | tail -1", check=False).stdout.strip()
    if free_kb.isdigit() and int(free_kb) < 3_300_000:
        return f"only {int(free_kb) // 1024} MB free on this VM's disk for the 2.7 GB AI model"
    return None


def _ai_on(run, **settings):
    """Turn the AI on with *settings*; returns once its engine is ready."""
    mark = run.log_mark()
    run.set_config(**settings)
    if run.wait_log(mark, "AI engine ready", timeout=180) is None:
        raise Abort("the AI engine didn't start")


@check(SECTION, "ai_self_correct", "AI self-corrections: “three, no wait, four” types four")
def ai_self_correct(run):
    no_room = _no_room(run)
    if no_room:
        return Outcome("skip", no_room)
    _put_ai(run)
    with run.settings_put_back("ai_corrections"):
        _ai_on(run, ai_corrections=True)
        run.sink_ready(fresh=True)
        typed, heard, log = run.say("ai_self_correct")
    typed = (typed or "").rstrip()
    if "four" in typed.lower() and "three" not in typed.lower():
        return Outcome("pass", "log: “AI cleanup fixed a self-correction”"
                       if "fixed a self-correction" in log else "typed with four only",
                       typed=typed, heard=heard)
    return Outcome("fail", "the correction wasn't made", typed=typed, heard=heard)


# What voice editing logs when the rewrite didn't go in (commands/voice_edit.py).
_EDIT_FAILED = re.compile(r"Voice edit: (?:typing the rewrite|selecting the text) failed")


@check(SECTION, "ai_voice_edit", "Voice editing: select, Shift+F8, “make this more formal”")
def ai_voice_edit(run):
    if run.vm.ssh(f"test -f ~/.cache/huggingface/hub/{MODEL_REPO_DIR}/snapshots/{MODEL_COMMIT}/"
                  f"{MODEL_FILE}", check=False).returncode != 0:
        return Outcome("skip", "the AI model isn't on this VM (see the self-corrections check)")
    with run.settings_put_back("ai_corrections", "voice_editing"):
        _ai_on(run, ai_corrections=True, voice_editing=True)
        run.sink_ready(fresh=True)
        before, _heard, _log = run.say("ai_edit_base")
        run.vm.tap("ctrl", "a")
        time.sleep(0.5)
        mark = run.log_mark()
        run.vm.key_down("shift")
        try:
            run.say("ai_edit_formal", key="f8", wait=False)
        finally:
            run.vm.key_up("shift")
        # The AI on a VM's processor can take a while over the rewrite.
        deadline = time.monotonic() + 60
        after = run.sink_text()
        while after.strip() == (before or "").strip() and time.monotonic() < deadline:
            time.sleep(1)
            after = run.sink_text()
        # Then until the typing is done: the same text two seconds running.
        settled = None
        while after != settled and time.monotonic() < deadline:
            settled = after
            time.sleep(2)
            after = run.sink_text()
        settled = after == settled
        log = run.log_since(mark)
    shot = run.shot("voice-edit")
    # Rewritten, not added to: the dictation was there to select, the AI's
    # answer replaced it with nothing logged as failed, the request itself
    # wasn't typed, and the point of the message ("file") survived.
    rewritten = after.strip().lower()
    if (settled and before and after and rewritten != before.strip().lower()
            and "Voice edit result:" in log and not _EDIT_FAILED.search(log)
            and "more formal" not in rewritten
            and before.strip().lower() not in rewritten and "file" in rewritten):
        return Outcome("pass", "the selection was rewritten", typed=after.strip(),
                       screenshot=shot)
    return Outcome("fail", "the selection wasn't rewritten", typed=after,
                   heard=heard_in(log), screenshot=shot)
