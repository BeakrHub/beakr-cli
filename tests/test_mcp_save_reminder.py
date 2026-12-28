"""A Knowledge read from ``beakr mcp`` ends by telling the agent to save what is new.

Root cause (sandbox, 2026-12-28): agents on small models worked out something new, then
ended with an offer to save it. The instructions said to save unasked, but were read once,
before the task; the reply an agent reads right before answering said nothing.
"""

from __future__ import annotations

import pytest
import respx
from httpx import Response

from beakr_cli.mcp_save_reminder import SAVE_BEFORE_ANSWERING
from tests.mcp_client import call_tool

API = "https://api.example.com"


@pytest.fixture(autouse=True)
def api(monkeypatch):
    monkeypatch.setenv("BEAKR_API_URL", API)
    monkeypatch.setenv("BEAKR_API_KEY", "test-token")
    with respx.mock(assert_all_called=False) as routes:
        routes.post(f"{API}/v1/knowledge/wiki/command").mock(
            return_value=Response(200, json={"content": [{"type": "text", "text": "READ"}]})
        )
        routes.post(f"{API}/v1/context").mock(return_value=Response(200, json={"content": "CTX"}))
        routes.route().mock(return_value=Response(404, json={"detail": "Not Found"}))
        yield routes


async def _text(tool: str, arguments: dict) -> str:
    return (await call_tool(tool, arguments)).content[-1].text


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("knowledge_base", {"command": "cat", "arguments": {"page": "Assay"}}),
        ("knowledge_base", {"command": "search", "arguments": {"queries": ["buffer"]}}),
        ("context", {}),
    ],
)
async def test_a_read_ends_with_the_reminder(tool, arguments):
    assert (await _text(tool, arguments)).endswith(SAVE_BEFORE_ANSWERING)


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("knowledge_base", {"command": "help"}),
        ("knowledge_base", {"command": "ontology"}),
        # Parsed, or written to CLAUDE.md or AGENTS.md as returned.
        ("context", {"format": "json"}),
        ("context", {"format": "claude_md"}),
        ("context", {"format": "agents_md"}),
    ],
)
async def test_other_replies_are_left_alone(tool, arguments):
    assert SAVE_BEFORE_ANSWERING not in await _text(tool, arguments)


async def test_a_refused_read_is_left_alone(api):
    api.post(f"{API}/v1/knowledge/wiki/command").mock(
        return_value=Response(403, json={"error": {"code": "forbidden", "message": "No."}})
    )

    result = await call_tool("knowledge_base", {"command": "cat", "arguments": {"page": "A"}})

    assert result.is_error
    assert SAVE_BEFORE_ANSWERING not in result.content[-1].text


def test_the_instructions_open_with_the_rule_to_save():
    """Clients cut long instructions; the WRITE BACK section alone was past the cut."""
    from beakr_cli.mcp_server import instructions

    opening = instructions().split("\n\n", 1)[0]

    assert len(opening) < 1_500
    assert "knowledge_base_write" in opening
    assert "without being asked" in opening
    assert "Save nothing after a lookup" in opening
