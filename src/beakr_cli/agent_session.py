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
2. **Otherwise, the agent running the command, from the process ancestry**
   (:mod:`beakr_cli.process_ancestry`) whenever it can be read: the nearest
   ancestor that is an agent owns the label and the session. If that agent's
   own variable is missing, nothing is declared rather than an outer agent's
   id. Only when ancestry cannot be read, or holds no agent, does a precedence
   rule guess (:data:`FALLBACK_ORDER`, non-Claude first); that guess is wrong
   when Codex orchestrates Claude Code.

**The parent.** An outer agent's inherited id is not dropped: the nearest outer
agent of another kind whose id is in the environment is reported as the parent
(``X-Beakr-Parent-Agent`` and ``X-Beakr-Parent-Session``), found from the
ancestry beyond the acting agent, else from the remaining variables. With none,
a Codex subagent's parent is the root thread it was spawned in
(``CODEX_SESSION_ID``, or ``sessionId`` in ``_meta``, when it differs from its
own ``CODEX_THREAD_ID`` / ``threadId``). The parent is never used as the
session or the agent.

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
    #: Where a subagent finds the root session it was spawned in, when the agent
    #: gives one: an environment variable and a ``_meta`` key. Differing from
    #: the agent's own session, it is the subagent's parent.
    root_session_variable: str | None = None
    root_meta_key: str | None = None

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

    def root_session(self, meta: Mapping[str, Any] | None) -> str | None:
        """The root session this agent's session was spawned in, when it says."""
        if meta and self.root_meta_key:
            value = meta.get(self.root_meta_key)
            return value.strip() if isinstance(value, str) and value.strip() else None
        if self.root_session_variable:
            return os.environ.get(self.root_session_variable, "").strip() or None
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
    # A subagent spawned by Codex (multi_agent v2, codex-cli 0.166.0) gets its
    # own CODEX_THREAD_ID and keeps the root thread's CODEX_SESSION_ID; its
    # MCP calls carry the same pair as threadId and sessionId.
    root_session_variable="CODEX_SESSION_ID",
    root_meta_key="sessionId",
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
    """The acting agent and its own session, and the agent that started it.

    ``agent`` and ``session`` always come from the same agent; ``parent_agent``
    and ``parent_session`` from the nearest outer agent whose id was inherited.
    The parent is never used as the session or the agent. Any may be None.
    """

    agent: str | None
    session: str | None
    parent_agent: str | None = None
    parent_session: str | None = None


NOTHING = Detected(agent=None, session=None)


def agent_named(label: str | None) -> Agent | None:
    """The agent an MCP clientInfo or ``BEAKR_AGENT`` label names, if a known one."""
    if not label:
        return None
    return next((agent for agent in AGENTS if agent.is_client(label)), None)


@cache
def agent_lineage() -> tuple[Agent, ...]:
    """The agents among this process's ancestors, nearest first; empty when none or unreadable.

    Cached for the process: a command's ancestry does not change while it
    runs, and the MCP server keeps the parent that started it.
    """
    lineage: list[Agent] = []
    for candidates in process_ancestry.ancestors():
        agent = next((agent for agent in AGENTS if agent.is_process(candidates)), None)
        if agent is not None:
            lineage.append(agent)
    return tuple(lineage)


def running_agent() -> Agent | None:
    """The nearest ancestor process that is a known agent; None when none or unreadable."""
    lineage = agent_lineage()
    return lineage[0] if lineage else None


def _outer(inner: Agent, outside: tuple[Agent, ...], present: list[Agent]) -> Agent | None:
    """The nearest agent outside ``inner`` whose own id is in the environment.

    ``outside`` is the ancestry beyond ``inner``, nearest first. An ancestor of
    ``inner``'s own kind is skipped: a nested Codex overwrote the outer one's
    variable, so its id is not known. An ancestor without its variable (an
    editor app holding the terminal) is skipped too. A variable whose agent was
    not seen among the ancestors (ancestry unreadable, or cut short) was still
    inherited from outside; it is taken last, in :data:`FALLBACK_ORDER`.
    """
    candidates = [agent for agent in outside if agent is not inner and agent in present]
    candidates += [agent for agent in present if agent is not inner]
    return candidates[0] if candidates else None


def _with_parent(
    agent_label: str,
    inner: Agent,
    session: str | None,
    parent: Agent | None,
    request_meta: Mapping[str, Any] | None = None,
) -> Detected:
    """``agent_label`` and ``session``, with the parent: another kind of agent
    outside it when there is one, else the root session ``inner`` was spawned in
    (a Codex subagent's root thread)."""
    parent_session = parent.session_from_environment() if parent else None
    if parent is not None and parent_session and parent_session != session:
        return Detected(
            agent=agent_label,
            session=session,
            parent_agent=parent.slug,
            parent_session=parent_session,
        )
    root = inner.root_session(request_meta)
    if root and session and root != session:
        return Detected(
            agent=agent_label, session=session, parent_agent=inner.slug, parent_session=root
        )
    return Detected(agent=agent_label, session=session)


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
        others = [other for other in present if other is not agent]
        if not others:
            return _with_parent(mcp_client, agent, session, None, request_meta)
        lineage = agent_lineage()
        outside = lineage[lineage.index(agent) + 1 :] if agent in lineage else lineage
        parent = _outer(agent, outside, present)
        return _with_parent(mcp_client, agent, session, parent, request_meta)
    if not present:
        return NOTHING
    lineage = agent_lineage()
    if lineage:
        inner = lineage[0]
        if inner not in present:
            # The agent running this command set no id of its own: an outer
            # agent's id must never be filed as its work.
            return NOTHING
        outside = lineage[1:]
    else:
        # Ancestry unreadable, or no agent among the ancestors (tmux, nohup):
        # the precedence guess, which can name the wrong agent (see FALLBACK_ORDER).
        inner, outside = present[0], ()
    return _with_parent(
        inner.slug, inner, inner.session_from_environment(), _outer(inner, outside, present)
    )


def session_of(agent: Agent, request_meta: Mapping[str, Any] | None = None) -> str | None:
    """``agent``'s own session: from the tool call's ``_meta``, else its variable."""
    return agent.session_from_meta(request_meta) or agent.session_from_environment()
