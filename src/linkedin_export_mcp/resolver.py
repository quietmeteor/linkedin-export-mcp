"""Resolve which archive is active, with runtime loading from the chat.

Keeps the "which file am I reading" concern out of the tool definitions so
the server module stays a thin layer of MCP tools.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import locate
from .archive import ArchiveError, LinkedInArchive


@dataclass
class Resolved:
    archive: LinkedInArchive
    source: str  # human-readable note on where the path came from


class ArchiveResolver:
    """Holds the session's active archive and knows how to find one."""

    def __init__(self) -> None:
        self._active: LinkedInArchive | None = None
        self._source: str | None = None

    # -- explicit loading --------------------------------------------------

    def load(self, path: str, remember: bool = True) -> Resolved:
        """Load an archive from an explicit path (ZIP or folder)."""
        archive = LinkedInArchive(path)  # raises ArchiveError if unusable
        self._active = archive
        self._source = f"loaded from chat: {path}"
        if remember:
            locate.remember(path)
        return Resolved(archive, self._source)

    def clear(self) -> None:
        self._active = None
        self._source = None
        locate.forget()

    # -- resolution --------------------------------------------------------

    def resolve(self, auto: bool = True) -> Resolved:
        """Return the active archive, resolving one if needed.

        Order: session-loaded -> remembered -> env var -> (optional)
        single auto-detected candidate. Raises ArchiveError with actionable
        guidance if nothing can be resolved.
        """
        if self._active is not None:
            return Resolved(self._active, self._source or "session")

        remembered = locate.recall()
        if remembered:
            return self._adopt(remembered, f"remembered: {remembered}")

        env = locate.env_path()
        if env:
            return self._adopt(env, f"LINKEDIN_EXPORT_PATH: {env}")

        if auto:
            candidates = locate.find_candidates()
            if len(candidates) == 1:
                p = str(candidates[0]["path"])
                return self._adopt(p, f"auto-detected: {p}")
            if len(candidates) > 1:
                listing = "\n".join(
                    f"  - {c['path']}  ({c['kind']})" for c in candidates
                )
                raise ArchiveError(
                    "Multiple LinkedIn exports found. Load one with "
                    "load_archive(path), e.g. the newest:\n"
                    f"  load_archive({candidates[0]['path']!r})\n"
                    f"Candidates:\n{listing}"
                )

        raise ArchiveError(
            "No LinkedIn export loaded. Either drop the path in the chat and "
            "call load_archive('C:/path/to/Basic_LinkedInDataExport.zip'), "
            "set the LINKEDIN_EXPORT_PATH env var, or place the export in your "
            "Downloads folder and call autodetect_archive()."
        )

    def _adopt(self, path: str, source: str) -> Resolved:
        archive = LinkedInArchive(path)
        self._active = archive
        self._source = source
        return Resolved(archive, source)

    @property
    def source(self) -> str | None:
        return self._source
