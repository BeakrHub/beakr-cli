"""Knowledge base commands."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

import click
import typer
from beakr_sdk.errors import BeakrError, KnowledgeCommandError, NotFoundError, ValidationError
from beakr_sdk.resources.knowledge import result_text
from rich.markup import escape

from beakr_cli.citations import (
    SECTION_MARKER_RE,
    CitationValidationError,
    normalize_stances,
    validate_proposal_sections,
)
from beakr_cli.cited_answer import print_research_result, research_lines
from beakr_cli.commands import kb_author_filters as author
from beakr_cli.compact import cell, next_page_hint, print_compact
from beakr_cli.errors import EXIT_ERROR, EXIT_USAGE, exit_code_for
from beakr_cli.kb_fact_lines import (
    any_of,
    card_of,
    fact_addresses,
    piped_refs,
    reads_of,
    row_addresses,
    short_id,
)
from beakr_cli.kb_search_results import (
    closing_shell_lines,
    print_records,
    sections_shell_lines,
    shell_lines,
    shell_result,
)
from beakr_cli.kb_shell_hints import DoorCall, next_lines, shell_acknowledgement, shell_reply
from beakr_cli.knowledge_door import SEARCH, ask, error_code
from beakr_cli.output import (
    console,
    err_console,
    is_interactive,
    machine_output,
    output_mode,
    page_rows,
    print_json,
    print_markdown,
    print_pages_table,
    print_search_results,
    print_table,
    readable_snippet,
    search_notes,
)
from beakr_cli.project_binding import project_is_pinned, resolve_project
from beakr_cli.project_ref import project_ref_callback
from beakr_cli.prompts import confirm_or_require_yes, confirmed
from beakr_cli.proposal_accept import (
    ReviewRequired,
    accept_reviewed,
    also_added_lines,
    checked_hash,
)
from beakr_cli.proposal_ids import resolve_proposal_id
from beakr_cli.proposal_view import filed_by_line, payload_lines, reviewed_payload
from beakr_cli.research_metadata import public_research
from beakr_cli.research_modes import HAVE_HELP, MODE_HELP, WEB_HELP, researched
from beakr_cli.revision_view import revision_writer
from beakr_cli.scope import get_personal_project_id, scope_params
from beakr_cli.sdk import get_sdk
from beakr_cli.source_records import with_agent_mark, with_read_call
from beakr_cli.terminal_text import visible

app = typer.Typer(
    help="""Read and write your organization's Knowledge.

    \b
    What you have            Command
    a need in words          beakr kb search "who signs" "renewal date"
    a search result, cut     beakr kb cat --row 2ea42e2f:9c41d07be2
    an exact name or id      beakr kb grep "INV-2041"
    one field, every card    beakr kb rows --attribute Status
    a page                   beakr kb cat "Launch Plan"
    nothing yet              beakr kb ls --type decision
    """
)
propose_app = typer.Typer(help="Create user-approved wiki write proposals.")
proposals_app = typer.Typer(help="Review and apply wiki write proposals.")
app.add_typer(propose_app, name="propose")
app.add_typer(proposals_app, name="proposals")

# Common scope options reused across commands. Every kb command spells it the same
# (-P, --scope, -s), as the card commands in kb_cards.py do.
_project_opt = typer.Option(
    None,
    "--project",
    "-P",
    "--scope",
    "-s",
    help="Project id, slug or name to scope the command.",
    callback=project_ref_callback,
)
_mine_opt = typer.Option(False, "--mine", "-m", help="Scope to your personal project only.")
_sections_opt = typer.Option(
    None,
    "--sections",
    help=(
        "Section metadata JSON array, or @path. Include event_start/event_end/date_precision "
        "and citations matching inline tokens like {{source_type:source_id}} in content."
    ),
)
_page_sections_opt = typer.Option(
    None,
    "--sections",
    help=(
        "The page: a JSON array (or @path) of {title, body, citations?, event_start?, "
        "event_end?, date_precision?}. Beakr writes the section markers and ids. Cite a "
        "claim in a body with a {{key}} token its section's citations declare ({key, "
        "source_type, source_title, stance: support|qualifies|contradicts, meta: {excerpt}}), "
        "or with the reference a read prints (memo.pdf › p. 7)."
    ),
)


def _scope_params(*, project: str | None = None, mine: bool = False) -> dict:
    """Build scope params and convert validation errors to CLI errors."""
    try:
        return scope_params(project=project, personal=mine)
    except ValueError as exc:
        err_console.print(str(exc), markup=False)
        raise typer.Exit(1) from exc


def _project_id(*, project: str | None = None, mine: bool = False) -> str | None:
    """The project a read is scoped to (``--project``, ``--mine`` or the binding)."""
    return _scope_params(project=project, mine=mine).get("project_id")


# ---------------------------------------------------------------------------
# ls
# ---------------------------------------------------------------------------


#: Most pages one list request returns.
_LS_PAGE_SIZE = 200


def _list_pages(
    sdk: object, *, limit: int | None, cursor: str | None, **filters: object
) -> tuple[list[dict], str | None, bool]:
    """Pages from ``cursor`` on, at most ``limit``: the rows, the next cursor, whether more exist.

    Each request asks for no more than is still wanted, so the cursor a short
    listing ends on continues exactly after its last row.
    """
    rows: list[dict] = []
    while True:
        size = min(limit - len(rows), _LS_PAGE_SIZE) if limit else _LS_PAGE_SIZE
        page = sdk.knowledge.pages.list(limit=size, cursor=cursor, **filters)  # type: ignore[attr-defined]
        batch = page_rows(page)
        rows.extend(batch)
        envelope = page if isinstance(page, dict) else {}
        cursor = envelope.get("next_cursor") or None
        has_more = bool(envelope.get("has_more", cursor is not None))
        if not has_more or cursor is None or not batch or (limit and len(rows) >= limit):
            break
    if limit and len(rows) > limit:
        # A server that returned more than was asked for: the cursor is past
        # rows this listing drops, so it cannot continue the listing exactly.
        return rows[:limit], None, True
    return rows, cursor, has_more


@app.command()
def ls(
    page_type: str | None = typer.Option(None, "--type", "-t", help="Filter by page type."),
    all_scopes: bool = typer.Option(False, "--all", "-a", help="Show pages across all scopes."),
    roots_only: bool = typer.Option(False, "--roots", help="Show only root pages (no parent)."),
    parent: str | None = typer.Option(
        None,
        "--parent",
        "-p",
        help="Filter to children of this page (title or UUID).",
    ),
    limit: int | None = typer.Option(
        None, "--limit", "-n", min=1, help="Max pages to return (default: every page)."
    ),
    cursor: str | None = typer.Option(
        None, "--cursor", help="Continue a listing cut by --limit (the cursor it named)."
    ),
    envelope: bool = typer.Option(
        False,
        "--envelope",
        help="With --json: print {data, has_more, next_cursor} instead of the plain array.",
    ),
    created_by: str | None = author.created_by_opt,
    created_via: str | None = author.created_via_opt,
    created_since: str | None = author.created_since_opt,
    changed_by: str | None = author.changed_by_opt,
    changed_via: str | None = author.changed_via_opt,
    changed_since: str | None = author.changed_since_opt,
    after_title: str | None = typer.Option(
        None,
        "--after-title",
        help="Continue a filtered listing after this title (a reply names it).",
    ),
    after_page_id: str | None = typer.Option(
        None, "--after-page-id", help="With --after-title: the page id a reply names beside it."
    ),
    json_out: bool = typer.Option(False, "--json", "-j", help="Output raw JSON."),
    project: str | None = _project_opt,
    mine: bool = _mine_opt,
) -> None:
    """List knowledge base pages in the current scope.

    Without --limit every page is listed. With --limit a listing that stops
    early says so on its last line and names the command that continues it
    (the same command with --cursor). --json prints a plain array (the notice
    goes to stderr); add --envelope for {data, has_more, next_cursor}.

    --created-by, --created-via and --created-since test a page's first
    revision; --changed-by, --changed-via and --changed-since test any one of
    its revisions. A filtered listing is the Knowledge door's `ls`: a flat list
    in title order (100 pages unless --limit, at most 500) that opens with the
    filters applied; a cut one names the title to pass as --after-title, with
    the page id to pass as --after-page-id when titles repeat.
    """
    filters = author.page_arguments(
        created_by=created_by,
        created_via=created_via,
        created_since=created_since,
        changed_by=changed_by,
        changed_via=changed_via,
        changed_since=changed_since,
    )
    if filters:
        _ls_by_author(
            filters,
            page_type=page_type,
            all_scopes=all_scopes,
            roots_only=roots_only,
            parent=parent,
            limit=limit,
            cursor=cursor,
            envelope=envelope,
            after_title=after_title,
            after_page_id=after_page_id,
            json_out=json_out,
            project=project,
            mine=mine,
        )
        return
    if after_title or after_page_id:
        err_console.print(
            "--after-title and --after-page-id continue a listing filtered by author "
            "(--created-by, --changed-via, ...); an unfiltered listing continues with --cursor."
        )
        raise typer.Exit(EXIT_USAGE)
    mode = output_mode(json_out)
    if envelope and mode != "json":
        err_console.print("--envelope shapes the JSON output; add --json.")
        raise typer.Exit(EXIT_USAGE)
    parent_page_id = None
    if parent:
        parent_data = _resolve_page(parent, project=project, mine=mine)
        if parent_data:
            parent_page_id = parent_data["id"]

    scope = _scope_params(project=project, mine=mine)
    with get_sdk() as sdk:
        pages, next_cursor, has_more = _list_pages(
            sdk,
            limit=limit,
            cursor=(cursor or "").strip() or None,
            project_id=scope.get("project_id"),
            page_type=page_type or None,
            roots_only=True if roots_only else None,
            parent_page_id=parent_page_id,
            all_scopes=True if all_scopes else None,
        )

    if not pages and not all_scopes and "project_id" not in scope:
        # With no project, the API lists only org-root pages, which is usually
        # none: an empty answer here used to look like an empty knowledge base.
        err_console.print(
            "No project is selected, so only organization-level pages are listed. "
            "Pass --project, bind this directory with `beakr init`, or use --all."
        )
    continue_with = (
        next_page_hint({"has_more": True, "next_cursor": next_cursor}) if next_cursor else None
    )
    notice = _incomplete_listing_notice(len(pages), continue_with) if has_more else None
    if mode == "json":
        if envelope:
            print_json({"data": pages, "has_more": has_more, "next_cursor": next_cursor})
            return
        # The plain array scripts read; what it leaves out is said on stderr.
        print_json(pages)
        if notice:
            err_console.print(notice, markup=False, highlight=False)
        return
    if mode == "compact":
        print_compact(pages)
        if notice:
            sys.stdout.write(visible(notice) + "\n")
        elif not pages:
            # An empty project printed nothing at all, which reads as a failed call.
            sys.stdout.write("note: No Knowledge pages here yet.\n")
        return
    print_pages_table(pages)
    if notice:
        # Not wrapped: the command it names is copied whole.
        console.print(notice, markup=False, highlight=False, soft_wrap=True)


def _ls_by_author(
    filters: dict[str, object],
    *,
    page_type: str | None,
    all_scopes: bool,
    roots_only: bool,
    parent: str | None,
    limit: int | None,
    cursor: str | None,
    envelope: bool,
    after_title: str | None,
    after_page_id: str | None,
    json_out: bool,
    project: str | None,
    mine: bool,
) -> None:
    """``kb ls`` filtered by who created or changed each page, read from the Knowledge door.

    The pages route takes no author filter. The door's listing is flat and
    paged by title, so the options that shape the route's listing are refused
    rather than ignored.
    """
    unsupported = [
        flag
        for flag, given in (("--roots", roots_only), ("--cursor", cursor), ("--envelope", envelope))
        if given
    ]
    if unsupported:
        err_console.print(
            f"{', '.join(unsupported)} cannot be combined with an author filter: a filtered "
            "listing is flat, in title order, and continues with --after-title."
        )
        raise typer.Exit(EXIT_USAGE)
    parent_id = None
    if parent:
        parent_data = _resolve_page(parent, project=project, mine=mine)
        if not parent_data:
            return
        parent_id = str(parent_data["id"])
    _door_print(
        "ls",
        # --all reads every project the caller can open: the door's unscoped read.
        scope=None if all_scopes else _project_id(project=project, mine=mine),
        json_out=json_out,
        flags=("--all",) if all_scopes else (),
        page_type=page_type or None,
        parent=parent_id,
        limit=limit,
        after_title=(after_title or "").strip() or None,
        after_page_id=(after_page_id or "").strip() or None,
        **filters,
    )


def _incomplete_listing_notice(shown: int, continue_with: str | None) -> str:
    """The last line of a listing that stopped before the end of the list."""
    if continue_with:
        return f"Incomplete: {shown} pages listed and more exist. Continue with: {continue_with}"
    return f"Incomplete: {shown} pages listed and more exist. Raise --limit to list them."


# ---------------------------------------------------------------------------
# cat
# ---------------------------------------------------------------------------


@app.command()
def cat(
    page: str | None = typer.Argument(
        None, help="Page title or UUID. `-` reads pages and addresses from stdin."
    ),
    row: list[str] = typer.Option(
        [],
        "--row",
        help=(
            "Open just the rows at these addresses (2ea42e2f:9c41d07be2) from `kb search`, "
            "whole, with their evidence. Several: separate them with commas."
        ),
    ),
    need: str | None = typer.Option(
        None, "--for", help="What you need from the card: only its lines that answer, best first."
    ),
    rev: int | None = typer.Option(None, "--rev", "-r", help="Specific revision number."),
    section_id: str | None = typer.Option(
        None, "--section-id", help="Read only this section (the id a cut read names)."
    ),
    lines: str | None = typer.Option(
        None, "--lines", help="Read only these lines, start-end or one line (a grep hit's line)."
    ),
    outline: bool = typer.Option(
        False, "--outline", help="The page's sections (title, id, size), not their text."
    ),
    full: bool = typer.Option(
        False, "--full", help="Every source record with its excerpt, not one per document."
    ),
    ledger: bool = typer.Option(
        False,
        "--ledger",
        help="Also the citation records the text no longer cites.",
    ),
    source_offset: int | None = typer.Option(
        None,
        "--source-offset",
        min=0,
        help="With --full: the first source record to return (a cut read names it).",
    ),
    raw: bool = typer.Option(
        False,
        "--raw",
        help=(
            "Export the whole stored page record with every source as JSON, however "
            "large (what --json printed before 0.6.0)."
        ),
    ),
    json_out: bool = typer.Option(
        False,
        "--json",
        "-j",
        help=(
            "The bounded read as JSON: {content, coverage, next, sources}; with --outline, "
            "the outline itself (title, sections, edges)."
        ),
    ),
    project: str | None = _project_opt,
    mine: bool = _mine_opt,
) -> None:
    """Read a page, or just the rows at the addresses `kb search` prints, with their citations.

    beakr kb cat --row 2ea42e2f:9c41d07be2,7c01aa9e:b51e88a0f3 opens those two rows
    in full with their evidence, not their cards. --for "a need" prints only the lines of a long
    card that answer it. `-` reads what another command printed, one per line,
    up to 60 addresses or 10 cards:
    beakr kb search --ids "a need" | head -5 | beakr kb cat -

    The text is the Knowledge door's `cat`, as the MCP tool shows it: each
    {{key}} citation is the name of what it cites, and the cited documents are
    listed after it. A read cut to the response budget says so (Coverage) and
    names how to continue (section_id=, lines=, source_offset=); --section-id,
    --lines and --source-offset take those, and --outline lists the sections.
    --json prints that same bounded read as {content, coverage, next, sources},
    and with --outline the outline's data (title, sections, edges). --raw
    exports the whole stored page record and all its sources as JSON instead,
    with no size bound.
    """
    if source_offset is not None and not full:
        err_console.print("--source-offset pages the records of a --full read; add --full.")
        raise typer.Exit(EXIT_USAGE)
    whole = not (
        rev is not None or section_id or lines or outline or full or ledger or raw or json_out
    )
    if row:
        if page is not None or need is not None or not (whole or json_out):
            err_console.print(
                "--row opens rows by their addresses: drop the page and the other options."
            )
            raise typer.Exit(EXIT_USAGE)
        addresses = row_addresses(" ".join(row))
        if not addresses:
            err_console.print(
                "--row takes the addresses `beakr kb search` prints, like 2ea42e2f:9c41d07be2."
            )
            raise typer.Exit(EXIT_USAGE)
        if json_out:
            _door_read("cat", project=project, mine=mine, json_out=True, row=", ".join(addresses))
        else:
            _cat_reads(addresses, None, project=project, mine=mine)
        return
    if page is None:
        err_console.print("Name a page, or open rows of a search with --row.")
        raise typer.Exit(EXIT_USAGE)
    if page == "-" or need is not None:
        if not whole:
            err_console.print("`-` and --for read the card's text: drop the other options.")
            raise typer.Exit(EXIT_USAGE)
        if page == "-":
            _cat_piped(need, project=project, mine=mine)
        else:
            _door_read(
                SEARCH,
                project=project,
                mine=mine,
                json_out=False,
                query=need,
                page=card_of(page),
            )
        return
    card = short_id(page)
    if raw and (
        rev is not None or section_id is not None or lines is not None or outline or full or ledger
    ):
        err_console.print(
            "--raw exports the whole stored page; drop --rev, --section-id, --lines, "
            "--outline, --full and --ledger, or drop --raw for the bounded read."
        )
        raise typer.Exit(EXIT_USAGE)
    # The door resolves a short id itself; --raw reads the stored page, by its full id.
    page_data = (
        {"id": card} if card and not raw else _resolve_page(page, project=project, mine=mine)
    )
    if not page_data:
        return

    if raw:
        with get_sdk() as sdk:
            source_list = sdk.knowledge.pages.sources(str(page_data["id"]))
        print_json({**page_data, "sources": source_list})
        return
    # The stored markdown carries raw {{artifact:...}} tokens; the door's `cat`
    # renders them as the references a reader can follow, within one bounded
    # reply. Every output mode reads it, so --json is the same data as the text.
    _door_read(
        "cat",
        project=project,
        mine=mine,
        json_out=json_out,
        page=str(page_data["id"]),
        rev=rev,
        section_id=section_id,
        lines=lines,
        outline=True if outline else None,
        detail="full" if full else None,
        ledger=True if ledger else None,
        source_offset=source_offset,
    )


def _cat_piped(need: str | None, *, project: str | None, mine: bool) -> None:
    """``cat -``: the pages and rows another command printed, or with ``--for`` the lines of
    those cards that answer a need."""
    refs = piped_refs(sys.stdin)
    if not refs:
        err_console.print(
            "Nothing came in on stdin: pipe page titles, ids or addresses, one a line."
        )
        raise typer.Exit(EXIT_USAGE)
    if need is not None:
        # An address's card: the need is asked of the cards, not of the rows.
        refs = list(dict.fromkeys(ref[:8] if row_addresses(ref) else ref for ref in refs))
    _cat_reads(refs, need, project=project, mine=mine)


def _cat_reads(refs: list[str], need: str | None, *, project: str | None, mine: bool) -> None:
    reads, left_out = reads_of(refs)
    for place, arguments in enumerate(reads):
        if place:
            sys.stdout.write("\n")
        if need is not None:
            _door_read(SEARCH, project=project, mine=mine, json_out=False, query=need, **arguments)
        else:
            _door_read("cat", project=project, mine=mine, json_out=False, **arguments)
    if left_out:
        err_console.print(
            f"note: {left_out} more not read: one call opens up to 60 addresses or 10 cards.",
            markup=False,
            highlight=False,
        )


# ---------------------------------------------------------------------------
# search
# ---------------------------------------------------------------------------


def _door_read(
    command: str,
    *,
    project: str | None,
    mine: bool,
    json_out: bool,
    source_mode: str | None = None,
    **arguments: object,
) -> None:
    """Run a Knowledge read command and print it as the MCP tools show it.

    The text is the engine's rendering, followed by one line per cited document
    (its citation tokens, filename, provider, the id ``beakr documents read``
    takes, one verbatim excerpt) -- the text an agent gets from the
    ``knowledge_base`` tool, with each call a hint names spelled as the
    ``beakr`` command that makes it (:mod:`beakr_cli.kb_shell_hints`).
    ``--json`` prints the door's reply unchanged.

    The reply's ``coverage`` is passed to the renderer, which prints it whenever
    the read is partial: a cut read is otherwise indistinguishable from a whole
    one in text.
    """
    _door_print(
        command,
        scope=_project_id(project=project, mine=mine),
        json_out=json_out,
        source_mode=source_mode,
        **arguments,
    )


def _outline_data(result: dict) -> object:
    """A ``cat --outline`` reply's outline: its ``outline`` field, else its JSON text.

    The engine answers outside callers with the outline as text in ``content``
    and the data in ``outline``; an older one sent the data as JSON text. A
    reply that is neither (a refusal) is printed whole.
    """
    if isinstance(result.get("outline"), dict):
        return result["outline"]
    try:
        data = json.loads(result_text(result))
    except ValueError:
        return result
    return data if isinstance(data, dict) and isinstance(data.get("sections"), list) else result


def _outline_text(content: str) -> str:
    """A ``cat --outline`` reply (the door's JSON outline) as lines a person reads; the
    text as it came when it is not that JSON."""
    try:
        data = json.loads(content)
    except ValueError:
        return content
    if not isinstance(data, dict) or not isinstance(data.get("sections"), list):
        return content
    head = str(data.get("title") or "")
    facts = [str(data[k]) for k in ("page_type",) if data.get(k)]
    if data.get("revision") is not None:
        facts.append(f"revision {data['revision']}")
    lines = [head + (f" ({', '.join(facts)})" if facts else "")]
    if data.get("summary"):
        lines.append(str(data["summary"]))
    lines.append(f"Sections ({len(data['sections'])}):")
    for section in data["sections"]:
        if not isinstance(section, dict):
            continue
        sizes = [
            f"{section['chars']} chars" if section.get("chars") is not None else "",
            f"{section['citations']} citations" if section.get("citations") is not None else "",
            f"lines {section['lines']}" if section.get("lines") else "",
        ]
        lines.append(
            f"- {section.get('title') or section.get('section_id')} "
            f"(section_id {section.get('section_id')}): {', '.join(s for s in sizes if s)}"
        )
    edges = data.get("edges") if isinstance(data.get("edges"), dict) else {}
    if edges:
        linked = edges.get("linked_from")
        linked_text = (
            ", ".join(f"{k} {v}" for k, v in linked.items()) if isinstance(linked, dict) else ""
        )
        parts = [
            f"parent {edges['parent']}" if edges.get("parent") else "no parent",
            f"{edges.get('children') or 0} children",
            f"linked from {linked_text}" if linked_text else "",
            f"links to {edges.get('links_to') or 0}",
        ]
        lines.append("Edges: " + "; ".join(p for p in parts if p))
    return "\n".join(lines)


def _door_print(
    command: str,
    *,
    scope: str | None,
    json_out: bool,
    flags: tuple[str, ...] = (),
    source_mode: str | None = None,
    **arguments: object,
) -> None:
    """:func:`_door_read` for a scope the caller already resolved (None: every project).

    ``flags`` are the options of this command that the door call does not carry
    (``--all``), so a hint that continues the listing repeats them.
    ``source_mode`` is how the Sources list closing the text is printed
    (``none``, ``brief`` or ``full``; None: as the command always printed it).
    """
    with get_sdk() as sdk:
        result = ask(
            lambda name, given: sdk.knowledge.command(name, scope=scope, check=False, **given),
            command,
            arguments,
        )
    _print_door_result(
        command,
        result,
        arguments,
        scope=scope,
        json_out=json_out,
        flags=flags,
        source_mode=source_mode,
    )


def _print_door_result(
    command: str,
    result: dict,
    arguments: dict[str, Any],
    *,
    scope: str | None,
    json_out: bool = False,
    flags: tuple[str, ...] = (),
    source_mode: str | None = None,
) -> None:
    """A Knowledge door reply already read, printed as :func:`_door_print` describes."""
    from beakr_sdk.sources import public_source

    from beakr_cli.mcp_render import SOURCE_MODE_KEY

    outcome = result.get("outcome") if isinstance(result.get("outcome"), dict) else {}
    outline = command == "cat" and bool(arguments.get("outline"))
    if json_out and outline:
        # The outline as data: the door's `outline` field, or (an engine that
        # still answers with JSON text) that text read as JSON.
        print_json(_outline_data(result))
    elif json_out:
        print_json(result)
    else:
        from beakr_cli.mcp_render import _page_named_in

        content = result_text(result)
        if command == "cat" and arguments.get("row"):
            content = shell_lines(content, project=scope)
        if command == "sections":
            query = arguments.get("query")
            content = sections_shell_lines(
                content, query=query if isinstance(query, str) else None, project=scope
            )
        if command in {"sections", "grep"}:
            content = closing_shell_lines(content, command=command, project=scope)
        if outline and not isinstance(result.get("outline"), dict):
            # An engine that answers with the outline as JSON text; a current one
            # sends it as text in `content`, which is printed as it is.
            content = _outline_text(content)
        # The Knowledge pages the text already names are left out of Sources, as the
        # MCP tools' default list leaves them out: a sections reply listed every hit
        # page again, a third of the reply. Documents keep their excerpt and command.
        sources = [
            with_agent_mark(with_read_call(public_source(r), r), r)
            for r in result.get("sources") or []
            if isinstance(r, dict) and not _page_named_in(r, content)
        ]
        body = {
            "content": content,
            "coverage": result.get("coverage"),
            "sources": sources,
            "next": result.get("next"),
            # The same steps as data, from an engine that sends them.
            "next_calls": result.get("next_calls"),
        }
        if source_mode:
            body[SOURCE_MODE_KEY] = source_mode
        # The door names its next calls as an MCP client makes them; a terminal
        # reads them as the `beakr kb ...` commands that do the same.
        call = DoorCall(command, {**arguments, "scope": scope}, flags=flags)
        # The reply quotes what other people wrote: nothing in it reaches the
        # terminal as a raw control, bidirectional or zero-width character.
        sys.stdout.write(visible(shell_reply("knowledge_base", body, call).rstrip()) + "\n")
    if outcome.get("status") == "error":
        # The refusal's own exit code, as a checked call gets it: a bad argument is a
        # usage error (2), a missing page 4. Every refusal exited 1.
        refusal = KnowledgeCommandError(
            result_text(result) or "Knowledge command failed.",
            code=outcome.get("error_code") or "command_error",
            status=200,
            result=result,
        )
        raise typer.Exit(exit_code_for(refusal))


@app.command()
def sections(
    query: str = typer.Argument(help="What you are looking for, in plain words."),
    page_type: str | None = typer.Option(
        None, "--type", "-t", help="Only sections of this page type (e.g. person, decision)."
    ),
    limit: int | None = typer.Option(None, "--limit", "-n", help="Max sections (default 10)."),
    sources: str | None = typer.Option(
        None,
        "--sources",
        click_type=click.Choice(["none", "brief", "full"]),
        help=(
            "The cited documents closing the reply. none: leave them out, for the "
            "shortest reply. brief: one line per document. full: each with its "
            "excerpt, url and file id (what is printed when not given)."
        ),
    ),
    json_out: bool = typer.Option(False, "--json", "-j", help="Output raw JSON."),
    project: str | None = _project_opt,
    mine: bool = _mine_opt,
) -> None:
    """Read whole passages about a topic, with the documents they cite.

    Semantic search over sections, for reading around a topic. For the facts
    that answer a need, start with `beakr kb search`: several needs in one
    call, one fact per line. Each cited
    document is listed with where it lives and where each passage sits
    (path › p. 7); --sources none drops that list and brief shortens it. The
    same command as the MCP tool's `knowledge_base sections`.
    """
    _door_read(
        "sections",
        project=project,
        mine=mine,
        json_out=json_out,
        source_mode=sources,
        query=query,
        page_type=page_type,
        limit=limit,
        # The door leaves its own "Documents these sections cite" legend out too.
        include_sources=False if sources == "none" else None,
    )


@app.command()
def search(
    query: list[str] = typer.Argument(
        help="What you need, in plain words. Quote each need; up to 8 in one call."
    ),
    card: str | None = typer.Option(
        None, "--card", help="Answer from this one card (title or id), not from every card."
    ),
    page_type: str | None = typer.Option(
        None, "--type", "-t", help="Only cards of this type (e.g. person, decision)."
    ),
    limit: int | None = typer.Option(
        None, "--limit", "-n", help="Max facts per need (default 18, at most 60)."
    ),
    per_card: int | None = typer.Option(
        None, "--per-card", help="Max facts from one card per need (default 3, at most 12)."
    ),
    ids: bool = typer.Option(
        False,
        "--ids",
        "-l",
        help="Only the facts' addresses, the best of each need first, for `beakr kb cat -`.",
    ),
    pages: bool = typer.Option(
        False, "--pages", help="List matching pages instead of facts (what search printed before)."
    ),
    sources: str | None = typer.Option(
        None,
        "--sources",
        click_type=click.Choice(["none", "brief", "full"]),
        help="The cited documents closing the reply, each with the command that opens it.",
    ),
    json_out: bool = typer.Option(
        False,
        "--json",
        "-j",
        help="One JSON object per result, with its full text. With --pages: the page list.",
    ),
    project: str | None = _project_opt,
    mine: bool = _mine_opt,
) -> None:
    """Find the facts and findings that answer, best first, from every card. START HERE.

    Ask for several things at once: beakr kb search "first need" "second need".
    Each line is its address, the card, the field and its value, with its date
    and source, whether a source disputes it, and any other value on record. The
    reply ends with the cited sources and the command that opens each one.

    A line marked \\[cut: ...] names the command that opens it in full, with its
    evidence: beakr kb cat --row 2ea42e2f:9c41d07be2 (several at once, separated by
    commas). Open it before you rely on it.

    Ranked by meaning and by words together, so ask in plain words; use
    `beakr kb grep` for an exact id or phrase, `beakr kb rows` for one field
    across every card and `beakr kb sections` for a whole passage.

    --json prints one object per line and never cuts a value: need, address,
    title, field, value, when, sources, disputed, also_recorded. --ids prints
    addresses only: beakr kb search --ids "a need" | head -5 | beakr kb cat -
    --pages lists pages instead: a page matches when its title or text holds
    every word of the query, or by meaning when no page does.
    """
    if pages:
        if card or page_type or per_card is not None or ids or sources:
            err_console.print(
                "--pages lists pages: drop --card, --type, --per-card, --ids and --sources."
            )
            raise typer.Exit(EXIT_USAGE)
        _search_pages(
            " ".join(query), limit=limit or 10, json_out=json_out, project=project, mine=mine
        )
        return
    if json_out and (ids or sources):
        err_console.print("--json carries each address and source: drop --ids and --sources.")
        raise typer.Exit(EXIT_USAGE)
    scope = _project_id(project=project, mine=mine)
    arguments = {
        "queries": query,
        "page": card,
        "page_type": page_type,
        "limit": limit,
        "per_card": per_card,
    }
    with get_sdk() as sdk:
        result = ask(
            lambda name, given: sdk.knowledge.command(name, scope=scope, check=False, **given),
            SEARCH,
            arguments,
        )
    refused = error_code(result)
    if refused == "unknown_command":
        # A server from before `find`: the page listing is what it serves.
        if card or ids or json_out:
            err_console.print(
                "This Beakr server does not support --card, --ids or --json on search yet. "
                "`--pages --json` lists pages."
            )
            raise typer.Exit(EXIT_ERROR)
        _search_pages(
            " ".join(query),
            limit=limit or 10,
            json_out=False,
            project=project,
            mine=mine,
            instead="sections",
        )
        return
    if json_out and not refused:
        print_records(result)
        return
    if ids and not refused:
        for address in fact_addresses(result_text(result)):
            sys.stdout.write(address + "\n")
        return
    # Opening a result reads the project this search was pointed at; a directory's own
    # binding applies to the next command by itself.
    within = scope if project or mine else None
    _print_door_result(
        SEARCH,
        shell_result(result, project=within),
        arguments,
        scope=scope,
        source_mode=sources,
    )


def _search_pages(
    query: str,
    *,
    limit: int,
    json_out: bool,
    project: str | None,
    mine: bool,
    instead: str = "search",
) -> None:
    """The page listing: ``kb search --pages``, and the answer of a server that does not
    serve ``find``."""
    project_id = _project_id(project=project, mine=mine)
    with get_sdk() as sdk:
        data = sdk.knowledge.pages.search(query, project_id=project_id, limit=limit)
    results = page_rows(data)
    notes = search_notes(data, query, instead=instead)

    # A piped run used to print nothing for an empty answer (Octant pilot,
    # 2026-11-02: an agent got 0 bytes and concluded Knowledge was empty). Compact
    # lines end with each note as ``note: ...``, the way ``next:`` hints end them;
    # JSON on stdout stays the plain list scripts read, with the notes on stderr.
    def lines(rows: list[dict]) -> list[str]:
        return [*_search_lines(rows), *(f"note: {note}" for note in notes)]

    if not machine_output(results, json_out=json_out, lines=lines):
        print_search_results(results, notes=notes)
    elif output_mode(json_out) == "json":
        for note in notes:
            err_console.print(note, markup=False, highlight=False)


def _search_lines(results: list[dict]) -> list[str]:
    """``id<TAB>title<TAB>type=..<TAB>the matching passage`` per page."""
    lines = []
    for hit in results:
        snippet = readable_snippet(str(hit.get("content_snippet") or hit.get("summary") or ""))
        columns = [str(hit.get("id") or ""), str(hit.get("title") or "")]
        if hit.get("page_type"):
            columns.append(f"type={hit['page_type']}")
        if snippet:
            columns.append(snippet[:300])
        lines.append("\t".join(columns))
    return lines


# ---------------------------------------------------------------------------
# grep
# ---------------------------------------------------------------------------


@app.command()
def grep(
    pattern: str = typer.Argument(help="Literal text (or a regex with --regex)."),
    regex: bool = typer.Option(False, "--regex", "-E", help="Treat the pattern as a regex."),
    fixed: bool = typer.Option(
        False, "--fixed-strings", "-F", help="Literal text, even when it holds a `|`."
    ),
    ignore_case: bool = typer.Option(
        False, "--ignore-case", "-i", help="Case is always ignored; accepted as grep's flag."
    ),
    context: int | None = typer.Option(
        None, "--context", "-C", help="Lines of context around each match (max 10)."
    ),
    limit: int | None = typer.Option(None, "--limit", "-n", help="Max pages."),
    files_with_matches: bool = typer.Option(
        False,
        "--files-with-matches",
        "-l",
        help="Only the pages that match, one line each (no matching lines).",
    ),
    count: bool = typer.Option(
        False, "--count", "-c", help="Only how many lines match, per page and in all."
    ),
    title: bool = typer.Option(
        False, "--title", help="Match page titles, not the text of the pages."
    ),
    after_title: str | None = typer.Option(
        None, "--after-title", help="Continue a listing after this page title (as a reply names)."
    ),
    after_page_id: str | None = typer.Option(
        None, "--after-page-id", help="With --after-title: the page id a reply names beside it."
    ),
    json_out: bool = typer.Option(False, "--json", "-j", help="Output raw JSON."),
    project: str | None = _project_opt,
    mine: bool = _mine_opt,
) -> None:
    """Find the lines that contain a word, id or exact name, with the section they are in.

    Case is ignored. "a|b|c" finds any of the words, as in grep -E; -F searches
    for the text as typed.

    -l lists only the pages that match and -c only counts the matches (the
    door's output_mode files_with_matches and count); --title searches page
    titles. A long listing ends "continue with after_title=...
    after_page_id=...": pass both back as --after-title and --after-page-id
    for the next pages.
    """
    if files_with_matches and count:
        err_console.print("Give --files-with-matches or --count, not both.")
        raise typer.Exit(EXIT_USAGE)
    if regex and fixed:
        err_console.print("Give --regex or --fixed-strings, not both.")
        raise typer.Exit(EXIT_USAGE)
    if not regex and not fixed and (either := any_of(pattern)):
        pattern, regex = either, True
    _door_read(
        "grep",
        project=project,
        mine=mine,
        json_out=json_out,
        query=pattern,
        mode="regex" if regex else None,
        context_lines=context,
        limit=limit,
        output_mode="files_with_matches" if files_with_matches else "count" if count else None,
        target="title" if title else None,
        after_title=after_title,
        after_page_id=after_page_id,
    )


# ---------------------------------------------------------------------------
# blame
# ---------------------------------------------------------------------------


@app.command()
def blame(
    page: str = typer.Argument(help="Page title or UUID."),
    json_out: bool = typer.Option(False, "--json", "-j", help="Output raw JSON."),
    project: str | None = _project_opt,
    mine: bool = _mine_opt,
) -> None:
    """Show paragraph-level source attribution."""
    page_data = _resolve_page(page, project=project, mine=mine)
    if not page_data:
        return

    page_id = page_data["id"]
    with get_sdk() as sdk:
        data = sdk.knowledge.pages.blame(page_id)
    blame_entries = data.get("blame", [])

    if machine_output(blame_entries, json_out=json_out):
        return

    for entry in blame_entries:
        source = entry.get("source_title", entry.get("compiled_by", "unknown"))
        rev = entry.get("revision", "?")
        text = entry.get("text", "").strip()
        if not text:
            continue
        display = text[:120] + "..." if len(text) > 120 else text
        console.print(
            f"[dim]rev {escape(str(rev))}[/dim]  [cyan]{escape(str(source[:40]))}[/cyan]  "
            f"{escape(str(display))}"
        )


# ---------------------------------------------------------------------------
# log
# ---------------------------------------------------------------------------


@app.command()
def log(
    page: str | None = typer.Argument(None, help="Page title or UUID. Omit for global."),
    by: str | None = author.by_opt,
    via: str | None = author.via_opt,
    session: str | None = author.session_opt,
    run: str | None = author.run_opt,
    parent_session: str | None = author.parent_session_opt,
    view: str | None = author.view_opt,
    kind: str | None = author.kind_opt,
    accepted_by: str | None = author.accepted_by_opt,
    since: str | None = author.since_opt,
    until: str | None = author.until_opt,
    offset: int | None = typer.Option(
        None, "--offset", min=0, help="The first revision to return (a cut reply names it)."
    ),
    limit: int | None = typer.Option(
        None, "--limit", "-n", min=1, help="Max revisions (the door's default when not given)."
    ),
    json_out: bool = typer.Option(False, "--json", "-j", help="Output raw JSON."),
    project: str | None = _project_opt,
    mine: bool = _mine_opt,
) -> None:
    """Show revision history for a page, or recent revisions across the knowledge base.

    --by, --via, --session, --run, --parent-session, --kind, --accepted-by,
    --since and --until keep the revisions a person or an agent wrote, for one
    page or across the scope. --view sessions lists one row per person, agent
    and session instead of one per revision. The filtered history is the
    Knowledge door's `log`: it opens with the filters applied, and a cut one
    names the --offset that continues it. --limit caps how many revisions one
    reply shows, as it does for the door's `log`.

    What did Sarah's agents change this week?

    beakr kb log --by sarah --kind agent --since 7d --view sessions

    What did this conversation write?

    beakr kb log --session current

    What did a swarm's workers write? (run by the agent that started them)

    beakr kb log --parent-session current --view sessions
    """
    filters = _history_filters(
        by=by,
        via=via,
        session=session,
        run=run,
        parent_session=parent_session,
        view=view,
        kind=kind,
        accepted_by=accepted_by,
        since=since,
        until=until,
        offset=offset,
        limit=limit,
    )
    if page:
        page_data = _resolve_page(page, project=project, mine=mine)
        if not page_data:
            return
        page_id = page_data["id"]
        if filters:
            # The revisions route takes no author filter or limit; the door's `log` does.
            _door_read(
                "log", project=project, mine=mine, json_out=json_out, page=str(page_id), **filters
            )
            return
        with get_sdk() as sdk:
            data = sdk.knowledge.pages.revisions(page_id)
        revisions = page_rows(data)

        if machine_output(revisions, json_out=json_out, lines=_revision_lines):
            return

        columns = ["Rev", "By", "Changed", "Date"]
        rows = []
        for r in revisions:
            rows.append(
                [
                    str(r.get("revision", "")),
                    revision_writer(r),
                    _what_changed(r)[:160],
                    r.get("created_at", "")[:16] if r.get("created_at") else "",
                ]
            )
        print_table(columns, rows, title=page_data.get("title", ""))
    else:
        # The Knowledge door's `log` with no page: recent revisions in scope,
        # printed as its text (piped too), not the reply's envelope.
        _door_read("log", project=project, mine=mine, json_out=json_out, **filters)


def _history_filters(**options: Any) -> dict[str, object]:
    """:func:`author.history_arguments`, refusing ``current`` when no session is known."""
    try:
        return author.history_arguments(**options)
    except author.NoCurrentSession as exc:
        err_console.print(str(exc))
        raise typer.Exit(EXIT_USAGE) from exc


def _what_changed(revision: dict) -> str:
    """What a revision changed, or the card's summary where the engine does not say.

    The summary is the whole card's, so it read the same on every line of a log.
    """
    return "; ".join(revision.get("changes") or []) or revision.get("summary") or ""


def _revision_lines(revisions: list[dict]) -> list[str]:
    """``rev=N<TAB>date<TAB>by=..<TAB>what changed`` per revision, newest first as listed."""
    lines = []
    for r in revisions:
        columns = [f"rev={r.get('revision', '')}", str(r.get("created_at") or "")[:16]]
        # The person and their agent, not the storage stamp (`proposal:<uuid>`).
        columns.append(f"by={cell(revision_writer(r), width=120)}")
        if said := _what_changed(r):
            columns.append(cell(said, width=400))
        lines.append("\t".join(columns))
    return lines


# ---------------------------------------------------------------------------
# sources
# ---------------------------------------------------------------------------


@app.command()
def sources(
    page: str = typer.Argument(help="Page title or UUID."),
    limit: int | None = typer.Option(
        None, "--limit", "-n", min=1, help="Max sources (the door's default when not given)."
    ),
    after_title: str | None = typer.Option(
        None, "--after-title", help="Continue after this source title (as a cut reply names)."
    ),
    after_source_id: str | None = typer.Option(
        None,
        "--after-source-id",
        help="With --after-title: the source id a cut reply names beside it.",
    ),
    json_out: bool = typer.Option(
        False, "--json", "-j", help="The door's reply as JSON: {content, coverage, next, sources}."
    ),
    project: str | None = _project_opt,
    mine: bool = _mine_opt,
) -> None:
    """Show the documents a page cites, each with the command that reads it.

    The Knowledge door's `sources`, as `kb cat` and `kb provenance` print
    their sources: one entry per document with its cited passages, and how to
    open it. A file is read with `beakr documents read <id>`; a connected item
    (a Slack channel, a meeting note, an email) with the `beakr integrations
    call ...` its record gives. --json prints the door's structured reply, each
    source a public source record with its `retrieval`. A cut listing names the
    --after-title and --after-source-id that continue it.
    """
    page_data = _resolve_page(page, project=project, mine=mine)
    if not page_data:
        return
    # The REST sources route carries no read call for a connected item
    # (`retrieval: null`), so this printed a url and no way to read the item,
    # and `beakr files download` for a file (sandbox run, 2026-11-14).
    _door_read(
        "sources",
        project=project,
        mine=mine,
        json_out=json_out,
        page=str(page_data["id"]),
        limit=limit,
        after_title=after_title,
        after_source_id=after_source_id,
    )


# ---------------------------------------------------------------------------
# hover, links, timeline, provenance: the Knowledge door's graph and lineage reads
# ---------------------------------------------------------------------------

# Each is the door command of the same name, the one the MCP `knowledge_base`
# tool runs, so a hint a read prints ("hover {page}", "links {page}
# direction=out", "timeline {page}") is a command here too. `page` goes to the
# door as given: it resolves a title, slug, UUID or `wiki:` key itself.


@app.command()
def hover(
    page: str = typer.Argument(help="Page title, slug, UUID or wiki: key."),
    json_out: bool = typer.Option(False, "--json", "-j", help="Output raw JSON."),
    project: str | None = _project_opt,
    mine: bool = _mine_opt,
) -> None:
    """A page's type, summary, revision and counts: a cheap look before `kb cat`."""
    _door_read("hover", project=project, mine=mine, json_out=json_out, page=page)


@app.command()
def provenance(
    page: str = typer.Argument(help="Page title, slug, UUID or wiki: key."),
    limit: int | None = typer.Option(None, "--limit", "-n", min=1, help="Max sections."),
    after_section: str | None = typer.Option(
        None, "--after-section", help="Continue after this section (as a cut reply names)."
    ),
    section_id: str | None = typer.Option(
        None, "--section-id", help="Only this section's citations (its section id)."
    ),
    json_out: bool = typer.Option(False, "--json", "-j", help="Output raw JSON."),
    project: str | None = _project_opt,
    mine: bool = _mine_opt,
) -> None:
    """Show each section's citations and their stance (support, qualifies, contradicts)."""
    _door_read(
        "provenance",
        project=project,
        mine=mine,
        json_out=json_out,
        page=page,
        limit=limit,
        after_section=after_section,
        section_id=section_id,
    )


@app.command()
def links(
    page: str = typer.Argument(help="Page title, slug, UUID or wiki: key."),
    direction: str | None = typer.Option(
        None,
        "--direction",
        "-d",
        click_type=click.Choice(["in", "out", "both"]),
        help=(
            "in (default): pages that link to this one. out: the pages it links to. "
            "both: the first page of each (page one direction at a time with --offset)."
        ),
    ),
    limit: int | None = typer.Option(None, "--limit", "-n", min=1, help="Max links."),
    offset: int | None = typer.Option(
        None, "--offset", min=0, help="Links to skip (as a cut reply names)."
    ),
    json_out: bool = typer.Option(False, "--json", "-j", help="Output raw JSON."),
    project: str | None = _project_opt,
    mine: bool = _mine_opt,
) -> None:
    """Show the pages that link to a page, or with --direction out the pages it links to."""
    _door_read(
        "links",
        project=project,
        mine=mine,
        json_out=json_out,
        page=page,
        direction=direction,
        limit=limit,
        offset=offset,
    )


@app.command()
def timeline(
    page: str | None = typer.Argument(
        None, help="Only this page's dated events (title, slug, UUID or wiki: key)."
    ),
    query: str | None = typer.Option(
        None, "--query", "-q", help="Keyword filter (section titles, page titles, content)."
    ),
    start_date: str | None = typer.Option(None, "--start", help="Start date YYYY-MM-DD."),
    end_date: str | None = typer.Option(None, "--end", help="End date YYYY-MM-DD."),
    page_type: str | None = typer.Option(None, "--type", "-t", help="Filter by page type."),
    include_content: bool = typer.Option(
        False,
        "--content",
        "-c",
        help="Include section markdown content.",
    ),
    limit: int | None = typer.Option(None, "--limit", "-n", min=1, help="Max events."),
    cursor: str | None = typer.Option(
        None, "--cursor", help="Continue a cut timeline (the cursor a reply names)."
    ),
    json_out: bool = typer.Option(False, "--json", "-j", help="Output raw JSON."),
    project: str | None = _project_opt,
    mine: bool = _mine_opt,
) -> None:
    """Dated events: one page's, or with no page every event in scope."""
    _door_read(
        "timeline",
        project=project,
        mine=mine,
        json_out=json_out,
        page=page,
        timeline_query=query,
        start_date=start_date,
        end_date=end_date,
        page_type=page_type,
        include_content=True if include_content else None,
        limit=limit,
        cursor=cursor,
    )


# ---------------------------------------------------------------------------
# The structured REST reads: unpublished (internal tree only)
# ---------------------------------------------------------------------------

# `kb provenance`, `kb links` and `kb timeline` are the Knowledge door's commands
# above. These three return the REST routes' structured rows instead and are
# registered in the full tree only (they are not in CORE_COMMANDS).


@app.command("section-provenance")
def section_provenance(
    page: str = typer.Argument(help="Page title or UUID."),
    json_out: bool = typer.Option(False, "--json", "-j", help="Output raw JSON."),
    project: str | None = _project_opt,
    mine: bool = _mine_opt,
) -> None:
    """Section provenance as structured rollups (REST), with inline citations and stance."""
    page_data = _resolve_page(page, project=project, mine=mine)
    if not page_data:
        return

    page_id = page_data["id"]
    with get_sdk() as sdk:
        data = sdk.knowledge.pages.section_provenance(page_id)
    prov = data.get("provenance", {})

    if machine_output(prov, json_out=json_out):
        return

    if not prov:
        err_console.print("No section provenance data.")
        return

    for section_id, section_data in prov.items():
        if isinstance(section_data, dict):
            title = section_data.get("title") or section_id
            citations = section_data.get("sources", [])
        else:
            title = section_id
            citations = section_data if isinstance(section_data, list) else [section_data]

        console.print(f"\n[bold]{escape(str(title))}[/bold]")
        for cit in citations:
            stance = cit.get("stance", "support")
            source = cit.get("source_title", cit.get("source_id", "unknown"))
            style = {"support": "green", "contradicts": "red", "qualifies": "yellow"}.get(
                stance, "white"
            )
            inline = " inline" if cit.get("inline") else ""
            key = f" ({cit.get('key')})" if cit.get("key") else ""
            console.print(
                f"  [{style}]{escape(str(stance))}{inline}[/{style}]  "
                f"{escape(str(source))}{escape(key)}"
            )


@app.command()
def backlinks(
    page: str = typer.Argument(help="Page title or UUID."),
    json_out: bool = typer.Option(False, "--json", "-j", help="Output raw JSON."),
    project: str | None = _project_opt,
    mine: bool = _mine_opt,
) -> None:
    """Pages that link to this page, as structured rows (REST)."""
    page_data = _resolve_page(page, project=project, mine=mine)
    if not page_data:
        return

    page_id = page_data["id"]
    with get_sdk() as sdk:
        # Every row of the paginated WikiBacklinks list, as a list.
        backlinks = sdk.knowledge.pages.backlinks(page_id)

    if machine_output(backlinks, json_out=json_out):
        return

    if not backlinks:
        err_console.print("No backlinks.")
        return

    columns = ["Title"]
    rows = [[b.get("title", "")] for b in backlinks]
    print_table(columns, rows)


@app.command()
def events(
    query: str | None = typer.Argument(
        None,
        help="Keyword filter (matches section titles, page titles, content).",
    ),
    start_date: str | None = typer.Option(None, "--start", help="Start date YYYY-MM-DD."),
    end_date: str | None = typer.Option(None, "--end", help="End date YYYY-MM-DD."),
    page_type: str | None = typer.Option(None, "--type", "-t", help="Filter by page type."),
    include_content: bool = typer.Option(
        False,
        "--content",
        "-c",
        help="Include section markdown content.",
    ),
    limit: int = typer.Option(50, "--limit", "-n", help="Max events (max 100)."),
    json_out: bool = typer.Option(False, "--json", "-j", help="Output raw JSON."),
    project: str | None = _project_opt,
    mine: bool = _mine_opt,
) -> None:
    """Dated events as structured rows (REST), by date range and keyword."""
    project_id = _project_id(project=project, mine=mine)
    with get_sdk() as sdk:
        data = sdk.knowledge.pages.timeline(
            project_id=project_id,
            q=query or None,
            start_date=start_date or None,
            end_date=end_date or None,
            page_type=page_type or None,
            include_content=True if include_content else None,
            limit=min(limit, 100),
        )
    events = page_rows(data)

    if machine_output(events, json_out=json_out):
        return

    if not events:
        err_console.print("No events found.")
        return

    for e in events:
        date_str = e.get("event_start", "?")
        if e.get("event_end") and e["event_end"] != date_str:
            date_str += f" -- {e['event_end']}"
        precision = e.get("date_precision", "")
        if precision and precision != "day":
            date_str += f" ({precision})"
        console.print(
            f"[dim]{escape(str(date_str))}[/dim]  "
            f"[cyan]\\[{escape(str(e.get('page_type', '')))}][/cyan]  "
            f"[bold]{escape(str(e.get('title', '')))}[/bold]"
        )
        console.print(f"  Page: {e.get('page_title', '')}", markup=False)
        if e.get("content"):
            console.print()
            print_markdown(e["content"])
            console.print()


# ---------------------------------------------------------------------------
# graph
# ---------------------------------------------------------------------------


@app.command()
def graph(
    json_out: bool = typer.Option(False, "--json", "-j", help="Output raw JSON."),
    project: str | None = _project_opt,
    mine: bool = _mine_opt,
) -> None:
    """Dump the knowledge graph (nodes + edges)."""
    project_id = _project_id(project=project, mine=mine)
    with get_sdk() as sdk:
        data = sdk.knowledge.pages.graph(project_id=project_id)

    if machine_output(data, json_out=json_out):
        return

    nodes = data.get("nodes", [])
    edges = data.get("edges", [])
    console.print(f"{len(nodes)} nodes, {len(edges)} edges")
    for n in nodes[:20]:
        # WikiGraphNode: ``label`` is the page title, ``page_type`` its kind
        # (``type`` is the node kind, "page" for every page).
        kind = n.get("page_type") or n.get("type") or ""
        line = f"  [{kind}] {n.get('label') or n.get('id', '')}"
        # Not markup: "[project]" would otherwise be read as a style tag and dropped.
        console.print(line, markup=False, highlight=False)
    if len(nodes) > 20:
        console.print(f"  ... and {len(nodes) - 20} more", markup=False)


# ---------------------------------------------------------------------------
# stats
# ---------------------------------------------------------------------------


@app.command()
def stats(
    json_out: bool = typer.Option(False, "--json", "-j", help="Output raw JSON."),
    project: str | None = _project_opt,
    mine: bool = _mine_opt,
) -> None:
    """Show knowledge base statistics for the current scope."""
    project_id = _project_id(project=project, mine=mine)
    with get_sdk() as sdk:
        data = sdk.knowledge.pages.stats(project_id=project_id)
    if not machine_output(data, json_out=json_out):
        console.print(f"Pages:   {data.get('pages', 0)}", markup=False)
        console.print(f"Sources: {data.get('sources', 0)}", markup=False)


# ---------------------------------------------------------------------------
# research
# ---------------------------------------------------------------------------


@app.command()
def research(
    query: str = typer.Argument(help="Question to research."),
    json_out: bool = typer.Option(False, "--json", "-j", help="Output raw JSON."),
    project: str | None = _project_opt,
    mine: bool = _mine_opt,
    quick: bool = typer.Option(
        True,
        "--quick/--deep",
        help=(
            "Quick (default): a short cited answer within 15 seconds from one search of "
            "Knowledge and documents. --deep: the full researcher (up to 150 seconds), "
            "which also reads connected services."
        ),
    ),
    mode: str | None = typer.Option(None, "--mode", help=MODE_HELP),
    have: list[str] | None = typer.Option(None, "--have", help=HAVE_HELP),
    web: bool = typer.Option(False, "--web", help=WEB_HELP),
) -> None:
    """Ask a question and get a researched answer with citations."""
    project_id = _project_id(project=project, mine=mine)
    data = public_research(
        researched(query, project_id=project_id, quick=quick, mode=mode, have=have, web_search=web)
    )

    if machine_output(
        data, json_out=json_out, lines=lambda answer: research_lines(answer, project_id)
    ):
        return

    print_research_result(data, project_id)


# ---------------------------------------------------------------------------
# proposal helpers
# ---------------------------------------------------------------------------


def _proposal_scope(project: str | None, *, mine: bool = False) -> dict:
    """Build required scope for write proposals.

    A write needs a project someone chose: ``--project``, ``--mine``, or a
    pin (``BEAKR_PROJECT_ID`` or this directory's binding). The CLI's default
    project is a read fallback, not a choice, so it never decides where a
    write lands.
    """
    selected = sum(bool(v) for v in (project, mine))
    if selected == 0 and project_is_pinned():
        pinned = resolve_project(None)
        if pinned:
            return {"project_id": pinned}
    if selected != 1:
        err_console.print(
            "Provide exactly one of --project or --mine for write proposals "
            "(or run it in a directory bound with `beakr init`)."
        )
        raise typer.Exit(1)
    if project:
        return {"project_id": project}
    personal_project_id = get_personal_project_id()
    if not personal_project_id:
        err_console.print("Could not resolve your personal project.")
        raise typer.Exit(1)
    return {"project_id": personal_project_id}


def _proposal_filter_scope(project: str | None, *, mine: bool = False) -> dict:
    """Build optional scope filter for listing proposals."""
    selected = sum(bool(v) for v in (project, mine))
    if selected > 1:
        err_console.print("Provide at most one of --project or --mine.")
        raise typer.Exit(1)
    if selected == 0:
        return {}
    return _proposal_scope(project, mine=mine)


def _read_content_arg(content: str | None, file: Path | None) -> str:
    """Read content from an inline argument or a file."""
    if bool(content) == bool(file):
        err_console.print("Provide exactly one of --content or --file.")
        raise typer.Exit(1)
    if file:
        return file.read_text()
    return content or ""


def _load_json_arg(value: str) -> object:
    """Load JSON from an inline value or @path."""
    if value.startswith("@"):
        return json.loads(Path(value[1:]).read_text())
    return json.loads(value)


def _load_sections_arg(value: str | None) -> list[dict]:
    """Load proposal section metadata from JSON."""
    if not value:
        return []
    data = _load_json_arg(value)
    if not isinstance(data, list):
        err_console.print("--sections must be a JSON array.")
        raise typer.Exit(1)
    return data


def _validate_sections_arg(
    content: str | None,
    sections: list[dict],
    *,
    require_content: bool,
) -> None:
    try:
        validate_proposal_sections(content, sections, require_content=require_content)
    except CitationValidationError as exc:
        err_console.print(f"Invalid --sections:\n{exc}", markup=False)
        raise typer.Exit(1) from exc


def _create_proposal(body: dict) -> dict:
    """Stage one of the CLI's proposal shapes (``create``, ``edit``, ``mv`` ...)."""
    fields = dict(body)
    action = fields.pop("action")
    # Every caller builds `body` with _proposal_scope, so project_id is always the
    # project's id; the SDK takes it as a required keyword since beakr-sdk c0765e9.
    project_id = fields.pop("project_id")
    with get_sdk() as sdk:
        return sdk.knowledge.proposals.create(action, project_id=project_id, **fields)


def _print_proposal(proposal: dict, *, with_payload: bool = False, raw: bool = False) -> None:
    """Print a proposal's summary, its payload when asked, and its content hash last.

    The hash comes last so it is on screen when the reviewer copies it into
    `kb proposals accept --reviewed-hash`; above a long payload it scrolled away.
    """
    console.print(f"[bold]Proposal:[/bold] {escape(str(proposal.get('id')))}")
    console.print(f"Type:   {proposal.get('proposal_type')}", markup=False)
    console.print(f"Status: {proposal.get('status')}", markup=False)
    if proposal.get("page_title"):
        console.print(f"Page:   {proposal.get('page_title')}", markup=False)
    if proposal.get("summary"):
        console.print(f"Summary: {proposal.get('summary')}", markup=False)
    if filed_by_line(proposal):
        console.print(filed_by_line(proposal), markup=False)
    payload = proposal.get("payload") or {}
    if proposal.get("proposal_type") == "find_replace":
        console.print(
            f"Changes: {payload.get('total_matches', 0)} match(es) across "
            f"{payload.get('total_pages', 0)} page(s)",
            markup=False,
        )
    elif proposal.get("proposal_type") == "archive":
        console.print(f"Pages:  {len(payload.get('archive_items') or [])}")
    elif proposal.get("proposal_type") == "mv":
        console.print(f"Moves:  {len(payload.get('reorg') or [])}")
    if with_payload and isinstance(payload, dict):
        console.print()
        shown = payload if raw else reviewed_payload(proposal)
        for text, style in payload_lines(shown, raw=raw):
            console.print(text, style=style, markup=False, highlight=False)
        console.print()
    if proposal.get("changes_card_tables"):
        console.print("Changes card table rows: accept with --reviewed-hash and this content hash.")
    if proposal.get("content_hash"):
        # Printed plainly: `kb proposals accept --reviewed-hash` takes it back.
        console.print(f"Content hash: {proposal['content_hash']}", markup=False)


def _accept_created_proposal(
    proposal: dict, *, accept: bool, yes: bool, auto_approve: bool = False
) -> None:
    _print_proposal(proposal)
    if not accept:
        return
    # The proposal exists either way: a "no" leaves it pending, not failed.
    # Auto-approve is the person's own standing yes, so it is not asked again.
    if not auto_approve and not confirmed("Accept and apply this proposal?", yes):
        return
    # Bound to the proposal this command created and just showed.
    result = _accept_created(proposal)
    _print_accepted(result, proposal["id"])


def _print_accepted(result: dict, proposal_id: str) -> None:
    for line in (
        f"Accepted proposal {result.get('proposal_id', proposal_id)}.",
        *also_added_lines(result),
    ):
        console.print(line, markup=False)


def _accept_created(proposal: dict) -> dict:
    """Accept the proposal this command staged; one auto-approve already applied is done.

    A write through the Knowledge door is applied by the owner's auto-approve
    worker within seconds, so ``--accept`` races it: the worker winning left the
    accept refused ("Proposal is accepted, not pending") and the command exiting
    1 though the page existed. An accepted proposal is the outcome asked for.
    """
    proposal_id = str(proposal["id"])
    applied = {"status": "accepted", "proposal_id": proposal_id, "applied_by": "auto-approve"}
    if proposal.get("status") == "accepted":
        return applied
    try:
        return _accept_bound(proposal_id, proposal.get("content_hash"))
    except BeakrError:
        with get_sdk() as sdk:
            current = sdk.knowledge.proposals.show(proposal_id)
        if isinstance(current, dict) and current.get("status") == "accepted":
            return applied
        raise


def _accept_bound(proposal_id: str, reviewed_hash: str | None) -> dict:
    """Accept bound to ``reviewed_hash``; a card-table proposal without one is refused (exit 2)."""
    try:
        with get_sdk() as sdk:
            return accept_reviewed(sdk, proposal_id, reviewed_hash)
    except ReviewRequired as refused:
        err_console.print(
            f"{refused} Review it with `beakr kb proposals show {proposal_id}`, then run "
            f"`beakr kb proposals accept {proposal_id} --reviewed-hash <its content hash>`.",
            markup=False,
        )
        raise typer.Exit(EXIT_USAGE) from refused


def _finish_proposal(
    proposal: dict, *, accept: bool, yes: bool, json_out: bool, auto_approve: bool = False
) -> None:
    """Show (or print as JSON) a created proposal and accept it when asked.

    ``--accept --yes`` accepts in every output mode. JSON and piped output used
    to skip the accept step entirely, so a CI job asking for ``--accept --yes``
    left the proposal pending and still exited 0. Without ``--yes`` there is no
    one to confirm in those modes, so ``--accept`` alone is refused rather than
    ignored. ``auto_approve`` (the write's reply said the owner's auto-approve
    applies it) needs no confirmation and no accept hint.
    """
    if output_mode(json_out) == "human":
        _accept_created_proposal(proposal, accept=accept, yes=yes, auto_approve=auto_approve)
        return
    accept_hint = (
        f"auto-approve applies it; confirm with beakr kb proposals show {proposal['id']}"
        if auto_approve
        else f"beakr kb proposals accept {proposal['id']}"
    )
    if accept and not yes and not auto_approve:
        machine_output(proposal, json_out=json_out, hint=accept_hint)
        err_console.print(
            "Not accepted: --accept needs --yes when output is JSON or piped. "
            f"Accept with `{accept_hint}`.",
            markup=False,
        )
        raise typer.Exit(1)
    if accept:
        # The proposal this command just created: what the caller itself submitted.
        result = _accept_created(proposal)
        # The proposal as it stands now: the create's own "pending" beside
        # accepted=true read as though the accept had not taken.
        status = (result or {}).get("status") or "accepted"
        machine_output(
            {**proposal, "status": status, "accepted": True, "accept_result": result},
            json_out=json_out,
        )
        return
    machine_output(proposal, json_out=json_out, hint=accept_hint)


# ---------------------------------------------------------------------------
# propose
# ---------------------------------------------------------------------------


@propose_app.command("create")
def propose_create(
    title: str = typer.Option(..., "--title", "-t", help="New page title."),
    sections: str | None = _page_sections_opt,
    content: str | None = typer.Option(
        None,
        "--content",
        "-c",
        help="The page as one markdown text, instead of --sections.",
    ),
    file: Path | None = typer.Option(None, "--file", "-f", help="Read --content from a file."),
    page_type: str | None = typer.Option(
        None, "--type", help="Page type (default: Beakr's choice; topic for --content)."
    ),
    summary: str = typer.Option("", "--summary", help="What the page is about, in one line."),
    rationale: str | None = typer.Option(
        None, "--rationale", help="Why this page should exist (default: the summary)."
    ),
    parent: str | None = typer.Option(None, "--parent", help="Parent page title or UUID."),
    project: str | None = _project_opt,
    mine: bool = _mine_opt,
    accept: bool = typer.Option(False, "--accept", help="Prompt to accept after creating."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation with --accept."),
    json_out: bool = typer.Option(False, "--json", "-j", help="Output raw JSON."),
) -> None:
    """Propose creating a wiki page.

    Give the page as --sections, a list of {title, body} objects, and Beakr
    writes the section markers and ids (the knowledge_base_write `new` action).
    --content alone stages one markdown text as it is; with --sections that
    carry no body, --content is the body of their one section.
    """
    section_data = normalize_stances(_load_sections_arg(sections))
    scope = _proposal_scope(project, mine=mine)
    page_content = _read_content_arg(content, file) if (content or file) else None
    if page_content is not None and section_data and not _marked_sections(section_data):
        section_data = _content_as_section(page_content, section_data)
        page_content = None
    if page_content is None:
        if not section_data:
            err_console.print(
                "Give the page as --sections [{title, body, citations?}], or --content/--file.",
                markup=False,
            )
            raise typer.Exit(EXIT_USAGE)
        proposal, auto_approve = _stage_new_page(
            title=title,
            sections=section_data,
            page_type=page_type,
            summary=summary,
            rationale=rationale or summary or f"Create the page {title}.",
            # Resolved first: the door puts a page whose parent it cannot find
            # at the root, where the older route answered 404 for a typo.
            parent=str(_resolve_page(parent, project=scope["project_id"])["id"])
            if parent
            else None,
            scope=scope["project_id"],
            json_out=json_out,
        )
        if proposal is not None:
            _finish_proposal(
                proposal,
                accept=accept,
                yes=yes,
                json_out=json_out,
                auto_approve=auto_approve,
            )
        return
    # The older shape: markdown whose <!-- sec:ID --> markers --sections annotates.
    _validate_sections_arg(page_content, section_data, require_content=True)
    body = {
        "action": "create",
        "title": title,
        "content": page_content,
        "page_type": page_type or "topic",
        "summary": summary,
        "sections": section_data,
        "parent": parent,
        "rationale": rationale,
        **scope,
    }
    proposal = _create_proposal(body)
    _finish_proposal(proposal, accept=accept, yes=yes, json_out=json_out)


def _marked_sections(sections: list[dict]) -> bool:
    """Whether ``sections`` annotate marked content (each names its marker's id)."""
    return any(isinstance(section, dict) and section.get("id") for section in sections)


def _content_as_section(content: str, sections: list[dict]) -> list[dict]:
    """``--content`` as the body of the one ``--sections`` entry that has none.

    So ``--content "... {{conversation:x}}" --sections '[{"title": ..., "citations":
    [...]}]'`` stages a one-section page without the caller writing a marker.
    Content that already has markers, or several sections, is refused here
    with one message rather than staged as a guess.
    """
    if SECTION_MARKER_RE.search(content):
        _usage_error(
            "--content has <!-- sec:ID --> markers, so each --sections entry needs its id. "
            "Or give the page as --sections [{title, body}] alone and Beakr writes the markers."
        )
    if len(sections) != 1 or not isinstance(sections[0], dict) or sections[0].get("body"):
        _usage_error(
            "With --content, give one --sections entry without a body (its title and "
            "citations), or give the whole page as --sections [{title, body}] alone."
        )
    return [{**sections[0], "body": content}]


def _usage_error(message: str) -> None:
    err_console.print(message, markup=False)
    raise typer.Exit(EXIT_USAGE)


#: The phrase the door's reply opens its auto-approve note with: the owner's
#: setting applies the proposal, so no one should be told to accept it. Read
#: only from a server whose outcome does not say so in ``auto_approve``.
_AUTO_APPROVE_REPLY = "Auto-approve is on"


def _auto_approved(result: object, reply: str) -> bool:
    """Whether the owner's auto-approve applies what this write staged.

    ``outcome.auto_approve`` says so where the server sends it (true or false);
    an older server says it only in the reply's text.
    """
    outcome = result.get("outcome") if isinstance(result, dict) else None
    flag = outcome.get("auto_approve") if isinstance(outcome, dict) else None
    if isinstance(flag, bool):
        return flag
    return _AUTO_APPROVE_REPLY in reply


def _staged_id(staged: object) -> bool:
    """Whether a write's reply names the proposal it staged."""
    return isinstance(staged, dict) and bool(staged.get("id"))


def _stage_new_page(
    *,
    title: str,
    sections: list[dict],
    page_type: str | None,
    summary: str,
    rationale: str,
    parent: str | None,
    scope: str,
    json_out: bool,
) -> tuple[dict | None, bool]:
    """Stage a new page from its sections: the proposal as ``show`` reads it, and
    whether the owner's auto-approve applies it.

    Through the Knowledge write door (``new``), where Beakr writes the section
    markers and ids, lays a new card out as a card and checks the citations:
    a refusal is the engine's, reported once by the root error handler.

    The door's reply text is printed (on stderr when output is piped or JSON,
    so stdout stays the proposal): it says when the owner's auto-approve
    applies the proposal, and names what a reviewer should know -- citations
    still owed, a page with a matching title, the page type used in place of
    the one asked for. An auto-approved write still answers its proposal's id,
    which is read back so ``--accept`` and the content hash work as for any
    proposal. A reply with no proposal at all is printed as the door answered.
    """
    with get_sdk() as sdk:
        result = sdk.knowledge.write(
            "new",
            title=title,
            sections=sections,
            page_type=page_type,
            summary=summary or None,
            parent=parent,
            rationale=rationale,
            scope=scope,
        )
        reply = result_text(result) if isinstance(result, dict) else str(result or "")
        staged = result.get("proposal") if isinstance(result, dict) else None
        # The reply as a terminal reads it: `accept_proposal` is `beakr kb proposals accept`.
        wrote = DoorCall(
            "new", {"scope": scope}, proposal_id=str(staged["id"]) if _staged_id(staged) else None
        )
        shown = shell_acknowledgement(reply, wrote)
        if isinstance(result, dict):
            # The reply's next steps as data, from an engine that sends them.
            _, block = next_lines(result, wrote, tool="knowledge_base_write")
            shown = "\n\n".join(part for part in (shown, "\n".join(block)) if part)
        # The reply quotes what people wrote: shown, never obeyed by the terminal.
        shown = visible(shown)
        proposal = sdk.knowledge.proposals.show(str(staged["id"])) if _staged_id(staged) else None
    if proposal is None:
        if not machine_output(
            result, json_out=json_out, lines=lambda r: visible(shown).split("\n")
        ):
            console.print(shown, markup=False)
        return None, False
    if shown:
        (console if output_mode(json_out) == "human" else err_console).print(
            shown, markup=False, highlight=False
        )
    return proposal, _auto_approved(result, reply)


@propose_app.command("edit")
def propose_edit(
    page: str = typer.Argument(..., help="Page title or UUID."),
    content: str | None = typer.Option(None, "--content", "-c", help="Replacement markdown."),
    file: Path | None = typer.Option(
        None,
        "--file",
        "-f",
        help="Read replacement markdown from file.",
    ),
    patches: str | None = typer.Option(
        None,
        "--patches",
        help="Patch JSON array, or @path to a JSON file.",
    ),
    title: str | None = typer.Option(None, "--title", help="Optional new title."),
    summary: str = typer.Option("", "--summary", help="Proposal summary."),
    sections: str | None = _sections_opt,
    project: str | None = _project_opt,
    mine: bool = _mine_opt,
    accept: bool = typer.Option(False, "--accept", help="Prompt to accept after creating."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation with --accept."),
    json_out: bool = typer.Option(False, "--json", "-j", help="Output raw JSON."),
) -> None:
    """Propose editing a wiki page."""
    if patches and (content or file):
        err_console.print("Use either --patches or --content/--file, not both.")
        raise typer.Exit(1)
    section_data = normalize_stances(_load_sections_arg(sections))
    body = {
        "action": "edit",
        "page": page,
        "title": title,
        "summary": summary,
        "sections": section_data,
        **_proposal_scope(project, mine=mine),
    }
    if patches:
        _validate_sections_arg(None, section_data, require_content=False)
        body["patches"] = _load_json_arg(patches)
    else:
        page_content = _read_content_arg(content, file)
        _validate_sections_arg(page_content, section_data, require_content=True)
        body["content"] = page_content
    proposal = _create_proposal(body)
    _finish_proposal(proposal, accept=accept, yes=yes, json_out=json_out)


@propose_app.command("replace")
def propose_replace(
    find: str = typer.Option(..., "--find", help="Text or regex to find."),
    replace: str = typer.Option("", "--replace", help="Replacement text."),
    regex: bool = typer.Option(False, "--regex", help="Treat --find as regex."),
    summary: str = typer.Option("", "--summary", help="Proposal summary."),
    project: str | None = _project_opt,
    mine: bool = _mine_opt,
    accept: bool = typer.Option(False, "--accept", help="Prompt to accept after creating."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation with --accept."),
    json_out: bool = typer.Option(False, "--json", "-j", help="Output raw JSON."),
) -> None:
    """Propose find/replace across pages in a scope."""
    body = {
        "action": "find_replace",
        "replacements": [{"find": find, "replace": replace, "regex": regex}],
        "summary": summary,
        **_proposal_scope(project, mine=mine),
    }
    proposal = _create_proposal(body)
    _finish_proposal(proposal, accept=accept, yes=yes, json_out=json_out)


@propose_app.command("move")
def propose_move(
    page: str = typer.Argument(..., help="Page title or UUID."),
    title: str | None = typer.Option(None, "--title", help="Optional new title."),
    parent: str | None = typer.Option(None, "--parent", help="Optional new parent."),
    summary: str = typer.Option("", "--summary", help="Proposal summary."),
    project: str | None = _project_opt,
    mine: bool = _mine_opt,
    accept: bool = typer.Option(False, "--accept", help="Prompt to accept after creating."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation with --accept."),
    json_out: bool = typer.Option(False, "--json", "-j", help="Output raw JSON."),
) -> None:
    """Propose moving or renaming a wiki page."""
    body = {
        "action": "mv",
        "page": page,
        "title": title,
        "parent": parent,
        "summary": summary,
        **_proposal_scope(project, mine=mine),
    }
    proposal = _create_proposal(body)
    _finish_proposal(proposal, accept=accept, yes=yes, json_out=json_out)


@propose_app.command("archive")
def propose_archive(
    page: str = typer.Argument(..., help="Page title or UUID."),
    include_children: bool = typer.Option(True, "--children/--no-children"),
    summary: str = typer.Option("", "--summary", help="Proposal summary."),
    project: str | None = _project_opt,
    mine: bool = _mine_opt,
    accept: bool = typer.Option(False, "--accept", help="Prompt to accept after creating."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation with --accept."),
    json_out: bool = typer.Option(False, "--json", "-j", help="Output raw JSON."),
) -> None:
    """Propose archiving a wiki page."""
    body = {
        "action": "archive",
        "page": page,
        "include_children": include_children,
        "summary": summary,
        **_proposal_scope(project, mine=mine),
    }
    proposal = _create_proposal(body)
    _finish_proposal(proposal, accept=accept, yes=yes, json_out=json_out)


# ---------------------------------------------------------------------------
# proposals
# ---------------------------------------------------------------------------


# `ls` is the spec's listing verb (W7 item 2: `beakr <resource> ls|show|create|edit|rm`).
# `list` stays registered, hidden, so scripts written against the earlier name keep
# working; tests/test_cli_command_grammar.py fails if a visible `list` returns.
@proposals_app.command("ls")
@proposals_app.command("list", hidden=True, deprecated=True)
def proposals_list(
    status_filter: str = typer.Option(
        "pending",
        "--status",
        help="pending, accepted, dismissed, superseded or resolved.",
    ),
    limit: int = typer.Option(50, "--limit", "-n", min=1, max=200, help="Proposals a page."),
    cursor: str | None = typer.Option(
        None, "--cursor", help="The next page: the cursor a previous listing printed."
    ),
    by: str | None = author.by_opt,
    via: str | None = author.via_opt,
    session: str | None = author.session_opt,
    run: str | None = author.run_opt,
    parent_session: str | None = author.parent_session_opt,
    kind: str | None = author.kind_opt,
    accepted_by: str | None = author.accepted_by_opt,
    since: str | None = author.since_opt,
    until: str | None = author.until_opt,
    offset: int | None = typer.Option(
        None,
        "--offset",
        min=0,
        help="The first proposal to return (a cut filtered reply names it).",
    ),
    project: str | None = _project_opt,
    mine: bool = _mine_opt,
    json_out: bool = typer.Option(False, "--json", "-j", help="Output raw JSON."),
) -> None:
    """List wiki proposals, one page at a time (--cursor continues).

    --by, --via, --session, --run, --parent-session, --kind, --accepted-by,
    --since and --until keep the proposals a person filed or an agent filed
    them through (--since and --until bound when it was filed; --accepted-by
    lists accepted ones). The filtered listing is the Knowledge door's
    `proposals`: it opens with the filters applied, and a cut one names the
    --offset that continues it. To see sessions rather than proposals, use
    `beakr kb log --view sessions`.

    What did Sarah's agents propose this week?

    beakr kb proposals ls --by sarah --kind agent --since 7d

    What did this conversation propose?

    beakr kb proposals ls --session current

    What did a swarm's workers propose? (run by the agent that started them)

    beakr kb proposals ls --parent-session current
    """
    filters = _history_filters(
        by=by,
        via=via,
        session=session,
        run=run,
        parent_session=parent_session,
        kind=kind,
        accepted_by=accepted_by,
        since=since,
        until=until,
        offset=offset,
    )
    if filters:
        if cursor:
            err_console.print(
                "--cursor pages the unfiltered listing; a filtered one continues with --offset."
            )
            raise typer.Exit(EXIT_USAGE)
        # The list route takes no author filter; the door's `proposals` does.
        _door_print(
            "proposals",
            scope=_proposal_filter_scope(project, mine=mine).get("project_id"),
            json_out=json_out,
            status=status_filter,
            limit=limit,
            **filters,
        )
        return
    params: dict = {
        "status": status_filter,
        "limit": limit,
        "cursor": cursor,
        **_proposal_filter_scope(project, mine=mine),
    }
    with get_sdk() as sdk:
        # The list route pages with a cursor; proposals.list returns one page's
        # rows only, so the envelope is read here to say where the next page is.
        page = sdk.request(
            "GET",
            "/v1/knowledge/wiki/proposals",
            params={key: value for key, value in params.items() if value is not None},
        )
    proposals = page_rows(page)
    has_more = isinstance(page, dict) and page.get("has_more")
    next_cursor = page.get("next_cursor") if has_more else None
    more = f"beakr kb proposals ls --cursor {next_cursor}" if next_cursor else None
    if machine_output(proposals, json_out=json_out, lines=_proposal_lines, hint=more):
        if more and output_mode(json_out) == "json":
            err_console.print(
                f"More proposals: {more}", highlight=False, soft_wrap=True, markup=False
            )
        return
    rows = [
        [
            _short_id(p),
            p.get("proposal_type", ""),
            p.get("status", ""),
            p.get("page_title", "")[:32],
            p.get("summary", "")[:48],
            _filer(p)[:32],
        ]
        for p in proposals
    ]
    print_table(
        ["ID", "Type", "Status", "Page", "Summary", "Filed by"], rows, title="Wiki Proposals"
    )
    if more:
        err_console.print(f"More proposals: {more}", highlight=False, soft_wrap=True, markup=False)


def _short_id(proposal: dict) -> str:
    """The start of the id: `kb proposals show|accept|dismiss` take it when it names one."""
    return str(proposal.get("id") or "")[:8]


def _filer(proposal: dict) -> str:
    """Who filed it, without the "filed by" lead: ``Dana Reyes via claude-code/2.1``."""
    filed_by = proposal.get("filed_by")
    text = filed_by.get("text") if isinstance(filed_by, dict) else None
    if not isinstance(text, str):
        return ""
    return text.strip().removeprefix("filed by ")


def _proposal_lines(proposals: list[dict]) -> list[str]:
    """``id<TAB>type=..<TAB>status=..<TAB>page=..<TAB>filed_by=..<TAB>summary`` per proposal."""
    lines = []
    for p in proposals:
        columns = [str(p.get("id") or "")]
        for key, name in (("proposal_type", "type"), ("status", "status"), ("page_title", "page")):
            if p.get(key):
                columns.append(f"{name}={cell(p[key])}")
        if _filer(p):
            columns.append(f"filed_by={cell(_filer(p))}")
        if p.get("summary"):
            columns.append(cell(p["summary"], width=200))
        lines.append("\t".join(columns))
    return lines


@proposals_app.command("show")
def proposals_show(
    proposal_id: str = typer.Argument(
        ..., help="Proposal id, or the start of it as `proposals ls` prints it."
    ),
    project: str | None = typer.Option(
        None,
        "--project",
        "-P",
        "--scope",
        "-s",
        help="Only if the proposal is in this project (id, slug or name).",
        callback=project_ref_callback,
    ),
    raw: bool = typer.Option(
        False,
        "--raw",
        help="Page text as it is stored, with its section markers and {{citation}} tokens, and "
        "every citation.",
    ),
    json_out: bool = typer.Option(False, "--json", "-j", help="Output raw JSON."),
) -> None:
    """Show one wiki proposal: its change as a diff, and the content hash to accept it with.

    Page text reads as a page read prints it: no section markers, and each
    citation as the title of what it cites, in parentheses. --raw prints the
    stored text; --json the whole proposal.
    """
    with get_sdk() as sdk:
        proposal_id = resolve_proposal_id(sdk, proposal_id)
        proposal = sdk.knowledge.proposals.show(proposal_id)
    if project and proposal.get("project_id") and str(proposal["project_id"]) != project:
        raise NotFoundError(f"Proposal {proposal_id} is not in project {project}.")
    if machine_output(
        proposal, json_out=json_out, lines=lambda p: _proposal_show_lines(p, raw=raw)
    ):
        return
    _print_proposal(proposal, with_payload=True, raw=raw)


def _proposal_show_lines(proposal: dict, *, raw: bool = False) -> list[str]:
    """The proposal for an agent: its summary line, the payload as read, the hash last."""
    lines = _proposal_lines([proposal])
    payload = proposal.get("payload")
    if isinstance(payload, dict):
        shown = payload if raw else reviewed_payload(proposal)
        lines += ["", *(text for text, _style in payload_lines(shown, raw=raw))]
    if proposal.get("content_hash"):
        lines += ["", f"content_hash={proposal['content_hash']}"]
    return lines


@proposals_app.command("accept")
def proposals_accept(
    proposal_id: str = typer.Argument(
        ..., help="Proposal id, or the start of it as `proposals ls` prints it."
    ),
    reviewed_hash: str | None = typer.Option(
        None,
        "--reviewed-hash",
        help="The content hash `beakr kb proposals show` printed for the proposal you reviewed.",
    ),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation."),
    json_out: bool = typer.Option(False, "--json", "-j", help="Output raw JSON."),
) -> None:
    """Accept and apply a wiki proposal, bound to the read you reviewed.

    Pass --reviewed-hash from `beakr kb proposals show`, or run this at a terminal
    without --yes to review the proposal here and confirm it. A proposal that
    changes card table rows is not accepted any other way.
    """
    try:
        given = checked_hash(reviewed_hash)
    except ValueError as exc:
        err_console.print(
            f"{exc} Copy it from `beakr kb proposals show {proposal_id}`.", markup=False
        )
        raise typer.Exit(EXIT_USAGE) from exc
    with get_sdk() as sdk:
        proposal_id = resolve_proposal_id(sdk, proposal_id, pending_only=True)
    if given is None and not yes and output_mode(json_out) == "human" and is_interactive():
        # Review here: show the proposal and bind the accept to exactly this read.
        with get_sdk() as sdk:
            proposal = sdk.knowledge.proposals.show(proposal_id) or {}
        _print_proposal(proposal, with_payload=True)
        if not confirmed("Accept and apply this proposal?", False):
            raise typer.Exit(EXIT_ERROR)
        given = proposal.get("content_hash")
    elif given is None:
        # A reviewed hash is the confirmation: it names the exact read that was
        # reviewed, and the server refuses it if the proposal has changed since.
        confirm_or_require_yes(f"Accept and apply proposal {proposal_id}?", yes)
    result = _accept_bound(proposal_id, given)
    if not machine_output(result, json_out=json_out):
        _print_accepted(result, proposal_id)


@proposals_app.command("dismiss")
def proposals_dismiss(
    proposal_id: str = typer.Argument(
        ..., help="Proposal id, or the start of it as `proposals ls` prints it."
    ),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation."),
    json_out: bool = typer.Option(False, "--json", "-j", help="Output raw JSON."),
) -> None:
    """Dismiss a wiki proposal."""
    with get_sdk() as sdk:
        proposal_id = resolve_proposal_id(sdk, proposal_id, pending_only=True)
    confirm_or_require_yes(f"Dismiss proposal {proposal_id}?", yes)
    with get_sdk() as sdk:
        result = sdk.knowledge.proposals.dismiss(proposal_id)
    if not machine_output(result, json_out=json_out):
        console.print(f"Dismissed proposal {result.get('proposal_id', proposal_id)}.", markup=False)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _title_key(text: str) -> str:
    """A title compared loosely: case, spacing and punctuation ignored (a slug matches)."""
    return "-".join(re.findall(r"[^\W_]+", text.casefold()))


#: A lookup that missed: the next way of finding the page is tried. Anything else (no
#: access, a session that holds the read, a lock to confirm, the server down) is the
#: answer, raised as it came: it used to be swallowed into "Page not found".
_MISSED = (NotFoundError, ValidationError, ValueError)


def _page_by_short_id(sdk: Any, short: str, *, project: str | None, mine: bool) -> dict | None:
    """The page whose id starts with ``short``, or None. The door resolves it, under the
    caller's access, and its reply cites the page by full id."""
    scope = _project_id(project=project, mine=mine)
    reply = sdk.knowledge.command("hover", scope=scope, check=False, page=short)
    cited = re.search(
        rf"beakr-source:v1:wiki:({short}(?:-[0-9a-f]{{4}}){{3}}-[0-9a-f]{{12}})",
        json.dumps(reply.get("sources") or []),
    )
    if not cited:
        return None
    try:
        data = sdk.knowledge.pages.get(cited[1])
    except _MISSED:
        return None
    return data if _page_matches_scope(data, project=project, mine=mine) else None


def _resolve_page(
    ref: str,
    *,
    project: str | None = None,
    mine: bool = False,
) -> dict | None:
    """Resolve a page reference (title or UUID) to a page dict.

    Title resolution goes through wiki_page_title_aliases so renamed
    pages still resolve via their previous titles. A page whose title is the
    reference written another way (a slug, ``kestrel-widget``) resolves too.
    Anything else is not found, with the closest titles as suggestions: the
    search's top hit used to be returned silently, so ``kb cat "No Such Page"``
    printed an unrelated page and exited 0.

    The closest titles are the server's own when its 404 names them
    (``error.details.suggestions``, ranked under the caller's access); a
    server without that field gets them from a search.

    Only a lookup that missed (:data:`_MISSED`) moves on to the next one.
    """
    suggestions: list[str] = []
    wanted = _title_key(ref)
    scope_id = _project_id(project=project, mine=mine)
    with get_sdk() as sdk:
        pages = sdk.knowledge.pages
        # Try UUID first
        if len(ref) == 36 and "-" in ref:
            try:
                data = pages.get(ref)
                if not _page_matches_scope(data, project=project, mine=mine):
                    raise ValueError("Page is outside the requested scope.")
                return data
            except _MISSED:
                pass

        short = short_id(ref)
        if short and short != ref.strip():  # written as an id, so no title can be meant
            if found := _page_by_short_id(sdk, short, project=project, mine=mine):
                return found

        # Try exact title (resolves through alias table -- current + previous)
        server_suggestions = None
        try:
            return pages.by_title(ref, project_id=scope_id)
        except NotFoundError as exc:
            reported = exc.details.get("suggestions")
            if isinstance(reported, list):
                server_suggestions = [str(title) for title in reported if title]
        except ValidationError:
            pass

        # A bare short id, after the title: a page can be titled with 8 digits.
        if short and (found := _page_by_short_id(sdk, short, project=project, mine=mine)):
            return found

        if server_suggestions is not None:
            for title in server_suggestions:
                if wanted and _title_key(title) == wanted:
                    return pages.by_title(title, project_id=scope_id)
            suggestions = server_suggestions
            hits = []
        else:
            # An older server names no suggestions: search for them.
            try:
                hits = page_rows(pages.search(ref, project_id=scope_id, limit=5))
            except _MISSED:
                hits = []
        for hit in hits:
            title = str(hit.get("title") or "")
            if title and title not in suggestions:
                suggestions.append(title)
            if wanted and _title_key(title) == wanted and hit.get("id"):
                data = pages.get(hit["id"])
                if _page_matches_scope(data, project=project, mine=mine):
                    return data

    # Not found (exit 4), the code every other missing object gets.
    if rows := row_addresses(ref):
        raise NotFoundError(
            f"Page not found: {ref}",
            fix=f"To open a search result by its address: `beakr kb cat --row {','.join(rows)}`.",
        )
    if suggestions:
        raise NotFoundError(
            f"Page not found: {ref}",
            fix="Close matches: " + ", ".join(f'"{title}"' for title in suggestions[:5]),
        )
    raise NotFoundError(f"Page not found: {ref}", fix="List pages with `beakr kb ls`.")


def _page_matches_scope(
    page: dict,
    *,
    project: str | None = None,
    mine: bool = False,
) -> bool:
    """Validate page IDs resolved directly still belong to the requested scope."""
    params = _scope_params(project=project, mine=mine)
    project_id = params.get("project_id")
    if project_id and str(page.get("project_id") or "") != str(project_id):
        return False
    return True
