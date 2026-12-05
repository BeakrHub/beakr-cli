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
   ``_meta`` (Codex: ``sessionId``; Antigravity:
   ``antigravity.google/conversation_id``), else its own variable. With neither,
   no session is sent, never an id inherited from another agent. A client that
   is none of the agents below gets no session.
2. **Otherwise, the agent running the command, from the process ancestry**
   (:mod:`beakr_cli.process_ancestry`) whenever it can be read: the nearest
   ancestor that is an agent owns the label and the session. If that agent's
   own variable is missing, nothing is declared rather than an outer agent's
   id. Only when ancestry cannot be read, or holds no agent, does a precedence
   rule guess (:data:`FALLBACK_ORDER`, non-Claude first); that guess is wrong
   when Codex orchestrates Claude Code.

**The session is the conversation.** A subagent works inside its agent's
conversation, as Claude Code's and Antigravity's do. For Codex that is the root
thread, ``CODEX_SESSION_ID`` (``sessionId`` in ``_meta``); a Codex subagent's
own thread, ``CODEX_THREAD_ID`` (``threadId``) where it differs, is sent as the
run (``X-Beakr-Run``) instead.

**The parent.** An outer agent's id is not dropped: the nearest outer agent
whose id is known is reported as the parent (``X-Beakr-Parent-Agent`` and
``X-Beakr-Parent-Session``), walking the ancestry beyond the acting agent,
else taken from the remaining variables. An outer agent of another kind gives
its inherited variable. An outer agent of the same kind overwrote that
variable; for Claude Code its session is read from the file it keeps for its
pid (:mod:`beakr_cli.claude_process_sessions`), while Codex keeps no such
record, so Codex under Codex gets no Codex parent. The parent is never used as
the session or the agent.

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
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import cache
from typing import Any

from beakr_cli import claude_process_sessions, process_ancestry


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
    #: Where a subagent's own thread is named, when the agent gives one: an
    #: environment variable and a ``_meta`` key. Differing from the session, it
    #: is sent as the run.
    run_variable: str | None = None
    run_meta_key: str | None = None
    #: The session a running process of this agent is in, by its pid, for an
    #: outer agent of the same kind whose variable the inner one overwrote.
    process_session: Callable[[int], str | None] | None = None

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

    def run_of(self, session: str | None, meta: Mapping[str, Any] | None) -> str | None:
        """A subagent's own thread, when it differs from ``session``; else None."""
        if meta is not None and self.run_meta_key:
            value = meta.get(self.run_meta_key)
            thread = value.strip() if isinstance(value, str) else ""
        elif self.run_variable:
            thread = os.environ.get(self.run_variable, "").strip()
        else:
            thread = ""
        return thread if thread and session and thread != session else None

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
    process_session=claude_process_sessions.session_of_process,
)

