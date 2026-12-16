"""The two ways onto Arch without a package file, in the CachyOS VM's Plasma
session: the README's From source steps (snapshot tuxtalk-clean) and
makepkg of aur/python-onnx-asr and a test copy of aur/tuxtalk (snapshot
tuxtalk-aur-deps, which holds TuxTalk's Arch dependencies).

  python3 -u cachyos.py source [STEP...]     every step, or the ones named
  python3 -u cachyos.py aur [STEP...]

Both run this checkout's HEAD. Its tag isn't published before the release,
so the archive GitHub will serve is made here with git archive: served
inside the VM for the source steps, put beside the test copy's PKGBUILD
(with its sha256, in the copy only) for makepkg. Results go in
runs/<date>-cachyos-<version>/: <flow>.json, <flow>.log with every command
and its answer, and the screenshots. Run it after Hyprland's and Sway's
runs: they use the same VM, and a run holding it refuses this one.
"""
import sys
import traceback

import cachyos_aur
import cachyos_source
from cachyos_flow import CACHY, Flow, prepare
from run import stop_on_signals
from vmlib import VMBusy, domains_held

FLOWS = {"source": (cachyos_source, "tuxtalk-clean"), "aur": (cachyos_aur, "tuxtalk-aur-deps")}


def main(argv):
    if not argv or argv[0] not in FLOWS:
        sys.exit(__doc__)
    module, snapshot = FLOWS[argv[0]]
    steps = argv[1:] or list(module.STEPS)
    unknown = [step for step in steps if step not in module.STEPS]
    if unknown:
        sys.exit(f"no step {', '.join(unknown)} in {argv[0]}; they are: "
                 f"{', '.join(module.STEPS)}")
    stop_on_signals()
    try:
        with domains_held([CACHY], holder=f"cachyos.py {' '.join(argv)}"):
            prepare()
            flow = Flow(argv[0], snapshot)
            try:
                for step in steps:
                    flow.say(f"#### {step}")
                    try:
                        module.STEPS[step](flow)
                    except SystemExit:
                        raise
                    except Exception as error:      # the next step may still tell something
                        flow.say(traceback.format_exc())
                        flow.record(step, "error", repr(error),
                                    flow.run.shot(f"{flow.name}-{step}-error"))
                flow.say("#### done")
            finally:
                flow.vm.power_off()
    except VMBusy as busy:
        sys.exit(f"cachyos.py: {busy}")


if __name__ == "__main__":
    main(sys.argv[1:])
