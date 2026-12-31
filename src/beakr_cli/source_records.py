"""What this CLI adds to the SDK's public source record.

``beakr_sdk.sources.public_source`` is the one shape the SDK, the CLI and the
stdio MCP server share. The CLI pins a released SDK, so a field the engine's
public contract gains reaches this code before the SDK release that forwards
it. This module holds what is kept here in the meantime.
"""

from __future__ import annotations

import re
from typing import Any

__all__ = ["READ_TOOLS", "native_read_call", "with_agent_mark", "with_read_call"]

#: Every provider read tool the API attaches to a cited item (the engine's
#: ``native_source_fetch.NATIVE_FETCH_TOOLS``). A read call that exists only as
#: text is turned into a command for these and no other tool
#: (:func:`beakr_cli.kb_shell_sources.text_integration_calls`), so text shaped
#: like a call can never name a tool that sends or changes something.
READ_TOOLS = frozenset(
    {
        "granola_get_note",
        "gmail_get_thread",
        "gcalendar_get_event",
        "github_get_issue",
        "github_get_pull_request",
        "github_get_file",
        "slack_get_thread",
        "slack_list_messages",
        "linear_get_issue",
    }
)
#: A tool or argument name: what the Sources line prints between quotes.
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def native_read_call(retrieval: object) -> dict[str, Any] | None:
    """The call that re-reads a connected item that is not a file, or ``None``.

    The API attaches to a cited meeting note, email or Slack thread the provider
    read tool and that item's own id (``granola_get_note`` with ``note_id``); the
    Sources list prints it as ``read with integrations command='call' ...``
    (``mcp_render._read_call``). ``beakr_sdk.sources.public_source`` up to 0.2.x
    forwards a ``retrieval`` only when it carries a file download ``handle``, so
    the stdio server and ``beakr kb`` dropped the call and the line ended at the
    ``source_ref``. The rule is the hosted server's ``formatting.public_source``
    (a named tool, scalar arguments, nothing nested); the API has already
    limited the tool to a known read. The tool and each argument name must be
    plain identifiers: the line prints the tool between quotes, and a name
    holding a quote would end them.
    """
    if not isinstance(retrieval, dict):
        return None
    tool = retrieval.get("tool")
    arguments = retrieval.get("arguments")
    if not isinstance(tool, str) or not _NAME.fullmatch(tool):
        return None
    if not isinstance(arguments, dict) or not arguments:
        return None
    if "handle" in arguments:
        return None
    clean: dict[str, Any] = {}
    for name, value in arguments.items():
        if not isinstance(name, str) or not _NAME.fullmatch(name) or isinstance(value, bool):
            return None
        if not isinstance(value, (str, int)) or value == "":
            return None
        clean[name] = value
    return {"tool": tool, "arguments": clean}


def with_read_call(record: dict[str, Any], source: dict[str, Any]) -> dict[str, Any]:
    """``record`` (a public source built from ``source``) with its read call, when it has one.

    The one workaround this CLI keeps for an SDK that does not forward the call,
    and the only place it lives:

    - ``beakr-sdk`` 0.2.x drops a connected item's ``retrieval`` from the record:
      it is added here from ``source`` (:func:`native_read_call`).
    - ``beakr-sdk`` 0.3.0 forwards it itself: the record already has it, and it
      is kept as the SDK built it when it meets this module's rule. The SDK does
      not test that the tool and argument names are plain identifiers, which the
      Sources line and the printed command rely on, so a read call that fails
      the rule is dropped here rather than printed.

    A file's download ``handle`` is the SDK's to forward and is never touched.
    ``tests/test_source_records_sdk_shapes.py`` runs both SDK shapes.
    """
    messages = source.get("cited_messages")
    if isinstance(messages, int) and not isinstance(messages, bool):
        # How many messages of one channel or email thread the record stands for,
        # which no SDK forwards yet: without it one message's call would read as
        # the call for all of them.
        record.setdefault("cited_messages", messages)
    forwarded = record.get("retrieval")
    if forwarded is None:
        call = native_read_call(source.get("retrieval"))
        if call:
            record["retrieval"] = call
        return record
    arguments = forwarded.get("arguments") if isinstance(forwarded, dict) else None
    if isinstance(arguments, dict) and "handle" in arguments:
        return record
    if native_read_call(forwarded) is None:
        del record["retrieval"]
    return record


def with_agent_mark(record: dict[str, Any], source: dict[str, Any]) -> dict[str, Any]:
    """``record`` with each excerpt the engine says an agent supplied marked as such.

    The engine marks words an agent or another program supplied with
    ``by_agent: true`` beside ``excerpt_kind: person``, on ``evidence`` and on each
    compact ``excerpts[]`` item. ``beakr_sdk.sources.public_source`` drops
    ``by_agent`` (and an older SDK the kind too), so the Sources list
    (``mcp_render._excerpt_kind``) printed an agent's words as a person's, or in
    quotation marks as the source's own. Only an excerpt the engine itself states
    is an agent's is marked, so a quote never is.
    """
    evidence, raw_evidence = record.get("evidence"), source.get("evidence")
    if isinstance(evidence, dict) and evidence.get("excerpt") and _agents(raw_evidence):
        evidence.update(_AGENT_MARK)
    raw = [e for e in source.get("excerpts") or [] if isinstance(e, dict) and e.get("text")]
    kept = record.get("excerpts")
    if isinstance(kept, list) and len(kept) == len(raw):
        for shown, excerpt in zip(kept, raw, strict=True):
            if isinstance(shown, dict) and _agents(excerpt):
                shown.update(_AGENT_MARK)
    return record


#: How the public contract states an agent's words (the engine's ``public_excerpt_fields``).
_AGENT_MARK = {"excerpt_kind": "person", "by_agent": True}


def _agents(evidence: object) -> bool:
    """Whether the engine states ``evidence`` is words an agent supplied."""
    return (
        isinstance(evidence, dict)
        and str(evidence.get("excerpt_kind") or "").strip().lower() == "person"
        and evidence.get("by_agent") is True
    )
