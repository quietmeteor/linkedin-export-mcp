"""Tests for archive discovery, remembering, and resolution."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from linkedin_export_mcp import locate
from linkedin_export_mcp.archive import ArchiveError
from linkedin_export_mcp.resolver import ArchiveResolver

PROFILE_CSV = "First Name,Last Name,Headline\nAda,Lovelace,Pioneer\n"


def _make_zip(path: Path) -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("Profile.csv", PROFILE_CSV)
    return path


def _make_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    (path / "Profile.csv").write_text(PROFILE_CSV, encoding="utf-8")
    return path


@pytest.fixture(autouse=True)
def isolate_state(tmp_path, monkeypatch):
    """Point the state file at a temp location so tests never touch real state."""
    state_dir = tmp_path / "_state"
    monkeypatch.setattr(locate, "_STATE_DIR", state_dir)
    monkeypatch.setattr(locate, "_STATE_FILE", state_dir / "state.json")
    monkeypatch.delenv("LINKEDIN_EXPORT_PATH", raising=False)


def test_find_candidates_zip_and_dir(tmp_path):
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    _make_zip(downloads / "Basic_LinkedInDataExport_2026.zip")
    _make_dir(downloads / "LinkedInExport_extracted")
    # A non-matching zip should be ignored.
    _make_zip(downloads / "random.zip")  # name lacks linkedin/export hints

    results = locate.find_candidates(dirs=[downloads])
    kinds = sorted(r["kind"] for r in results)
    assert kinds == ["folder", "zip"]


def test_remember_and_recall(tmp_path):
    zp = _make_zip(tmp_path / "export.zip")
    locate.remember(zp)
    assert locate.recall() == str(zp)
    locate.forget()
    assert locate.recall() is None


def test_recall_ignores_missing_file(tmp_path):
    locate.remember(tmp_path / "gone.zip")
    assert locate.recall() is None


def test_resolver_load_and_resolve(tmp_path):
    zp = _make_zip(tmp_path / "export.zip")
    r = ArchiveResolver()
    loaded = r.load(str(zp))
    assert "loaded from chat" in loaded.source
    # A fresh resolver should recall the remembered path.
    r2 = ArchiveResolver()
    resolved = r2.resolve(auto=False)
    assert resolved.archive.read_rows("profile")[0]["First Name"] == "Ada"
    assert "remembered" in resolved.source


def test_resolver_raises_when_nothing(tmp_path):
    r = ArchiveResolver()
    with pytest.raises(ArchiveError):
        r.resolve(auto=False)


def test_resolver_load_bad_path():
    r = ArchiveResolver()
    with pytest.raises(ArchiveError):
        r.load("does/not/exist.zip")
