"""The dictation service's requests: to start or stop recording, to quit,
and the tray's toggle, made by app.py's signal handlers, the D-Bus thread
and the portal's shortcuts, and taken by the service tick (service_tick)."""
import threading

# Requests to start or stop recording, set by the signal handler, the D-Bus
# thread or the portal's shortcuts, and taken by the service tick. Two Events
# rather than one flag, so a start and a stop can't overwrite each other.
# Hands-free's own stop is the recording's (Recording.went_quiet).
start_requested = threading.Event()
stop_requested = threading.Event()
# Set by the SIGTERM handler (Quit, Restart Service, an update), taken by the
# service tick, which finishes what's being typed before the process exits.
quit_asked = False
# Counted up by the SIGUSR1 handler (the tray's toggle); the service tick
# acts on a change (service_tick._take_toggle).
toggles_asked = 0

# Set alongside start_requested when the Flatpak's toggle SHORTCUT (not a
# menu) started it, so a quick second press can switch it to hands-free.
started_from_toggle_key = threading.Event()
