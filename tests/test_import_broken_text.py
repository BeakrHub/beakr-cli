"""A session that holds half an emoji is imported like any other.

Root cause: a tool that cuts its output by UTF-16 units can leave half of a surrogate pair. JSON
can hold it, but it cannot be written as UTF-8, so hashing a message or building the request
raised UnicodeEncodeError and nothing was imported. Every session here is made up.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import respx
from typer.testing import CliRunner

from beakr_cli.main import internal_app as app

API = "https://api.test"
SESSION = "11111111-2222-4333-8444-555555555555"
HALF = "cut here \ud83d"
MENDED = "cut here \ufffd"


def _claude() -> str:
    write = {"type": "tool_use", "id": "t1", "name": "Write", "input": {"file_path": f"/{HALF}"}}
    turns = [
        {"type": "user", "message": {"role": "user", "content": HALF}},
        {"type": "assistant", "message": {"role": "assistant", "content": [write]}},
        {"type": "assistant", "message": {"role": "assistant", "content": "Whole \U0001f600."}},
    ]
    return "".join(json.dumps({"sessionId": SESSION, **turn}) + "\n" for turn in turns)


def _codex() -> str:
    said = [{"type": "input_text", "text": HALF}]
    # A call's arguments are JSON inside a string, with an escape of their own.
    sent = json.dumps({"server": "beakr", "path": HALF, "page_id": HALF, "command": HALF})
    items = [
        {"type": "session_meta", "payload": {"id": SESSION}},
        {"type": "response_item", "payload": {"type": "message", "role": "user", "content": said}},
        {
            "type": "response_item",
            "payload": {
                "type": "function_call",
                "name": "mcp__beakr__read_file",
                "call_id": "c1",
                "arguments": sent,
            },
        },
    ]
    return "".join(json.dumps(item) + "\n" for item in items)


def _chatgpt() -> str:
    message = {"author": {"role": "user"}, "content": {"content_type": "text", "parts": [HALF]}}
    mapping = {"a": {"id": "a", "parent": None, "children": [], "message": message}}
    return json.dumps([{"id": "c", "title": HALF, "mapping": mapping, "current_node": "a"}])


def _file() -> str:
    return json.dumps({"session_id": SESSION, "messages": [{"role": "user", "content": HALF}]})


@respx.mock
@pytest.mark.parametrize(
    ("client", "content", "option"),
    [
        ("claude-code", _claude, "--from-transcript"),
        ("codex", _codex, "--from-transcript"),
        ("chatgpt-export", _chatgpt, "--from-transcript"),
        ("claude-code", _file, "--file"),
    ],
)
def test_half_an_emoji_is_replaced_and_the_messages_are_imported(
    tmp_path: Path, monkeypatch, client, content, option
):
    monkeypatch.setenv("BEAKR_API_URL", API)
    monkeypatch.setenv("BEAKR_API_KEY", "bk_live_test")
    path = tmp_path / "session.json"
    path.write_text(content())
    respx.get(url__regex=".*").respond(json={})
    route = respx.post(f"{API}/v1/conversations/import").respond(
        json={"conversation_id": "conv-1", "created": True, "stored": "summary"}
    )
    args = ["conversations", "import", "--client", client, option, str(path)]
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 0, result.output
    messages = json.loads(route.calls.last.request.content)["messages"]
    assert messages[0]["content"] == MENDED
    if content is _claude:
        assert messages[-1]["content"] == "Whole \U0001f600."
