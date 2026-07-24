"""Tests for the live Member Snapshot API source, using a fake transport."""

from __future__ import annotations

import pytest

from linkedin_export_mcp.api import ApiError, LinkedInApiSource


class FakeTransport:
    """Serves canned JSON pages keyed by request URL substring."""

    def __init__(self, pages: dict[str, dict]):
        self.pages = pages
        self.calls: list[str] = []

    def __call__(self, url: str, token: str) -> dict:
        self.calls.append(url)
        for needle, body in self.pages.items():
            if needle in url:
                if body.get("__raise_no_data__"):
                    raise ApiError("No data found for this memberId", no_data=True)
                if body.get("__raise_401__"):
                    raise ApiError("Unauthorized", status=401)
                return body
        raise ApiError("No data found for this memberId", no_data=True)


def _page(rows, domain, next_start=None):
    links = []
    if next_start is not None:
        links.append(
            {
                "rel": "next",
                "href": f"/rest/memberSnapshotData?q=criteria&domain={domain}&start={next_start}",
            }
        )
    return {
        "paging": {"links": links},
        "elements": [{"snapshotDomain": domain, "snapshotData": rows}],
    }


def test_requires_token():
    with pytest.raises(ApiError):
        LinkedInApiSource("")


def test_read_single_page():
    rows = [{"First Name": "Ada", "Headline": "Pioneer"}]
    t = FakeTransport({"domain=PROFILE": _page(rows, "PROFILE")})
    src = LinkedInApiSource("tok", transport=t)
    out = src.read_rows("profile")
    assert out == rows
    assert "Linkedin-Version" not in "".join(t.calls)  # header set inside transport
    assert t.calls[0].endswith("domain=PROFILE")


def test_pagination_follows_next_links():
    # start=0 -> next start=1 -> next start=2 (last page, no next link)
    pages = {
        "domain=POSITIONS&start=1": _page([{"Title": "B"}], "POSITIONS", next_start=2),
        "domain=POSITIONS&start=2": _page([{"Title": "C"}], "POSITIONS"),
        # base request (no &start=) is the first page
        "q=criteria&domain=POSITIONS": _page([{"Title": "A"}], "POSITIONS", next_start=1),
    }
    t = FakeTransport(pages)
    src = LinkedInApiSource("tok", transport=t)
    titles = [r["Title"] for r in src.read_rows("positions")]
    assert titles == ["A", "B", "C"]


def test_no_data_is_treated_as_end():
    t = FakeTransport({"domain=SKILLS": {"__raise_no_data__": True}})
    src = LinkedInApiSource("tok", transport=t)
    assert src.read_rows("skills") == []


def test_401_propagates():
    t = FakeTransport({"domain=PROFILE": {"__raise_401__": True}})
    src = LinkedInApiSource("tok", transport=t)
    with pytest.raises(ApiError) as exc:
        src.read_rows("profile")
    assert exc.value.status == 401


def test_unknown_section_returns_empty():
    t = FakeTransport({})
    src = LinkedInApiSource("tok", transport=t)
    assert src.read_rows("not_a_real_section") == []


def test_verify_calls_profile():
    t = FakeTransport({"domain=PROFILE": _page([{"First Name": "Ada"}], "PROFILE")})
    src = LinkedInApiSource("tok", transport=t)
    v = src.verify()
    assert v["ok"] is True and v["profile_rows"] == 1 and v["data_ready"] is True


def test_verify_when_snapshot_not_ready():
    # LinkedIn's "not ready yet" 404 must be treated as valid-but-empty.
    t = FakeTransport({"domain=PROFILE": {"__raise_no_data__": True}})
    src = LinkedInApiSource("tok", transport=t)
    v = src.verify()
    assert v["ok"] is True and v["profile_rows"] == 0 and v["data_ready"] is False


def test_available_sections_and_files():
    src = LinkedInApiSource("tok", transport=FakeTransport({}))
    assert "profile" in src.available_sections()
    assert "PROFILE" in src.list_files()
