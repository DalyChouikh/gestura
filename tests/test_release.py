"""The release page is written from the changelog, so the two must always name the same version."""

import importlib.util
from pathlib import Path

import pytest

from gestura import __version__

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("release_notes", ROOT / "installer" / "release_notes.py")
release_notes = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release_notes)

LOG = "# Changelog\n\n## 1.2.0\n\n- New\n\n## 1.1.0\n\n- Old\n"


def test_the_notes_are_the_versions_own_section():
    assert release_notes.notes("v1.2.0", "1.2.0", LOG) == "- New\n"
    assert release_notes.notes("v1.1.0", "1.1.0", LOG) == "- Old\n"


def test_a_tag_that_does_not_match_stops_the_release():
    with pytest.raises(ValueError, match=r"says 1\.1\.0"):
        release_notes.notes("v1.2.0", "1.1.0", LOG)
    with pytest.raises(ValueError, match="no section"):
        release_notes.notes("v1.3.0", "1.3.0", LOG)


def test_this_version_is_in_the_changelog():
    assert release_notes.notes(f"v{__version__}", __version__, (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
