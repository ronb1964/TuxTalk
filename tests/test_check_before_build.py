"""The pre-build gate's checks of the bookkeeping (scripts/check-before-build.py,
RELEASE.md Step 2): a release's entries are under [Unreleased] until the
version bump names the section [X.Y.Z], and a rebuild after the bump must
still pass; no CODE_HEALTH row is left open for a release already out; the
release's grade is recorded."""
import importlib.util

import pytest
from places import ROOT



@pytest.fixture
def module(monkeypatch):
    """scripts/check-before-build.py as a module, reading the files in its .files
    ({name: text}) instead of the repository's."""
    spec = importlib.util.spec_from_file_location("gate", ROOT / "scripts/check-before-build.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    loaded.files = {}
    monkeypatch.setattr(loaded, "_read", lambda name: loaded.files[name])
    return loaded


@pytest.fixture
def gate(module):
    """The CHANGELOG check, run on the CHANGELOG it's given."""
    def check(changelog, version):
        module.files["CHANGELOG.md"] = changelog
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
    ok, said = gate("# Changelog\n\n## [0.27.0] - 2026-12-08\n\n- One.\n\n" + OLDER, "0.27.1")
    assert not ok and "no [Unreleased] or [0.27.1] section" in said
    ok, said = gate("# Changelog\n\n## [0.27.1] - 2026-12-09\n\n- Fix.\n\n## [0.27.0]\n\n- One.\n",
                    "0.27.1")
    assert ok and said == "[0.27.1] has 1 entries"


def test_an_empty_unreleased_above_the_bumped_section_still_passes(gate):
    ok, said = gate("# Changelog\n\n## [Unreleased]\n\n## [0.27.0] - 2026-12-08\n\n- One.\n"
                    "- Two.\n\n" + OLDER, "0.27")
    assert ok and said == "[0.27.0] has 2 entries"


@pytest.mark.parametrize("header", ["## [0.270]", "## [0.26.1]", "## [0.27.1]", "### [0.27.0]"])
def test_other_sections_never_count_for_0_27(gate, header):
    ok, _ = gate(f"# Changelog\n\n{header}\n\n- One.\n\n" + OLDER, "0.27")
    assert not ok


def test_the_last_section_in_the_file_and_an_entry_right_under_its_header(gate):
    ok, said = gate("# Changelog\n\n" + OLDER + "## [0.27.0] - 2026-12-08\n- One.\n- Two.", "0.27")
    assert ok and said == "[0.27.0] has 2 entries"


@pytest.mark.parametrize("changelog", [
    "## [0.27.0]\n- \n\n" + OLDER,                                   # an empty bullet
    '[ref]: https://example.org "## [0.27.0]"\n\n- Unrelated.\n\n' + OLDER,
    "Notes ## [0.27.0] inline\n\n- Unrelated.\n\n" + OLDER,
])
def test_no_real_entry_never_passes(gate, changelog):
    ok, _ = gate("# Changelog\n\n" + changelog, "0.27")
    assert not ok


def _rows(*statuses):
    rows = "".join(f"| {n} | A finding | S | {status} |\n" for n, status in enumerate(statuses, 1))
    return "| # | Task | Size | Status |\n|---|---|---|---|\n" + rows


def test_a_row_open_for_a_release_already_out_stops_the_build(module):
    module.files["CODE_HEALTH.md"] = _rows("done 0.28", "open, 0.25", "partly done; the rest open, 0.22",
                                           "open, 0.30", "in progress, 0.29",
                                           "partly done. Open, 0.27: the rest")
    ok, said = module.nothing_left_open("0.29")
    assert not ok and "2 (0.25), 3 (0.22), 5 (0.29), 6 (0.27)" in said and "ask Ron" in said


def test_rows_for_later_releases_dont_stop_the_build(module):
    module.files["CODE_HEALTH.md"] = _rows("done 0.28", "open, 0.30", "open, 0.29.1")
    assert module.nothing_left_open("0.29") == (True, "no row open for 0.29 or an earlier release")


def test_a_point_release_is_after_the_release_it_fixes(module):
    module.files["CODE_HEALTH.md"] = _rows("open, 0.29")
    ok, said = module.nothing_left_open("0.29.1")
    assert not ok and "1 (0.29)" in said


GRADES = "| Release | Date | Grade |\n|---|---|---|\n| 0.28 | 2026-12-15 | B |\n"


def test_the_release_s_grade_must_be_recorded(module):
    module.files["CODE_HEALTH_GRADES.md"] = GRADES
    assert module.grade_recorded("0.28")[0]
    ok, said = module.grade_recorded("0.29")
    assert not ok and "no line for 0.29" in said


def test_a_point_release_counts_its_release_s_grade(module):
    module.files["CODE_HEALTH_GRADES.md"] = GRADES
    assert module.grade_recorded("0.28.1")[0]
    assert not module.grade_recorded("0.2")[0]
