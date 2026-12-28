"""The line a Knowledge read ends with: save what is new before answering.

Root cause (sandbox, 2026-12-28): agents on small models read Knowledge, worked
out something new, then ended with "I haven't written this to Beakr, do you want
me to?". The server instructions already said to write without being asked, but
they are read once, before the task. The hosted server ends its reads with the
same line (the engine's ``beakr/api/mcp_remote/save_reminder.py``). Here it works
together with the instructions' opening: alone it moved Haiku from 0 to 3 of 24.

This server does not know its credential's scopes, so a read-only key gets the
line too; the write is then refused with the scope it needs.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from mcp.types import CallToolResult, TextContent

SAVE_BEFORE_ANSWERING = (
    "Before you answer: if this task produced something these cards do not hold (a decision, "
    "a result or change the person reported, a likely cause, a recommendation and its reason, "
    "a new owner), save it now with knowledge_base_write and say so in one line. Do not ask "
    "first or offer to. Record what the person told you as they said it, and your own guess "
    "as a hypothesis. If you only looked something up or reworded it, save nothing."
)

#: ``knowledge_base`` commands that answer about the tool, not about the project.
_NOT_A_READ = frozenset({"help", "ontology", "proposals", "diagnostics"})


def applies(tool: str, arguments: Mapping[str, Any]) -> bool:
    """Whether a successful reply to this call ends with the line."""
    if tool == "knowledge_base":
        return arguments.get("command") not in _NOT_A_READ
    # json is parsed, and claude_md / agents_md are written to disk as returned.
    return tool == "context" and arguments.get("format", "markdown") == "markdown"


def with_save_reminder(tool: str, arguments: Mapping[str, Any], result: Any) -> Any:
    """``result``, ending with the line when it is a successful Knowledge read."""
    if not isinstance(result, CallToolResult) or result.is_error or not applies(tool, arguments):
        return result
    texts = [block for block in result.content if isinstance(block, TextContent)]
    if texts:
        texts[-1].text = f"{texts[-1].text}\n\n{SAVE_BEFORE_ANSWERING}"
    return result
