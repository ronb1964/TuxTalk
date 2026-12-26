#!/usr/bin/python3
"""Keyboards TuxTalk didn't see at its start, for the break-it checks. Runs as
root in the test VM (sudo), with the guest's own python3: uinput and evdev by
their ioctls, so nothing needs installing.

  fake_keyboard.py combo FIFO   a keyboard that's a mouse too, as a Logitech
                                receiver makes its keyboards, plugged in now;
                                each line written to FIFO, "down 66" or
                                "up 66" (an evdev key code), presses a key
  fake_keyboard.py remap NAME   a remapper, as keyd or kanata: takes every
                                keyboard for itself (EVIOCGRAB) and sends their
                                keys on again from its own keyboard, NAME

Each runs until it's stopped, letting go of what it took.
"""
import fcntl
import os
import select
import signal
import stat
import struct
import sys
import time

UI_SET_EVBIT, UI_SET_KEYBIT, UI_SET_RELBIT = 0x40045564, 0x40045565, 0x40045566
UI_DEV_SETUP, UI_DEV_CREATE = 0x405C5503, 0x5501
EVIOCGRAB = 0x40044590
EV_SYN, EV_KEY, EV_REL = 0, 1, 2
EVENT = struct.Struct("llHHi")
BUS_USB = 0x03
KEYS = range(1, 249)                        # every ordinary key
BUTTONS = (0x110, 0x111, 0x112)             # left, right, middle
OWN_NAMES = ("TuxTalk", "fake")


def make_device(name, mouse=False):
    """A uinput keyboard called *name*, a mouse too with *mouse*; its fd."""
    fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
    fcntl.ioctl(fd, UI_SET_EVBIT, EV_KEY)
    for code in [*KEYS, *(BUTTONS if mouse else ())]:
        fcntl.ioctl(fd, UI_SET_KEYBIT, code)
    if mouse:
        fcntl.ioctl(fd, UI_SET_EVBIT, EV_REL)
        for axis in (0, 1, 8):              # x, y, wheel
            fcntl.ioctl(fd, UI_SET_RELBIT, axis)
    setup = struct.pack("HHHH80sI", BUS_USB, 0x1209, 0x7474, 1, name.encode()[:79], 0)
    fcntl.ioctl(fd, UI_DEV_SETUP, setup)
    fcntl.ioctl(fd, UI_DEV_CREATE)
    time.sleep(1)                           # udev and the readers notice it
    return fd


def emit(fd, kind, code, value):
    now = time.time()
    os.write(fd, EVENT.pack(int(now), int(now % 1 * 1e6), kind, code, value))
    os.write(fd, EVENT.pack(int(now), int(now % 1 * 1e6), EV_SYN, 0, 0))


def keyboards():
    """The event nodes of the keyboards plugged in, from /proc, leaving out
    TuxTalk's own and this script's."""
    found, name = [], ""
    with open("/proc/bus/input/devices") as f:
        for line in f:
            if line.startswith("N: Name="):
                name = line.split("=", 1)[1].strip().strip('"')
            elif (line.startswith("H: Handlers=") and "kbd" in line and "leds" in line
                  and not any(own in name for own in OWN_NAMES)):
                found += [f"/dev/input/{h}" for h in line.split("=", 1)[1].split()
                          if h.startswith("event")]
    return found


def private_fifo(path):
    """*path* as a FIFO only the test account (sudo's caller) can write
    to; anything else there, another account's, is taken away first."""
    uid, gid = int(os.environ["SUDO_UID"]), int(os.environ["SUDO_GID"])
    if os.path.lexists(path):
        found = os.lstat(path)
        if stat.S_ISFIFO(found.st_mode) and found.st_uid == uid:
            os.chmod(path, 0o600)
            return
        os.remove(path)
    os.mkfifo(path, 0o600)
    os.chown(path, uid, gid)


def combo(fifo):
    fd = make_device("TT fake keyboard and mouse", mouse=True)
    private_fifo(fifo)
    print("ready", flush=True)
    while True:
        with open(fifo) as commands:
            for line in commands:
                what, _, code = line.strip().partition(" ")
                if what in ("down", "up") and code.isdigit():
                    emit(fd, EV_KEY, int(code), 1 if what == "down" else 0)


def remap(name):
    taken = []
    for path in keyboards():
        dev = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        fcntl.ioctl(dev, EVIOCGRAB, 1)
        taken.append(dev)
    out = make_device(name)
    print(f"ready: took {len(taken)} keyboard(s)", flush=True)
    while True:
        ready, _, _ = select.select(taken, [], [])
        for dev in ready:
            try:
                data = os.read(dev, EVENT.size * 64)
            except BlockingIOError:
                continue
            for i in range(0, len(data) - EVENT.size + 1, EVENT.size):
                _s, _us, kind, code, value = EVENT.unpack_from(data, i)
                if kind == EV_KEY:
                    emit(out, kind, code, value)


def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    mode, arg = sys.argv[1], sys.argv[2]
    try:
        combo(arg) if mode == "combo" else remap(arg)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
