"""The agent label and the agent session a request names come from the same agent.

Root cause guarded: the CLI read agents' session variables in a fixed order,
``CLAUDE_CODE_SESSION_ID`` first. Codex and Antigravity started from a Claude
Code shell inherit that variable beside their own, so their writes were filed
under the Claude Code conversation that started them and labelled Claude Code;
and Antigravity passes it on to the MCP servers it starts, so ``beakr mcp``
under Antigravity sent Claude Code's id under Antigravity's name. The agent is
now the innermost one, found from the process ancestry, and its session is
only ever its own; an inherited outer agent's id is sent as the parent
(``X-Beakr-Parent-Agent``/``X-Beakr-Parent-Session``), never as the session
(measured 2026-12-05: Claude Code 2.1.337, codex-cli 0.166.0, agy 1.5.25).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
import respx
from mcp import types
from typer.testing import CliRunner

from beakr_cli import agent_session, process_ancestry
from beakr_cli.main import internal_app
from beakr_cli.sdk import MCP_RUN_LABEL
from tests import mcp_client

API = "https://api.test"
PROPOSAL = "11111111-2222-3333-4444-555555555555"
CLAUDE_ID = "421a41f6-c0cd-4b40-b390-7f1eca784966"
CODEX_ID = "01a24783-5a4d-78a3-b334-2c2afb47733d"
ANTIGRAVITY_ID = "b28d27aa-38fb-4e1d-ae87-99f73f25ce99"

# Ancestors as process_ancestry reports them, nearest first, from the real
# process trees measured on macOS (the Claude Code native build's kernel name is
# its version; only argv[0] says "claude").
SHELL = ("zsh", "/bin/zsh")
CLAUDE = ("2.1.337", "/users/me/.local/share/claude/versions/2.1.337", "claude")
CODEX = (
    "codex",
    "/opt/homebrew/lib/node_modules/@openai/codex/node_modules/@openai/codex-darwin-arm64"
    "/vendor/aarch64-apple-darwin/bin/codex",
)
AGY = ("agy", "/users/me/.local/bin/agy")

#: Captured at import, before conftest swaps in an empty walk for each test.
_REAL_ANCESTORS = process_ancestry.ancestors


@pytest.fixture(autouse=True)
def api_env(monkeypatch):
    monkeypatch.setenv("BEAKR_API_URL", API)
    monkeypatch.setenv("BEAKR_API_KEY", "bk_live_test")


def _ancestry(monkeypatch, *processes: tuple[str, ...] | process_ancestry.Ancestor) -> None:
    """Ancestors nearest first; a bare names tuple gets a made-up pid."""
    ancestors = [
        process
        if isinstance(process, process_ancestry.Ancestor)
        else process_ancestry.Ancestor(pid=1000 + index, names=process)
        for index, process in enumerate(processes)
    ]
    monkeypatch.setattr(process_ancestry, "ancestors", lambda: iter(ancestors))
    agent_session.agent_lineage.cache_clear()


def _ancestry_unreadable(monkeypatch) -> None:
    """As in Antigravity's sandbox where ``ps`` is refused, or on Windows."""

    def refused():
        raise PermissionError("Operation not permitted")

    # The real walk (conftest replaces it with an empty one), over readers that fail.
    monkeypatch.setattr(process_ancestry, "ancestors", _REAL_ANCESTORS)
    monkeypatch.setattr(process_ancestry, "_darwin_ancestors", lambda pid: refused())
    monkeypatch.setattr(process_ancestry, "_linux_ancestors", lambda pid: refused())
    agent_session.agent_lineage.cache_clear()


def _cli_headers() -> dict[str, str]:
    with respx.mock:
        route = respx.get(f"{API}/v1/projects").respond(json={"data": [], "has_more": False})
        result = CliRunner().invoke(internal_app, ["projects", "ls", "--json"])
        assert result.exit_code == 0, result.output
        return dict(route.calls.last.request.headers)


async def _mcp_headers(client: types.Implementation, *, meta: dict | None = None) -> dict[str, str]:
    with respx.mock:
        route = respx.post(f"{API}/v1/knowledge/wiki/proposals/{PROPOSAL}/dismiss").respond(
            json={"proposal_id": PROPOSAL}
        )
        async with mcp_client.client(client_info=client) as session:
            result = await session.call_tool(
                "dismiss_proposal", {"proposal_id": PROPOSAL}, meta=meta
            )
        assert not result.is_error, result
        return dict(route.calls.last.request.headers)


