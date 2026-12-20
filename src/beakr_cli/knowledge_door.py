"""Knowledge search on a server that does not serve it by that name yet.

``search`` is newer than some servers this package talks to. One without it refuses in a way
that names what it lacks, and is asked again for ``find``, the command's first name.
:func:`older_call` decides that from the refusal alone, so ``beakr kb`` and the MCP server,
one synchronous and one not, share the rule.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

SEARCH = "search"
#: The name ``search`` had first, which every server that has the command answers to.
FIND = "find"


def error_code(result: Any) -> str | None:
    """The code a reply refuses with, or None when it answered."""
    outcome = result.get("outcome") if isinstance(result, dict) else None
    if not isinstance(outcome, dict) or outcome.get("status") != "error":
        return None
    return str(outcome.get("error_code") or "command_error")


def older_call(command: str, result: Any) -> str | None:
    """The command that asks an older server for the same thing; None when it answered."""
    return FIND if command == SEARCH and error_code(result) == "unknown_command" else None


def ask(send: Callable[[str, dict[str, Any]], Any], command: str, arguments: dict[str, Any]) -> Any:
    """``send``'s reply to the call, or an older server's reply to what it serves instead."""
    result = send(command, arguments)
    older = older_call(command, result)
    return send(older, arguments) if older else result


async def ask_async(
    send: Callable[[str, dict[str, Any]], Awaitable[Any]], command: str, arguments: dict[str, Any]
) -> Any:
    """:func:`ask` for an asynchronous ``send``."""
    result = await send(command, arguments)
    older = older_call(command, result)
    return await send(older, arguments) if older else result


__all__ = ["FIND", "SEARCH", "ask", "ask_async", "error_code", "older_call"]
