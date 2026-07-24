"""Reader for a LinkedIn data-export archive.

LinkedIn lets you download a full copy of your own data from
Settings -> Data Privacy -> "Get a copy of your data". The result is a ZIP
containing a collection of CSV files (Profile.csv, Positions.csv, ...).

This module reads those CSVs from either the ZIP itself or an already
extracted folder, without unpacking anything to disk. It is deliberately
tolerant: filenames have drifted over the years, some files carry a notes
preamble before the real header, and any given export may be missing files
depending on what the account contains.
"""

from __future__ import annotations

import csv
import io
import zipfile
from pathlib import Path


class ArchiveError(Exception):
    """Raised when the configured archive path cannot be used."""


# Canonical section name -> candidate file names seen across export versions.
# Matching is case-insensitive and ignores the ".csv" suffix.
SECTION_FILES: dict[str, tuple[str, ...]] = {
    "profile": ("Profile",),
    "positions": ("Positions",),
    "education": ("Education",),
    "skills": ("Skills",),
    "certifications": ("Certifications",),
    "languages": ("Languages",),
    "projects": ("Projects",),
    "publications": ("Publications",),
    "honors": ("Honors", "Honors and Awards"),
    "courses": ("Courses",),
    "volunteering": ("Volunteering", "Volunteering Experiences"),
    "connections": ("Connections",),
    "emails": ("Email Addresses", "Email Address", "Emails"),
    "recommendations_received": ("Recommendations Received", "Recommendations_Received"),
    "recommendations_given": ("Recommendations Given", "Recommendations_Given"),
    "endorsements_received": (
        "Endorsement Received Info",
        "Endorsement_Received_Info",
    ),
    "phone_numbers": ("PhoneNumbers", "Phone Numbers"),
    "websites": ("Websites",),
    "rich_media": ("Rich Media", "Rich_Media"),
}

# Sections whose CSV begins with a free-text "Notes:" preamble before the
# real header row. We locate the header by the column it is known to contain.
PREAMBLE_HEADER_HINTS: dict[str, str] = {
    "connections": "First Name",
}


class LinkedInArchive:
    """Lazy, read-only view over a LinkedIn export (ZIP or folder)."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        if not self.path.exists():
            raise ArchiveError(f"Archive path does not exist: {self.path}")
        self._is_zip = self.path.is_file() and zipfile.is_zipfile(self.path)
        if not self._is_zip and not self.path.is_dir():
            raise ArchiveError(
                f"Archive path is neither a ZIP file nor a directory: {self.path}"
            )
        # Map of lowercased stem -> the entry used to open it.
        self._index: dict[str, str] = self._build_index()

    # -- discovery ---------------------------------------------------------

    def _build_index(self) -> dict[str, str]:
        index: dict[str, str] = {}
        if self._is_zip:
            with zipfile.ZipFile(self.path) as zf:
                for name in zf.namelist():
                    if name.endswith("/"):
                        continue
                    stem = Path(name).stem.lower()
                    index.setdefault(stem, name)
        else:
            for p in self.path.rglob("*.csv"):
                index.setdefault(p.stem.lower(), str(p.relative_to(self.path)))
        return index

    def _resolve(self, section: str) -> str | None:
        """Return the archive entry for a canonical section, or None."""
        for candidate in SECTION_FILES.get(section, (section,)):
            entry = self._index.get(candidate.lower())
            if entry:
                return entry
        return None

    def available_sections(self) -> list[str]:
        """Canonical section names present in this archive."""
        return sorted(s for s in SECTION_FILES if self._resolve(s) is not None)

    def list_files(self) -> list[str]:
        """Every CSV file name found in the archive."""
        return sorted(self._index.values())

    # -- reading -----------------------------------------------------------

    def _read_text(self, entry: str) -> str:
        if self._is_zip:
            with zipfile.ZipFile(self.path) as zf:
                data = zf.read(entry)
        else:
            data = (self.path / entry).read_bytes()
        # utf-8-sig strips the BOM LinkedIn sometimes emits.
        return data.decode("utf-8-sig", errors="replace")

    def read_rows(self, section: str) -> list[dict[str, str]]:
        """Rows for a canonical section as a list of dicts.

        Returns an empty list if the section is absent. Header preambles
        (e.g. the notes block in Connections.csv) are skipped automatically.
        """
        entry = self._resolve(section)
        if entry is None:
            return []
        text = self._read_text(entry)

        hint = PREAMBLE_HEADER_HINTS.get(section)
        if hint:
            text = _strip_preamble(text, hint)

        reader = csv.DictReader(io.StringIO(text))
        rows: list[dict[str, str]] = []
        for row in reader:
            cleaned = {
                (k.strip() if k else k): (v.strip() if isinstance(v, str) else v)
                for k, v in row.items()
                if k is not None
            }
            if any(cleaned.values()):
                rows.append(cleaned)
        return rows

    def summary(self) -> dict[str, object]:
        """A quick description of what this archive contains."""
        sections = self.available_sections()
        counts = {s: len(self.read_rows(s)) for s in sections}
        kind = "zip" if self._is_zip else "folder"
        return {
            "source": str(self.path),
            "kind": kind,
            "available_sections": sections,
            "row_counts": counts,
        }

    def read_file(self, filename: str) -> list[dict[str, str]]:
        """Rows for a raw CSV file name (with or without .csv)."""
        stem = Path(filename).stem.lower()
        entry = self._index.get(stem)
        if entry is None:
            raise ArchiveError(f"File not found in archive: {filename}")
        text = self._read_text(entry)
        return [dict(r) for r in csv.DictReader(io.StringIO(text))]


def _strip_preamble(text: str, header_hint: str) -> str:
    """Drop any notes lines before the real header row.

    LinkedIn prefixes some CSVs with a "Notes:" block and a blank line. We
    scan for the first line that starts with the known header column and
    treat everything from there on as the actual CSV.
    """
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.lstrip().lower().startswith(header_hint.lower()):
            return "\n".join(lines[i:])
    return text