# --- A command run by an agent ---------------------------------------------


def test_codex_started_from_claude_code_is_codex(monkeypatch) -> None:
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", CLAUDE_ID)
    monkeypatch.setenv("CODEX_THREAD_ID", CODEX_ID)
    monkeypatch.setenv("CODEX_SESSION_ID", CODEX_ID)
    _ancestry(monkeypatch, CODEX, SHELL, CLAUDE, SHELL)

    headers = _cli_headers()

    assert headers["x-beakr-agent"] == "codex"
    assert headers["x-beakr-session"] == CODEX_ID
    # The inherited id is kept, as the parent, never as the session.
    assert headers["x-beakr-parent-agent"] == "claude-code"
    assert headers["x-beakr-parent-session"] == CLAUDE_ID


def test_antigravity_started_from_claude_code_is_antigravity(monkeypatch) -> None:
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", CLAUDE_ID)
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", ANTIGRAVITY_ID)
    _ancestry(monkeypatch, AGY, SHELL, CLAUDE, SHELL)

    headers = _cli_headers()

    assert headers["x-beakr-agent"] == "antigravity"
    assert headers["x-beakr-session"] == ANTIGRAVITY_ID
    assert headers["x-beakr-parent-agent"] == "claude-code"
    assert headers["x-beakr-parent-session"] == CLAUDE_ID


def test_claude_code_started_from_codex_is_claude_code(monkeypatch) -> None:
    # Swarms may be orchestrated by Codex: the nearest agent decides, whichever
    # order the variables are read in, and Codex is its parent.
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", CLAUDE_ID)
    monkeypatch.setenv("CODEX_THREAD_ID", CODEX_ID)
    _ancestry(monkeypatch, SHELL, CLAUDE, CODEX, SHELL)

    headers = _cli_headers()

    assert headers["x-beakr-agent"] == "claude-code"
    assert headers["x-beakr-session"] == CLAUDE_ID
    assert headers["x-beakr-parent-agent"] == "codex"
    assert headers["x-beakr-parent-session"] == CODEX_ID


def test_the_parent_is_the_nearest_outer_agent(monkeypatch) -> None:
    # Codex started from Antigravity started from Claude Code.
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", CLAUDE_ID)
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", ANTIGRAVITY_ID)
    monkeypatch.setenv("CODEX_THREAD_ID", CODEX_ID)
    _ancestry(monkeypatch, CODEX, SHELL, AGY, SHELL, CLAUDE)

    headers = _cli_headers()

    assert headers["x-beakr-agent"] == "codex"
    assert headers["x-beakr-session"] == CODEX_ID
    assert headers["x-beakr-parent-agent"] == "antigravity"
    assert headers["x-beakr-parent-session"] == ANTIGRAVITY_ID


def test_an_outer_agent_of_the_same_kind_or_without_an_id_is_not_the_parent(monkeypatch) -> None:
    # A nested Codex overwrote the outer Codex's variable, so that id is not
    # known; an editor app holding a terminal has none. Claude Code's is.
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", CLAUDE_ID)
    monkeypatch.setenv("CODEX_THREAD_ID", CODEX_ID)
    cursor_app = ("cursor", "/applications/cursor.app/contents/macos/cursor")
    _ancestry(monkeypatch, CODEX, SHELL, CODEX, cursor_app, CLAUDE)

    headers = _cli_headers()

    assert headers["x-beakr-session"] == CODEX_ID
    assert headers["x-beakr-parent-agent"] == "claude-code"
    assert headers["x-beakr-parent-session"] == CLAUDE_ID


def test_claude_code_alone_is_claude_code(monkeypatch) -> None:
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", CLAUDE_ID)
    _ancestry(monkeypatch, SHELL, CLAUDE, SHELL)

    headers = _cli_headers()

    assert headers["x-beakr-agent"] == "claude-code"
    assert headers["x-beakr-session"] == CLAUDE_ID
    assert "x-beakr-parent-agent" not in headers
    assert "x-beakr-parent-session" not in headers


def test_claude_code_alone_needs_no_ancestry(monkeypatch) -> None:
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", CLAUDE_ID)
    _ancestry_unreadable(monkeypatch)

    headers = _cli_headers()

    assert headers["x-beakr-agent"] == "claude-code"
    assert headers["x-beakr-session"] == CLAUDE_ID


