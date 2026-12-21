"""Tool-level behaviour: private state file and readable errors from any source."""

from __future__ import annotations

import os
import stat

import pytest

from linkedin_export_mcp import locate, server
from linkedin_export_mcp.api import ApiError, LinkedInApiSource


@pytest.fixture(autouse=True)
def isolate_state(tmp_path, monkeypatch):
    """Point the state file at a temp location and reset the server's source."""
    state_dir = tmp_path / "_state"
    monkeypatch.setattr(locate, "_STATE_DIR", state_dir)
    monkeypatch.setattr(locate, "_STATE_FILE", state_dir / "state.json")
    monkeypatch.delenv("LINKEDIN_EXPORT_PATH", raising=False)
    monkeypatch.delenv("LINKEDIN_ACCESS_TOKEN", raising=False)
    server._resolver.clear()
    yield
    server._resolver.clear()


def _use_api(transport) -> None:
    server._resolver._set(LinkedInApiSource("test-token", transport=transport), "test")


@pytest.mark.skipif(os.name == "nt", reason="POSIX file modes")
def test_state_file_is_owner_only():
    locate.remember_token("secret-token")
    assert stat.S_IMODE(locate._STATE_FILE.stat().st_mode) == 0o600
    assert stat.S_IMODE(locate._STATE_DIR.stat().st_mode) == 0o700


@pytest.mark.skipif(os.name == "nt", reason="POSIX file modes")
def test_existing_world_readable_state_is_tightened():
    locate._STATE_DIR.mkdir(parents=True, exist_ok=True)
    locate._STATE_FILE.write_text("{}", encoding="utf-8")
    os.chmod(locate._STATE_FILE, 0o644)
    locate.remember_token("secret-token")
    assert stat.S_IMODE(locate._STATE_FILE.stat().st_mode) == 0o600


def test_tools_return_a_message_when_the_api_token_expired():
    def expired(url: str, token: str) -> dict:
        raise ApiError("Unauthorized (401): token expired", status=401)

    _use_api(expired)
    for tool in (server.get_profile, server.get_experience, server.get_resume):
        assert "401" in tool()


def test_recommendations_from_the_api_are_flagged_as_combined():
    def transport(url: str, token: str) -> dict:
        return {"elements": [{"snapshotData": [{"Text": "Great to work with"}]}]}

    _use_api(transport)
    out = server.get_recommendations("given")
    assert "together" in out
    assert "Great to work with" in out
