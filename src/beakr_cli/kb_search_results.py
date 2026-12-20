"""``beakr kb search`` replies for a terminal and for a script.

A reader sees the server's lines, with the call a cut line names spelled as the command that
makes it. A script (``--json``) gets one JSON object per result, the same fields the MCP
tool's ``output: json`` gives, with the full text in ``value``.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Iterator
from typing import Any

from beakr_sdk.resources.knowledge import result_text

from beakr_cli import tool_surface
from beakr_cli.kb_shell_commands import shell_word
from beakr_cli.kb_shell_hints import shell_hint
from beakr_cli.output import err_console
from beakr_cli.terminal_text import visible

#: ``[cut: cat {page: "2ea42e2f:31"}]``, where the server cut a line. Only an address is
#: read out of it: the line also quotes the organization's own text.
_CUT = re.compile(r'\[cut: cat \{page: "(?P<address>[0-9a-f]{8}:\d{1,7})"\}\]')
_NEED = re.compile(r"^== (?P<need>.*?)(?:  \([^()]*\))?$")
_LINE = re.compile(r"^\[(?P<address>[0-9a-f]{8}:\d{1,7})\] (?P<text>.+)$")
_SHELL_TERMS = (
    ("raise limit", "raise --limit"),
    ("name a page", "name one card with --card"),
)


def shell_lines(text: str, *, project: str | None = None) -> str:
    """The reply with its advice in shell terms. ``project`` is the ``--project`` the search
    was given, which opening one of its results needs too."""
    within = f" --project {shell_word(project)}" if project else ""
    out = []
    for line in text.split("\n"):
        if line.startswith("["):
            line = _CUT.sub(lambda cut: f"[cut: beakr kb cat {cut['address']}{within}]", line)
        elif line.startswith("No line matched."):
            # The commands to try, holding the words this search was given.
            line = shell_hint(line)
        elif line.startswith("== ") and line.endswith(")"):
            need, gap, said = line.rpartition("  (")
            for door, shell in _SHELL_TERMS:
                said = said.replace(door, shell)
            line = need + gap + said
        out.append(line)
    return "\n".join(out)


def shell_result(result: dict[str, Any], *, project: str | None = None) -> dict[str, Any]:
    """The reply with :func:`shell_lines` applied to its text."""
    text = shell_lines(result_text(result), project=project)
    return {**result, "content": [{"type": "text", "text": text}]}


def print_records(result: dict[str, Any]) -> None:
    """The results on stdout, one JSON object per line; anything else on stderr, so what a
    script reads is only results."""
    text = result_text(result)
    records, as_data = result_records(text)
    for record in records:
        sys.stdout.write(json.dumps(record, ensure_ascii=False) + "\n")
    notes = []
    if not records:
        notes.append(shell_lines(text))
    elif not as_data:
        notes.append(
            "note: this Beakr server sends lines, not data: each value is the line as it "
            "printed it, which may be cut. Open one with beakr kb cat <address>."
        )
    coverage = result.get("coverage")
    total = coverage.get("total") if isinstance(coverage, dict) else None
    if isinstance(total, int) and total > len(records) > 0:
        notes.append(f"note: {len(records)} of {total} matching lines; raise --limit for more.")
    for note in notes:
        err_console.print(visible(note), markup=False, highlight=False)


def result_fields() -> list[str]:
    """What one result says, in order: the contract every door shares."""
    return list(tool_surface.document()["knowledge_search"]["result_fields"])


def result_records(text: str) -> tuple[list[dict[str, Any]], bool]:
    """The results in a reply, and whether the server sent them as data.

    An older server sends lines only: each becomes a record with its address and, as the
    value, the line as printed, which that server may have cut without saying so.
    """
    records = list(_as_data(text))
    if records:
        return records, True
    return list(_from_lines(text)), False


def _as_data(text: str) -> Iterator[dict[str, Any]]:
    for line in text.splitlines():
        if not line.startswith("{"):
            continue
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if isinstance(record, dict) and "address" in record:
            yield record


def _from_lines(text: str) -> Iterator[dict[str, Any]]:
    need = None
    blank = dict.fromkeys(result_fields())
    for line in text.splitlines():
        if heading := _NEED.match(line):
            need = heading["need"]
        elif fact := _LINE.match(line):
            yield {**blank, "need": need, "address": fact["address"], "value": fact["text"]}


__all__ = ["print_records", "result_fields", "result_records", "shell_lines", "shell_result"]
