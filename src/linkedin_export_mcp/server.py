"""LinkedIn Export MCP server.

Exposes read-only tools over your own LinkedIn data-export archive so an
MCP-compatible AI client (Claude Desktop, Claude Code, Cursor, ...) can read
and extract structured data from your profile.

You don't have to configure anything up front. From the chat you can:

  * "load my export at C:/path/to/export.zip"  -> load_archive(path)
  * "find my LinkedIn export"                  -> autodetect_archive()

The path you load is remembered across restarts. Setting the
LINKEDIN_EXPORT_PATH environment variable still works as a default.
"""

from __future__ import annotations

import json
from typing import Any

from mcp.server.fastmcp import FastMCP

from . import locate
from .api import ApiError, LinkedInApiSource
from .archive import ArchiveError
from .resolver import DataSource, SourceResolver

mcp = FastMCP("linkedin-export")
_resolver = SourceResolver()

# Errors a data source can raise while resolving or reading. Tools turn them
# into a readable message instead of a failed call, whichever source is active
# (an expired API token is as normal an outcome as a missing archive).
_SOURCE_ERRORS = (ArchiveError, ApiError)


def _dump(data: Any) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False)


def _archive() -> DataSource:
    """Resolve the active data source (archive or API) or raise with guidance."""
    return _resolver.resolve().data


# --------------------------------------------------------------------------
# Archive management (the "drop it in the chat" workflow)
# --------------------------------------------------------------------------


@mcp.tool()
def load_archive(path: str) -> str:
    """Load a LinkedIn export from a path, given right here in the chat.

    Point it at either the downloaded ZIP or a folder you extracted it into.
    The path is remembered, so you only need to do this once: it persists
    across restarts and future sessions until you change it.

    Args:
        path: Absolute path to the export ZIP or extracted folder.
    """
    try:
        resolved = _resolver.load(path)
    except _SOURCE_ERRORS as exc:
        return str(exc)
    return _dump(
        {**resolved.data.summary(), "loaded": True, "resolved_from": resolved.origin}
    )


@mcp.tool()
def autodetect_archive() -> str:
    """Find LinkedIn exports in common folders (Downloads, Desktop, ...).

    If exactly one is found it is loaded automatically. If several are found
    they are listed so you can pick one with load_archive().
    """
    candidates = locate.find_candidates()
    if not candidates:
        return (
            "No LinkedIn export found in Downloads, Desktop, Documents, or "
            "home. Download one from LinkedIn (Settings -> Data Privacy -> "
            "Get a copy of your data), then call load_archive(path)."
        )
    if len(candidates) == 1:
        path = str(candidates[0]["path"])
        try:
            resolved = _resolver.load(path)
        except ArchiveError as exc:
            return str(exc)
        return _dump(
            {**resolved.data.summary(), "loaded": True, "resolved_from": resolved.origin}
        )
    return _dump(
        {
            "loaded": False,
            "message": "Multiple exports found; load one with load_archive(path).",
            "candidates": candidates,
        }
    )


@mcp.tool()
def current_archive() -> str:
    """Show which archive is active and where it was resolved from."""
    try:
        resolved = _resolver.resolve()
    except _SOURCE_ERRORS as exc:
        return str(exc)
    return _dump({**resolved.data.summary(), "resolved_from": resolved.origin})


@mcp.tool()
def unload_archive() -> str:
    """Forget the active/remembered data source (archive path and API token)."""
    _resolver.clear()
    return (
        "Data source cleared. Use load_archive(path), autodetect_archive(), or "
        "connect_api(token) to set one."
    )


@mcp.tool()
def connect_api(token: str) -> str:
    """Connect to the live LinkedIn Member Data Portability API (EU/EEA only).

    Reads your data straight from LinkedIn instead of a downloaded ZIP, so it
    is always current and needs no manual export. The token is remembered
    across restarts.

    Get a token: create an app at https://developer.linkedin.com using the
    "Member Data Portability (Member) Default Company" page, request the
    "Member Data Portability API (Member)" product, then use the OAuth Token
    Generator Tool with scope r_dma_portability_self_serve. Paste that token
    here.

    Args:
        token: A LinkedIn OAuth access token with r_dma_portability_self_serve.
    """
    try:
        resolved = _resolver.connect_api(token)
    except ApiError as exc:
        return f"Could not connect: {exc}"
    return _dump(
        {**resolved.data.summary(), "connected": True, "resolved_from": resolved.origin}
    )


@mcp.tool()
def disconnect_api() -> str:
    """Disconnect from the live API and forget the remembered access token."""
    locate.forget_token()
    _resolver.clear()
    return "Disconnected from the LinkedIn API and cleared the saved token."


# --------------------------------------------------------------------------
# Profile data
# --------------------------------------------------------------------------


@mcp.tool()
def list_sections() -> str:
    """List the profile sections available in the active export archive.

    Use this to see what data is present before calling the specific tools.
    """
    try:
        arc = _archive()
    except _SOURCE_ERRORS as exc:
        return str(exc)
    return _dump(
        {
            "source": str(arc.path),
            "available_sections": arc.available_sections(),
            "files": arc.list_files(),
        }
    )


@mcp.tool()
def get_profile() -> str:
    """Get the core profile: name, headline, summary/about, location, industry."""
    try:
        rows = _archive().read_rows("profile")
    except _SOURCE_ERRORS as exc:
        return str(exc)
    if not rows:
        return "No Profile.csv found in the archive."
    return _dump(rows[0])


@mcp.tool()
def get_experience() -> str:
    """Get work experience / positions (company, title, dates, description)."""
    try:
        rows = _archive().read_rows("positions")
    except _SOURCE_ERRORS as exc:
        return str(exc)
    return _dump(rows) if rows else "No positions found in the archive."


