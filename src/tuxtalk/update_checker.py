"""Asks GitHub whether a newer TuxTalk (and GNOME extension) has been
released, and fetches a release's notes. Putting an update in place is update_install;
how this TuxTalk was installed is installation.
"""

import json
import logging
import re
import threading
import urllib.request
import urllib.error
from pathlib import Path
from typing import Optional, Tuple

from . import gnome_extensions
from .extension_helper import EXTENSION_UUID

logger = logging.getLogger(__name__)

# GitHub API endpoint for latest release
GITHUB_API_URL = "https://api.github.com/repos/ronb1964/TuxTalk/releases/latest"

# GitHub raw content URL for fetching extension metadata from a specific tag
GITHUB_RAW_URL = "https://raw.githubusercontent.com/ronb1964/TuxTalk"


def get_current_version() -> str:
    """This TuxTalk's version ("0.28.0")."""
    from . import __version__
    return __version__


# The D-Bus signal carries an extension's version as a signed 32-bit number.
_MAX_EXTENSION_VERSION = 2**31 - 1


def _extension_version(metadata, where: str) -> Optional[int]:
    """The "version" of an extension's metadata.json read from *where*: a
    whole number the D-Bus signal can carry, else None, logged. Compared
    with the other one, a string there failed the whole check."""
    version = metadata.get("version") if isinstance(metadata, dict) else None
    if isinstance(version, int) and not isinstance(version, bool) \
            and 0 <= version <= _MAX_EXTENSION_VERSION:
        return version
    logger.warning(f"The extension's metadata.json {where} has no usable version: "
                   f"{version!r}")
    return None


def get_extension_version() -> Optional[int]:
    """The installed GNOME extension's version (2), from its metadata.json;
    None when it isn't installed or that can't be read."""
    ext_path = Path(gnome_extensions.extension_folder(EXTENSION_UUID)) / "metadata.json"

    if not ext_path.exists():
        return None

    try:
        with open(ext_path, "r", encoding="utf-8") as f:
            metadata = json.load(f)
    except (OSError, ValueError) as e:
        logger.warning(f"Could not read extension version: {e}")
        return None
    return _extension_version(metadata, "installed")


def compare_versions(current: str, latest: str) -> bool:
    """Whether the version *latest* ("v0.5.0") is newer than *current*
    ("0.4.0")."""
    def parse_version(v: str) -> Tuple[int, ...]:
        """Parse version string to tuple of integers."""
        # Remove 'v' prefix if present
        v = v.lstrip("v")
        # Split on dots and convert to integers
        parts = []
        for part in v.split("."):
            # Handle parts like "0-beta" by taking just the number
            num_match = re.match(r"(\d+)", part)
            if num_match:
                parts.append(int(num_match.group(1)))
            else:
                parts.append(0)
        return tuple(parts)

    return parse_version(latest) > parse_version(current)


def fetch_extension_version_from_release(tag: str) -> Optional[int]:
    """The GNOME extension's version in the release tagged *tag* ("v0.5.0"),
    from its metadata.json on GitHub, to compare with the installed one;
    None when it couldn't be read."""
    # URL to the extension metadata.json in the repo at the given tag
    metadata_url = f"{GITHUB_RAW_URL}/{tag}/gnome-extension/{EXTENSION_UUID}/metadata.json"

    try:
        request = urllib.request.Request(
            metadata_url,
            headers={"User-Agent": "TuxTalk-UpdateChecker"}
        )

        with urllib.request.urlopen(request, timeout=10) as response:
            data = json.loads(response.read().decode("utf-8"))
        return _extension_version(data, f"in {tag}")

    except urllib.error.HTTPError as e:
        logger.debug(f"Could not fetch extension metadata for {tag}: {e.code}")
        return None
    except Exception as e:      # offline, or an odd answer: the extension check waits
        logger.info(f"Error fetching extension version for {tag}: {e}")
        return None


def fetch_release_by_tag(tag: str) -> Optional[dict]:
    """The GitHub release tagged *tag* ("v0.5.1", the v optional): its
    notes ("body") and its page ("html_url"); None when it couldn't be
    read."""
    # Ensure tag has 'v' prefix
    if not tag.startswith("v"):
        tag = f"v{tag}"

    url = f"https://api.github.com/repos/ronb1964/TuxTalk/releases/tags/{tag}"

    try:
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": "TuxTalk-UpdateChecker",
                "Accept": "application/vnd.github.v3+json"
            }
        )

        with urllib.request.urlopen(request, timeout=10) as response:
            data = json.loads(response.read().decode("utf-8"))
            return {
                "tag_name": data.get("tag_name", ""),
                "name": data.get("name", ""),
                "body": data.get("body", ""),
                "html_url": data.get("html_url", ""),
                "published_at": data.get("published_at", ""),
            }

    except urllib.error.HTTPError as e:
        logger.debug(f"Could not fetch release for {tag}: {e.code}")
        return None
    except Exception as e:      # offline, or an odd answer: no release notes this time
        logger.info(f"Error fetching release {tag}: {e}")
        return None


def get_releases_url() -> str:
    """Get the URL to the GitHub releases page."""
    return "https://github.com/ronb1964/TuxTalk/releases"


# Why this thread's last fetch_latest_release() failed: ("network" | "http" |
# "other", HTTP code or None), so the message can say what really happened.
# One per thread: the tray's daily check and a manual one can overlap.
_fetch_error = threading.local()


