"""The SDK clients the CLI and its MCP server use, identified as the CLI.

Every request the CLI makes to the Beakr API goes through ``beakr_sdk``
(developer platform W7: the CLI is rebuilt on the Python SDK), so credentials,
refresh, retries, the error envelope and attribution headers behave the same
in the terminal, in the stdio MCP server and in a customer's own SDK script.

They are the CLI's private clients (:mod:`beakr_cli._private_api`): the SDK's
``Beakr`` covers only the documented contract, while the CLI also signs in and
runs commands and MCP tools over a few routes that are reachable but not
documented (profile, skills, memory, outputs, workflows...), each listed in
``_private_api/operations.allowlist``.
"""

from __future__ import annotations

import os
import re
import uuid
from collections.abc import Mapping
from contextvars import ContextVar
from dataclasses import dataclass, replace
from typing import Any

from beakr_cli import __version__, agent_session
from beakr_cli._private_api import AsyncPrivateBeakr, PrivateBeakr

CLI_CLIENT_NAME = f"beakr-cli/{__version__}"

#: ``X-Beakr-Client`` for requests from the MCP server, so the API can tell
#: agent traffic from a person at the terminal.
MCP_CLIENT_NAME = f"beakr-mcp/{__version__}"

#: The run label of this MCP server process: every Knowledge write it files
#: carries it, so one agent session's writes can be undone together.
MCP_RUN_LABEL = f"stdio:{uuid.uuid4().hex}"

#: The version lets the API tell which clients are still on an old release.
_CLI_HEADERS = {"User-Agent": f"beakr-cli/{__version__}"}


#: The MCP client the stdio server is answering, as ``name/version`` from its
#: ``initialize`` clientInfo (``claude-code/2.1.283``). Set around each tool
#: call by ``tool_surface.TieredMCPServer``; unset at a terminal, where the
#: person is the actor and no agent is declared.
MCP_CLIENT_AGENT: ContextVar[str | None] = ContextVar("beakr_mcp_client_agent", default=None)

#: The ``_meta`` of the MCP tool call being answered, set beside
#: ``MCP_CLIENT_AGENT``. Codex and Antigravity send their session id there
#: (:mod:`beakr_cli.agent_session`), since their MCP servers get none in the
#: environment.
MCP_REQUEST_META: ContextVar[Mapping[str, Any] | None] = ContextVar(
    "beakr_mcp_request_meta", default=None
)

#: Longest agent label sent; the API keeps the first 200 characters.
_MAX_AGENT_CHARS = 200
_UNSAFE_AGENT_CHARS = re.compile(r"[^A-Za-z0-9._:@+/ -]+")


#: MCP clientInfo names that are not the agent's own slug, and the slug the
#: engine names the agent by (``citation_filer._AGENT_NAMES``: ``codex`` reads as
#: "Codex"). Codex's MCP client declares ``codex-mcp-client``, which the engine
#: printed as it is; Antigravity's declares ``antigravity-client`` (agy 1.5.25).
#: The slug, not the display name, is sent: ``--via codex`` and every other
#: ``via`` filter match the stored label by prefix.
_AGENT_SLUGS = {"codex-mcp-client": "codex", "antigravity-client": "antigravity"}


def client_agent(name: str | None, version: str | None) -> str | None:
    """``name/version`` from an MCP clientInfo, as a header-safe agent label."""
    name = _AGENT_SLUGS.get(str(name or "").strip().lower(), name)
    parts = [_UNSAFE_AGENT_CHARS.sub("-", str(part or "")).strip(" -") for part in (name, version)]
    if not parts[0]:
        return None
    label = f"{parts[0]}/{parts[1]}" if parts[1] else parts[0]
    return label[:_MAX_AGENT_CHARS]


def _header_safe(value: str | None) -> str | None:
    """``value`` with characters a header cannot carry replaced, at most 200 characters."""
    cleaned = _UNSAFE_AGENT_CHARS.sub("-", value or "").strip(" -")
    return cleaned[:_MAX_AGENT_CHARS] or None


@dataclass(frozen=True)
class Attribution:
    """Who is acting and in which session, and the agent session that started it."""

    #: ``X-Beakr-Agent``.
    agent: str | None
    #: ``X-Beakr-Session``.
    session: str | None
    #: ``X-Beakr-Parent-Agent``: the outer agent whose session was inherited.
    parent_agent: str | None = None
    #: ``X-Beakr-Parent-Session``: that outer agent's id; never the session.
    parent_session: str | None = None
    #: ``X-Beakr-Run``: ``BEAKR_RUN``, else a Codex subagent's own thread inside
    #: the session; None leaves the client's default (the MCP server's run label).
    run: str | None = None