@mcp.tool()
def get_education() -> str:
    """Get education history (school, degree, field, dates)."""
    try:
        rows = _archive().read_rows("education")
    except _SOURCE_ERRORS as exc:
        return str(exc)
    return _dump(rows) if rows else "No education entries found in the archive."


@mcp.tool()
def get_skills() -> str:
    """Get the list of skills on the profile."""
    try:
        rows = _archive().read_rows("skills")
    except _SOURCE_ERRORS as exc:
        return str(exc)
    return _dump(rows) if rows else "No skills found in the archive."


@mcp.tool()
def get_certifications() -> str:
    """Get licenses and certifications (name, authority, dates, url)."""
    try:
        rows = _archive().read_rows("certifications")
    except _SOURCE_ERRORS as exc:
        return str(exc)
    return _dump(rows) if rows else "No certifications found in the archive."


@mcp.tool()
def get_projects() -> str:
    """Get projects listed on the profile."""
    try:
        rows = _archive().read_rows("projects")
    except _SOURCE_ERRORS as exc:
        return str(exc)
    return _dump(rows) if rows else "No projects found in the archive."


@mcp.tool()
def get_recommendations(direction: str = "received") -> str:
    """Get recommendations.

    Args:
        direction: "received" (default) or "given".
    """
    section = (
        "recommendations_given"
        if direction.lower().startswith("giv")
        else "recommendations_received"
    )
    try:
        source = _archive()
        rows = source.read_rows(section)
    except _SOURCE_ERRORS as exc:
        return str(exc)
    if not rows:
        return f"No {section.replace('_', ' ')} found."
    if isinstance(source, LinkedInApiSource):
        # The live API has a single RECOMMENDATIONS domain, so "given" and
        # "received" come back together. Say so instead of implying a filter.
        return _dump(
            {
                "note": (
                    "The live LinkedIn API returns given and received "
                    "recommendations together; use each row's fields to tell "
                    "them apart."
                ),
                "recommendations": rows,
            }
        )
    return _dump(rows)


@mcp.tool()
def get_connections(limit: int = 50, search: str = "") -> str:
    """Get connections. This can be large, so it is paged and searchable.

    Args:
        limit: Maximum number of connections to return (default 50).
        search: Optional case-insensitive filter matched against name,
            company, and position.
    """
    try:
        rows = _archive().read_rows("connections")
    except _SOURCE_ERRORS as exc:
        return str(exc)
    if not rows:
        return "No connections found in the archive."

    if search:
        needle = search.lower()
        rows = [r for r in rows if any(needle in str(v).lower() for v in r.values())]

    total = len(rows)
    capped = rows[: max(0, limit)]
    return _dump(
        {"total_matched": total, "returned": len(capped), "connections": capped}
    )


@mcp.tool()
def get_section(section: str) -> str:
    """Get raw rows for any available section by its canonical name.

    Call list_sections() to see valid names (e.g. "languages", "honors",
    "volunteering", "publications", "courses", "emails").
    """
    try:
        rows = _archive().read_rows(section.lower().strip())
    except _SOURCE_ERRORS as exc:
        return str(exc)
    return _dump(rows) if rows else f"No data for section '{section}'."


@mcp.tool()
def get_resume() -> str:
    """Assemble a consolidated resume-style Markdown summary of the profile.

    Combines profile, experience, education, skills, and certifications into
    one document suitable for review, editing, or export.
    """
    try:
        return _resume_markdown(_archive())
    except _SOURCE_ERRORS as exc:
        return str(exc)


def _resume_markdown(arc: DataSource) -> str:
    """Render the resume Markdown from any data source (may raise source errors)."""
    profile = arc.read_rows("profile")
    p = profile[0] if profile else {}
    lines: list[str] = []

    name = " ".join(v for v in (p.get("First Name"), p.get("Last Name")) if v).strip()
    if name:
        lines.append(f"# {name}")
    for key in ("Headline", "Industry", "Geo Location", "Location"):
        if p.get(key):
            lines.append(f"*{p[key]}*")
            break
    summary = p.get("Summary") or p.get("About")
    if summary:
        lines += ["", "## Summary", summary]

    positions = arc.read_rows("positions")
    if positions:
        lines += ["", "## Experience"]
        for pos in positions:
            title = pos.get("Title", "")
            company = pos.get("Company Name", "")
            started = pos.get("Started On", "")
            finished = pos.get("Finished On", "") or "Present"
            dates = f" ({started} - {finished})" if started else ""
            lines.append(f"- **{title}**, {company}{dates}".rstrip(", "))
            if pos.get("Description"):
                lines.append(f"  - {pos['Description']}")

    education = arc.read_rows("education")
    if education:
        lines += ["", "## Education"]
        for ed in education:
            school = ed.get("School Name", "")
            degree = ed.get("Degree Name", "")
            field = ed.get("Notes") or ed.get("Field Of Study", "")
            detail = ", ".join(v for v in (degree, field) if v)
            lines.append(f"- **{school}**" + (f" - {detail}" if detail else ""))

    skills = arc.read_rows("skills")
    if skills:
        names = [s.get("Name", "") for s in skills if s.get("Name")]
        if names:
            lines += ["", "## Skills", ", ".join(names)]

    certs = arc.read_rows("certifications")
    if certs:
        lines += ["", "## Certifications"]
        for c in certs:
            nm = c.get("Name", "")
            auth = c.get("Authority", "")
            lines.append(f"- {nm}" + (f" - {auth}" if auth else ""))

    return "\n".join(lines) if lines else "No profile data found to build a resume."


def main() -> None:
    """Entry point for the stdio MCP server."""
    mcp.run()


if __name__ == "__main__":
    main()
