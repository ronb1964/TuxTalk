"""Putting a new TuxTalk in place: an update downloaded and checked against
the release's SHA256SUMS.txt, installed as the AppImage in ~/AppImages or as
the .deb or .rpm through the package manager, and a fresh TuxTalk started
once this one has quit. First run's copy into ~/AppImages goes through the
same safe copy."""

import contextlib
import os
import secrets
import shlex
import subprocess
import threading
from typing import Callable, NamedTuple, Optional, Tuple

from tuxtalk import config
from tuxtalk.install import installation
from tuxtalk.i18n import tr
from tuxtalk.logger import setup_logger
from tuxtalk.package_files import package_file


logger = setup_logger(__name__)

# Where updates are downloaded to: the data folder's (the development
# version's own, or the Flatpak's), so the uninstall finds them.
UPDATE_DIR = os.path.join(config.get_data_dir(), "updates")

# Anything in UPDATE_DIR this old is left over from an earlier update. An hour
# is far longer than any installer takes to open its package.
STALE_UPDATE_S = 60 * 60


class Downloaded(NamedTuple):
    """A downloaded update, the SHA256 from the release's SHA256SUMS.txt it
    was checked against, and its size when it was checked."""
    path: str
    sha256: str
    size: int


def fetch_expected_sha256(checksums_url: str, filename: str) -> Optional[str]:
    """Fetch the release's SHA256SUMS.txt and return the hash for *filename*.

    Returns None when the file can't be fetched or doesn't list the filename.
    """
    from tuxtalk.download_utils import fetch_sha256sums
    try:
        return fetch_sha256sums(checksums_url, "TuxTalk-UpdateChecker").get(filename)
    except Exception as e:
        logger.warning(f"Could not fetch checksums file: {e}")
        return None


def download_update(
    url: str,
    filename: str,
    progress_callback: Optional[Callable[[str, int], None]] = None,
    checksums_url: Optional[str] = None,
) -> Optional[Downloaded]:
    """Download the update at *url* as *filename*, under a temporary name
    until its size matches Content-Length and its SHA256 the release's
    SHA256SUMS.txt at *checksums_url* (without one nothing is downloaded), so
    a cut-off, damaged or unchecked file never reaches the installer.
    *progress_callback(message, percent)*, if given, hears how it goes, and
    last why it failed, at 0 %. Returns a Downloaded (the file, its checked
    SHA256 and size), or None."""
    from tuxtalk.download_utils import download_file, remove_stale_files

    try:
        # Create update directory
        os.makedirs(UPDATE_DIR, exist_ok=True)
        # A package whose installer outlived TuxTalk is never deleted by it.
        remove_stale_files(UPDATE_DIR, "*", STALE_UPDATE_S)
        # A name of its own: the tray and Preferences may each download this
        # release, and the first to install it deletes its file.
        stem, extension = os.path.splitext(filename)
        dest_path = os.path.join(UPDATE_DIR, f"{stem}.{secrets.token_hex(4)}{extension}")

        if progress_callback:
            progress_callback(tr("Starting download..."), 0)

        # Every release since 0.5.17 publishes SHA256SUMS.txt, and only one
        # newer than this TuxTalk is offered, so one without it was published
        # by mistake. Its update isn't installed unchecked: a .deb or .rpm
        # goes in as root. A checksums file that can't be read, or that
        # doesn't list this file, may be truncated or someone else's: the
        # same refusal.
        if not checksums_url:
            logger.error(f"The release publishes no SHA256SUMS.txt; refusing to install "
                         f"{filename} unchecked")
            if progress_callback:
                progress_callback(
                    tr("This release has no checksums to check the update against"), 0)
            return None
        expected_sha256 = fetch_expected_sha256(checksums_url, filename)
        if not expected_sha256:
            logger.error(f"{filename} is not listed in the release's SHA256SUMS.txt — "
                         f"refusing to install an unverified update")
            if progress_callback:
                progress_callback(tr("Could not verify the update's integrity"), 0)
            return None
        logger.info(f"Verifying download against published sha256 for {filename}")

        # Each 64 KB chunk calls this; only a new whole percent is passed on,
        # since every callback queues GTK redraws on the main loop.
        last_percent = [-1]

        def progress_hook(downloaded, total):
            if progress_callback and total > 0:
                percent = min(100, int((downloaded / total) * 100))
                if percent == last_percent[0]:
                    return
                last_percent[0] = percent
                downloaded_mb = downloaded / (1024 * 1024)
                total_mb = total / (1024 * 1024)
                progress_callback(
                    tr("Downloading... {done} / {size} MB").format(
                        done=f"{downloaded_mb:.1f}", size=f"{total_mb:.1f}"),
                    percent
                )

        if not download_file(
            url, dest_path,
            timeout=60,
            progress_hook=progress_hook,
            expected_sha256=expected_sha256,
            user_agent="TuxTalk-UpdateChecker",
            report=progress_callback,
        ):
            return None

        if progress_callback:
            progress_callback(tr("Download complete!"), 100)

        # Make AppImage executable
        if filename.endswith(".AppImage"):
            os.chmod(dest_path, 0o755)

        return Downloaded(dest_path, expected_sha256, os.path.getsize(dest_path))

    except Exception as e:
        logger.error(f"Download failed: {e}")
        if progress_callback:
            progress_callback(tr("Download failed: {error}").format(error=e), 0)
        return None


