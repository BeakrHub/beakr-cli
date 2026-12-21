"""``beakr kb search`` replies for a terminal and for a script.

A reader sees the server's lines, with the call a cut line names spelled as the command that
makes it. A script (``--json``) gets one JSON object per result, from the reply's ``results``,
with the full text in ``value``.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Iterator
from typing import Any

from beakr_sdk.resources.knowledge import result_text

from beakr_cli import tool_surface
from beakr_cli.kb_fact_lines import ROW_OR_LINE
from beakr_cli.kb_shell_commands import DoorCall, Unprintable, option_word, positional_word
from beakr_cli.kb_shell_hints import shell_hint
from beakr_cli.output import err_console
from beakr_cli.terminal_text import visible

#: The calls a reply of rows closes a cut with: ``[cut: cat {row: "2ea42e2f:9c41d07be2"}]``
#: after a line, the rows that did not fit, and how to read on in a row too long for a reply.
#: Only addresses are read out of them: the reply also quotes the organization's own text.
_ROW = r"[0-9a-f]{8}:[0-9a-f]{10}"
_OPENS = re.compile(
    rf'(?P<said>\[(?:cut|\d+ more did not fit): )cat \{{row: "(?P<rows>{_ROW}(?:, {_ROW})*)"\}}\]'
)
_READS_ON = re.compile(
    r'(?P<said>\[\d+ more characters of this row: )search \{queries: \["<words>"\], '
    r'page: "(?P<card>[0-9a-f]{8})"\}'
)
#: The trailer an "also states" line closes with under ``kb_matching_rows``: the search that
#: opens a card's rows by one field name, which the server spells as an MCP call. The name is
#: the organization's text, so it is read only as the JSON string the server wrote.
_BY_FIELD = re.compile(
    r'(?P<said>\[open by field name: )search \{query: (?P<name>"(?:[^"\\]|\\.)*"), '
    r'page: "(?P<card>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})"\}\]$'
)
_NEED = re.compile(r"^== (?P<need>.*?)(?:  \([^()]*\))?$")
_LINE = re.compile(rf"^\[(?P<address>[0-9a-f]{{8}}:{ROW_OR_LINE})\] (?P<text>.+)$")
_SHELL_TERMS = (
    ("raise limit", "raise --limit"),
    ("name a page", "name one card with --card"),
)


def shell_lines(text: str, *, project: str | None = None) -> str:
    """The reply with its advice in shell terms. ``project`` is the ``--project`` the search
    was given, which opening one of its results needs too."""
    within = f" {option_word('--project', project)}" if project else ""
    out = []
    for line in text.split("\n"):
        if line.startswith("["):
            line = _OPENS.sub(
                lambda cut: (
                    f"{cut['said']}beakr kb cat --row {cut['rows'].replace(' ', '')}{within}]"
                ),
                line,
            )
            line = _READS_ON.sub(
                lambda cut: f"{cut['said']}beakr kb search '<words>' --card {cut['card']}{within}",
                line,
            )
        elif line.startswith("-- [") and " also states: " in line:
            # A terminal cannot run the MCP call the trailer names (sandbox QA, 20 Dec 2026).
            line = _BY_FIELD.sub(lambda named: _by_field(named, project), line)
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


def _command(path: str, positional: str, options: list[tuple[str, str]]) -> str:
    """``beakr <path> <positional> <options>``, every value guarded as the hint builders do.

    A value that opens with a dash would be read as an option when the hint is pasted: an
    option's value is joined to its flag with ``=``, and such a positional goes last, after
    ``--`` (``kb_shell_commands.positional_word``). Raises ``Unprintable`` for a value holding
    a character a terminal hides.
    """
    word = positional_word(positional)
    flags = " ".join(option_word(flag, value) for flag, value in options)
    if word.startswith("-- "):
        return f"beakr {path} {flags} {word}"
    return f"beakr {path} {word} {flags}"


def _scoped(options: list[tuple[str, str]], project: str | None) -> list[tuple[str, str]]:
    return [*options, ("--project", project)] if project else options


def _by_field(named: re.Match[str], project: str | None) -> str:
    try:
        name = json.loads(named["name"])
    except ValueError:
        return named[0]
    if not isinstance(name, str):
        return named[0]
    try:
        command = _command("kb search", name, _scoped([("--card", named["card"])], project))
    except Unprintable:
        return named[0]
    return f"{named['said']}{command}]"


#: The notice under a ``sections`` hit that shows only some of its rows, naming the two calls
#: that read on. A current server gives the hit's own arguments as JSON; an older one gave
#: placeholders (``search {query, page}``, or ``find`` before that).
_READ_ON = re.compile(
    r"(?P<said>; )(?:search|find) \{query: (?P<query>\"(?:[^\"\\]|\\.)*\"), "
    r"page: \"(?P<page>[0-9a-f-]{36})\"\} ranks the rest, "
    r"cat \{page: \"[0-9a-f-]{36}\", section_id: (?P<section>\"(?:[^\"\\]|\\.)*\")\} "
    r"reads them all\]$"
)
_READ_ON_PLACEHOLDERS = re.compile(
    r"(?P<said>; )(?:search|find) \{query, page\} ranks the rest, "
    r"cat \{page, section_id\} reads them all\]$"
)
#: The line closing a ``sections`` hit: ``page_id: <id>  section_id: <id>`` for a page's first
#: hit, ``section_id: <id>`` for another section of the same page.
_HIT_IDS = re.compile(
    r"^\s*(?:page_id: (?P<page>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})"
    r"\s+)?section_id: (?P<section>\S+)\s*$"
)


#: The lines a ``sections`` or ``grep`` reply closes with that name a read the way an MCP client
#: makes it (``cat {page: <page_id>, section_id: <section_id>}``, ``sources {page}``). Each is
#: one of the server's own sentences, matched whole from its first word, so a hit's text is never
#: read for a call: the engine's ``kb_read_v2/sections_reply.py`` (the statement over a cut
#: selection, the "Not shown" heading, the legend's overflow), ``sections_compact.py`` (the
#: footer, the closest-in-meaning fallback) and ``grep.py`` (its footer).
_CLOSING_NOTICES = (
    re.compile(
        r"^Showing the top \d+ of these \d+ results \(.+ \(cat \{page: <page_id>, "
        r"section_id: <section_id>\}\)\.$"
    ),
    re.compile(
        r"^Not shown \(\d+ lower-ranked results?; open one with "
        r"cat \{page: <page_id>, section_id: <section_id>\}\):$"
    ),
    re.compile(
        r"^  \(\+\d+ more documents?; sources \{page\} lists every document a page cites\)$"
    ),
    re.compile(r"^Read a hit with cat \{page, section_id\}: "),
    re.compile(r"^Read a hit with `cat <page> section_id=<id>`\. "),
    re.compile(
        r"^These pages may say it in other words or not at all; read a section with "
        r"cat \{page, section_id\} before relying on one"
    ),
)
#: The notice closing a ``sections`` hit cut to fit: ``[3 more lines of this hit not shown; read
#: the section with cat {page: <uuid>, section_id: sec_x}]``, the ids written without quotes.
_HIT_CUT = re.compile(
    r"^(?P<lead>\s*\[\d+ more lines? of this hit not shown; read the section with )"
    r"cat \{page: (?P<page>[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}), "
    r"section_id: (?P<section>[^\s{}]+)\}\]$"
)


def closing_shell_lines(text: str, *, command: str, project: str | None = None) -> str:
    """A ``sections`` or ``grep`` reply with the reads its notices name spelled as commands.

    ROOT CAUSE (sandbox QA, 21 Dec 2026): after the read-on notice was fixed, ``beakr kb
    sections`` still printed ``cat {page: <page_id>, section_id: <section_id>}`` over its "Not
    shown" list and ``Read a hit with cat {page, section_id}`` in its footer, MCP calls that no
    terminal runs. The server writes those for every outside caller, and the stdio MCP server's
    agents do call them that way, so the CLI spells them for a terminal, in the project the
    command ran in. Only the server's own notice lines are read (``_CLOSING_NOTICES``); every
    value is guarded as the hint builders guard it, and a hit cut whose ids cannot be printed
    keeps its notice as written.
    """
    call = DoorCall(command, {"scope": project})
    lines = text.split("\n")
    for at, line in enumerate(lines):
        if any(notice.match(line) for notice in _CLOSING_NOTICES):
            lines[at] = shell_hint(line, call)
            continue
        cut = _HIT_CUT.match(line)
        if cut:
            try:
                read = _command(
                    "kb cat", cut["page"], _scoped([("--section-id", cut["section"])], project)
                )
            except Unprintable:
                continue
            lines[at] = f"{cut['lead']}{read}]"
    return "\n".join(lines)


def sections_shell_lines(text: str, *, query: str | None, project: str | None = None) -> str:
    """A ``sections`` reply with its read-on notices spelled as the commands that run.

    ROOT CAUSE (sandbox QA, 20 Dec 2026): ``beakr kb sections`` printed the notice's MCP calls
    (``search {query, page} ranks the rest``), which a terminal cannot run. A notice naming
    the hit's page, section and query is rewritten from those; an older server's placeholders
    are filled from the ids the hit closes with and the query this command was given.
    """
    lines = text.split("\n")
    pending: list[int] = []
    page = None

    def commands(words: str, card: str, section: str) -> str | None:
        """The two commands, or None when a value cannot be printed (the notice stays)."""
        try:
            search = _command("kb search", words, _scoped([("--card", card)], project))
            cat = _command("kb cat", card, _scoped([("--section-id", section)], project))
        except Unprintable:
            return None
        return f"{search} ranks the rest, {cat} reads them all]"

    for at, line in enumerate(lines):
        named = _READ_ON.search(line)
        if named:
            try:
                words, section = json.loads(named["query"]), json.loads(named["section"])
            except ValueError:
                continue
            if isinstance(words, str) and isinstance(section, str):
                spelled = commands(words, named["page"], section)
                if spelled is not None:
                    lines[at] = line[: named.start()] + named["said"] + spelled
            continue
        if query is not None and _READ_ON_PLACEHOLDERS.search(line):
            pending.append(at)
            continue
        ids = _HIT_IDS.match(line)
        if ids:
            page = ids["page"] or page
            for waiting in pending:
                placeholder = _READ_ON_PLACEHOLDERS.search(lines[waiting])
                spelled = commands(query, page, ids["section"]) if page and query else None
                if placeholder and spelled is not None:
                    lines[waiting] = (
                        lines[waiting][: placeholder.start()] + placeholder["said"] + spelled
                    )
            pending = []
    return "\n".join(lines)


def shell_result(result: dict[str, Any], *, project: str | None = None) -> dict[str, Any]:
    """The reply with :func:`shell_lines` applied to its text."""
    text = shell_lines(result_text(result), project=project)
    return {**result, "content": [{"type": "text", "text": text}]}


def print_records(result: dict[str, Any]) -> None:
    """The results on stdout, one JSON object per line; anything else on stderr, so what a
    script reads is only results."""
    text = result_text(result)
    records = result.get("results")
    as_data = isinstance(records, list)
    if not as_data:
        records = list(_from_lines(text))
    for record in records:
        sys.stdout.write(json.dumps(record, ensure_ascii=False) + "\n")
    notes = []
    if not records:
        notes.append(shell_lines(text))
    elif not as_data:
        notes.append(
            "note: this Beakr server sends lines, not data: each value is the line as it "
            "printed it, which may be cut. Open one with beakr kb cat --row <address>."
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


def _from_lines(text: str) -> Iterator[dict[str, Any]]:
    """The records of a server that sends lines only: each line's address and, as the value,
    the line as printed, which that server may have cut without saying so."""
    need = None
    blank = dict.fromkeys(result_fields())
    for line in text.splitlines():
        if heading := _NEED.match(line):
            need = heading["need"]
        elif fact := _LINE.match(line):
            yield {**blank, "need": need, "address": fact["address"], "value": fact["text"]}


__all__ = [
    "closing_shell_lines",
    "print_records",
    "result_fields",
    "sections_shell_lines",
    "shell_lines",
    "shell_result",
]
