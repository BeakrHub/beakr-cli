"""Knowledge reads a server may not serve yet, asked for the way it does serve them.

``search`` and ``cat`` with a result's address (``2ea42e2f:31``) are newer than some
servers this package talks to. A current server answers both. An older one refuses, in a
way that names what it lacks, and is asked again: ``find`` for ``search`` (its first name),
and ``cat {page, lines}`` for an address. :func:`older_calls` decides that from the refusal
alone, so ``beakr kb`` and the MCP server, one synchronous and one not, share the rule.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any

from beakr_sdk.resources.knowledge import result_text

from beakr_cli.kb_fact_lines import row_addresses

SEARCH = "search"
#: The name ``search`` had first, which every server that has the command answers to.
FIND = "find"

Call = tuple[str, dict[str, Any]]


def error_code(result: Any) -> str | None:
    """The code a reply refuses with, or None when it answered."""
    outcome = result.get("outcome") if isinstance(result, dict) else None
    if not isinstance(outcome, dict) or outcome.get("status") != "error":
        return None
    return str(outcome.get("error_code") or "command_error")


def older_calls(command: str, arguments: Mapping[str, Any], result: Any) -> list[Call]:
    """The calls that ask an older server for the same thing; none when it answered."""
    code = error_code(result)
    if command == SEARCH and code == "unknown_command":
        # `output` came with the name `search`.
        return [(FIND, {key: value for key, value in arguments.items() if key != "output"})]
    if command == "cat" and code == "page_not_found":
        return [
            ("cat", {**arguments, "page": card, "lines": line})
            for card, line in row_addresses(arguments.get("page"))
        ]
    return []


def joined(results: Sequence[Any]) -> Any:
    """Several replies as one: their texts and sources in order, refused only if all were."""
    if len(results) == 1:
        return results[0]
    answered = [result for result in results if error_code(result) is None]
    sources: dict[str, Any] = {}
    for result in answered:
        for record in result.get("sources") or []:
            sources.setdefault(str(record.get("source_ref") or record), record)
    return {
        **(answered or results)[0],
        "content": [{"type": "text", "text": "\n\n".join(map(result_text, results))}],
        "sources": list(sources.values()),
        "next": [],
        "next_calls": [],
    }


def ask(send: Callable[[str, dict[str, Any]], Any], command: str, arguments: dict[str, Any]) -> Any:
    """``send``'s reply to the call, or an older server's reply to what it serves instead."""
    result = send(command, arguments)
    older = older_calls(command, arguments, result)
    return joined([send(*call) for call in older]) if older else result


async def ask_async(
    send: Callable[[str, dict[str, Any]], Awaitable[Any]], command: str, arguments: dict[str, Any]
) -> Any:
    """:func:`ask` for an asynchronous ``send``."""
    result = await send(command, arguments)
    older = older_calls(command, arguments, result)
    return joined([await send(*call) for call in older]) if older else result


__all__ = [
    "FIND",
    "SEARCH",
    "ask",
    "ask_async",
    "error_code",
    "joined",
    "older_calls",
]
