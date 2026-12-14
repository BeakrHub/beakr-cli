"""``beakr mcp`` leaves ``integrations`` out for a credential that reads no connected service.

Octant R6 (seen on 1.0.8 with beakr-cli 0.8.0, 4 December): a person with
nothing connected in Beakr was offered the ``integrations`` tool; her agent
read its empty list and sent her off to connect Slack in Beakr to read a Slack
DM her client could already read. A key without ``integrations:read`` was
offered the tool too, and every call was refused with ``insufficient_scope``.

Now one ``GET /v1/integrations/tools?limit=1``, asked when the server starts and
kept for the process, decides: an empty page or a scope refusal leaves the tool
and its instructions sentence out, and the instructions point at the client's
own connector instead and say a service connected later shows the tool after a
restart. A person with a connection keeps the tool, since a Sources line sends
agents to it. The empty list's own wording is in ``test_mcp_integrations.py``.
"""

from __future__ import annotations

import asyncio
import math
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import anyio
import httpx
import pytest
import respx
from mcp import ClientSession, types
from mcp.shared.memory import create_client_server_memory_streams

from beakr_cli import mcp_server, tool_surface

API = "https://api.test"
TOOLS_ROUTE = f"{API}/v1/integrations/tools"

#: An installation that serves integrations (the hosted one, a Full deployment).
DOCUMENT = {
    "paths": {
        "/v1/projects": {"get": {}, "post": {}},
        "/v1/context": {"post": {}},
        "/v1/knowledge/research": {"post": {}},
        "/v1/knowledge/wiki/command": {"post": {}},
        "/v1/me/skills/library": {"get": {}},
        "/v1/integrations/tools": {"get": {}},
        "/v1/integrations/tools/{tool_name}/call": {"post": {}},
    }
}
SLACK = {
    "name": "slack_list_messages",
    "provider": "slack:nango",
    "connections": [{"connector_id": "c1", "label": "Lab Slack"}],
    "description": "Get recent messages from a Slack channel.",
    "input_schema": {"type": "object", "properties": {}},
}
NO_SCOPE = {
    "error": {
        "code": "insufficient_scope",
        "message": "This credential lacks the integrations:read scope.",
        "fix": "Use a key with integrations:read.",
    }
}

#: The sentence the instructions send an agent to the tool with.
LISTED_SENTENCE = "'integrations' reads one connected service"
#: What they say instead for a credential that reads no connected service.
HIDDEN_SENTENCE = "Nothing is connected in Beakr that this credential may read"

pytestmark = pytest.mark.real_capabilities


@pytest.fixture(autouse=True)
def api_env(monkeypatch):
    monkeypatch.setenv("BEAKR_API_URL", API)
    monkeypatch.setenv("BEAKR_API_KEY", "bk_live_test")
    monkeypatch.setenv("BEAKR_NO_UPDATE_CHECK", "1")
    monkeypatch.delenv(tool_surface.TOOLS_ENV, raising=False)


@pytest.fixture(autouse=True)
def fresh_server(monkeypatch):
    """The server is one process-wide object: each test starts it from scratch."""
    server = mcp_server.mcp
    monkeypatch.setattr(server._lowlevel_server, "instructions", server.instructions)
    for name, value in (
        ("_revealed", set()),
        ("_hidden", set()),
        ("_learned", None),
        ("_remembered", None),
        ("_learning", None),
        ("_last_read_started", -math.inf),
        ("_options", None),
        ("_listing_context", None),
        ("_credential_unlisted", None),
        ("_credential_learning", None),
        ("_credential_read_started", -math.inf),
    ):
        monkeypatch.setattr(server, name, value, raising=False)


@asynccontextmanager
async def _served(handler=None) -> AsyncIterator[ClientSession]:
    """A client of ``run_stdio_async``, with stdio replaced by in-memory streams."""
    async with create_client_server_memory_streams() as (client_streams, server_streams):

        @asynccontextmanager
        async def stdio_server():
            yield server_streams

        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(tool_surface, "stdio_server", stdio_server)
            async with anyio.create_task_group() as group:
                group.start_soon(mcp_server.mcp.run_stdio_async)
                async with ClientSession(*client_streams, message_handler=handler) as session:
                    yield session
                group.cancel_scope.cancel()


def _names(listing: types.ListToolsResult) -> set[str]:
    return {tool.name for tool in listing.tools}


async def _start(route_answer: httpx.Response) -> tuple[str, set[str], set[str], respx.Route]:
    """Serve a client: its instructions, its first and second listing, and the check's route."""
    with respx.mock:
        respx.get(f"{API}/v1/public/openapi.json").respond(json=DOCUMENT)
        route = respx.get(TOOLS_ROUTE).mock(return_value=route_answer)
        async with _served() as session:
            with anyio.fail_after(5):
                initialized = await session.initialize()
                first = _names(await session.list_tools())
                second = _names(await session.list_tools())
    return initialized.instructions or "", first, second, route