@pytest.mark.parametrize(
    ("variable", "value", "agent"),
    [
        ("CODEX_THREAD_ID", CODEX_ID, "codex"),
        ("ANTIGRAVITY_CONVERSATION_ID", ANTIGRAVITY_ID, "antigravity"),
    ],
)
def test_without_ancestry_another_agent_wins_over_claude_code(
    monkeypatch, variable, value, agent
) -> None:
    # Only when ancestry cannot be read: Claude Code usually starts the
    # others, so its variable is guessed to be the inherited one.
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", CLAUDE_ID)
    monkeypatch.setenv(variable, value)
    _ancestry_unreadable(monkeypatch)

    headers = _cli_headers()

    assert headers["x-beakr-agent"] == agent
    assert headers["x-beakr-session"] == value
    assert headers["x-beakr-parent-agent"] == "claude-code"
    assert headers["x-beakr-parent-session"] == CLAUDE_ID


def test_without_ancestry_the_guess_misnames_claude_code_started_from_codex(monkeypatch) -> None:
    # The documented limit of the fallback: with no ancestry, Claude Code run
    # from a Codex shell reads as Codex, with Claude Code as its parent. Both
    # ids are still sent, each under its own agent's name.
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", CLAUDE_ID)
    monkeypatch.setenv("CODEX_THREAD_ID", CODEX_ID)
    _ancestry_unreadable(monkeypatch)

    headers = _cli_headers()

    assert headers["x-beakr-agent"] == "codex"
    assert headers["x-beakr-session"] == CODEX_ID
    assert headers["x-beakr-parent-agent"] == "claude-code"
    assert headers["x-beakr-parent-session"] == CLAUDE_ID


def test_an_ancestry_with_no_agent_falls_back_the_same_way(monkeypatch) -> None:
    # A command left running under tmux or nohup has no agent among its ancestors.
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", CLAUDE_ID)
    monkeypatch.setenv("CODEX_THREAD_ID", CODEX_ID)
    _ancestry(monkeypatch, SHELL, ("tmux", "/opt/homebrew/bin/tmux"))

    headers = _cli_headers()

    assert headers["x-beakr-agent"] == "codex"
    assert headers["x-beakr-session"] == CODEX_ID


def test_an_agent_without_its_own_variable_never_takes_an_outer_agents_id(monkeypatch) -> None:
    # A Codex that sets no CODEX_THREAD_ID, started from Claude Code: the command
    # is Codex's, and Claude Code's session is not its session.
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", CLAUDE_ID)
    _ancestry(monkeypatch, CODEX, SHELL, CLAUDE)

    headers = _cli_headers()

    assert "x-beakr-agent" not in headers
    assert "x-beakr-session" not in headers
    assert "x-beakr-parent-session" not in headers


def test_a_person_at_a_terminal_declares_nothing(monkeypatch) -> None:
    _ancestry(monkeypatch, SHELL, ("ghostty", "/applications/ghostty.app/contents/macos/ghostty"))

    headers = _cli_headers()

    assert "x-beakr-agent" not in headers
    assert "x-beakr-session" not in headers


# --- Codex subagents ----------------------------------------------------------
# Measured with codex-cli 0.166.0 (multi_agent v2): a subagent spawned by
# `codex exec` gets its own CODEX_THREAD_ID and keeps the root thread's
# CODEX_SESSION_ID; its rollout file records the root as parent_thread_id. The
# session is the conversation, so a subagent's session is the root thread and
# its own thread is the run. (beakr-cli 0.9.0 before release named the root as
# the subagent's parent, which a probe showed was lost under Claude Code.)

CODEX_SUBAGENT_ID = "01a24790-dcf3-7b53-8f48-8d106d737d15"
CODEX_ROOT_ID = "01a24790-cce5-7cc0-8b3e-38850e2220af"


def _codex_subagent(monkeypatch) -> None:
    monkeypatch.setenv("CODEX_THREAD_ID", CODEX_SUBAGENT_ID)
    monkeypatch.setenv("CODEX_SESSION_ID", CODEX_ROOT_ID)


def test_a_codex_subagent_is_in_its_root_threads_session(monkeypatch) -> None:
    _codex_subagent(monkeypatch)
    _ancestry(monkeypatch, CODEX, SHELL)

    headers = _cli_headers()

    assert headers["x-beakr-agent"] == "codex"
    assert headers["x-beakr-session"] == CODEX_ROOT_ID
    assert headers["x-beakr-run"] == CODEX_SUBAGENT_ID
    # The root is the session itself, never the parent.
    assert "x-beakr-parent-agent" not in headers
    assert "x-beakr-parent-session" not in headers