def get_package_asset(release: dict, install_type: str) -> Tuple[Optional[str], Optional[str]]:
    """(download_url, filename) of the .rpm/.deb asset for this install type."""
    if install_type == "rpm":
        return (release.get("rpm_url"), release.get("rpm_name", "tuxtalk-update.rpm"))
    if install_type == "deb":
        return (release.get("deb_url"), release.get("deb_name", "tuxtalk-update.deb"))
    return (None, None)


# How long apt and zypper wait for another program's lock before giving up.
LOCK_WAIT_S = 120


def package_install_argv(install_type: str,
                         which: Optional[Callable[[str], Optional[str]]] = None):
    """The system package manager's command to install a package file named
    after it (so dependencies resolve), or None if unsupported. `which` is
    injectable for testing."""
    if which is None:
        import shutil
        which = shutil.which
    # Right after login the desktop's own updater (PackageKit, unattended
    # upgrades) often holds the package manager's lock: dnf waits for it by
    # itself, apt and zypper are told to, or they give up at once.
    if install_type == "rpm":
        if which("dnf"):
            return ["dnf", "install", "-y"]
        if which("zypper"):
            # zypper refuses a package signed by a key it doesn't know, so
            # root adds TuxTalk's first (_key_to_import). --allow-unsigned-rpm
            # takes a package from before the signing.
            return ["env", f"ZYPP_LOCK_TIMEOUT={LOCK_WAIT_S}", "zypper", "--non-interactive",
                    "install", "--allow-unsigned-rpm"]
        if which("rpm"):
            return ["rpm", "-U"]
    elif install_type == "deb":
        if which("apt"):
            return ["apt", "-o", f"DPkg::Lock::Timeout={LOCK_WAIT_S}", "install", "-y"]
        if which("apt-get"):
            return ["apt-get", "-o", f"DPkg::Lock::Timeout={LOCK_WAIT_S}", "install", "-y"]
        if which("dpkg"):
            return ["dpkg", "-i"]
    return None


# TuxTalk's .rpm signing key (packaging/rpm-signing.sh), the same file as
# docs/rpm/RPM-GPG-KEY-tuxtalk, which the README tells openSUSE users to import.
# On an .rpm install it's under /opt/talktype, which only root can change.
RPM_KEY_FILE = package_file("RPM-GPG-KEY-tuxtalk")


def _key_to_import(manager) -> str:
    """The signing key root adds before installing, or "-" for none. zypper
    refuses a package signed by a key it doesn't know (NOKEY, seen in the
    openSUSE VM), so TuxTalk's own is added, with signatures still checked;
    dnf installs a downloaded .rpm without it. It's added every time: adding
    a key rpm has already is a no-op (rpm 4.14, 4.20 and 6.0), and rpm 6
    names an imported key by its whole fingerprint, so asking for it by its
    short id would never find it."""
    return RPM_KEY_FILE if "zypper" in manager else "-"


