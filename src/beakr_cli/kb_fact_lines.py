"""Addresses and patterns that let ``beakr kb`` commands be chained in a shell.

``beakr kb search`` prints one fact per line, each opening with its address,
``[card:line]``: the first 8 characters of the card's id and the line ``cat`` numbers.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from itertools import zip_longest

#: Cards one ``cat -`` reads: a page list piped in whole would print a whole project.
MAX_PIPED_CARDS = 10
#: Rows one ``cat`` opens: a row is about a thousand characters, a card twenty times that.
MAX_ROWS = 60
#: Addresses the server opens in one call.
ROWS_PER_CALL = 12

_ADDRESS = re.compile(r"^\[?([0-9a-f]{8}):(\d+)\]?(?=\s|$)")
_ONE_ADDRESS = re.compile(r"\[?(?:wiki:)?([0-9a-f]{8}):(\d{1,7})\]?")
_SHORT_ID = re.compile(r"(?:\{\{|\[)?(?:wiki:)?([0-9a-f]{8})(?::\d+)?(?:\}\}|\])?")
_UUID = re.compile(r"^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}(?=\s|$)")


def fact_addresses(text: str) -> list[str]:
    """The ``card:line`` of every fact in a ``find`` reply, the best of each need first.

    Interleaved, so cutting the list with ``head`` keeps every need.
    """
    blocks: list[list[str]] = []
    for line in text.splitlines():
        if line.startswith("== ") or not blocks:
            blocks.append([])
        if match := _ADDRESS.match(line):
            blocks[-1].append(f"{match[1]}:{match[2]}")
    rounds = zip_longest(*blocks)
    return list(dict.fromkeys(address for best in rounds for address in best if address))


def card_of(ref: str) -> str:
    """The page a reference names: an address's card, any other text unchanged."""
    return short_id(ref) or ref


def short_id(ref: str) -> str | None:
    """The 8-character card id ``ref`` is written as, or None.

    Every way replies print one: ``2ea42e2f:31``, ``[2ea42e2f:31]``, ``[2ea42e2f]``,
    ``wiki:2ea42e2f``, ``{{wiki:2ea42e2f}}`` and the bare id. Root cause (benchmark run,
    2026-12-13): agents drop the line from a fact's address, and ``kb cat 2ea42e2f``
    answered "Page not found" 44 times in 135 runs.
    """
    match = _SHORT_ID.fullmatch(ref.strip())
    return match[1] if match else None


def row_addresses(ref: object) -> list[tuple[str, str]]:
    """``(card, line)`` for each address ``ref`` is made of, or none when any part is not one."""
    parts = [part for part in re.split(r"[\s,;]+", str(ref or "").strip()) if part]
    found = [_ONE_ADDRESS.fullmatch(part) for part in parts]
    if not found or not all(found):
        return []
    return list(dict.fromkeys((match[1], match[2]) for match in found if match))


def piped_refs(lines: Iterable[str]) -> list[str]:
    """What the lines another command printed name, for ``cat -``: an address for a fact
    line, an id or a title for a listing row. Each once, in order.

    Root cause (agents' runs, 2026-12-19): ``search --ids | cat -`` dropped the line from
    every address and printed the whole card, twenty times what the fact takes.
    """
    refs = []
    for line in lines:
        text = line.strip()
        if not text or text.startswith(("== ", "-- ", "note: ", "next: ")):
            continue
        if match := _ADDRESS.match(text):
            refs.append(f"{match[1]}:{match[2]}")
        elif match := _UUID.match(text):
            refs.append(match[0])
        else:
            refs.append(text.split("\t")[0])
    return list(dict.fromkeys(refs))


def reads_of(refs: Iterable[str]) -> tuple[list[str], int]:
    """The ``page`` of each ``cat`` call that opens ``refs`` in order, and how many were left out.

    Addresses that follow one another open together; a card is a call of its own.
    """
    pages: list[str] = []
    batch: list[str] = []
    rows = cards = left_out = 0
    for ref in refs:
        addresses = [f"{card}:{line}" for card, line in row_addresses(ref)]
        if addresses:
            kept = addresses[: max(MAX_ROWS - rows, 0)]
            rows += len(kept)
            left_out += len(addresses) - len(kept)
            for address in kept:
                batch.append(address)
                if len(batch) == ROWS_PER_CALL:
                    pages.append(", ".join(batch))
                    batch = []
            continue
        if cards == MAX_PIPED_CARDS:
            left_out += 1
            continue
        if batch:
            pages.append(", ".join(batch))
            batch = []
        pages.append(card_of(ref))
        cards += 1
    if batch:
        pages.append(", ".join(batch))
    return pages, left_out


def any_of(pattern: str) -> str | None:
    """``a|b|c`` as a regex matching any of the words, or None when it is plain text.

    Only where ``|`` joins words: a card's table rows hold `` | `` between cells, and
    searching for one (``| Status |``, ``Status | Open``) stays a literal search.
    """
    parts = pattern.split("|")
    if len(parts) < 2 or any(not part or part != part.strip() for part in parts):
        return None
    return "|".join(re.sub(r"([.^$*+?()\[\]{}\\])", r"\\\1", part) for part in parts)
