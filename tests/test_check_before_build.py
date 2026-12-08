"""The pre-build gate's CHANGELOG check (check-before-build.py, CLAUDE.md
Step 2): a release's entries are under [Unreleased] until the version bump
names the section [X.Y.Z], and a rebuild after the bump must still pass."""
import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent


@pytest.fixture
def gate(monkeypatch):
    """check-before-build.py as a module, reading the CHANGELOG it's given."""
    spec = importlib.util.spec_from_file_location("gate", ROOT / "check-before-build.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    text = {}
    monkeypatch.setattr(module, "_read", lambda name: text["changelog"])

    def check(changelog, version):
        text["changelog"] = changelog
        return module.changelog_has_the_release(version)
    return check


OLDER = "## [0.26.0] - 2026-11-30\n\n- An older change.\n"


def test_unreleased_entries_count_before_the_bump(gate):
    ok, said = gate("# Changelog\n\n## [Unreleased]\n\n- One.\n- Two.\n\n" + OLDER, "0.27")
    assert ok and said == "[Unreleased] has 2 entries"


def test_the_section_the_bump_named_counts_for_a_rebuild(gate):
    ok, said = gate("# Changelog\n\n## [0.27.0] - 2026-12-08\n\n- One.\n\n" + OLDER, "0.27")
    assert ok and said == "[0.27.0] has 1 entries"


def test_an_older_release_section_never_counts(gate):
    ok, said = gate("# Changelog\n\n" + OLDER + "## [0.25.0]\n\n- Old.\n", "0.27")
    assert not ok and "no [Unreleased] or [0.27] section" in said


def test_a_point_release_needs_its_own_section(gate):
    ok, _ = gate("# Changelog\n\n## [0.27.0] - 2026-12-08\n\n- One.\n\n" + OLDER, "0.27.1")
    assert not ok