# Run as root by bash, with the downloaded package, its SHA256 and size, the
# signing key to add ("-" for none) and the package manager's command as
# arguments. The package waits in the user's own
# updates folder, where any program running as the user could swap it after
# TuxTalk checked it; so it's copied into a folder only root can write to,
# checked again there, and that copy is what's installed. The copy follows no
# symlink (to a file the user may not read), doesn't wait on a pipe with no
# writer, and reads no more than the download's size, so whatever was put
# there ends at that size and must still match the SHA256. The folder opens to others
# only once the copy is checked, as apt hands a local package to its _apt user.
_ROOT_INSTALL_SCRIPT = r"""set -eu
package=$1 sha256=$2 size=$3 key=$4
shift 4
folder=$(mktemp -d /var/tmp/tuxtalk-update.XXXXXXXX)
trap 'rm -rf "$folder"' EXIT
copy=$folder/$(basename "$package")
if ! dd if="$package" of="$copy" iflag=nofollow,nonblock,count_bytes count="$size" \
        status=none 2>/dev/null \
        || ! echo "$sha256  $copy" | sha256sum --check --status; then
    echo "The update changed after TuxTalk checked it, so it wasn't installed." >&2
    exit 3
fi
if [ "$key" != - ]; then
    dd if="$key" of="$folder/key" iflag=nofollow,nonblock,count_bytes count=65536 status=none
    rpm --import "$folder/key"
fi
chmod 755 "$folder"
"$@" "$copy" </dev/null
"""


# Installing a package can legitimately take minutes: the package manager may be
# waiting on another transaction's lock. This bounds only how long TuxTalk WAITS
# — it never interrupts the installer. See install_package_update().
PACKAGE_INSTALL_TIMEOUT_S = 300.0


def _remove_package(package_path: str) -> None:
    """Delete a downloaded update package. It wraps the whole AppImage, and
    every version has its own file name, so each one left behind is
    hundreds of MB."""
    try:
        os.remove(package_path)
    except FileNotFoundError:
        pass
    except OSError as e:
        logger.warning(f"Couldn't remove the downloaded update {package_path}: {e}")


def _finish_in_background(proc, package_path: str, exited: Callable[[], None]) -> None:
    """Wait for an installer that outlived PACKAGE_INSTALL_TIMEOUT_S on a
    background thread, then delete its package and call *exited*. If TuxTalk
    exits first the installer is unaffected, and the next update download
    sweeps the package."""

    def wait():
        try:
            proc.wait()
            logger.info(f"Background package install finished with exit code {proc.returncode}")
        except Exception as e:
            logger.warning(f"Background package install: {e}")
        _remove_package(package_path)
        exited()

    threading.Thread(target=wait, name="package-install", daemon=True).start()


def install_package_update(download: Downloaded, install_type: str,
                           exited: Callable[[], None] = lambda: None) -> Tuple[bool, str]:
    """Install a downloaded .rpm/.deb as root via pkexec (PolicyKit prompts for
    the password), the copy root checked against *download*'s SHA256
    (_ROOT_INSTALL_SCRIPT). Returns (success, message). Does NOT restart
    TuxTalk. The package file is deleted once the installer is done with it.
    *exited* is called once no installer started here runs any more: before
    this returns, or, for one that outlived PACKAGE_INSTALL_TIMEOUT_S, from
    the thread left waiting for it (a window held until then)."""
    outlived = []           # the installer, when it outlived the wait
    try:
        return _install_as_root(download, install_type, outlived.append)
    finally:
        if outlived:
            _finish_in_background(outlived[0], download.path, exited)
        else:
            exited()


