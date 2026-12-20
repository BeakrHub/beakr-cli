"""``beakr research --mode``: a list or an evidence table in place of a prose answer.

``POST /v1/knowledge/research`` takes ``mode`` for a question whose answer is a
list of items. ``mode: "list"`` returns the Knowledge cards that could fit, as
rows, with no source read; ``mode: "evidence"`` also reads each card's source
and returns one row per source that fits, with what it says and a quote checked
against the source. ``have`` (with ``mode`` only) names what the caller already
holds, and rows for those are left out.

The engine's rules are applied here first, with its own wording, so a wrong
combination fails before a request is sent: ``mode`` takes the place of
``quick`` (the two are never sent together), and ``have`` is only read with
``mode``.

``web_search`` (``--web``) lets the full researcher use the public web as well.
It takes the place of ``quick`` and is refused beside ``mode``.

A mode can run for up to 150 seconds, longer than the CLI's 60 second client,
so a mode or web call uses a client that waits as long as ``--deep`` does.
"""

from __future__ import annotations

import inspect
from typing import Any

MODES: tuple[str, ...] = ("list", "evidence", "challenge")
#: The mode that checks one claim: it returns no list to take known items out of.
CHALLENGE = "challenge"
#: The engine's limits on ``have`` (``invalid_have``).
MAX_HAVE = 500
MAX_HAVE_ENTRY_CHARS = 300
#: Seconds a mode call waits: the SDK's wait for the full researcher, which the
#: engine holds to the same 150 seconds.
MODE_TIMEOUT = 170.0
RESEARCH_PATH = "/v1/knowledge/research"

MODE_HELP = (
    "For a question whose answer is a list of items, in place of --quick or --deep: "
    "'list' returns the Knowledge cards that could fit as rows in about 75 seconds, with "
    "no source read; 'evidence' also reads each card's source and returns one row per "
    "source that fits, with what it says and a quote checked against the source (up to "
    "150 seconds). Either list may be incomplete and says what it covered. 'challenge' "
    "checks a claim: pass the claim as the question (name its card by title and state the "
    "value as the card writes it) and it returns the Facts rows that state the claim and "
    "the ones that state otherwise, newest first, and does not decide between them."
)
WEB_HELP = (
    "Also search and read the public web, and cite each page by its address. Runs the full "
    "researcher (up to 150 seconds). Off by default: search queries go to an outside search "
    "provider. Cannot be combined with --mode."
)
HAVE_HELP = (
    "With --mode: a card title, card id or source file name you already hold; rows for "
    "it are left out, so the call returns what you have not seen. Repeat for each."
)


class ResearchOptionsError(ValueError):
    """``--mode``, ``--have`` and ``--deep`` were combined in a way the API refuses."""


def checked_options(
    *, mode: str | None, have: list[str] | None, quick: bool, web_search: bool = False
) -> tuple[str | None, list[str]]:
    """``mode`` and ``have`` as they will be sent, or the reason they cannot be.

    The messages are the engine's own (``invalid_mode``,
    ``mode_conflicts_with_quick``, ``have_needs_mode``, ``invalid_have``).
    """
    names = [name for name in (have or []) if name.strip()]
    if mode is None:
        if names:
            raise ResearchOptionsError(
                "--have is only read together with --mode. Pass --mode list (or evidence) "
                "with --have to get the rows you have not seen, or leave --have out."
            )
        return None, []
    if mode not in MODES:
        raise ResearchOptionsError(
            "--mode must be one of: " + ", ".join(MODES) + ". Pass --mode list for the cards "
            "that could fit the question, --mode evidence for a source-checked row per "
            "source, --mode challenge for the rows for and against a claim, or leave it out."
        )
    if web_search:
        raise ResearchOptionsError(
            "--web and --mode cannot be used together: the modes do not search the web. Pass "
            "--web alone for an answer that uses the public web, or --mode alone."
        )
    if not quick:
        raise ResearchOptionsError(
            "--mode and --deep cannot be used together. Pass --mode alone for a list, an "
            "evidence table or a claim check, or --deep alone for the full researcher."
        )
    if names and mode == CHALLENGE:
        raise ResearchOptionsError(
            "--have is not read by --mode challenge. Leave --have out: --mode challenge "
            "returns the statements for and against one claim, not a list to take known "
            "items out of."
        )
    if len(names) > MAX_HAVE or any(len(name) > MAX_HAVE_ENTRY_CHARS for name in names):
        raise ResearchOptionsError(
            f"--have takes at most {MAX_HAVE} names, each of at most "
            f"{MAX_HAVE_ENTRY_CHARS} characters."
        )
    return mode, names


def run_mode(sdk: Any, query: str, *, project_id: str | None, mode: str, have: list[str]) -> Any:
    """One mode call on ``sdk``, which must wait at least :data:`MODE_TIMEOUT`.

    ``quick`` is not sent: the engine refuses it beside ``mode``. An SDK whose
    ``knowledge.research`` takes ``mode`` is called as such; an earlier one
    sends the same body through ``sdk.request``.
    """
    research = sdk.knowledge.research
    if "mode" in inspect.signature(research).parameters:
        return research(query, project_id=project_id, mode=mode, have=have or None)
    body: dict[str, Any] = {"query": query, "mode": mode}
    if project_id:
        body["project_id"] = project_id
    if have:
        body["have"] = have
    return sdk.request("POST", RESEARCH_PATH, json=body)


