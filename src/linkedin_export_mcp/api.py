"""Live data source backed by LinkedIn's Member Data Portability API.

This is the official DMA (Digital Markets Act) API that lets a member fetch
their own LinkedIn data over HTTP with an OAuth access token. It is available
only to members located in the EEA and Switzerland.

The Member Snapshot API returns rows whose shape matches the CSV export
(``{"First Name": "...", "Headline": "..."}``), so this source exposes the
same ``read_rows(section)`` interface as :class:`~.archive.LinkedInArchive`
and plugs straight into the existing tools.

Docs: https://learn.microsoft.com/en-us/linkedin/dma/member-data-portability/shared/member-snapshot-api
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Callable

API_BASE = "https://api.linkedin.com"
SNAPSHOT_PATH = "/rest/memberSnapshotData?q=criteria"
# The snapshot endpoint only accepts this exact version header.
LINKEDIN_VERSION = "202312"

# Canonical section name -> Member Snapshot domain enum (case sensitive).
SECTION_TO_DOMAIN: dict[str, str] = {
    "profile": "PROFILE",
    "positions": "POSITIONS",
    "education": "EDUCATION",
    "skills": "SKILLS",
    "certifications": "CERTIFICATIONS",
    "languages": "LANGUAGES",
    "projects": "PROJECTS",
    "publications": "PUBLICATIONS",
    "honors": "HONORS",
    "courses": "COURSES",
    "volunteering": "VOLUNTEERING_EXPERIENCES",
    "connections": "CONNECTIONS",
    "emails": "EMAIL_ADDRESSES",
    "phone_numbers": "PHONE_NUMBERS",
    # The API exposes a single combined recommendations domain.
    "recommendations_received": "RECOMMENDATIONS",
    "recommendations_given": "RECOMMENDATIONS",
    "endorsements_received": "ENDORSEMENTS",
    "organizations": "ORGANIZATIONS",
    "test_scores": "TEST_SCORES",
    "patents": "PATENTS",
}


class ApiError(Exception):
    """An error talking to the Member Snapshot API."""

    def __init__(self, message: str, status: int | None = None, no_data: bool = False):
        super().__init__(message)
        self.status = status
        self.no_data = no_data


# A transport takes (url, token) and returns the decoded JSON body. Injectable
# so tests can run without hitting the network.
Transport = Callable[[str, str], dict]


def _default_transport(url: str, token: str) -> dict:
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Linkedin-Version": LINKEDIN_VERSION,
            "Content-Type": "application/json",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 (trusted host)
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="replace")
        except Exception:  # pragma: no cover - defensive
            pass
        # LinkedIn returns a "No data found ..." error both when you page past
        # the last page and when a domain's snapshot isn't ready yet. Both mean
        # "no rows to return" for us. The message has appeared in a couple of
        # phrasings ("... for this memberId" / "... for this domain and
        # memberId"), so match the stable prefix.
        no_data = "No data found" in body
        if exc.code == 401:
            raise ApiError(
                "Unauthorized (401): the access token is missing, invalid, or "
                "expired. Generate a fresh token and call connect_api(token).",
                status=401,
            ) from exc
        if exc.code == 426:
            raise ApiError(
                "Version error (426): the API requires Linkedin-Version "
                f"{LINKEDIN_VERSION}. This is a bug if you see it.",
                status=426,
            ) from exc
        raise ApiError(
            f"HTTP {exc.code} from Member Snapshot API: {body[:300]}",
            status=exc.code,
            no_data=no_data,
        ) from exc
    except urllib.error.URLError as exc:  # pragma: no cover - network dependent
        raise ApiError(f"Network error calling LinkedIn API: {exc.reason}") from exc


class LinkedInApiSource:
    """Read-only view over LinkedIn data via the Member Snapshot API.

    Mirrors the :class:`~.archive.LinkedInArchive` interface so the server
    tools can use either interchangeably.
    """

    path = "LinkedIn Member Data Portability API (live)"

    def __init__(self, token: str, transport: Transport | None = None):
        if not token or not token.strip():
            raise ApiError("An access token is required.")
        self._token = token.strip()
        self._transport = transport or _default_transport

    # -- interface shared with LinkedInArchive -----------------------------

    def available_sections(self) -> list[str]:
        """Sections this source can request (data may still be empty)."""
        return sorted(SECTION_TO_DOMAIN)

    def list_files(self) -> list[str]:
        """The distinct snapshot domains behind the supported sections."""
        return sorted(set(SECTION_TO_DOMAIN.values()))

    def read_rows(self, section: str) -> list[dict[str, str]]:
        """Fetch all rows for a canonical section, following pagination."""
        domain = SECTION_TO_DOMAIN.get(section)
        if domain is None:
            return []
        return self._fetch_domain(domain)

    def summary(self) -> dict[str, object]:
        return {
            "source": self.path,
            "kind": "api",
            "note": (
                "Live LinkedIn data via the Member Data Portability API. "
                "Row counts are omitted here to avoid fetching every domain; "
                "call a specific tool to pull a section."
            ),
            "available_sections": self.available_sections(),
        }

    def verify(self) -> dict[str, object]:
        """Make one cheap call to confirm the token authenticates.

        A valid token that authenticates but whose snapshot isn't ready yet
        returns 0 rows rather than raising (LinkedIn collates data after first
        consent). Only a genuine auth failure (401) raises.
        """
        rows = self._fetch_domain("PROFILE")
        ready = len(rows) > 0
        return {
            "ok": True,
            "profile_rows": len(rows),
            "data_ready": ready,
            "note": (
                None
                if ready
                else "Token is valid, but LinkedIn hasn't finished preparing "
                "your data snapshot yet. This can take a while after first "
                "consent — try again later."
            ),
        }

    # -- internals ---------------------------------------------------------

    def _fetch_domain(self, domain: str) -> list[dict[str, str]]:
        url = f"{API_BASE}{SNAPSHOT_PATH}&domain={domain}"
        rows: list[dict[str, str]] = []
        seen_urls: set[str] = set()
        while url and url not in seen_urls:
            seen_urls.add(url)
            try:
                data = self._transport(url, self._token)
            except ApiError as exc:
                if exc.no_data:
                    break  # walked past the last page
                raise
            for element in data.get("elements", []):
                rows.extend(element.get("snapshotData", []))
            url = _next_url(data)
        return rows


def _next_url(data: dict) -> str | None:
    """Extract the absolute URL of the next page, if any."""
    links = data.get("paging", {}).get("links", [])
    for link in links:
        if link.get("rel") == "next" and link.get("href"):
            href = link["href"]
            return href if href.startswith("http") else f"{API_BASE}{href}"
    return None