def test_a_codex_root_thread_sends_no_run(monkeypatch) -> None:
    monkeypatch.setenv("CODEX_THREAD_ID", CODEX_ROOT_ID)
    monkeypatch.setenv("CODEX_SESSION_ID", CODEX_ROOT_ID)
    _ancestry(monkeypatch, CODEX, SHELL)

    headers = _cli_headers()

    assert headers["x-beakr-session"] == CODEX_ROOT_ID
    assert "x-beakr-run" not in headers
    assert "x-beakr-parent-session" not in headers


def test_a_codex_subagent_under_claude_code_has_claude_code_as_parent(monkeypatch) -> None:
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", CLAUDE_ID)
    _codex_subagent(monkeypatch)
    _ancestry(monkeypatch, CODEX, SHELL, CLAUDE)

    headers = _cli_headers()

    assert headers["x-beakr-agent"] == "codex"
    assert headers["x-beakr-session"] == CODEX_ROOT_ID
    assert headers["x-beakr-run"] == CODEX_SUBAGENT_ID
    assert headers["x-beakr-parent-agent"] == "claude-code"
    assert headers["x-beakr-parent-session"] == CLAUDE_ID


def test_beakr_run_wins_over_a_codex_subagents_thread(monkeypatch) -> None:
    monkeypatch.setenv("BEAKR_RUN", "nightly-run-3")
    _codex_subagent(monkeypatch)
    _ancestry(monkeypatch, CODEX, SHELL)

    headers = _cli_headers()

    assert headers["x-beakr-run"] == "nightly-run-3"
    assert headers["x-beakr-session"] == CODEX_ROOT_ID


def test_a_codex_without_codex_session_id_uses_its_thread(monkeypatch) -> None:
    monkeypatch.setenv("CODEX_THREAD_ID", CODEX_ID)
    _ancestry(monkeypatch, CODEX, SHELL)

    headers = _cli_headers()

    assert headers["x-beakr-session"] == CODEX_ID
    assert "x-beakr-run" not in headers


# --- Claude Code under Claude Code ---------------------------------------------
# `claude -p` run by Claude Code overwrites CLAUDE_CODE_SESSION_ID. The outer
# session is read from ~/.claude/sessions/<pid>.json, which every running Claude
# Code keeps, for the outer `claude` process found among the ancestors.

OUTER_CLAUDE_ID = "6a0f5e1c-1111-4c2b-9d3e-2f4a5b6c7d8e"
INNER_CLAUDE_PID = 41001
OUTER_CLAUDE_PID = 41002


def _claude_in_claude(monkeypatch) -> None:
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", CLAUDE_ID)
    _ancestry(
        monkeypatch,
        process_ancestry.Ancestor(pid=INNER_CLAUDE_PID, names=CLAUDE),
        SHELL,
        process_ancestry.Ancestor(pid=OUTER_CLAUDE_PID, names=CLAUDE),
    )


def _session_files() -> Path:
    # conftest points CLAUDE_CONFIG_DIR at the test's own home.
    directory = Path(os.environ["CLAUDE_CONFIG_DIR"]) / "sessions"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def test_claude_p_under_claude_code_names_the_outer_session_from_its_pid_file(
    monkeypatch,
) -> None:
    _claude_in_claude(monkeypatch)
    (_session_files() / f"{INNER_CLAUDE_PID}.json").write_text(
        json.dumps({"pid": INNER_CLAUDE_PID, "sessionId": CLAUDE_ID})
    )
    (_session_files() / f"{OUTER_CLAUDE_PID}.json").write_text(
        json.dumps({"pid": OUTER_CLAUDE_PID, "sessionId": OUTER_CLAUDE_ID, "cwd": "/x"})
    )

    headers = _cli_headers()

    assert headers["x-beakr-agent"] == "claude-code"
    assert headers["x-beakr-session"] == CLAUDE_ID
    assert headers["x-beakr-parent-agent"] == "claude-code"
    assert headers["x-beakr-parent-session"] == OUTER_CLAUDE_ID