def _fetch_failure_message():
    kind, code = getattr(_fetch_error, "reason", ("other", None))
    if kind == "network":
        return "Could not connect to GitHub. Check your internet connection."
    if kind == "http" and code in (403, 429):
        return "GitHub is limiting update checks right now. Try again later."
    if kind == "http":
        return (f"GitHub couldn't give TuxTalk's release information (error {code}). "
                "Try again later.")
    return "Couldn't check for updates. Try again later."


def fetch_latest_release() -> Optional[dict]:
    """The latest GitHub release: "tag_name" ("v0.5.0"), "body" (its notes,
    in markdown), "html_url" (its page), "appimage_url", "deb_url",
    "rpm_url" and "checksums_url" (SHA256SUMS.txt), each None when the
    release has no such file, and "appimage_name", "deb_name" and
    "rpm_name" for the files it has. None when it couldn't be read."""
    try:
        # Create request with User-Agent (GitHub requires this)
        request = urllib.request.Request(
            GITHUB_API_URL,
            headers={
                "User-Agent": "TuxTalk-UpdateChecker",
                "Accept": "application/vnd.github.v3+json"
            }
        )

        with urllib.request.urlopen(request, timeout=10) as response:
            data = json.loads(response.read().decode("utf-8"))

            # Extract useful info
            result = {
                "tag_name": data.get("tag_name", ""),
                "name": data.get("name", ""),
                "body": data.get("body", ""),
                "html_url": data.get("html_url", ""),
                "published_at": data.get("published_at", ""),
                "appimage_url": None,
                "checksums_url": None,
                "rpm_url": None,
                "deb_url": None,
            }

            # Find the AppImage, package and checksums URLs in the assets
            for asset in data.get("assets", []):
                name = asset.get("name", "").lower()
                url = asset.get("browser_download_url", "")

                if name in ("sha256sums.txt", "checksums.txt"):
                    result["checksums_url"] = url
                elif name.endswith(".appimage"):
                    result["appimage_url"] = url
                    result["appimage_name"] = asset.get("name", "")
                elif name.endswith(".rpm"):
                    result["rpm_url"] = url
                    result["rpm_name"] = asset.get("name", "")
                elif name.endswith(".deb"):
                    result["deb_url"] = url
                    result["deb_name"] = asset.get("name", "")

            return result

    except urllib.error.HTTPError as e:
        _fetch_error.reason = ("http", e.code)
        if e.code == 403:
            logger.warning("GitHub API rate limit exceeded. Try again later.")
        else:
            logger.warning(f"GitHub API error: {e.code} {e.reason}")
        return None
    except urllib.error.URLError as e:
        _fetch_error.reason = ("network", None)
        logger.warning(f"Network error checking for updates: {e.reason}")
        return None
    except Exception as e:
        _fetch_error.reason = ("other", None)
        logger.warning(f"Error fetching latest release: {e}")
        return None


def check_for_updates() -> dict:
    """Compare this TuxTalk and its GNOME extension with the latest GitHub
    release. Returns "success", and "error" when it failed; this TuxTalk's
    version and the latest ("current_version", "latest_version") and
    whether it's newer ("update_available"); the same for the extension
    ("extension_current", None when not installed, "extension_latest",
    "extension_update"); and the release itself ("release")."""
    result = {
        "success": False,
        "error": None,
        "current_version": get_current_version(),
        "latest_version": None,
        "update_available": False,
        "extension_current": get_extension_version(),
        "extension_latest": None,
        "extension_update": False,
        "release": None,
    }

    # Fetch latest release
    release = fetch_latest_release()
    if not release:
        result["error"] = _fetch_failure_message()
        return result

    result["release"] = release

    # Parse latest version from tag (strip 'v' prefix)
    tag = release.get("tag_name", "")
    latest_version = tag.lstrip("v") if tag else None
    result["latest_version"] = latest_version

    # Check if AppImage update is available
    if latest_version and result["current_version"] != "unknown":
        result["update_available"] = compare_versions(
            result["current_version"],
            latest_version
        )

    # Check extension update - smart comparison
    # Fetch the extension version from the release to compare with installed version
    tag = release.get("tag_name", "")
    if tag:
        latest_ext_version = fetch_extension_version_from_release(tag)
        result["extension_latest"] = latest_ext_version

        # Not installed is no update (it would be a new install), and a
        # version not known means none is offered.
        if result["extension_current"] is not None and latest_ext_version is not None:
            result["extension_update"] = latest_ext_version > result["extension_current"]

    result["success"] = True
    return result


def open_release_page(url: str):
    """Open the release page in the browser (web_links.show_web_page)."""
    from gi.repository import GLib
    from .web_links import show_web_page
    try:
        show_web_page(url)
    except GLib.Error as e:
        logger.error(f"Could not open the release page {url}: {e.message}")


def should_check_today(last_check: str) -> bool:
    """Whether today's update check is still to do: *last_check*, the last
    one's ISO time, is empty, unreadable or before today."""
    from datetime import datetime, date

    if not last_check:
        return True

    try:
        # Parse the ISO timestamp
        last_check_time = datetime.fromisoformat(last_check)
        last_check_date = last_check_time.date()
        today = date.today()
        return last_check_date < today
    except (ValueError, TypeError):
        # Invalid timestamp, check anyway
        return True


def get_current_timestamp() -> str:
    """The time now, as an ISO timestamp."""
    from datetime import datetime
    return datetime.now().isoformat()
