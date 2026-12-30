"""TuxTalk - voice dictation for Linux"""

# First of all: move a TalkType install's folders to TuxTalk's names, before
# any module (the logger above all) creates the new ones. What was moved, or
# couldn't be, is logged by the tray. See install/rename_migration.py.
from tuxtalk.install import rename_migration as _rename_migration
MIGRATION_LOG = _rename_migration.run_at_startup()

import ctypes.util  # noqa: E402
import os  # noqa: E402

__version__ = "0.30.0"

# Here, as the package is imported before any module of it and so before
# huggingface_hub, which reads its settings once, on import: its XET
# transfer bypasses tqdm_class, so the download windows' progress bars
# would never move. launch_env keeps it out of the apps TuxTalk starts.
os.environ["HF_HUB_DISABLE_XET"] = "1"

# Also read once, when onnxruntime loads: from 1.29 it reports the computer's
# details (processor, memory, distribution) to Microsoft unless this is set.
# The user's own value, "" for none, is kept beside it for launch_env to give
# the apps TuxTalk starts; one an earlier TuxTalk process kept stays.
USERS_ORT_TELEMETRY = "TUXTALK_USERS_ORT_DISABLE_TELEMETRY"
os.environ.setdefault(USERS_ORT_TELEMETRY, os.environ.get("ORT_DISABLE_TELEMETRY", ""))
os.environ["ORT_DISABLE_TELEMETRY"] = "1"

# Where the AppImage (and the .deb/.rpm made from it) keeps its own PortAudio:
# <root>/usr/src/tuxtalk/ -> <root>/usr/lib/portaudio/. In a dev checkout or
# the Flatpak this folder doesn't exist and nothing changes.
_BUNDLED_PORTAUDIO_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir, "lib", "portaudio")


def _use_bundled_portaudio(lib_dir=_BUNDLED_PORTAUDIO_DIR):
    """Let sounddevice fall back to the bundled PortAudio.

    sounddevice finds PortAudio with ctypes.util.find_library("portaudio"),
    which only consults the system's linker cache, so a copy inside the
    AppImage is invisible to it and a system without libportaudio would have
    no microphone at all.

    The system's PortAudio still wins when there is one. Runs on package
    import, which is always before sounddevice is imported.
    """
    bundled = os.path.join(lib_dir, "libportaudio.so.2")
    if not os.path.isfile(bundled):
        return
    system_find_library = ctypes.util.find_library

    def find_library(name):
        found = system_find_library(name)
        if found is None and name == "portaudio":
            return os.path.normpath(bundled)
        return found

    ctypes.util.find_library = find_library


_use_bundled_portaudio()

# The AppImage's own OpenSSL 3, beside its PortAudio: <root>/usr/lib/openssl3/.
# The AI engine gets it too (ai_server), as its build needs libssl.so.3.
BUNDLED_OPENSSL_DIR = os.path.join(os.path.dirname(_BUNDLED_PORTAUDIO_DIR), "openssl3")
# Where distributions keep the certificates they trust, most common first.
_SYSTEM_CA_BUNDLES = (
    "/etc/ssl/certs/ca-certificates.crt",                 # Debian, Arch, Fedora
    "/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem",  # Fedora, RHEL
    "/etc/ssl/ca-bundle.pem",                             # openSUSE
    "/etc/ssl/cert.pem",
)
# Set beside SSL_CERT_FILE when TuxTalk set it, so launch_env can tell it
# apart from a value of the user's own and keep it out of the apps it starts.
SSL_CERT_FILE_SET_BY_TUXTALK = "TUXTALK_SET_SSL_CERT_FILE"


def _system_ssl_loads():
    """Whether Python's ssl module loads with the system's libssl.so.3."""
    try:
        import _ssl  # noqa: F401
    except ImportError:
        return False
    return True


def _use_bundled_openssl(lib_dir=BUNDLED_OPENSSL_DIR, ca_bundles=_SYSTEM_CA_BUNDLES,
                         ssl_loads=_system_ssl_loads, load=ctypes.CDLL):
    """Load the bundled OpenSSL 3 when the system has none; True if it did.

    The AppImage's Python takes libssl.so.3 from the system. Fedora 45 ships
    only OpenSSL 4, so there the ssl module didn't load and every download
    failed with "unknown url type: https". Loaded first, the bundled
    libraries are found by name when the ssl module is imported; loaded
    locally, so no library of the system's binds to them by accident.

    The bundled copy is Ubuntu's, which looks for trusted certificates where
    Ubuntu keeps them, so SSL_CERT_FILE points it at the system's own list.
    Where the system's OpenSSL 3 works, nothing changes.
    """
    crypto = os.path.join(lib_dir, "libcrypto.so.3")
    if not os.path.isfile(crypto) or ssl_loads():
        return False
    load(crypto)
    load(os.path.join(lib_dir, "libssl.so.3"))
    if "SSL_CERT_FILE" not in os.environ:
        found = next((path for path in ca_bundles if os.path.isfile(path)), None)
        if found:
            os.environ["SSL_CERT_FILE"] = found
            os.environ[SSL_CERT_FILE_SET_BY_TUXTALK] = "1"
    return True


# Read by the tray, which logs it once its logger exists.
USING_BUNDLED_OPENSSL = _use_bundled_openssl()