@pytest.mark.parametrize(
    "outer_file",
    [
        None,  # no file
        "not json",
        json.dumps(["a list"]),
        json.dumps({"pid": OUTER_CLAUDE_PID}),  # no sessionId
        json.dumps({"sessionId": CLAUDE_ID}),  # the inner session again
    ],
)
def test_a_missing_or_unusable_pid_file_gives_no_parent(monkeypatch, outer_file) -> None:
    _claude_in_claude(monkeypatch)
    if outer_file is not None:
        (_session_files() / f"{OUTER_CLAUDE_PID}.json").write_text(outer_file)

    headers = _cli_headers()

    assert headers["x-beakr-session"] == CLAUDE_ID
    assert "x-beakr-parent-agent" not in headers
    assert "x-beakr-parent-session" not in headers


def test_an_unreadable_pid_file_gives_no_parent(monkeypatch) -> None:
    _claude_in_claude(monkeypatch)
    (_session_files() / f"{OUTER_CLAUDE_PID}.json").mkdir()  # a directory: read fails

    headers = _cli_headers()

    assert headers["x-beakr-session"] == CLAUDE_ID
    assert "x-beakr-parent-session" not in headers


def test_the_key_file_beside_a_pid_file_is_never_read(monkeypatch) -> None:
    _claude_in_claude(monkeypatch)
    key = _session_files() / f"{OUTER_CLAUDE_PID}.0123abcd.key"
    key.write_text(json.dumps({"sessionId": "from-the-key-file"}))

    headers = _cli_headers()

    assert "x-beakr-parent-session" not in headers


def test_the_nearest_outer_agent_wins_over_an_outer_claude_code(monkeypatch) -> None:
    # Claude Code run from Codex run from Claude Code: Codex is the parent.
    monkeypatch.setenv("CODEX_THREAD_ID", CODEX_ID)
    _claude_in_claude(monkeypatch)
    _ancestry(
        monkeypatch,
        process_ancestry.Ancestor(pid=INNER_CLAUDE_PID, names=CLAUDE),
        CODEX,
        process_ancestry.Ancestor(pid=OUTER_CLAUDE_PID, names=CLAUDE),
    )
    (_session_files() / f"{OUTER_CLAUDE_PID}.json").write_text(
        json.dumps({"sessionId": OUTER_CLAUDE_ID})
    )

    headers = _cli_headers()

    assert headers["x-beakr-parent-agent"] == "codex"
    assert headers["x-beakr-parent-session"] == CODEX_ID


async def test_claude_code_mcp_server_under_claude_code_names_the_outer_session(
    monkeypatch,
) -> None:
    _claude_in_claude(monkeypatch)
    (_session_files() / f"{OUTER_CLAUDE_PID}.json").write_text(
        json.dumps({"sessionId": OUTER_CLAUDE_ID})
    )

    headers = await _mcp_headers(types.Implementation(name="claude-code", version="2.1.337"))

    assert headers["x-beakr-session"] == CLAUDE_ID
    assert headers["x-beakr-parent-agent"] == "claude-code"
    assert headers["x-beakr-parent-session"] == OUTER_CLAUDE_ID


# --- BEAKR_SESSION and BEAKR_AGENT -------------------------------------------


def test_beakr_session_overrides_the_detected_session(monkeypatch) -> None:
    monkeypatch.setenv("BEAKR_SESSION", "nightly-7")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", CLAUDE_ID)
    monkeypatch.setenv("CODEX_THREAD_ID", CODEX_ID)
    _ancestry(monkeypatch, CODEX, SHELL, CLAUDE)

    headers = _cli_headers()

    assert headers["x-beakr-session"] == "nightly-7"
    assert headers["x-beakr-agent"] == "codex"
    # The parent is still sent when one is detectable.
    assert headers["x-beakr-parent-agent"] == "claude-code"
    assert headers["x-beakr-parent-session"] == CLAUDE_ID


def test_beakr_agent_naming_an_agent_takes_only_that_agents_session(monkeypatch) -> None:
    monkeypatch.setenv("BEAKR_AGENT", "codex")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", CLAUDE_ID)
    _ancestry(monkeypatch, SHELL, CLAUDE)

    headers = _cli_headers()

    assert headers["x-beakr-agent"] == "codex"
    assert "x-beakr-session" not in headers


def test_beakr_agent_of_its_own_keeps_the_running_agents_session(monkeypatch) -> None:
    # A script run by Claude Code that names itself still ran in that session.
    monkeypatch.setenv("BEAKR_AGENT", "nightly-bot")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", CLAUDE_ID)
    _ancestry(monkeypatch, SHELL, CLAUDE)

    headers = _cli_headers()

    assert headers["x-beakr-agent"] == "nightly-bot"
    assert headers["x-beakr-session"] == CLAUDE_ID


