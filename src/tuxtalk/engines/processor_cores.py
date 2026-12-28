"""
How many threads a speech engine on the processor should run.

onnxruntime (Parakeet) and CTranslate2 (faster-whisper) run fastest with one
thread per physical core. Given every logical processor instead, the two
threads of a core fight over it. Measured on an 8-core, 16-thread Ryzen, per
10 s of speech: Parakeet 0.49 s on 16 threads (onnxruntime's own default
there) and 0.26 s on 8, Whisper Small 1.22 s and 0.86 s.
"""
import os

_TOPOLOGY = "/sys/devices/system/cpu/cpu{}/topology/{}"


def _read(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def physical_cores(topology=_TOPOLOGY) -> int:
    """The physical cores among the processors TuxTalk may run on: the
    threads of one core share a sibling list, so each core counts once.
    Falls back to the processor count when Linux doesn't say (some
    containers). A CPU quota (docker --cpus) isn't counted."""
    cpus = os.sched_getaffinity(0)
    cores = set()
    for cpu in cpus:
        siblings = (_read(topology.format(cpu, "core_cpus_list"))
                    or _read(topology.format(cpu, "thread_siblings_list")))
        if not siblings:
            return len(cpus)
        cores.add(siblings)
    return len(cores)