def run_web(sdk: Any, query: str, *, project_id: str | None) -> Any:
    """One full research call that may use the public web.

    Like :func:`run_mode`: ``quick`` is not sent, and an SDK whose
    ``knowledge.research`` has no ``web_search`` gets the same body through
    ``sdk.request``, on a client that must wait at least :data:`MODE_TIMEOUT`.
    """
    research = sdk.knowledge.research
    if "web_search" in inspect.signature(research).parameters:
        return research(query, project_id=project_id, web_search=True)
    body: dict[str, Any] = {"query": query, "web_search": True}
    if project_id:
        body["project_id"] = project_id
    return sdk.request("POST", RESEARCH_PATH, json=body)


def tool_research(
    sdk: Any,
    query: str,
    *,
    project_id: str | None,
    quick: bool,
    mode: str | None,
    have: list[str] | None,
    web_search: bool = False,
) -> Any:
    """The `research` tool's call: as it always was, or with ``mode`` and ``have``.

    A tool call's arguments go to the API as given, so a wrong combination
    comes back as the API's own refusal with its fix (``invalid_mode``,
    ``have_needs_mode``). ``quick`` is not sent beside either: a tool call
    cannot say whether the caller stated it, and the API refuses it with
    ``mode``.
    """
    names = [name for name in (have or []) if isinstance(name, str) and name.strip()]
    if web_search:
        if not mode and not names:
            return run_web(sdk, query, project_id=project_id)
        # Left to the API, whose refusal says why the two do not go together.
        refused: dict[str, Any] = {"query": query, "web_search": True}
        refused |= {"mode": mode} if mode else {}
        refused |= {"have": names} if names else {}
        refused |= {"project_id": project_id} if project_id else {}
        return sdk.request("POST", RESEARCH_PATH, json=refused)
    if not mode and not names:
        return sdk.knowledge.research(query, project_id=project_id, quick=quick)
    if mode:
        return run_mode(sdk, query, project_id=project_id, mode=mode, have=names)
    body: dict[str, Any] = {"query": query, "have": names}
    if project_id:
        body["project_id"] = project_id
    return sdk.request("POST", RESEARCH_PATH, json=body)


def researched(
    query: str,
    *,
    project_id: str | None,
    quick: bool,
    mode: str | None,
    have: list[str] | None,
    web_search: bool = False,
) -> Any:
    """The answer `beakr research` prints: quick, deep, with the web, or one of the modes.

    A combination the API refuses is a usage error here, before any request.
    """
    import typer

    from beakr_cli.sdk import get_sdk

    try:
        mode, names = checked_options(mode=mode, have=have, quick=quick, web_search=web_search)
    except ResearchOptionsError as error:
        raise typer.BadParameter(str(error)) from error
    if web_search:
        with get_sdk(timeout=MODE_TIMEOUT) as sdk:
            return run_web(sdk, query, project_id=project_id)
    if mode is None:
        with get_sdk() as sdk:
            return sdk.knowledge.research(query, project_id=project_id, quick=quick)
    with get_sdk(timeout=MODE_TIMEOUT) as sdk:
        return run_mode(sdk, query, project_id=project_id, mode=mode, have=names)


def _one_line(value: Any) -> str:
    return " ".join(str(value).split())


def row_notes(data: dict[str, Any]) -> list[str]:
    """What the rows carry that the answer's table does not: disputed values and flags.

    The table in ``text`` already shows each row's title, fit, sources, finding
    and quote. A row's ``disputed`` values and the reason of each open review
    flag on its card are only in ``evidence``, so they are listed here, one
    block per row that has either; a quote that was not found in the source is
    said too. Empty when no row has anything to add.
    """
    rows = data.get("evidence")
    if not isinstance(rows, list):
        return []
    lines: list[str] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        notes: list[str] = []
        disputed = row.get("disputed")
        if isinstance(disputed, list) and disputed:
            notes.append("  disputed: " + "; ".join(_one_line(value) for value in disputed))
        flags = row.get("flags")
        if isinstance(flags, list):
            for flag in flags:
                if isinstance(flag, dict) and flag.get("kind"):
                    reason = _one_line(flag.get("reason") or "")
                    notes.append(f"  flag {flag['kind']}: {reason}".rstrip(": "))
        if row.get("quote_verified") is False:
            notes.append("  quote not found in the source text that was read")
        if notes:
            title = _one_line(row.get("title") or row.get("page_id") or "row")
            source = row.get("source_name")
            lines.append(f"{title} ({_one_line(source)})" if source else title)
            lines += notes
    return lines


def quote_notes(data: dict[str, Any]) -> list[str]:
    """The passage behind each row of a claim check, which its tables do not show.

    ``mode: "challenge"`` answers with the rows for and against the claim in
    tables (date, card, row, value, source). A row's ``quote``, the words of
    its cited passage that show the stance, is only in ``evidence``, so each
    quoted row is named here with its stance and its quote. A row on a card
    other than the claim's says so: it may concern a different subject.
    """
    rows = data.get("evidence")
    if not isinstance(rows, list):
        return []
    lines: list[str] = []
    for row in rows:
        if not isinstance(row, dict) or not row.get("stance") or not row.get("quote"):
            continue
        where = "" if row.get("on_claim_card") is not False else ", on another card"
        stated = ": ".join(_one_line(row[key]) for key in ("field", "value") if row.get(key))
        head = (
            f"{row['stance']}{where}: {_one_line(row.get('title') or row.get('page_id') or 'row')}"
        )
        dated = f" ({row['date']})" if row.get("date") else ""
        lines.append(f"{head}{dated}" + (f" | {stated}" if stated else ""))
        lines.append(f"  quote: {_one_line(row['quote'])}")
    return lines
