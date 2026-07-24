"""Resolve which data source is active: a local export archive or the live API.

Keeps the "where does the data come from" concern out of the tool definitions.
Both source types expose the same ``read_rows`` / ``available_sections`` /
``summary`` interface, so the server tools treat them identically.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from . import locate
from .api import ApiError, LinkedInApiSource, Transport
from .archive import ArchiveError, LinkedInArchive


class DataSource(Protocol):
    """Common shape of both the archive and API sources."""

    path: str

    def read_rows(self, section: str) -> list[dict[str, str]]: ...
    def available_sections(self) -> list[str]: ...
    def list_files(self) -> list[str]: ...
    def summary(self) -> dict[str, object]: ...


@dataclass
class Resolved:
    data: DataSource
    origin: str  # human-readable note on where the data came from


class SourceResolver:
    """Holds the session's active data source and knows how to find one."""

    def __init__(self) -> None:
        self._active: DataSource | None = None
        self._origin: str | None = None

    # -- explicit selection ------------------------------------------------

    def load(self, path: str, remember: bool = True) -> Resolved:
        """Activate a local export archive from an explicit path."""
        archive = LinkedInArchive(path)  # raises ArchiveError if unusable
        self._set(archive, f"loaded from chat: {path}")
        if remember:
            locate.remember(path)
        return Resolved(self._active, self._origin)  # type: ignore[arg-type]

    def connect_api(
        self, token: str, remember: bool = True, transport: Transport | None = None
    ) -> Resolved:
        """Activate the live Member Data Portability API with an access token."""
        source = LinkedInApiSource(token, transport=transport)
        source.verify()  # one cheap call; raises ApiError on a bad token
        self._set(source, "connected to LinkedIn API (live)")
        if remember:
            locate.remember_token(token)
        return Resolved(self._active, self._origin)  # type: ignore[arg-type]

    def clear(self) -> None:
        self._active = None
        self._origin = None
        locate.forget()
        locate.forget_token()

    # -- resolution --------------------------------------------------------

    def resolve(self, auto: bool = True) -> Resolved:
        """Return the active source, resolving one if needed.

        Honors the most recently used source first, then falls back to the
        other, then to env vars, then (for archives) auto-detection. Raises
        ArchiveError with actionable guidance if nothing resolves.
        """
        if self._active is not None:
            return Resolved(self._active, self._origin or "session")

        # Ordered list of (resolver) callables based on what was used last.
        api_first = locate.last_source() == "api"
        steps = (
            [self._from_remembered_token, self._from_remembered_path]
            if api_first
            else [self._from_remembered_path, self._from_remembered_token]
        )
        steps += [self._from_env_token, self._from_env_path]

        for step in steps:
            resolved = step()
            if resolved is not None:
                return resolved

        if auto:
            resolved = self._from_autodetect()
            if resolved is not None:
                return resolved

        raise ArchiveError(
            "No LinkedIn data source active. Either:\n"
            "  - connect_api('<access token>') to read live data (EU/EEA), or\n"
            "  - load_archive('C:/path/to/Basic_LinkedInDataExport.zip'), or\n"
            "  - autodetect_archive() with an export in your Downloads folder."
        )

    # -- resolution steps --------------------------------------------------

    def _from_remembered_token(self) -> Resolved | None:
        token = locate.recall_token()
        if not token:
            return None
        try:
            source = LinkedInApiSource(token)
            return self._adopt(source, "remembered API token")
        except ApiError:
            return None

    def _from_env_token(self) -> Resolved | None:
        token = locate.env_token()
        if not token:
            return None
        try:
            source = LinkedInApiSource(token)
            return self._adopt(source, "LINKEDIN_ACCESS_TOKEN")
        except ApiError:
            return None

    def _from_remembered_path(self) -> Resolved | None:
        path = locate.recall()
        if not path:
            return None
        return self._adopt(LinkedInArchive(path), f"remembered: {path}")

    def _from_env_path(self) -> Resolved | None:
        path = locate.env_path()
        if not path:
            return None
        return self._adopt(LinkedInArchive(path), f"LINKEDIN_EXPORT_PATH: {path}")

    def _from_autodetect(self) -> Resolved | None:
        candidates = locate.find_candidates()
        if len(candidates) == 1:
            p = str(candidates[0]["path"])
            return self._adopt(LinkedInArchive(p), f"auto-detected: {p}")
        if len(candidates) > 1:
            listing = "\n".join(f"  - {c['path']}  ({c['kind']})" for c in candidates)
            raise ArchiveError(
                "Multiple LinkedIn exports found. Load one with "
                "load_archive(path), e.g. the newest:\n"
                f"  load_archive({candidates[0]['path']!r})\n"
                f"Candidates:\n{listing}"
            )
        return None

    # -- helpers -----------------------------------------------------------

    def _set(self, source: DataSource, origin: str) -> None:
        self._active = source
        self._origin = origin

    def _adopt(self, source: DataSource, origin: str) -> Resolved:
        self._set(source, origin)
        return Resolved(source, origin)

    @property
    def origin(self) -> str | None:
        return self._origin


# Backwards-compatible alias (the resolver used to be archive-only).
ArchiveResolver = SourceResolver