async def test_nothing_connected_leaves_the_tool_and_its_sentence_out() -> None:
    instructions, first, second, route = await _start(
        httpx.Response(200, json={"data": [], "has_more": False, "next_cursor": None})
    )
    assert "integrations" not in first and "integrations" not in second
    assert {"knowledge_base", "research", "list_projects"} <= first
    assert LISTED_SENTENCE not in instructions
    assert HIDDEN_SENTENCE in instructions
    assert "your client's own connectors" in instructions
    assert "shows the tool once the agent restarts" in instructions
    # A cited item is re-read with the client's connector, not a tool it cannot see.
    assert "re-read it with your client's own connector for that service" in instructions
    assert "the exact `integrations` call" not in instructions
    # One cheap call, decided at start-up and kept for the process.
    assert route.call_count == 1
    assert route.calls[0].request.url.params["limit"] == "1"


async def test_a_key_without_integrations_read_leaves_the_tool_out() -> None:
    instructions, first, _, route = await _start(httpx.Response(403, json=NO_SCOPE))
    assert "integrations" not in first
    assert LISTED_SENTENCE not in instructions
    assert "This credential may not read connected services in Beakr" in instructions
    assert "it lacks integrations:read" in instructions
    # Connecting a service would not bring the tool back: no restart promise.
    assert HIDDEN_SENTENCE not in instructions and "restarts" not in instructions
    assert route.call_count == 1


async def test_a_first_page_with_more_after_it_keeps_the_tool() -> None:
    instructions, first, _, _ = await _start(
        httpx.Response(200, json={"data": [], "has_more": True, "next_cursor": "c2"})
    )
    assert "integrations" in first and LISTED_SENTENCE in instructions


async def test_discover_tools_does_not_offer_a_tool_the_check_left_out(monkeypatch) -> None:
    monkeypatch.setenv(tool_surface.TOOLS_ENV, "eager")
    with respx.mock:
        respx.get(f"{API}/v1/public/openapi.json").respond(json=DOCUMENT)
        respx.get(TOOLS_ROUTE).respond(json={"data": [], "has_more": False, "next_cursor": None})
        async with _served() as session:
            with anyio.fail_after(5):
                await session.initialize()
                found = await session.call_tool("discover_tools", {"search": "slack"})
                listing = _names(await session.list_tools())
    text = "\n".join(block.text for block in found.content)
    assert "- integrations:" not in text
    assert "integrations" not in listing


async def test_a_connected_service_keeps_the_tool_and_its_sentence() -> None:
    instructions, first, second, route = await _start(
        httpx.Response(200, json={"data": [SLACK], "has_more": False, "next_cursor": None})
    )
    assert "integrations" in first and "integrations" in second
    assert LISTED_SENTENCE in instructions and HIDDEN_SENTENCE not in instructions
    assert "the exact `integrations` call its source line gives" in instructions
    assert route.call_count == 1


async def test_a_check_that_fails_keeps_the_tool_listed() -> None:
    instructions, first, _, _ = await _start(
        httpx.Response(500, json={"error": {"code": "internal_error", "message": "boom"}})
    )
    assert "integrations" in first
    assert LISTED_SENTENCE in instructions


async def test_a_check_slower_than_the_grace_corrects_the_listing_when_it_answers(
    monkeypatch,
) -> None:
    monkeypatch.setattr(tool_surface, "CREDENTIAL_GRACE_SECONDS", 0.05)
    release = anyio.Event()
    changed = anyio.Event()

    async def slow_check(request):
        await release.wait()
        return httpx.Response(200, json={"data": [], "has_more": False, "next_cursor": None})

    async def handler(message) -> None:
        if isinstance(message, types.ToolListChangedNotification):
            changed.set()

    with respx.mock:
        respx.get(f"{API}/v1/public/openapi.json").respond(json=DOCUMENT)
        respx.get(TOOLS_ROUTE).mock(side_effect=slow_check)
        async with _served(handler) as session:
            with anyio.fail_after(2):
                initialized = await session.initialize()
                first = _names(await session.list_tools())
            # Answered at once, with the tool listed until the check says otherwise.
            assert "integrations" in first
            assert LISTED_SENTENCE in (initialized.instructions or "")
            release.set()
            with anyio.fail_after(5):
                await changed.wait()
            second = _names(await session.list_tools())
    assert "integrations" not in second
    # Instructions still to be answered (2026-07-28 ``server/discover``) follow too.
    assert HIDDEN_SENTENCE in (mcp_server.mcp._lowlevel_server.instructions or "")


async def test_a_direct_listing_asks_the_route_each_time() -> None:
    """Outside a served client (a test, a direct call) nothing is kept, as for the document."""
    with respx.mock:
        respx.get(f"{API}/v1/public/openapi.json").respond(json=DOCUMENT)
        route = respx.get(TOOLS_ROUTE).respond(
            json={"data": [], "has_more": False, "next_cursor": None}
        )
        assert "integrations" not in {tool.name for tool in await mcp_server.mcp.list_tools()}
        await mcp_server.mcp.fit_instructions()
        assert HIDDEN_SENTENCE in (mcp_server.mcp.instructions or "")
        route.respond(json={"data": [SLACK], "has_more": False, "next_cursor": None})
        assert "integrations" in {tool.name for tool in await mcp_server.mcp.list_tools()}
        await mcp_server.mcp.fit_instructions()
        assert LISTED_SENTENCE in (mcp_server.mcp.instructions or "")


