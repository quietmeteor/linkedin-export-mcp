"""LinkedIn Export MCP server.

Exposes read-only tools over your own LinkedIn data-export archive so an
MCP-compatible AI client (Claude Desktop, Claude Code, Cursor, ...) can read
and extract structured data from your profile.

Configure the archive location with the LINKEDIN_EXPORT_PATH environment
variable. It may point at either the downloaded ZIP or an extracted folder.
"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from typing import Any

from mcp.server.fastmcp import FastMCP

from .archive import ArchiveError, LinkedInArchive

mcp = FastMCP("linkedin-export")

ENV_VAR = "LINKEDIN_EXPORT_PATH"


@lru_cache(maxsize=1)
def _archive() -> LinkedInArchive:
    path = os.environ.get(ENV_VAR)
    if not path:
        raise ArchiveError(
            f"{ENV_VAR} is not set. Point it at your LinkedIn export ZIP or "
            "the folder you extracted it to."
        )
    return LinkedInArchive(path)


def _dump(data: Any) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False)


@mcp.tool()
def list_sections() -> str:
    """List the profile sections available in the configured export archive.

    Use this first to see what data is present before calling the more
    specific tools.
    """
    try:
        arc = _archive()
    except ArchiveError as exc:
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
    except ArchiveError as exc:
        return str(exc)
    if not rows:
        return "No Profile.csv found in the archive."
    # Profile.csv is a single-row file.
    return _dump(rows[0])


@mcp.tool()
def get_experience() -> str:
    """Get work experience / positions (company, title, dates, description)."""
    try:
        rows = _archive().read_rows("positions")
    except ArchiveError as exc:
        return str(exc)
    return _dump(rows) if rows else "No positions found in the archive."


@mcp.tool()
def get_education() -> str:
    """Get education history (school, degree, field, dates)."""
    try:
        rows = _archive().read_rows("education")
    except ArchiveError as exc:
        return str(exc)
    return _dump(rows) if rows else "No education entries found in the archive."


@mcp.tool()
def get_skills() -> str:
    """Get the list of skills on the profile."""
    try:
        rows = _archive().read_rows("skills")
    except ArchiveError as exc:
        return str(exc)
    return _dump(rows) if rows else "No skills found in the archive."


@mcp.tool()
def get_certifications() -> str:
    """Get licenses and certifications (name, authority, dates, url)."""
    try:
        rows = _archive().read_rows("certifications")
    except ArchiveError as exc:
        return str(exc)
    return _dump(rows) if rows else "No certifications found in the archive."


@mcp.tool()
def get_projects() -> str:
    """Get projects listed on the profile."""
    try:
        rows = _archive().read_rows("projects")
    except ArchiveError as exc:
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
        rows = _archive().read_rows(section)
    except ArchiveError as exc:
        return str(exc)
    return _dump(rows) if rows else f"No {section.replace('_', ' ')} found."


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
    except ArchiveError as exc:
        return str(exc)
    if not rows:
        return "No connections found in the archive."

    if search:
        needle = search.lower()
        rows = [
            r
            for r in rows
            if any(needle in str(v).lower() for v in r.values())
        ]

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
    except ArchiveError as exc:
        return str(exc)
    return _dump(rows) if rows else f"No data for section '{section}'."


@mcp.tool()
def get_resume() -> str:
    """Assemble a consolidated resume-style Markdown summary of the profile.

    Combines profile, experience, education, skills, and certifications into
    one document suitable for review, editing, or export.
    """
    try:
        arc = _archive()
    except ArchiveError as exc:
        return str(exc)

    profile = arc.read_rows("profile")
    p = profile[0] if profile else {}
    lines: list[str] = []

    name = " ".join(
        v for v in (p.get("First Name"), p.get("Last Name")) if v
    ).strip()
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
            dates = f" ({started} – {finished})" if started else ""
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
            lines.append(f"- **{school}**" + (f" — {detail}" if detail else ""))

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
            lines.append(f"- {nm}" + (f" — {auth}" if auth else ""))

    return "\n".join(lines) if lines else "No profile data found to build a resume."


def main() -> None:
    """Entry point for the stdio MCP server."""
    mcp.run()


if __name__ == "__main__":
    main()
