"""Tests for the archive reader using synthetic fixtures (no real data)."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest

from linkedin_export_mcp.archive import ArchiveError, LinkedInArchive

PROFILE_CSV = (
    "First Name,Last Name,Headline,Summary,Industry,Geo Location\n"
    "Ada,Lovelace,Analytical Engine Pioneer,I like math.,Computing,London\n"
)
POSITIONS_CSV = (
    "Company Name,Title,Description,Started On,Finished On\n"
    "Analytical Engine Co,Programmer,Wrote the first algorithm,Jan 1843,Dec 1843\n"
    "Royal Society,Fellow,,Jan 1844,\n"
)
SKILLS_CSV = "Name\nMathematics\nProgramming\n"
# Connections.csv carries a notes preamble before the real header.
CONNECTIONS_CSV = (
    "Notes:\n"
    '"When exporting your connection data, you may notice ..."\n'
    "\n"
    "First Name,Last Name,Company,Position\n"
    "Charles,Babbage,Analytical Engine Co,Inventor\n"
    "Mary,Somerville,Royal Society,Scientist\n"
)


def _build_zip(path: Path) -> None:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("Profile.csv", PROFILE_CSV)
        zf.writestr("Positions.csv", POSITIONS_CSV)
        zf.writestr("Skills.csv", SKILLS_CSV)
        zf.writestr("Connections.csv", CONNECTIONS_CSV)


@pytest.fixture
def zip_archive(tmp_path: Path) -> LinkedInArchive:
    zp = tmp_path / "export.zip"
    _build_zip(zp)
    return LinkedInArchive(zp)


@pytest.fixture
def dir_archive(tmp_path: Path) -> LinkedInArchive:
    d = tmp_path / "export"
    d.mkdir()
    (d / "Profile.csv").write_text(PROFILE_CSV, encoding="utf-8")
    (d / "Positions.csv").write_text(POSITIONS_CSV, encoding="utf-8")
    return LinkedInArchive(d)


def test_missing_path_raises(tmp_path: Path):
    with pytest.raises(ArchiveError):
        LinkedInArchive(tmp_path / "nope.zip")


def test_available_sections(zip_archive: LinkedInArchive):
    sections = zip_archive.available_sections()
    assert {"profile", "positions", "skills", "connections"} <= set(sections)


def test_read_profile(zip_archive: LinkedInArchive):
    rows = zip_archive.read_rows("profile")
    assert len(rows) == 1
    assert rows[0]["First Name"] == "Ada"
    assert rows[0]["Headline"] == "Analytical Engine Pioneer"


def test_read_positions(zip_archive: LinkedInArchive):
    rows = zip_archive.read_rows("positions")
    assert len(rows) == 2
    assert rows[0]["Title"] == "Programmer"
    # Empty trailing field is preserved as empty string.
    assert rows[1]["Finished On"] == ""


def test_connections_preamble_skipped(zip_archive: LinkedInArchive):
    rows = zip_archive.read_rows("connections")
    assert len(rows) == 2
    assert rows[0]["First Name"] == "Charles"
    assert rows[0]["Company"] == "Analytical Engine Co"


def test_absent_section_returns_empty(zip_archive: LinkedInArchive):
    assert zip_archive.read_rows("education") == []


def test_directory_archive(dir_archive: LinkedInArchive):
    assert dir_archive.read_rows("profile")[0]["Last Name"] == "Lovelace"
    assert len(dir_archive.read_rows("positions")) == 2