# --- beakr mcp ---------------------------------------------------------------

CODEX_CLIENT = types.Implementation(name="codex-mcp-client", version="0.166.0")
ANTIGRAVITY_CLIENT = types.Implementation(name="antigravity-client", version="v1.0.0")


async def test_codex_mcp_client_never_sends_an_inherited_claude_session(monkeypatch) -> None:
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", CLAUDE_ID)
    _ancestry(monkeypatch, CODEX, SHELL, CLAUDE)

    headers = await _mcp_headers(CODEX_CLIENT)

    assert headers["x-beakr-agent"] == "codex/0.166.0"
    assert "x-beakr-session" not in headers
    assert headers["x-beakr-parent-agent"] == "claude-code"
    assert headers["x-beakr-parent-session"] == CLAUDE_ID


async def test_codex_mcp_client_in_its_fixed_environment_has_no_parent(monkeypatch) -> None:
    # As measured: Codex starts MCP servers with no agent variables at all.
    _ancestry(monkeypatch, CODEX, SHELL, CLAUDE)

    headers = await _mcp_headers(CODEX_CLIENT, meta={"threadId": CODEX_ID})

    assert headers["x-beakr-session"] == CODEX_ID
    assert "x-beakr-parent-session" not in headers


async def test_codex_mcp_client_sends_the_thread_id_from_its_call(monkeypatch) -> None:
    # Codex 0.166.0 sends threadId (and sessionId) in each tools/call _meta,
    # equal to the CODEX_THREAD_ID its shell commands get.
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", CLAUDE_ID)
    meta = {"threadId": CODEX_ID, "sessionId": CODEX_ID, "callId": "exec-1"}

    headers = await _mcp_headers(CODEX_CLIENT, meta=meta)

    assert headers["x-beakr-agent"] == "codex/0.166.0"
    assert headers["x-beakr-session"] == CODEX_ID


async def test_a_codex_subagents_mcp_call_is_in_the_root_session(monkeypatch) -> None:
    meta = {"threadId": CODEX_SUBAGENT_ID, "sessionId": CODEX_ROOT_ID}

    headers = await _mcp_headers(CODEX_CLIENT, meta=meta)

    assert headers["x-beakr-session"] == CODEX_ROOT_ID
    assert headers["x-beakr-run"] == CODEX_SUBAGENT_ID
    assert "x-beakr-parent-session" not in headers


async def test_a_codex_root_mcp_call_keeps_the_servers_run(monkeypatch) -> None:
    meta = {"threadId": CODEX_ROOT_ID, "sessionId": CODEX_ROOT_ID}

    headers = await _mcp_headers(CODEX_CLIENT, meta=meta)

    assert headers["x-beakr-session"] == CODEX_ROOT_ID
    assert headers["x-beakr-run"] == MCP_RUN_LABEL
    assert "x-beakr-parent-session" not in headers


async def test_a_codex_subagents_mcp_call_under_claude_code(monkeypatch) -> None:
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", CLAUDE_ID)
    _ancestry(monkeypatch, CODEX, SHELL, CLAUDE)
    meta = {"threadId": CODEX_SUBAGENT_ID, "sessionId": CODEX_ROOT_ID}

    headers = await _mcp_headers(CODEX_CLIENT, meta=meta)

    assert headers["x-beakr-session"] == CODEX_ROOT_ID
    assert headers["x-beakr-run"] == CODEX_SUBAGENT_ID
    assert headers["x-beakr-parent-agent"] == "claude-code"
    assert headers["x-beakr-parent-session"] == CLAUDE_ID


async def test_beakr_run_wins_over_a_codex_subagents_mcp_thread(monkeypatch) -> None:
    monkeypatch.setenv("BEAKR_RUN", "nightly-run-3")
    meta = {"threadId": CODEX_SUBAGENT_ID, "sessionId": CODEX_ROOT_ID}

    headers = await _mcp_headers(CODEX_CLIENT, meta=meta)

    assert headers["x-beakr-run"] == "nightly-run-3"