CODEX = Agent(
    slug="codex",
    # The session is the conversation: the root thread. A subagent spawned by
    # Codex (multi_agent v2, codex-cli 0.166.0) gets its own CODEX_THREAD_ID
    # and keeps the root thread's CODEX_SESSION_ID; its MCP calls carry the
    # same pair as threadId and sessionId. On a root thread they are equal.
    session_variables=("CODEX_SESSION_ID", "CODEX_THREAD_ID"),
    meta_session_keys=("sessionId", "threadId"),
    client_names=("codex",),
    process_names=frozenset({"codex"}),
    process_path_markers=("/@openai/codex/",),
    run_variable="CODEX_THREAD_ID",
    run_meta_key="threadId",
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

#: Every agent recognised, in the precedence used only when the process
#: ancestry cannot decide: any non-Claude agent before Claude Code. That guess
#: is wrong when Codex orchestrates (Claude Code started from a Codex shell has
#: both variables and is the innermost), which is why ancestry comes first.
FALLBACK_ORDER: tuple[Agent, ...] = (CODEX, ANTIGRAVITY, CURSOR, CLAUDE_CODE)
AGENTS = FALLBACK_ORDER

#: Every variable read as an agent's session, for tests and docs.
SESSION_VARIABLES: tuple[str, ...] = tuple(
    variable for agent in AGENTS for variable in agent.session_variables
)


@dataclass(frozen=True)
class Detected:
    """The acting agent and its own session, and the agent session that started it.

    ``agent``, ``session`` and ``run`` always come from the same agent;
    ``parent_agent`` and ``parent_session`` from the nearest outer agent whose
    id is known. The parent is never used as the session or the agent. Any may
    be None.
    """

    agent: str | None
    session: str | None
    parent_agent: str | None = None
    parent_session: str | None = None
    #: A subagent's own thread inside ``session`` (Codex), for ``X-Beakr-Run``.
    run: str | None = None


NOTHING = Detected(agent=None, session=None)


@dataclass(frozen=True)
class FoundAgent:
    """An ancestor process that is a known agent."""

    agent: Agent
    pid: int


def agent_named(label: str | None) -> Agent | None:
    """The agent an MCP clientInfo or ``BEAKR_AGENT`` label names, if a known one."""
    if not label:
        return None
    return next((agent for agent in AGENTS if agent.is_client(label)), None)


@cache
def agent_lineage() -> tuple[FoundAgent, ...]:
    """The agents among this process's ancestors, nearest first; empty when none or unreadable.

    Cached for the process: a command's ancestry does not change while it
    runs, and the MCP server keeps the parent that started it.
    """
    lineage: list[FoundAgent] = []
    for ancestor in process_ancestry.ancestors():
        agent = next((agent for agent in AGENTS if agent.is_process(ancestor.names)), None)
        if agent is not None:
            lineage.append(FoundAgent(agent=agent, pid=ancestor.pid))
    return tuple(lineage)


def running_agent() -> Agent | None:
    """The nearest ancestor process that is a known agent; None when none or unreadable."""
    lineage = agent_lineage()
    return lineage[0].agent if lineage else None


def _parent(
    inner: Agent, outside: tuple[FoundAgent, ...], present: list[Agent], session: str | None
) -> tuple[str, str] | None:
    """``(slug, session)`` of the nearest agent outside ``inner`` whose id is known.

    ``outside`` is the ancestry beyond ``inner``, nearest first. An ancestor of
    another kind gives its variable from the environment, inherited. An
    ancestor of ``inner``'s own kind overwrote that variable, so its session is
    read from its process (Claude Code's pid file); where the agent keeps none
    (Codex), it is skipped. An ancestor with no id (an editor app holding the
    terminal) is skipped too. A variable whose agent was not seen among the
    ancestors (ancestry unreadable, or cut short) was still inherited from
    outside; it is taken last, in :data:`FALLBACK_ORDER`. An id equal to
    ``session`` is never a parent.
    """
    for found in outside:
        if found.agent is inner:
            reader = inner.process_session
            candidate = reader(found.pid) if reader is not None else None
        elif found.agent in present:
            candidate = found.agent.session_from_environment()
        else:
            candidate = None
        if candidate and candidate != session:
            return found.agent.slug, candidate
    for agent in present:
        candidate = agent.session_from_environment()
        if agent is not inner and candidate and candidate != session:
            return agent.slug, candidate
    return None


def _detected(
    label: str,
    inner: Agent,
    session: str | None,
    outside: tuple[FoundAgent, ...],
    present: list[Agent],
    request_meta: Mapping[str, Any] | None = None,
) -> Detected:
    parent = _parent(inner, outside, present, session)
    return Detected(
        agent=label,
        session=session,
        parent_agent=parent[0] if parent else None,
        parent_session=parent[1] if parent else None,
        run=inner.run_of(session, request_meta),
    )


def _present() -> list[Agent]:
    return [agent for agent in FALLBACK_ORDER if agent.session_from_environment()]


def detect(
    *, mcp_client: str | None = None, request_meta: Mapping[str, Any] | None = None
) -> Detected:
    """The agent running this command, its own session, and the agent that started it.

    ``mcp_client`` is the MCP client being answered (``name/version`` from its
    clientInfo), ``request_meta`` the tool call's ``_meta``; both None outside a
    ``beakr mcp`` tool call.
    """
    present = _present()
    if mcp_client:
        agent = agent_named(mcp_client)
        if agent is None:
            return Detected(agent=mcp_client, session=None)
        session = session_of(agent, request_meta)
        lineage = agent_lineage()
        # The client is the server's nearest agent ancestor; what is beyond it
        # started it. With no ancestry, every other variable is outside it.
        agents = [found.agent for found in lineage]
        outside = lineage[agents.index(agent) + 1 :] if agent in agents else lineage
        return _detected(mcp_client, agent, session, outside, present, request_meta)
    if not present:
        return NOTHING
    lineage = agent_lineage()
    if lineage:
        inner = lineage[0].agent
        if inner not in present:
            # The agent running this command set no id of its own: an outer
            # agent's id must never be filed as its work.
            return NOTHING
        outside = lineage[1:]
    else:
        # Ancestry unreadable, or no agent among the ancestors (tmux, nohup):
        # the precedence guess, which can name the wrong agent (see FALLBACK_ORDER).
        inner, outside = present[0], ()
    return _detected(inner.slug, inner, inner.session_from_environment(), outside, present)


def session_of(agent: Agent, request_meta: Mapping[str, Any] | None = None) -> str | None:
    """``agent``'s own session: from the tool call's ``_meta``, else its variable."""
    return agent.session_from_meta(request_meta) or agent.session_from_environment()


def run_of(agent: Agent, request_meta: Mapping[str, Any] | None = None) -> str | None:
    """``agent``'s subagent thread inside its session, when it is in one."""
    return agent.run_of(session_of(agent, request_meta), request_meta)