def _install_as_root(download: Downloaded, install_type: str,
                     outlived: Callable[[subprocess.Popen], None]) -> Tuple[bool, str]:
    """install_package_update's work. An installer still running after
    PACKAGE_INSTALL_TIMEOUT_S is handed to *outlived*, and keeps its package."""
    import tempfile
    package_path = download.path
    manager = package_install_argv(install_type)
    if not manager:
        return (False, tr("No supported package manager was found to install the update."))
    argv = ["pkexec", "/bin/bash", "-s", "--", package_path, download.sha256,
            str(download.size), _key_to_import(manager), *manager]
    # The installer writes to an unnamed file rather than a pipe: a pipe closes
    # when TuxTalk exits, and the installer's next write would then kill it
    # part-way through the transaction. The file disappears once both close it.
    with tempfile.TemporaryFile(dir=os.path.dirname(package_path) or None) as output:
        try:
            proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=output,
                                    stderr=subprocess.STDOUT)
        except FileNotFoundError:
            _remove_package(package_path)
            return (False, tr("pkexec (PolicyKit) is not available. Please install the "
                              "update through your package manager."))

        try:
            # Small enough for the pipe to hold it whole, so bash reads it all
            # even if TuxTalk exits while the password prompt is open.
            proc.stdin.write(_ROOT_INSTALL_SCRIPT.encode())
            proc.stdin.close()
        except BrokenPipeError:
            pass        # pkexec already ended: its exit code says why
        try:
            proc.wait(timeout=PACKAGE_INSTALL_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            # Deliberately NOT killed. The child runs as root, so a user process
            # could not reap it anyway — and interrupting dpkg or rpm mid-transaction
            # can leave the package database broken, which is far worse than an
            # update that takes a long time. A package lock (unattended-upgrades on
            # Ubuntu, dnf-makecache on Fedora) is the usual cause and clears itself.
            # Let it finish in the background and give the dialog something to say.
            logger.warning(
                f"Package install still running after {PACKAGE_INSTALL_TIMEOUT_S}s; "
                f"leaving it to finish")
            outlived(proc)
            return (False, tr("The installer is taking longer than expected — your system "
                              "may be waiting on another package operation. It will keep "
                              "running in the background; check again in a few minutes."))
        output.seek(0)
        detail = output.read().decode("utf-8", "replace").strip()
    _remove_package(package_path)
    if proc.returncode == 0:
        return (True, tr("Update installed. Restart TuxTalk to use the new version."))
    from tuxtalk.pkexec_runner import was_declined
    if was_declined(proc.returncode, detail):
        return (False, tr("Authorization was cancelled — the update was not installed."))
    if proc.returncode == 127:
        return (False, tr("Could not start the installer (authorization failed)."))
    # The last lines hold the error; apt and dnf print pages of progress first.
    detail = "\n".join(detail.splitlines()[-8:])
    return (False, tr("Install failed: {error}").format(
        error=detail or tr("exit code {code}").format(code=proc.returncode)))


def restart_via_launcher(target: Optional[str] = None) -> Tuple[bool, str]:
    """Spawn a fresh, DETACHED TuxTalk that waits for THIS process to fully
    exit before starting. That clean-slate start is essential: an in-place
    os.execv restart brings the new tray up while the old process's
    dictation-service child, D-Bus name and single-instance lock are still
    held, so the new tray either exits at once or keeps the old service.
    The caller MUST quit cleanly afterwards (the tray's quit_app, which stops
    the service + releases the name/lock); this function does NOT exit the
    current process itself.

    target: the AppImage to start (its AppRun opens the tray with no
    arguments). Without one, the package launcher is used: /usr/bin/tuxtalk,
    or /usr/bin/talktype on packages from before 0.15.0."""
    if target:
        command = shlex.quote(target)
        if not os.access(target, os.X_OK):
            return (False, tr("{file} is missing or not executable; please restart TuxTalk "
                              "manually.").format(file=target))
    else:
        launcher = next((p for p in ("/usr/bin/tuxtalk", "/usr/bin/talktype")
                         if os.path.exists(p)), "/usr/bin/tuxtalk")
        if not os.path.exists(launcher):
            return (False, tr("Launcher not found at {file}; please restart TuxTalk "
                              "manually.").format(file=launcher))
        command = f"{shlex.quote(launcher)} tray"
    # start_new_session detaches it so it survives this process exiting.
    script = handover_script(os.getpid(), command, previous_appimage() if target else None)
    try:
        subprocess.Popen(["/bin/sh", "-c", script],
                         start_new_session=True, close_fds=True)
    except OSError as e:        # the caller shows it and the user restarts by hand
        return (False, tr("Could not start the new instance: {error}").format(error=e))
    return (True, "restarting")


def handover_script(oldpid: int, command: str, previous: Optional[str] = None) -> str:
    """The shell script that starts *command* once process *oldpid* (the old
    tray, waiting for its service to type what it holds, or for the first-run
    copy) has exited, however long that takes. Never while it runs: the new
    tray would find its lock, exit, and nothing would be left running.
    With *previous* (previous_appimage), *command* is the AppImage just
    updated. If it fails with that file still there it never came up:
    *previous* goes back in its place and is started instead. Told by the
    file's inode, as an update since keeps another under the same name."""
    wait = f"while kill -0 {oldpid} 2>/dev/null; do sleep 0.5; done; "
    if previous is None or not os.path.exists(previous):
        return f"{wait}exec {command}"
    kept = shlex.quote(previous)
    # Not after an exit without an error: it found TuxTalk opened by hand.
    return (f"{wait}{command} || {{ [ \"$(stat -c %i {kept} 2>/dev/null)\" = "
            f"{os.stat(previous).st_ino} ] && mv -f {kept} {command} && exec {command}; }}")


def _not_enough_space(src: str, dest_dir: str) -> Optional[str]:
    """A message when dest_dir can't hold a second full copy of src, else None.
    The 50 MB margin keeps a nearly full disk usable after the copy."""
    from tuxtalk.download_utils import free_space_bytes
    try:
        needed = os.path.getsize(src)
    except OSError:
        return None
    free = free_space_bytes(dest_dir)
    if needed and free and free < needed + 50 * 1024 * 1024:
        return tr("Not enough disk space: need ~{size} MB free in {folder}").format(
            size=f"{needed / (1024 ** 2):.0f}", folder=dest_dir)
    return None


# How long a copy into ~/AppImages waits for another to finish (the
# first-run copy of a large AppImage on a slow disk).
INSTALL_WAIT_S = 300


def _install_appimage_file(src: str, dest: str, sha256: str | None = None) -> None:
    """Copy src onto dest so that dest is always either the old file or the
    complete new one, and, given its *sha256* (an update), only that file,
    with the old one kept (_keep_previous). Copies take turns, in the order
    they began: an update installed while the first-run copy ran was
    replaced by that older copy when it finished. Raises on failure."""
    from tuxtalk import single_instance
    # No private folder for the lock (a hostile /tmp) raises: copying anyway
    # could put the older file last.
    with single_instance.open_lock("appimage-install.lock") as lock:
        if not single_instance.claim(lock, wait_s=INSTALL_WAIT_S):
            raise OSError(tr("another copy into ~/AppImages didn't finish"))
        _copy_into_place(src, dest, sha256)


def _copy_into_place(src: str, dest: str, sha256: str | None) -> None:
    """_install_appimage_file's copy, its lock held. The copy goes to a
    hidden sibling first and is renamed into place: os.replace() unlinks a
    running AppImage rather than writing into it ("Text file busy"), and a
    full disk or a quit part-way through leaves dest untouched; the partial
    copy is removed. With *sha256*, the copy must be the file checked at
    download: one swapped in the folder since never goes in."""
    import glob
    import shutil
    import tempfile
    from tuxtalk.download_utils import STALE_PARTIAL_S, file_sha256, remove_stale_files
    dest_dir = os.path.dirname(dest)
    os.makedirs(dest_dir, exist_ok=True)
    prefix = f".{os.path.basename(dest)}."
    remove_stale_files(dest_dir, glob.escape(prefix) + "*.part", STALE_PARTIAL_S)
    fd, staging_path = tempfile.mkstemp(dir=dest_dir, prefix=prefix, suffix=".part")
    os.close(fd)
    try:
        shutil.copy2(src, staging_path)
        if sha256 and file_sha256(staging_path) != sha256.strip().lower():
            raise ValueError(tr("the update changed after TuxTalk checked it"))
        os.chmod(staging_path, 0o755)
        if sha256:
            _keep_previous(dest)
        os.replace(staging_path, dest)
    except BaseException:
        try:
            os.remove(staging_path)
        except OSError as e:    # the copy's own error is the one to raise
            logger.warning(f"Couldn't remove the partial copy {staging_path}: {e}")
        raise


def previous_appimage() -> str:
    """Where the version an update replaced is kept until the new one is up."""
    return os.path.join(installation.APPIMAGE_DIR, f".{installation.APPIMAGE_NAME}.previous")


def _keep_previous(dest: str) -> None:
    """Keep the AppImage at *dest*, about to be replaced, as
    previous_appimage(), by a second name for the same file: no copy, and no
    moment without a TuxTalk at *dest*. One kept already stays: the version
    at *dest* then never came up. Where the disk can't do it the update goes
    in without one to go back to."""
    try:
        os.link(dest, previous_appimage())
    except (FileNotFoundError, FileExistsError):
        pass        # nothing there yet, or an older one that did start
    except OSError as e:
        logger.warning(f"Couldn't keep the version before the update: {e}")


def drop_previous_appimage() -> None:
    """This version came up, so the one an update replaced isn't needed any
    more: handover_script starts nothing else from here on."""
    try:
        with contextlib.suppress(FileNotFoundError):
            os.remove(previous_appimage())
    except OSError as e:
        logger.warning(f"Couldn't remove the version before the update: {e}")


def install_appimage_update(
    download: Downloaded,
    progress_callback: Optional[Callable[[str, int], None]] = None
) -> Tuple[bool, str]:
    """Put the downloaded AppImage *download*, as checked, in place at
    APPIMAGE_PATH (~/AppImages/TuxTalk.AppImage), telling
    *progress_callback(message, percent)* if given. Returns (whether it
    worked, a message). Nothing is restarted: only the tray does that
    cleanly (restart_app stops the dictation service, then starts the new
    copy), so the caller asks it afterwards."""
    downloaded_path = download.path
    try:
        if progress_callback:
            progress_callback(tr("Installing update..."), 90)

        space_problem = _not_enough_space(downloaded_path, installation.APPIMAGE_DIR)
        if space_problem:
            logger.error(f"Could not install the update: {space_problem}")
            return (False, tr("Could not install the update. {why}").format(why=space_problem))

        if progress_callback:
            progress_callback(tr("Copying to AppImages folder..."), 95)
        _install_appimage_file(downloaded_path, installation.APPIMAGE_PATH, download.sha256)

        if progress_callback:
            progress_callback(tr("Update installed!"), 100)

        # Only this download: the folder is shared, and the tray and
        # Preferences may each be downloading an update into it.
        try:
            os.remove(downloaded_path)
        except OSError as e:
            logger.info(f"Couldn't remove the downloaded update: {e}")

        logger.info(f"Update installed to {installation.APPIMAGE_PATH}")

        # Tells the new version it was just updated, so it can say so.
        try:
            just_updated_file = os.path.join(installation.APPIMAGE_DIR, ".tuxtalk_just_updated")
            with open(just_updated_file, "w") as f:
                from tuxtalk import __version__
                f.write(__version__)
        except OSError as e:    # only the "updated" notice is lost
            logger.info(f"Couldn't leave the just-updated note: {e}")

        return (True, tr("Update installed."))

    except Exception as e:
        logger.error(f"Failed to install update: {e}")
        return (False, tr("Failed to install update: {error}").format(error=e))


def copy_appimage_to_standard_location() -> Tuple[bool, str]:
    """Copy the AppImage running to ~/AppImages/TuxTalk.AppImage. Returns
    (whether it worked, a message)."""
    current_path = installation.get_running_appimage_path()
    if not current_path:
        return (False, tr("Not running from an AppImage."))

    try:
        space_problem = _not_enough_space(current_path, installation.APPIMAGE_DIR)
        if space_problem:
            logger.error(f"Could not copy the AppImage. {space_problem}")
            return (False, space_problem)

        # The desktop launcher and autostart already point at APPIMAGE_PATH,
        # so it must never hold a half-written copy.
        _install_appimage_file(current_path, installation.APPIMAGE_PATH)

        logger.info(f"AppImage copied to {installation.APPIMAGE_PATH}")
        return (True, tr("AppImage installed to:\n{file}").format(file=installation.APPIMAGE_PATH))

    except Exception as e:
        logger.error(f"Failed to copy AppImage: {e}")
        return (False, tr("Failed to copy AppImage: {error}").format(error=e))


def check_just_updated() -> Optional[str]:
    """The version before an update just installed, for its notice, or
    None; this very version when the new one didn't start and
    handover_script came back to it. install_appimage_update leaves a marker
    file saying it before the restart; it's deleted once read."""
    # A 0.14.x (TalkType) updater leaves the marker under the old name.
    for marker in (".tuxtalk_just_updated", ".talktype_just_updated"):
        just_updated_file = os.path.join(installation.APPIMAGE_DIR, marker)
        if os.path.exists(just_updated_file):
            break
    else:
        return None

    try:
        with open(just_updated_file, "r") as f:
            previous_version = f.read().strip()

        # Delete the flag file
        os.remove(just_updated_file)

        return previous_version
    except (OSError, UnicodeDecodeError) as e:
        logger.info(f"Error checking just_updated flag: {e}")
        # Try to clean up the file anyway
        try:
            os.remove(just_updated_file)
        except OSError:
            pass        # it can't be read or removed: nothing more to do about a note
        return None
