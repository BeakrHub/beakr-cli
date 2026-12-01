"""``403 session_project_required`` (engine #2651): a call in a session that must name a
project named none. It used to answer ``insufficient_scope``, whose fix pointed at a
missing key scope; the CLI and ``beakr mcp`` now say how to name one of the session's
projects.
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone

import pytest
import respx
from typer.testing import CliRunner

from beakr_cli import scope_session
from beakr_cli.main import internal_app as app
from beakr_cli.scope_session import McpSession, TokenState

API = "https://api.test"
SID = "7c1e2d3f-4a5b-4c6d-8e7f-9a0b1c2d3e4f"

runner = CliRunner()

_REFUSAL = {
    "detail": {
        "code": "session_project_required",
        "message": "Research in a session must name a project (`project_id`).",
        "fix": "Pass `project_id` with one of the session's projects (GET /v1/sessions/current "
        "lists them), and repeat the call for each project you need.",
        "session_id": SID,
    },
    "error": {
        "code": "session_project_required",
        "message": "Research in a session must name a project (`project_id`).",
        "fix": "Pass `project_id` with one of the session's projects.",
    },
}


@pytest.fixture(autouse=True)
def api(monkeypatch):
    monkeypatch.setenv("BEAKR_API_URL", API)
    monkeypatch.setenv("BEAKR_API_KEY", "bk_live_person")
    scope_session.ACTIVE = None
    yield
    scope_session.ACTIVE = None


def _later() -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()


@respx.mock
def test_the_cli_says_to_name_one_of_the_sessions_projects(monkeypatch):
    scope_session.save_state(TokenState(SID, "bk_st_shell", _later()))
    monkeypatch.setenv(scope_session.SESSION_ENV, SID)
    respx.post(f"{API}/v1/knowledge/research").respond(403, json=_REFUSAL)

    result = runner.invoke(app, ["research", "What changed?"])

    assert result.exit_code == 3, result.output
    text = " ".join(result.output.split())
    assert "Research in a session must name a project" in text
    assert "with --project" in text and "`beakr session show` lists them." in text
    assert "lacks the" not in text and "beakr keys create" not in text


@respx.mock
def test_beakr_mcp_says_to_pass_the_project():
    from beakr_cli.mcp_server import mcp

    held = McpSession(folder=None)
    held.state = TokenState(SID, "bk_st_first", _later())
    held.session = {"id": SID, "status": "active", "read_projects": [], "write_projects": []}
    scope_session.ACTIVE = held
    respx.post(f"{API}/v1/knowledge/research").respond(403, json=_REFUSAL)

    result = asyncio.run(mcp.call_tool("research", {"question": "What changed?"}))

    assert result.is_error
    body = json.loads(result.content[0].text)
    assert body["error_code"] == "session_project_required"
    # research lists `project`, so its fix names `project` (Octant, 30 Nov 2026).
    assert "Pass `project`" in body["fix"] and "session_status lists them" in body["fix"]


# Octant, 30 Nov 2026: an agent refused for naming no project left Beakr for Slack
# and Notion. The engine's refusal now lists the session's projects with their
# descriptions (``detail.projects``), and both surfaces pass them on.
LIBRA = "5f0e1a2b-3c4d-4e5f-8a9b-0c1d2e3f4a5b"
MERAK = "6a1b2c3d-4e5f-4a6b-9c8d-7e6f5a4b3c2d"
_LISTING_REFUSAL = {
    "detail": {
        **_REFUSAL["detail"],
        "projects": [
            {"id": LIBRA, "name": "Libra", "description": "Polaris program assays and decisions."},
            {"id": MERAK, "name": "Merak", "description": ""},
        ],
    },
    "error": _REFUSAL["error"],
}


@respx.mock
def test_beakr_mcp_names_the_sessions_projects_with_their_descriptions():
    from beakr_cli.mcp_server import mcp

    held = McpSession(folder=None)
    held.state = TokenState(SID, "bk_st_first", _later())
    held.session = {"id": SID, "status": "active", "read_projects": [], "write_projects": []}
    scope_session.ACTIVE = held
    respx.post(f"{API}/v1/knowledge/research").respond(403, json=_LISTING_REFUSAL)

    result = asyncio.run(mcp.call_tool("research", {"question": "Status of Polaris?"}))

    assert result.is_error
    fix = json.loads(result.content[0].text)["fix"]
    assert "Pass `project`" in fix
    assert f"Libra (id: {LIBRA}): Polaris program assays and decisions; Merak (id: {MERAK})." in fix
    # The engine's own route is not an MCP agent's to call.
    assert "GET /v1/sessions/current" not in fix


@respx.mock
def test_the_cli_names_the_sessions_projects(monkeypatch):
    scope_session.save_state(TokenState(SID, "bk_st_shell", _later()))
    monkeypatch.setenv(scope_session.SESSION_ENV, SID)
    respx.post(f"{API}/v1/knowledge/research").respond(403, json=_LISTING_REFUSAL)

    result = runner.invoke(app, ["research", "Status of Polaris?"])

    assert result.exit_code == 3, result.output
    text = " ".join(result.output.split())
    assert "--project" in text
    assert f"Libra (id: {LIBRA}): Polaris program assays and decisions;" in text


def test_the_instructions_say_to_pick_a_project_by_its_description_and_retry():
    from beakr_cli.mcp_server import instructions

    text = instructions()
    assert "call list_projects first" in text
    assert "Pick the project whose description names the subject" in text
    assert "research, documents and read_file take it as 'project'" in text
    assert "A read or research naming no project covers this session's projects" in text
    assert "call again with the one that fits instead of answering without Beakr" in text
    # The guidance no longer sends research to an argument it does not list.
    assert "omit it to read everything" not in text



def test_researchs_project_argument_is_described_in_its_schema():
    from beakr_cli.mcp_server import mcp

    tool = mcp._tool_manager.get_tool("research")
    described = tool.parameters["properties"]["project"].get("description", "")
    assert "list_projects" in described and "Left out, research covers" in described


@respx.mock
def test_a_project_refusal_through_research_names_its_project_argument():
    from beakr_cli.mcp_server import mcp

    held = McpSession(folder=None)
    held.state = TokenState(SID, "bk_st_first", _later())
    held.session = {"id": SID, "status": "active", "read_projects": [], "write_projects": []}
    scope_session.ACTIVE = held
    respx.post(f"{API}/v1/knowledge/research").respond(403, json=_LISTING_REFUSAL)

    result = asyncio.run(mcp.call_tool("research", {"question": "Status of Polaris?"}))

    fix = json.loads(result.content[0].text)["fix"]
    assert "Pass `project`" in fix and "`scope`" not in fix
