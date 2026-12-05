"""Which coding agent is running the CLI, and which of its sessions: one answer for both.

``X-Beakr-Agent`` and ``X-Beakr-Session`` name the agent and the agent session
behind a request, and a write's provenance shows them side by side. They must
come from the same agent. Agents start one another: Codex or Antigravity run
from a Claude Code shell inherit ``CLAUDE_CODE_SESSION_ID`` beside their own
variable, and Antigravity passes it on to the MCP servers it starts. Reading the
variables in a fixed order filed Codex's and Antigravity's writes under the
Claude Code conversation that started them, labelled Claude Code.

The answer, :func:`detect`:

1. **In ``beakr mcp``, the MCP client decides** (its ``initialize`` clientInfo,
   ``MCP_CLIENT_AGENT``). Its session is the id it sends in the tool call's
   ``_meta`` (Codex: ``threadId``; Antigravity:
   ``antigravity.google/conversation_id``), else its own variable. With neither,
   no session is sent, never an id inherited from another agent. A client that
   is none of the agents below gets no session.
2. **Otherwise, the agent whose session variable is set.** When several are set,
   the innermost one, the agent actually running this command, is found from
   the process ancestry (:mod:`beakr_cli.process_ancestry`): the nearest
   ancestor that is an agent decides. If that agent's own variable is missing,
   nothing is declared rather than an outer agent's id. When no ancestor is an
   agent, or ancestry cannot be read, a non-Claude agent's variable is preferred
   to ``CLAUDE_CODE_SESSION_ID`` (:data:`FALLBACK_ORDER`): Claude Code is the
   usual orchestrator, so its variable is the one most likely inherited.

``BEAKR_AGENT`` and ``BEAKR_SESSION`` still win for their own header (see
:func:`beakr_cli.sdk.attribution`).

Measured 2026-12-05 (Claude Code 2.1.337, codex-cli 0.166.0, agy 1.5.25), from
a Claude Code shell: Codex's shell commands get ``CODEX_THREAD_ID`` and
``CODEX_SESSION_ID`` (both its session id) and the parent's
``CLAUDE_CODE_SESSION_ID``; Antigravity's get ``ANTIGRAVITY_CONVERSATION_ID``
and the parent's ``CLAUDE_CODE_SESSION_ID``. Codex starts MCP servers with a
fixed environment (no ids); Antigravity's MCP servers inherit only
``CLAUDE_CODE_SESSION_ID``. Both send their own id in each ``tools/call``
``_meta``, equal to the shell variable; their clientInfo names are
``codex-mcp-client`` and ``antigravity-client``.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cache
from typing import Any

from beakr_cli import process_ancestry


@dataclass(frozen=True)
class Agent:
    """A coding agent the CLI can recognise, and where its session id is found."""

    #: The label sent as ``X-Beakr-Agent``, as the engine names it
    #: (``citation_filer._AGENT_NAMES``); ``via`` filters match it by prefix.
    slug: str
    #: Environment variables holding its session id, set for the shell commands
    #: it runs (and, for Claude Code, for its MCP servers); first set wins.
    session_variables: tuple[str, ...]
    #: ``tools/call`` ``_meta`` keys holding its session id, sent to MCP servers.
    meta_session_keys: tuple[str, ...]
    #: MCP clientInfo names, matched exactly or as ``<name>-...``.
    client_names: tuple[str, ...]
    #: Process names (lowercased base names of the executable or ``argv[0]``).
    process_names: frozenset[str]
    #: Substrings of a lowercased executable or script path that mark it.
    process_path_markers: tuple[str, ...]

    def session_from_environment(self) -> str | None:
        for variable in self.session_variables:
            value = os.environ.get(variable, "").strip()
            if value:
                return value
        return None

    def session_from_meta(self, meta: Mapping[str, Any] | None) -> str | None:
        for key in self.meta_session_keys:
            value = (meta or {}).get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        return None

    def is_client(self, label: str) -> bool:
        name = label.split("/", 1)[0].strip().lower()
        return any(name == known or name.startswith(f"{known}-") for known in self.client_names)

    def is_process(self, candidates: tuple[str, ...]) -> bool:
        return any(
            process_ancestry.base_name(value) in self.process_names
            or any(marker in value for marker in self.process_path_markers)
            for value in candidates
        )


CLAUDE_CODE = Agent(
    slug="claude-code",
    session_variables=("CLAUDE_CODE_SESSION_ID",),
    meta_session_keys=(),
    client_names=("claude-code",),
    # The native build runs from ~/.local/share/claude/versions/<version> with
    # argv[0] "claude"; the npm build is node running @anthropic-ai/claude-code.
    process_names=frozenset({"claude"}),
    process_path_markers=("/claude/versions/", "/@anthropic-ai/claude-code/"),
)

CODEX = Agent(
    slug="codex",
    session_variables=("CODEX_THREAD_ID", "CODEX_SESSION_ID"),
    meta_session_keys=("threadId", "sessionId"),
    client_names=("codex",),
    process_names=frozenset({"codex"}),
    process_path_markers=("/@openai/codex/",),
)

ANTIGRAVITY = Agent(
    slug="antigravity",
    session_variables=("ANTIGRAVITY_CONVERSATION_ID",),
    meta_session_keys=("antigravity.google/conversation_id",),
    client_names=("antigravity",),
    # The CLI is "agy"; the desktop apps are Antigravity.app (executable
    # "Antigravity") and "Antigravity IDE.app" (executable "Electron").
    process_names=frozenset({"agy", "antigravity"}),
    process_path_markers=("/antigravity.app/", "/antigravity ide.app/"),
)

CURSOR = Agent(
    slug="cursor",
    session_variables=("CURSOR_CONVERSATION_ID",),
    meta_session_keys=(),
    client_names=("cursor",),
    process_names=frozenset({"cursor", "cursor-agent"}),
    process_path_markers=("/cursor.app/",),
)

#: Every agent recognised, in the order used when ancestry cannot decide: any
#: non-Claude agent before Claude Code, which usually started the others.
FALLBACK_ORDER: tuple[Agent, ...] = (CODEX, ANTIGRAVITY, CURSOR, CLAUDE_CODE)
AGENTS = FALLBACK_ORDER

#: Every variable read as an agent's session, for tests and docs.
SESSION_VARIABLES: tuple[str, ...] = tuple(
    variable for agent in AGENTS for variable in agent.session_variables
)


@dataclass(frozen=True)
class Detected:
    """The agent label and session, both from the same agent; either may be None."""

    agent: str | None
    session: str | None


NOTHING = Detected(agent=None, session=None)


def agent_named(label: str | None) -> Agent | None:
    """The agent an MCP clientInfo or ``BEAKR_AGENT`` label names, if a known one."""
    if not label:
        return None
    return next((agent for agent in AGENTS if agent.is_client(label)), None)


@cache
def running_agent() -> Agent | None:
    """The nearest ancestor process that is a known agent; None when none or unreadable.

    Cached for the process: a command's ancestry does not change while it
    runs, and the MCP server keeps the parent that started it.
    """
    for candidates in process_ancestry.ancestors():
        for agent in AGENTS:
            if agent.is_process(candidates):
                return agent
    return None


def _innermost(present: list[Agent]) -> Agent | None:
    """Of the agents whose variable is set, the one running this command."""
    nearest = running_agent()
    if nearest is not None:
        # The nearest agent decides, even when its variable is missing: an outer
        # agent's id must never be filed as this agent's work.
        return nearest if nearest in present else None
    return present[0]  # ``present`` is in FALLBACK_ORDER


def detect(
    *, mcp_client: str | None = None, request_meta: Mapping[str, Any] | None = None
) -> Detected:
    """The agent running this command and its session, never one agent's id under another's name.

    ``mcp_client`` is the MCP client being answered (``name/version`` from its
    clientInfo), ``request_meta`` the tool call's ``_meta``; both None outside a
    ``beakr mcp`` tool call.
    """
    if mcp_client:
        agent = agent_named(mcp_client)
        if agent is None:
            return Detected(agent=mcp_client, session=None)
        return Detected(agent=mcp_client, session=session_of(agent, request_meta))
    present = [agent for agent in FALLBACK_ORDER if agent.session_from_environment()]
    if not present:
        return NOTHING
    agent = _innermost(present)
    if agent is None:
        return NOTHING
    return Detected(agent=agent.slug, session=agent.session_from_environment())


def session_of(agent: Agent, request_meta: Mapping[str, Any] | None = None) -> str | None:
    """``agent``'s own session: from the tool call's ``_meta``, else its variable."""
    return agent.session_from_meta(request_meta) or agent.session_from_environment()