def attribution() -> Attribution:
    """The agent headers: who is acting, in which agent session, started by whom.

    Never invented, and never one agent's session under another agent's name:

    - The agent is ``BEAKR_AGENT`` when set; else the MCP client being answered
      (its clientInfo, ``claude-code/2.1.283``); else the agent running the
      command, found from the process ancestry and its session variable
      (:func:`beakr_cli.agent_session.detect`: Codex started from Claude Code is
      Codex). A person at their own terminal declares none.
    - The session is ``BEAKR_SESSION`` when set. Else, when ``BEAKR_AGENT`` names
      a known agent (``codex``), that agent's own session; when it is a label of
      the caller's own (``nightly-bot``), the session of the agent that ran it.
      Else the detected agent's own session, or none: in ``beakr mcp`` an id
      inherited from another agent (Antigravity passes on Claude Code's) is
      never sent as the session. For Codex the session is the conversation,
      the root thread, also for a subagent.
    - The run is ``BEAKR_RUN`` when set; else a Codex subagent's own thread,
      when it differs from the session; else the client's default.
    - The parent is the nearest outer agent whose id is known (Claude Code, for
      Codex started from its shell, or the outer Claude Code session of
      ``claude -p`` run by Claude Code); it is sent even when ``BEAKR_SESSION``
      is set. It is dropped when it repeats the session, or when ``BEAKR_AGENT``
      renames the acting agent to the parent's kind.
    """
    meta = MCP_REQUEST_META.get()
    detected = agent_session.detect(mcp_client=MCP_CLIENT_AGENT.get(), request_meta=meta)
    declared_agent = os.environ.get("BEAKR_AGENT", "").strip() or None
    named = agent_session.agent_named(declared_agent)
    session = os.environ.get("BEAKR_SESSION", "").strip() or None
    if session is None:
        session = agent_session.session_of(named, meta) if named else detected.session
    run = os.environ.get("BEAKR_RUN", "").strip() or (
        agent_session.run_of(named, meta) if named else detected.run
    )
    agent = declared_agent or detected.agent
    parent_agent, parent_session = detected.parent_agent, detected.parent_session
    detected_agent = agent_session.agent_named(detected.agent)
    renamed_to_parent = (
        named is not None
        and named.slug == parent_agent
        and (detected_agent is None or detected_agent.slug != parent_agent)
    )
    if renamed_to_parent or parent_session == session:
        parent_agent = parent_session = None
    return Attribution(
        agent=agent,
        session=_header_safe(session),
        parent_agent=parent_agent,
        parent_session=_header_safe(parent_session),
        run=_header_safe(run),
    )


def _headers(who: Attribution) -> dict[str, str]:
    """The CLI's own headers: its version, and the agent sessions when known.

    Sent as default headers, not the SDK's ``session=`` option, so they work with
    SDK builds that predate it; the API shows them on the writes' provenance. An
    engine that predates ``X-Beakr-Parent-*`` ignores them.
    """
    headers = dict(_CLI_HEADERS)
    if who.session:
        headers["X-Beakr-Session"] = who.session
    if who.parent_session and who.parent_agent:
        headers["X-Beakr-Parent-Agent"] = who.parent_agent
        headers["X-Beakr-Parent-Session"] = who.parent_session
    return headers


def get_sdk(
    *, client_name: str | None = None, timeout: float = 60.0, base_url: str | None = None
) -> PrivateBeakr:
    """A client sending ``X-Beakr-Client: beakr-cli/<version>`` (or ``client_name``).

    The acting agent, its session and the agent session that started it
    (:func:`attribution`) are sent as ``X-Beakr-Agent``, ``X-Beakr-Session`` and
    ``X-Beakr-Parent-Agent``/``X-Beakr-Parent-Session``, and ``BEAKR_RUN`` as
    ``X-Beakr-Run`` so `beakr kb undo-run <run>` can take back one run's writes.
    ``base_url`` overrides the configured API (``BEAKR_BASE_URL``, the config).
    """
    who = attribution()
    return PrivateBeakr(
        base_url=base_url,
        client_name=client_name or CLI_CLIENT_NAME,
        agent=who.agent,
        run=who.run,
        timeout=timeout,
        default_headers=_headers(who),
    )


#: Seconds the MCP server's requests may spend connecting to the API (TCP and
#: TLS) before the installation counts as unreachable; ``BEAKR_CONNECT_TIMEOUT``
#: overrides it for a slow link.
CONNECT_TIMEOUT_ENV = "BEAKR_CONNECT_TIMEOUT"
DEFAULT_CONNECT_TIMEOUT = 5.0


def connect_timeout() -> float:
    """``BEAKR_CONNECT_TIMEOUT`` when it is a positive number of seconds, else 5."""
    try:
        value = float(os.environ.get(CONNECT_TIMEOUT_ENV, "") or DEFAULT_CONNECT_TIMEOUT)
    except ValueError:
        return DEFAULT_CONNECT_TIMEOUT
    return value if value > 0 else DEFAULT_CONNECT_TIMEOUT


def get_async_sdk(
    *, client_name: str = MCP_CLIENT_NAME, timeout: float = 170.0, without_session: bool = False
) -> AsyncPrivateBeakr:
    """The async client for the stdio MCP server.

    Both clients wait past the research route limit because the engine gives research
    (an agentic loop that downloads and reads documents from connected
    services) up to 150s; 170s outwaits it, as the SDK's research call does
    (``beakr_sdk.resources.knowledge.RESEARCH_TIMEOUT``). Connecting is capped
    far shorter (:func:`connect_timeout`): an installation that cannot be
    reached answers a tool call with "can't reach" in seconds, not minutes.
    Writes carry ``BEAKR_RUN`` when a script declares one, else a Codex
    subagent's own thread (:func:`attribution`), else this process's run label.

    ``without_session`` sends no agent session at all (no ``X-Beakr-Session``,
    not even ``BEAKR_SESSION``'s, and no ``X-Beakr-Parent-*``): for a request
    the server makes on its own, such as its start-up check, which must never
    join or start an agent session.
    """
    who = attribution()
    if without_session:
        who = replace(who, session=None, parent_agent=None, parent_session=None)
    run = who.run or (MCP_RUN_LABEL if client_name == MCP_CLIENT_NAME else None)
    options: dict[str, Any] = {
        "client_name": client_name,
        "agent": who.agent,
        "run": run,
        "timeout": timeout,
        "connect_timeout": min(timeout, connect_timeout()),
        "default_headers": _headers(who),
    }
    if without_session:
        try:
            # "" sends none even when BEAKR_SESSION is set.
            return AsyncPrivateBeakr(**options, session="")
        except TypeError:
            # An SDK from before ``session=``, which sends none of its own.
            pass
    return AsyncPrivateBeakr(**options)