def test_a_box_without_integrations_says_so_without_promising_a_restart() -> None:
    text = mcp_server.instructions({"integrations"})
    assert "This Beakr reads no connected service" in text
    assert "restarts" not in text and LISTED_SENTENCE not in text


async def test_the_check_names_no_agent_session(monkeypatch) -> None:
    """A self-hosted engine records a session for any request naming one: the check names none."""
    monkeypatch.setenv("BEAKR_SESSION", "s-from-env")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "cc-session")
    _, first, _, route = await _start(
        httpx.Response(200, json={"data": [SLACK], "has_more": False, "next_cursor": None})
    )
    assert "integrations" in first
    headers = route.calls[0].request.headers
    assert "x-beakr-session" not in headers
    assert "x-beakr-parent-session" not in headers and "x-beakr-parent-agent" not in headers


#: A Sources line naming the integrations call that re-reads a cited Granola note.
SOURCES_LINE = (
    "- Granola: Investor Update · granola · https://notes.granola.ai/d/ef1a85e3 · "
    "source_ref beakr-source:v1:n · read with integrations command='call' "
    'tool=\'granola_get_note\' arguments={"note_id": "not_KwJkAq0ZqUsOG1"}'
)


def test_a_reply_never_sends_the_agent_to_integrations_where_it_is_left_out(monkeypatch) -> None:
    """Sources, fetch: lines and refusals point at the client's own connector instead."""
    from mcp.types import CallToolResult, TextContent

    server = mcp_server.mcp

    def reply() -> CallToolResult:
        return CallToolResult(content=[TextContent(type="text", text=SOURCES_LINE)])

    listed = server._for_credential("knowledge_base", reply())
    assert listed.content[0].text == SOURCES_LINE  # listed: as before

    monkeypatch.setattr(
        server,
        "_credential_unlisted",
        {tool_surface.INTEGRATIONS_TOOL, tool_surface.NOTHING_CONNECTED},
    )
    text = server._for_credential("knowledge_base", reply()).content[0].text
    assert "integrations command='call'" not in text
    assert text.endswith(
        "read it with your client's own Granola connector, if it has one: "
        '{"note_id": "not_KwJkAq0ZqUsOG1"}'
    )
    assert "https://notes.granola.ai/d/ef1a85e3" in text  # the rest of the line stays


def test_the_integrations_tools_own_replies_are_left_as_they_are(monkeypatch) -> None:
    from mcp.types import CallToolResult, TextContent

    server = mcp_server.mcp
    monkeypatch.setattr(
        server,
        "_credential_unlisted",
        {tool_surface.INTEGRATIONS_TOOL, tool_surface.NOTHING_CONNECTED},
    )
    reply = CallToolResult(content=[TextContent(type="text", text=SOURCES_LINE)])
    assert server._for_credential("integrations", reply).content[0].text == SOURCES_LINE


def test_a_files_own_text_is_left_as_stored(monkeypatch) -> None:
    """read_file through the server, as a client calls it: its text as stored, its refusal fitted.

    The first version read ``result.isError``, which mcp 2's CallToolResult does not
    have (``is_error``; ``isError`` is only the wire alias): every read_file through
    ``beakr mcp`` raised AttributeError (review of #278/#280).
    """
    server = mcp_server.mcp
    monkeypatch.setattr(
        server,
        "_credential_unlisted",
        {tool_surface.INTEGRATIONS_TOOL, tool_surface.NOTHING_CONNECTED},
    )
    window = {
        "file": {
            "id": "6f1c2d3e-4a5b-4c6d-8e7f-901234567890",
            "version_id": None,
            "title": "notes.md",
            "display_path": "notes.md",
            "upload_path": None,
        },
        "unit": None,
        "text": SOURCES_LINE,
        "start": 0,
        "end": len(SOURCES_LINE),
        "total_chars": len(SOURCES_LINE),
        "has_more": False,
        "next_offset": None,
        "next_reference": None,
    }
    with respx.mock:
        respx.post(f"{API}/v1/artifacts/read").respond(json=window)
        read = asyncio.run(server.call_tool("read_file", {"path": "notes.md"}))
    assert not read.is_error, read.content
    assert SOURCES_LINE in read.content[0].text  # the file's own text, as stored

    refusal = {
        "error": {
            "code": "not_a_file",
            "message": "Granola: Investor Update is a connected item, not a file. Re-read it "
            "with integrations command='call' tool='granola_get_note' "
            'arguments={"note_id": "n"}.',
        }
    }
    with respx.mock:
        # The route refuses a connected item with a 400 (file_reads._not_a_file), which
        # the CLI raises and answers as an error result (tool_surface._call_tool).
        respx.post(f"{API}/v1/artifacts/read").respond(400, json=refusal)
        refused = asyncio.run(server.call_tool("read_file", {"path": "notes.md"}))
    assert refused.is_error
    assert "integrations command='call'" not in refused.content[0].text
    assert "Re-read it with your client's own Granola connector" in refused.content[0].text
