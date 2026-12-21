"""Locate and remember a LinkedIn export archive.

This module makes the server usable *without* editing MCP config. It can:

  * discover export archives sitting in common download locations, and
  * remember the last archive you loaded (in a small state file), so a path
    you set once from the chat survives client restarts.

Resolution order used by the server (see ``resolver`` below):

  1. an archive explicitly loaded this session (``load``),
  2. the last archive remembered in the state file,
  3. the ``LINKEDIN_EXPORT_PATH`` environment variable,
  4. auto-detection from common folders (used only when a single best
     candidate is found).
"""

from __future__ import annotations

import json
import os
import zipfile
from pathlib import Path

# Filename fragments that identify a LinkedIn export (case-insensitive).
_NAME_HINTS = ("linkedin", "export")
# A folder counts as an extracted export if it directly contains this file.
_MARKER_FILE = "Profile.csv"

_STATE_DIR = Path.home() / ".linkedin-export-mcp"
_STATE_FILE = _STATE_DIR / "state.json"


def _search_dirs() -> list[Path]:
    """Common places a downloaded export tends to land."""
    home = Path.home()
    candidates = [
        home / "Downloads",
        home / "Desktop",
        home / "Documents",
        home,
        Path.cwd(),
    ]
    seen: set[Path] = set()
    out: list[Path] = []
    for d in candidates:
        try:
            resolved = d.resolve()
        except OSError:
            continue
        if resolved in seen or not resolved.is_dir():
            continue
        seen.add(resolved)
        out.append(resolved)
    return out


def _looks_like_export_zip(path: Path) -> bool:
    name = path.name.lower()
    if not all(h in name for h in _NAME_HINTS):
        return False
    try:
        with zipfile.ZipFile(path) as zf:
            return any(Path(n).name == _MARKER_FILE for n in zf.namelist())
    except (zipfile.BadZipFile, OSError):
        return False


def _looks_like_export_dir(path: Path) -> bool:
    return (path / _MARKER_FILE).is_file()


def find_candidates(dirs: list[Path] | None = None) -> list[dict[str, object]]:
    """Return discovered export archives, most-recently-modified first.

    Each entry is ``{"path": str, "kind": "zip"|"folder", "mtime": float}``.

    Args:
        dirs: Directories to scan. Defaults to common download locations;
            mainly overridden in tests.
    """
    found: list[tuple[float, Path, str]] = []
    for base in dirs or _search_dirs():
        # Zips: only shallow scan of the base dir to stay fast.
        try:
            entries = list(base.iterdir())
        except OSError:
            continue
        for entry in entries:
            try:
                if entry.is_file() and entry.suffix.lower() == ".zip":
                    if _looks_like_export_zip(entry):
                        found.append((entry.stat().st_mtime, entry, "zip"))
                elif entry.is_dir() and _looks_like_export_dir(entry):
                    found.append((entry.stat().st_mtime, entry, "folder"))
            except OSError:
                continue

    # De-duplicate by resolved path, keep newest.
    best: dict[Path, tuple[float, str]] = {}
    for mtime, path, kind in found:
        rp = path.resolve()
        if rp not in best or mtime > best[rp][0]:
            best[rp] = (mtime, kind)

    ordered = sorted(best.items(), key=lambda kv: kv[1][0], reverse=True)
    return [
        {"path": str(p), "kind": kind, "mtime": mtime}
        for p, (mtime, kind) in ordered
    ]


def _read_state() -> dict:
    try:
        return json.loads(_STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _write_state(state: dict) -> None:
    """Persist state readable by the current user only.

    The state file can hold an API access token, so it is created with mode
    0600 inside a 0700 directory (on POSIX; Windows ignores these modes and
    relies on the per-user profile ACLs). Files written by older versions are
    tightened on the next write.
    """
    try:
        _STATE_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(_STATE_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(state, fh)
        os.chmod(_STATE_FILE, 0o600)
    except OSError:
        # Persisting is a convenience; never fail the caller over it.
        pass


def _update_state(**changes: object) -> None:
    state = _read_state()
    for key, value in changes.items():
        if value is None:
            state.pop(key, None)
        else:
            state[key] = value
    _write_state(state)


# -- archive path ----------------------------------------------------------


def remember(path: str | Path) -> None:
    """Persist the given path as the last-used archive (marks source=archive)."""
    _update_state(path=str(path), last="archive")


def recall() -> str | None:
    """Return the last remembered archive path, if any and still present."""
    path = _read_state().get("path")
    if path and Path(path).exists():
        return path
    return None


def forget() -> None:
    """Clear the remembered archive path (and source marker if it was archive)."""
    state = _read_state()
    state.pop("path", None)
    if state.get("last") == "archive":
        state.pop("last", None)
    _write_state(state)


def env_path() -> str | None:
    """The LINKEDIN_EXPORT_PATH env var, if set and pointing somewhere real."""
    path = os.environ.get("LINKEDIN_EXPORT_PATH")
    if path and Path(path).exists():
        return path
    return None


# -- API token -------------------------------------------------------------


def remember_token(token: str) -> None:
    """Persist an API access token (marks source=api)."""
    _update_state(token=token, last="api")


def recall_token() -> str | None:
    """Return the remembered API access token, if any."""
    token = _read_state().get("token")
    return token or None


def forget_token() -> None:
    """Clear the remembered API token (and source marker if it was api)."""
    state = _read_state()
    state.pop("token", None)
    if state.get("last") == "api":
        state.pop("last", None)
    _write_state(state)


def env_token() -> str | None:
    """The LINKEDIN_ACCESS_TOKEN env var, if set."""
    return os.environ.get("LINKEDIN_ACCESS_TOKEN") or None


def last_source() -> str | None:
    """Which source was most recently used: "api", "archive", or None."""
    return _read_state().get("last")