async def test_antigravity_mcp_client_sends_its_conversation_not_claudes(monkeypatch) -> None:
    # Antigravity passes Claude Code's variable on to its MCP servers.
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", CLAUDE_ID)
    meta = {"antigravity.google/conversation_id": ANTIGRAVITY_ID}

    with_meta = await _mcp_headers(ANTIGRAVITY_CLIENT, meta=meta)
    without_meta = await _mcp_headers(ANTIGRAVITY_CLIENT)

    assert with_meta["x-beakr-agent"] == "antigravity/v1.0.0"
    assert with_meta["x-beakr-session"] == ANTIGRAVITY_ID
    assert without_meta["x-beakr-agent"] == "antigravity/v1.0.0"
    assert "x-beakr-session" not in without_meta
    # The inherited Claude Code id is the parent, with or without the client's own.
    for headers in (with_meta, without_meta):
        assert headers["x-beakr-parent-agent"] == "claude-code"
        assert headers["x-beakr-parent-session"] == CLAUDE_ID


async def test_claude_code_mcp_client_sends_its_session_variable(monkeypatch) -> None:
    # Claude Code started from a Codex shell: its MCP servers inherit Codex's id.
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", CLAUDE_ID)
    monkeypatch.setenv("CODEX_THREAD_ID", CODEX_ID)
    _ancestry(monkeypatch, CLAUDE, SHELL, CODEX)

    headers = await _mcp_headers(types.Implementation(name="claude-code", version="2.1.337"))

    assert headers["x-beakr-agent"] == "claude-code/2.1.337"
    assert headers["x-beakr-session"] == CLAUDE_ID
    assert headers["x-beakr-parent-agent"] == "codex"
    assert headers["x-beakr-parent-session"] == CODEX_ID


async def test_an_unknown_mcp_client_sends_no_session(monkeypatch) -> None:
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", CLAUDE_ID)

    headers = await _mcp_headers(types.Implementation(name="some-editor", version="3"))

    assert headers["x-beakr-agent"] == "some-editor/3"
    assert "x-beakr-session" not in headers
    assert "x-beakr-parent-session" not in headers


async def test_beakr_session_overrides_the_mcp_clients_session(monkeypatch) -> None:
    monkeypatch.setenv("BEAKR_SESSION", "nightly-7")

    headers = await _mcp_headers(CODEX_CLIENT, meta={"threadId": CODEX_ID})

    assert headers["x-beakr-session"] == "nightly-7"


# --- Reading the ancestry ----------------------------------------------------


@pytest.mark.parametrize(
    ("candidates", "slug"),
    [
        (CLAUDE, "claude-code"),
        (
            (
                "node",
                "/usr/local/bin/node",
                "/usr/local/lib/node_modules/@anthropic-ai/claude-code/cli.js",
            ),
            "claude-code",
        ),
        (CODEX, "codex"),
        (("node", "/opt/homebrew/bin/node", "/opt/homebrew/bin/codex"), "codex"),
        (AGY, "antigravity"),
        (("electron", "/applications/antigravity ide.app/contents/macos/electron"), "antigravity"),
        (("cursor", "/applications/cursor.app/contents/macos/cursor"), "cursor"),
        (SHELL, None),
        (("2.1.337", "/opt/tools/versions/2.1.337"), None),
    ],
)
def test_agent_processes_are_recognised_by_their_real_names(monkeypatch, candidates, slug) -> None:
    _ancestry(monkeypatch, candidates)

    agent = agent_session.running_agent()

    assert (agent.slug if agent else None) == slug


def test_reading_the_ancestry_never_raises(monkeypatch) -> None:
    _ancestry_unreadable(monkeypatch)

    assert list(process_ancestry.ancestors()) == []
    assert agent_session.running_agent() is None


@pytest.mark.skipif(
    sys.platform not in ("darwin", "linux"), reason="ancestry is read on macOS and Linux only"
)
def test_a_real_parent_named_codex_is_found(tmp_path: Path) -> None:
    """End to end on this OS: a process run as ``codex`` starts one that looks up."""
    codex = tmp_path / "codex"
    codex.symlink_to(sys.executable)
    child = textwrap.dedent(
        """
        from beakr_cli import agent_session
        agent = agent_session.running_agent()
        print(agent.slug if agent else "none")
        """
    )
    parent = (
        f"import subprocess, sys; subprocess.run([sys.executable, '-c', {child!r}], check=True)"
    )
    environment = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}

    result = subprocess.run(
        [str(codex), "-c", parent], capture_output=True, text=True, timeout=60, env=environment
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "codex"
