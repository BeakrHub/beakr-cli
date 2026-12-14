"""MCP server exposing Beakr knowledge base tools for Claude Code and other AI assistants."""

from __future__ import annotations

import asyncio
import json
import re
import time
from collections.abc import Collection
from pathlib import PurePosixPath
from typing import Annotated, Any, Literal

from beakr_sdk.sources import public_source as _shared_public_source
from pydantic import Field

from beakr_cli import __version__, mcp_render, request_logs, tool_surface

# Underscored: every public coroutine in this module is read as an MCP tool.
from beakr_cli.mcp_errors import call_api as _call_api
from beakr_cli.mcp_knowledge_status import knowledge_notice
from beakr_cli.mcp_render import (
    DEFAULT_SOURCE_MODE,
    SOURCE_MODE_KEY,
    SourceMode,
    organization_line,
)
from beakr_cli.mcp_tools_platform import PageLimit, _project_by_name_or_id
from beakr_cli.mcp_workspace import connected_line as _connected_line
from beakr_cli.proposal_view import held_line
from beakr_cli.source_records import with_read_call
from beakr_cli.updates import (
    CHECK_OFF,
    box_line,
    bundled_with_box,
    check_disabled,
    check_off_fix,
    detect_install,
    get_update_status,
    installed_version_on_path,
    run_upgrade,
)

_INSTRUCTIONS_TEMPLATE = (
    "Beakr is this organization's shared memory: what the team knows, decided and is "
    "working on, with the source behind every claim. It holds Knowledge (a map of cards "
    "for people, organizations, projects, decisions and events, each with dated Facts, "
    "Connections and Findings){services} Use it in both directions: read it before you "
    "answer or act on anything "
    "about the organization, and write back what you learn so the next person or agent "
    "starts from it.\n\n"
    "READ with knowledge_base, narrowest read first, and cite what you use. A fact, a "
    "count, the latest or largest, a comparison: command='rows' (every card's Facts, "
    "Connections and Findings as one table, each row with its entity, entity_type, table, "
    "field, value, When and sources; filter by page_type, entity and table; view='census' "
    "for one field across every card). An exact name, id or phrase: command='grep'. "
    "Something you can only describe: command='sections', a ranked selection of sections, "
    "not a census; each hit is Knowledge's own text with the documents it cites. Read one "
    "section with cat {page, section_id}; walk a record with links, hover and timeline "
    "(its parties, documents and events) rather than searching again. Open the "
    "source when a deciding detail is missing. "
    "For 'every X', counts and superlatives use 'rows' or 'ls' (by page_type), "
    "then inspect coverage: rows holds only what was structured, and compilation, scan and "
    "result limits can omit records. "
    "An absent row or graph link does not establish absence from the source documents. "
    "When 'next' appears, follow it; a card scan cap requires narrower searches, "
    "whereas row offset only pages rows already found. Exact wording: "
    "command='sources' {page} lists every cited passage. Each citation reads as the "
    "document and the place in it, in parentheses, naming the file by its drive path "
    "when it is known (deals/acme/memo.pdf \u203a p. 7), and each Sources "
    "line names where a document lives and every place cited in it: read_file with that "
    "path \u203a place or a file id opens the original there. A cited message, email, "
    "event or comment is dated by its own time: re-read it with {reread} (its url opens "
    "it for a person). Check a "
    "decisive value in the file; when the file and a card disagree, the file wins. In a "
    "code cell (Codex), print "
    "only the result's text and make one Knowledge call per cell. Where 'research' is "
    "available it writes one cited answer for you: use it when you want an answer "
    "composed from several sources, not for a lookup. It is quick by default (one search, "
    "within 15 seconds); quick=false takes minutes and is for questions about connected "
    "services.{integrations}{start}\n\n"
    "Projects: name a project to work in it alone. knowledge_base takes it as 'scope'; "
    "research, documents and read_file take it as 'project' (a project's name or id). Left "
    "out, a read or research covers every project you can read. When a question names a "
    "program, product, customer or person and you do not know which project holds it, call "
    "list_projects first: it lists every project with its description, the user's personal "
    "project included (project_type='personal'). Pick the project whose description names "
    "the subject.\n\n"
    "WRITE BACK with knowledge_base_write, often and without being asked. This is half "
    "of the job: Beakr knows only what is written to it, and what you worked out in this "
    "session is gone when it ends unless you save it. What to write, before you finish a "
    "task: a decision and its reason; an answer you assembled from several reads; a fact a "
    "source states that no card holds yet; who owns something; a status change; a dated "
    "event; a correction to something Knowledge has wrong; a cause you found and how it "
    "was fixed. Skip one-off chatter and personal preferences. How: find the card with "
    "knowledge_base grep or rows on the thing's name; if it exists add one row to it: "
    "add_fact {page, attribute, value, when, evidence} for what a source states, "
    "add_finding {page, date, kind, text, evidence} for what you concluded, decided or "
    "learned, add_connection {page, relation, to, evidence} for how two things relate; if "
    "it does not exist, create it with action 'new' and the most specific card type from "
    "knowledge_base command='ontology', then add its rows. Then tell the user in one line "
    "what you saved. Writing is safe: every change stages a PROPOSAL (a table sort, which "
    "changes no content, applies at once) that a person or the project's auto-approve "
    "decides. Never accept one unless the user asks to accept that specific proposal, and "
    "do not ask for approval when the write result says auto-approve is on. One that needs "
    "a person to accept is the user's to accept in Beakr, never yours. Cite this chat as a "
    "'conversation' source keyed conversation:<label> with meta.excerpt, and put "
    "{{conversation:<label>}} after the claim it supports. Cite a record in a system "
    "outside Beakr (CDD Vault, Torx) by its link, {source_type: external_record, url, "
    "title, meta: {system, record_id, excerpt}}, which Beakr never opens. Cite a source "
    "Knowledge has "
    "inline with the readable reference a read printed, in parentheses after the claim "
    "(memo.pdf \u203a p. 7, Page Title \u203a Section): Beakr stores it as that citation. "
    "Cite a web page by its url, title and the passage you quote, and a record in a "
    "system outside Beakr (an ELN entry, a registry compound, a connected item Knowledge "
    "does not hold yet) as {source_type: external_record, url, title, meta: {system, "
    "record_id, excerpt}}; Beakr never opens either link. "
    "In answers to people cite inline the same way. Never invent Beakr's internal ids."
    "{setup}\n\n"
    "Evidence: an excerpt in quotation marks is the source's own words. 'Described by "
    "Beakr:' leads Beakr's own wording (a figure, a computed value) and 'Added by a "
    "person:' a person's attribution or an outside record's words: open the source before "
    "quoting either as the source. 'at:' locates the excerpt; 'source changed since cited' "
    "means a newer version exists.\n\n"
    "Version: beakr_version says whether this server is out of date; call update_beakr "
    "only when the user asks, then they restart the client."
)


#: The two rules and the three session modes, in the engine remote MCP server's words
#: (the engine's API contract, project boundaries section 6).
BOUNDARIES_INSTRUCTIONS = (
    "Project boundaries. list_projects shows each project's boundary. Beakr enforces two "
    "rules on this session. Content out: once the session reads or writes a project whose "
    'boundary says "Touching it locks", it can write only to that project, and after two '
    "such projects it is read-only. Content in: a project that takes no content from other "
    "projects refuses writes from a session that has read another project, and one whose "
    "owners approve holds those writes for them. A write that cites or copies a locked "
    "project's content into another project is refused. A session works one of three ways: "
    "automatic (the default; the server tracks what it touches), picked (call start_session "
    "with read and write before anything else) or read everything (start_session "
    "read_everything=true: every project, locked ones included, and no writes). In a "
    "Must-pick organization start_session proposes: the person confirms at the link it "
    "returns. Only the person can widen a session. Searches "
    "that name no project skip locked projects this session has not touched; name the "
    "project to search it. session_status says where this session can still write and why. "
    "In an automatic session that already worked in another project, the first call that "
    "touches a locked project is held with a one-line warning (session_lock_confirm) and "
    'nothing is read or written: to go in, repeat the call with confirm_lock="<the project '
    'id it names>", or ask the user. '
    "When a write is refused, tell the user and start a new session (a new agent "
    "conversation) to work in the other project. "
    "A read or research naming no project covers this session's projects, less locked "
    "ones it has not touched. A call refused for naming no project "
    "(session_project_required) lists this session's projects with their descriptions: "
    "call again with the one that fits instead of answering without Beakr."
)


def instructions(hidden: Collection[str] = ()) -> str:
    """The server instructions, naming only tools this installation lists.

    ``hidden`` are the tools left out of the listing (a self-hosted installation
    serves no skills): a sentence that sends the agent to one would send it to
    a tool it cannot see.
    """
    if "skills" in hidden:
        start = " 'context' once at the start of a task for the user's profiles and memories."
        if "context" in hidden:
            start = ""
    elif "context" in hidden:
        start = " 'skills' to read a SKILL.md before following it."
    else:
        start = (
            " 'context' once at the start of a task for the user's profiles, memories "
            "and skills; 'skills' to read a SKILL.md before following it."
        )
    # A self-hosted installation without integrations leaves the tool out, and
    # so does a credential that reads no connected service (Octant R6): the
    # agent is told where else to read one, never sent to a tool it cannot see.
    if "integrations" not in hidden:
        services = ", the original files, and live access to connected services."
        reread = "the exact `integrations` call its source line gives"
        integrations = (
            " 'integrations' reads one connected service (Slack, Drive, Gmail, Jira, ...) "
            "live: command='list' for its read tools, then command='call'."
        )
    else:
        services = " and the original files."
        reread = "your client's own connector for that service, if it has one"
        if tool_surface.NOTHING_CONNECTED in hidden:
            integrations = (
                " Nothing is connected in Beakr that this credential may read, so Beakr's "
                "`integrations` tool is not listed: read Slack, Drive, Gmail and other "
                "services with your client's own connectors, if it has them. A service the "
                "person connects in Beakr later shows the tool once the agent restarts."
            )
        elif tool_surface.NO_INTEGRATIONS_SCOPE in hidden:
            # Connecting a service would not bring the tool back: no restart promise.
            integrations = (
                " This credential may not read connected services in Beakr (it lacks "
                "integrations:read), so Beakr's `integrations` tool is not listed: read "
                "Slack, Drive, Gmail and other services with your client's own connectors, "
                "if it has them."
            )
        else:
            integrations = (
                " This Beakr reads no connected service: read Slack, Drive, Gmail and other "
                "services with your client's own connectors, if it has them."
            )
    # Setting a project up, where the installation lets this credential create projects.
    setup = (
        ""
        if "create_project" in hidden
        else (
            " To set a project up, with the person's agreement: create_project, then its "
            "Knowledge profile with set_project_profile (entity types first), then "
            "upload_files and add_project_member."
        )
    )
    # The two boundary rules and the three session modes come last, as on the hosted server.
    return (
        _INSTRUCTIONS_TEMPLATE.replace("{integrations}", integrations)
        .replace("{services}", services)
        .replace("{reread}", reread)
        .replace("{start}", start)
        .replace("{setup}", setup)
        + "\n\n"
        + BOUNDARIES_INSTRUCTIONS
    )


_INSTRUCTIONS = instructions()


def _update_notice() -> str:
    """One line for the instructions when the cached check says we are behind.

    Cache only: no network while the client is waiting for ``initialize``. The
    background refresh in ``run_server`` updates the cache for the next launch.
    """
    try:
        status = get_update_status(allow_network=False)
    except Exception:
        return ""
    if not status.update_available:
        return ""
    return (
        f"\n\nUPDATE AVAILABLE: this Beakr MCP server is {status.current}; "
        f"{status.latest} is released. Tell the user once, and offer to run update_beakr."
    )


# W8.2: every tool is listed by default; BEAKR_MCP_TOOLS=eager lists the eager
# set and adds what discover_tools finds.
_NOTES = tool_surface.discovery_note() + _update_notice()
mcp = tool_surface.TieredMCPServer(
    "beakr",
    # serverInfo.version: mcp 1 filled in its own package version when a server
    # gave none; mcp 2 sends an empty string. This installation's version is
    # what a client should see.
    version=__version__,
    instructions=_INSTRUCTIONS + _NOTES,
    # Rebuilt once the installation's tools are known, before `initialize` is answered.
    instructions_for=lambda hidden: instructions(hidden) + _NOTES,
)
# Building the server configured logging (a RichHandler at INFO on stderr): keep
# httpx's request lines, with an upload's presigned URL, out of the client's log.
request_logs.quiet_request_logs()


def _format_proposal(data: dict) -> str:
    payload = data.get("payload") or {}
    from beakr_cli.proposal_accept import review_lines
    from beakr_cli.proposal_view import NEEDS_A_PERSON_LINE, decided_line, filed_by_line

    lines = [f"Proposal {data.get('id')}"]
    # Who filed it, once, at the top: each citation used to repeat it.
    filed = filed_by_line(data)
    if filed:
        lines.append(filed)
    held = held_line(data)
    if held:
        lines.append(held)
    lines.extend([f"Type: {data.get('proposal_type')}", f"Status: {data.get('status')}"])
    decided = decided_line(data)
    if decided:
        lines.append(decided)
    if data.get("page_title"):
        lines.append(f"Page: {data['page_title']}")
    if data.get("summary"):
        lines.append(f"Summary: {data['summary']}")
    rationale = payload.get("rationale") if isinstance(payload, dict) else None
    if rationale and str(rationale).strip() != str(data.get("summary") or "").strip():
        lines.append(f"Rationale: {rationale}")

    # Printed plainly: accept_proposal takes content_hash back as reviewed_hash.
    lines.extend(review_lines(data))
    if data.get("needs_person_to_accept") and data.get("status") == "pending":
        lines.append(NEEDS_A_PERSON_LINE)
    if data.get("proposal_type") == "find_replace":
        lines.append(
            f"Changes: {payload.get('total_matches', 0)} match(es) across "
            f"{payload.get('total_pages', 0)} page(s)"
        )
    elif data.get("proposal_type") == "archive":
        lines.append(f"Pages: {len(payload.get('archive_items') or [])}")
    elif data.get("proposal_type") == "mv":
        lines.append(f"Moves: {len(payload.get('reorg') or [])}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Source rendering
#
# Used only for an engine without the public answer form (``research`` below).
# The engine's source endpoints return the citation record -- excerpt, locator,
# url, doi, artifact_id, availability, and whether the source has changed since
# it was cited -- and an MCP agent holding a citation has to see where in the
# document a claim came from and how to open it.
#
# The in-product twin of this is ``_source_detail_lines`` in
# ``beakr/engines/tools/graph/wiki_tools.py``. This is deliberately NOT a copy of
# it: that surface can mint a per-caller connector handle because it runs inside
# the tool runtime with the caller's ctx, and this one cannot. The shared part is
# the contract -- what a citation is obliged to show a reader -- and it is
# restated here rather than imported because the two repositories do not share a
# package.
# ---------------------------------------------------------------------------

#: Fidelity values meaning the excerpt is the SOURCE's words rather than the
#: compiler's. Mirrors ``QUOTED_FIDELITIES`` in the engine's evidence DTOs.
_QUOTED_FIDELITIES = frozenset({"verbatim", "normalized"})

#: Evidence budget in a multi-result listing. This keeps enough surrounding
#: source text to judge the citation; page/provenance reads return the complete
#: retained 1,000-character context window.
_LIST_EXCERPT_CHARS = 600


_EXCERPT_KINDS = frozenset({"quote", *mcp_render.EXCERPT_LABELS})

#: What an engine from before ``evidence.excerpt_kind`` says about a check, which
#: no result carries on.
_CHECK_STATE_FIELDS = ("fidelity", "evidence_kind", "anchor_status", "quote_origin")


def _legacy_excerpt_kind(source: dict) -> str | None:
    """Whose words an older engine's excerpt is, or None when it is not shown.

    The engine's rule (``beakr/services/evidence/display.py``), applied here to
    the columns an engine from before ``evidence.excerpt_kind`` still sends: the
    origin decides first, then the older verdict. Such an engine marks no
    difference between a passage it retrieved and a citation nothing compared
    with a source, so text with neither column is shown as the source's. No
    stored text is hidden.
    """
    evidence = source.get("evidence") or {}
    meta = source.get("meta") or {}

    def column(name: str) -> str:
        return str(source.get(name) or evidence.get(name) or meta.get(name) or "").strip().lower()

    if column("excerpt_kind") in _EXCERPT_KINDS:
        return column("excerpt_kind")
    if "external_record" in (column("source_type"), column("type"), column("source_kind")):
        return "person"
    origin, fidelity, kind = column("quote_origin"), column("fidelity"), column("evidence_kind")
    if origin == "located":
        return "quote"
    if origin == "human" or fidelity == "human_asserted":
        return "person"
    if origin == "authored" or kind in ("description", "caption"):
        return "description"
    if fidelity in _QUOTED_FIDELITIES or not fidelity:
        return "quote"
    # A typed quote the source search did not find: usually a formatting miss,
    # so it is shown, as Beakr's wording and never in quotation marks.
    return "description"


def _excerpt_line(source: dict, *, excerpt_chars: int | None) -> str | None:
    """The recorded evidence, shown by whose words it is and with no check state.

    Only the source's own words stand in quotation marks; Beakr's wording and a
    person's attribution say who wrote them on the SAME line, so the text cannot
    be read while skipping the label.
    """
    excerpt = str(source.get("excerpt") or (source.get("meta") or {}).get("quote") or "").strip()
    kind = _legacy_excerpt_kind(source) if excerpt else None
    if kind is None:
        return None
    excerpt = " ".join(excerpt.split())
    if excerpt_chars is not None and len(excerpt) > excerpt_chars:
        excerpt = excerpt[:excerpt_chars].rstrip() + "..."
    label = mcp_render.EXCERPT_LABELS.get(kind)
    return f"{label}: {excerpt}" if label else f'"{excerpt}"'


def _context_line(source: dict, *, excerpt_chars: int | None) -> str | None:
    """The larger verified source window surrounding the exact quote."""
    evidence = source.get("evidence") or {}
    # The surrounding text is the source's: only beside the source's own words.
    if _legacy_excerpt_kind(source) != "quote":
        return None
    context = str(
        source.get("context_excerpt")
        or evidence.get("context_excerpt")
        or (source.get("meta") or {}).get("context_excerpt")
        or ""
    ).strip()
    if not context:
        return None
    context = " ".join(context.split())
    if excerpt_chars is not None and len(context) > excerpt_chars:
        context = context[:excerpt_chars].rstrip() + "..."
    return f"context: {context}"


def _source_lines(source: dict, *, indent: str, excerpt_chars: int | None) -> list[str]:
    """The evidence and access lines under one source.

    Used by ``research``; every knowledge_base command arrives already rendered by
    the engine, which owns one formatter shared with the in-product tools, so
    the four cannot describe the same citation differently -- they previously
    did, each printing its own two-field subset.
    """
    lines: list[str] = []
    meta = source.get("meta") or {}

    provider = source.get("source_provider") or meta.get("provider")
    path = source.get("display_path") or source.get("path") or meta.get("path")
    filename = source.get("filename") or source.get("file_name") or meta.get("filename")
    if not filename and path:
        filename = PurePosixPath(str(path).rstrip("/")).name
    if filename or provider:
        identity = " · ".join(str(value) for value in (filename, provider) if value)
        lines.append(f"{indent}{identity}")

    bits: list[str] = []
    if source.get("unit_kind"):
        bits.append(str(source["unit_kind"]))
    availability = str(source.get("source_availability") or "")
    if availability:
        bits.append(availability)
    if source.get("source_moved"):
        # Not the same fact as a stale anchor: the source has a newer reading
        # than the one this claim was checked against.
        bits.append("source changed since cited")
    if bits:
        lines.append(f"{indent}{' · '.join(bits)}")

    excerpt = _excerpt_line(source, excerpt_chars=excerpt_chars)
    if excerpt:
        lines.append(f"{indent}{excerpt}")
    context = _context_line(source, excerpt_chars=excerpt_chars)
    if context:
        lines.append(f"{indent}{context}")

    if source.get("locator"):
        lines.append(f"{indent}at: {source['locator']}")

    url = source.get("url") or source.get("web_view_url") or meta.get("web_view_url")
    if url:
        lines.append(f"{indent}url: {url}")
    if path:
        lines.append(f"{indent}path: {path}")
    if source.get("doi"):
        lines.append(f"{indent}doi: {source['doi']}")

    # No connector handle or artifact id here. They are Beakr implementation
    # details and this external surface has no tool that can redeem them. The
    # structured result carries an opaque source_ref plus public URL/path.
    if availability and availability != "live":
        lines.append(f"{indent}unavailable: source is {availability}")

    return lines


def _result_text(result: dict) -> str:
    """Extract the canonical human-readable rendering from an engine result."""
    blocks = result.get("content") if isinstance(result, dict) else None
    if isinstance(blocks, list):
        text_blocks = [
            str(block["text"])
            for block in blocks
            if isinstance(block, dict) and block.get("type") == "text" and block.get("text")
        ]
        if text_blocks:
            return "\n".join(text_blocks)
    return json.dumps(result, indent=2, default=str)


def _public_source(source: dict, *, citation_key: str | None = None) -> dict:
    """Keep only the public source contract; never forward backend row fields.

    The one shape the SDK, the CLI and this server share (``beakr_sdk.sources``),
    plus what a Knowledge read adds to name its citations readably: every place
    the text cites in the document (``cited_places``), the name it uses for it
    when that is not ``filename`` (``reference``), the call that re-reads a
    connected item (``retrieval``) and who wrote a cited file (``written_by``), as
    the hosted server's ``formatting.public_source`` keeps them.
    """
    item = _shared_public_source(source, citation_key=citation_key)
    _show_excerpts_by_origin(item, source)
    places = [str(place) for place in source.get("cited_places") or [] if place]
    if places:
        item["cited_places"] = places
    if source.get("reference"):
        item["reference"] = str(source["reference"])
    # Who wrote a cited file, as its upload recorded it (``SourceRecord.written_by``,
    # R11), as the hosted ``formatting.public_source`` keeps it beside ``filed_by``.
    written_by = source.get("written_by")
    if isinstance(written_by, dict) and written_by.get("text"):
        public_written: dict = {
            field: written_by[field]
            for field in ("by_agent", "text")
            if written_by.get(field) not in (None, "")
        }
        authors = [
            {key: author[key] for key in ("name", "org_member") if key in author}
            for author in written_by.get("authors") or []
            if isinstance(author, dict) and author.get("name")
        ]
        if authors:
            public_written["authors"] = authors
        item["written_by"] = public_written
    # The record a cited file was made from (``SourceRecord.origin_record``, R3), a
    # link only, as the hosted ``formatting.public_source`` keeps it.
    origin = _origin_record(source.get("origin_record"))
    if origin is not None:
        item["origin_record"] = origin
    return with_read_call(item, source)


def _origin_record(value: object) -> dict | None:
    """``{url, title?}`` when ``url`` is an http(s) link with a host and no user info."""
    import unicodedata
    from urllib.parse import urlsplit

    if not isinstance(value, dict) or not isinstance(value.get("url"), str):
        return None
    url = value["url"].strip()
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if (
        parts.scheme.lower() not in ("http", "https")
        or not parts.hostname
        or "@" in parts.netloc
        or "\\" in url
        or any(char.isspace() or unicodedata.category(char) in ("Cc", "Cf") for char in url)
    ):
        return None
    record = {"url": url}
    title = value.get("title")
    if isinstance(title, str) and title.strip():
        record["title"] = " ".join(title.split())
    return record


def _show_excerpts_by_origin(item: dict, source: dict) -> None:
    """Give ``item`` each excerpt's origin (``excerpt_kind``) and no check state.

    The engine says whose words an excerpt is and sends none it would not show;
    the shared record (``beakr_sdk.sources``) predates that field and keeps the
    older state columns instead. So the kind is carried over here, worked out by
    the same rule for an engine that does not state it, and the state columns
    are dropped: a result says where text came from, never whether it was
    checked.
    """
    evidence = item.get("evidence")
    if isinstance(evidence, dict):
        kind = _legacy_excerpt_kind(source) if evidence.get("excerpt") else None
        for name in _CHECK_STATE_FIELDS:
            evidence.pop(name, None)
        if kind is None:
            evidence.pop("excerpt", None)
        else:
            evidence["excerpt_kind"] = kind
        if not evidence:
            del item["evidence"]
    raw = [e for e in source.get("excerpts") or [] if isinstance(e, dict) and e.get("text")]
    kept = item.get("excerpts")
    if isinstance(kept, list) and len(kept) == len(raw):
        for shown, excerpt in zip(kept, raw, strict=True):
            kind = str(excerpt.get("excerpt_kind") or "").strip().lower()
            if not kind and excerpt.get("authored") is True:
                kind = "description"
            if kind in mcp_render.EXCERPT_LABELS:
                shown["excerpt_kind"] = kind


def _wiki_result(result: dict) -> dict:
    """Return canonical text plus the engine's sanitized structured sources."""
    outcome = result.get("outcome") if isinstance(result.get("outcome"), dict) else {}
    return {
        "content": _result_text(result),
        "sources": [
            _public_source(source)
            for source in result.get("sources", [])
            if isinstance(source, dict)
        ],
        "status": outcome.get("status", "ok"),
        **({"error_code": outcome["error_code"]} if outcome.get("error_code") else {}),
        # A read's coverage and next-step hints, as the engine sent them
        # (beakr/engines/tools/graph/kb_result_coverage.py in beakr-engine).
        **({"coverage": result["coverage"]} if isinstance(result.get("coverage"), dict) else {}),
        # A staged write's id, content hash and filer, so the caller can accept it.
        **(
            {"proposal": dict(result["proposal"])}
            if isinstance(result.get("proposal"), dict)
            else {}
        ),
        # Whether a staged write waits for review, is applied by auto-approve, or
        # needs a person (pending | auto_apply_queued | needs_person).
        **({"approval_state": state} if (state := _approval_state(result)) else {}),
        # Held by the project's cross-project guard: a normal outcome, not an error.
        **({"held_for_approval": held} if (held := held_line(result)) else {}),
        # Older compact API responses report truncation only through next.
        "next": list(result.get("next") or []),
    }


def _approval_state(result: dict) -> str | None:
    """A write reply's ``approval_state``, wherever this engine puts it; None from older ones."""
    outcome = result.get("outcome") if isinstance(result.get("outcome"), dict) else {}
    proposal = result.get("proposal") if isinstance(result.get("proposal"), dict) else {}
    for holder in (result, outcome, proposal):
        state = holder.get("approval_state")
        if isinstance(state, str) and state.strip():
            return state.strip()
    return None


#: A span token's passage suffix: ``artifact:<version>-u3`` is passage 3 of the
#: document ``artifact:<version>``.
_SPAN_SUFFIX = re.compile(r"-u\d+$")


def _research_document(key: str, source: dict) -> str:
    """What makes two cited passages the same document in a research answer."""
    meta = source.get("meta") or {}
    for name in ("artifact_id", "file_id", "artifact_version_id"):
        value = source.get(name) or meta.get(name) or (source.get("location") or {}).get(name)
        if value:
            return f"{name}:{value}"
    return _SPAN_SUFFIX.sub("", key)


#: Appended wherever sources are listed.
_SOURCE_NOTE = (
    "\nCite with the readable reference in parentheses (memo.pdf \u203a p. 7); a Knowledge "
    "write accepts it as reference, or the source_ref above. Open the document "
    "(read_file, or its url) before quoting it or resting a conclusion on it."
)
#: The note under an older engine's answer, whose Sources list still names tokens.
_TOKEN_SOURCE_NOTE = (
    "\nCite with the {{token}}. An excerpt in quotation marks is the source's own words; "
    "'Described by Beakr:' and 'Added by a person:' lead text that is not. "
    "Open the url before quoting it, or before resting a conclusion on it."
)


# ---------------------------------------------------------------------------
# Workspace discovery
# ---------------------------------------------------------------------------


@mcp.tool(**tool_surface.tool_kwargs("list_projects"))
async def list_projects(cursor: str = "", limit: PageLimit = 50) -> dict[str, Any]:
    """List projects in the organization, including the user's personal project.

    Pass a project's name or id as ``scope`` to any tool that takes a project:
    ``scope``, ``project`` and ``project_id`` are read as the same argument.
    One page at a time (SPEC-488); the hosted server answers the same shape.

    Args:
        cursor: The next_cursor from the previous page's coverage.
        limit: Projects per page (1-50).
    """
    from beakr_cli import scope_session
    from beakr_cli.mcp_tools_platform import (
        _bounded_limit,
        _cursor,
        _noted,
        _page_of,
        _page_result,
    )

    session = scope_session.ACTIVE
    held = session is not None and session.state is not None
    if (
        held
        and session is not None
        and not scope_session.automatic(session.session)
        and not scope_session.reads_everything(session.session)
    ):
        # A picked session reaches only the projects chosen for it; listing the
        # organization's projects is not open to its token.
        return await _session_projects_result()
    page_size, reduced = _bounded_limit(limit)
    page = await _call_api(
        lambda sdk: sdk.api.projects.list_projects(
            cursor=_cursor(cursor), limit=page_size, include_knowledge=True
        )
    )
    rows, has_more, next_cursor = _page_of(page, "data", "projects")
    lines = []
    for p in rows[:50]:
        name = p.get("name", "Untitled")
        pid = p.get("id", "")
        project_type = p.get("project_type", "standard")
        desc = p.get("description", "") or ""
        lines.append(f"- {name} ({project_type}, id: {pid}){f' -- {desc}' if desc else ''}")
        lines.extend(_boundary_lines(p))
    projects = "\n".join(lines) if lines else "No projects found."
    listed = _with_organization(await _organization_line(), projects)
    # Where the session can still write is session_status's to say, as on the hosted
    # server: list_projects answers the same text on both.
    # Which listed projects' Knowledge is still building or has failed files,
    # the same notice the hosted server appends.
    notice = knowledge_notice(rows[:50])
    return _page_result(
        _noted(f"{listed}\n\n{notice}" if notice else listed, reduced),
        tool="list_projects",
        returned=min(len(rows), 50),
        has_more=has_more,
        next_cursor=next_cursor,
    )


def _boundary_lines(project: dict[str, Any]) -> list[str]:
    """The project's boundary in plain words (``boundary.summary``), while boundaries are on."""
    boundary = project.get("boundary")
    if isinstance(boundary, dict) and boundary.get("summary"):
        return [f"  Boundary: {boundary['summary']}"]
    return []


async def _boundaries_of(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Each project's ``boundary``, read with the session's token (reading a project's
    name and metadata touches nothing). Projects it can't read are left out."""
    ids = [str(p.get("id")) for p in rows[:50] if p.get("id")]

    async def one(project_id: str) -> tuple[str, Any]:
        try:
            project = await _call_api(lambda sdk: sdk.projects.get(project_id))
        except Exception:  # noqa: BLE001 - the line is shown without its boundary
            return project_id, None
        return project_id, project.get("boundary") if isinstance(project, dict) else None

    found = await asyncio.gather(*(one(project_id) for project_id in ids))
    return {pid: boundary for pid, boundary in found if isinstance(boundary, dict)}


async def _session_projects_result() -> dict[str, Any]:
    from beakr_cli import mcp_session, scope_session
    from beakr_cli.mcp_tools_platform import _page_result

    session = scope_session.ACTIVE
    assert session is not None
    await session.refresh()
    rows = mcp_session.session_projects(session)
    boundaries = await _boundaries_of(rows)
    lines = []
    for p in rows:
        lines.append(
            f"- {p.get('name') or 'Untitled'} (id: {p.get('id')}) -- {p['session_access']}"
        )
        lines.extend(_boundary_lines({"boundary": boundaries.get(str(p.get("id")))}))
    text = (
        "This session's projects (chosen for it; session_scope shows or narrows them):\n"
        + ("\n".join(lines) if lines else "None yet.")
        + f"\nTo add a project, give the person this link: {session.picker_url}"
    )
    return _page_result(
        text, tool="list_projects", returned=len(rows), has_more=False, next_cursor=None
    )


@mcp.tool(**tool_surface.tool_kwargs("get_profile"))
async def get_profile(
    profile_type: Literal["org", "project"] | None = None,
    project_id: str = "",
) -> str | dict[str, Any]:
    """Get the knowledge profile for an org or project.

    Profiles contain goals, focus areas, core people/organizations/topics,
    and extraction guidance that shape how knowledge is organized.

    Args:
        profile_type: 'org' or 'project'. Omitted, a project's when project_id is
            given, else the org's.
        project_id: The project's id or name (list_projects), for its profile.
    """
    project_ref = (project_id or "").strip()
    profile_type = profile_type or ("project" if project_ref else "org")
    if profile_type == "project" and not project_ref:
        # Said once, in the tool's own terms. It used to read "profile_type='project'
        # requires profile_type='org' or project_id" (Y13), and a project NAME went
        # to the route as its id and came back as a UUID parser's dump.
        return {
            "status": "error",
            "error_code": "invalid_arguments",
            "message": "A project profile needs the project: pass project_id.",
            "fix": "Pass project_id (a project id or name from list_projects), or "
            "profile_type='org' for the organization's profile.",
        }
    if profile_type == "org":
        data = await _call_api(lambda sdk: sdk.profile.org())
    else:
        resolved = await _project_by_name_or_id(project_ref)
        data = await _call_api(lambda sdk: sdk.profile.project(resolved))

    return _with_organization(await _organization_line(), _profile_text(data, profile_type))


async def _organization_line() -> str:
    """Which org this server's calls act in, and what fixed it; "" when it can't be read.

    The hosted server opens get_profile and list_projects with the same line
    (``render.organization_line``): a person in several orgs could not tell
    which one an agent's calls were acting in.

    Root cause (Box 0.1.13 qualification, 17 Nov): a box serves no organization
    administration, so ``GET`` of the active org answers ``not_provided``, and
    list_projects and get_profile failed whole for a line that only says where the
    calls land. Reading it never fails the tool: without it, the line is left out.
    """

    async def read(sdk: Any) -> tuple[Any, str | None]:
        return await sdk.me.active_org(), _organization_pin(sdk)

    try:
        org, pinned_by = await _call_api(read)
    except Exception:  # noqa: BLE001 - the tool answers without the line
        return ""
    return organization_line(org if isinstance(org, dict) else {}, pinned_by=pinned_by)


def _with_organization(line: str, text: str) -> str:
    """``text``, opened with the organization line when there is one."""
    return f"{line}\n\n{text}" if line else text


def _organization_pin(sdk: Any) -> str | None:
    """What fixed the org these calls act in, or None for the person's active org.

    An API key and a Beakr device token act in the org they were issued for,
    whatever ``X-Org-Id`` says. A Clerk sign-in acts in the org set with
    ``beakr auth set-org`` (or ``BEAKR_ORG_ID``), else in the person's active
    org, which follows the web app.
    """
    credential = sdk.credential
    if credential.kind == "api_key":
        return "the API key"
    bearer = credential.tokens.access_token if credential.tokens else credential.token
    if str(bearer or "").startswith("bk_at_"):
        return "this CLI sign-in"
    if sdk.org_id:
        return "the CLI's org setting (beakr auth set-org or BEAKR_ORG_ID)"
    return None


def _profile_text(data: Any, profile_type: str) -> str:
    """A profile as text, as the hosted get_profile prints it (``formatting.profile``).

    Each list is one item per line: a goal is a sentence with commas of its own,
    so goals joined with ", " read as one run-on list (Y13).
    """
    if not data:
        return f"No {profile_type} profile found."
    # A profile saved with no name (set_project_profile asks for none) printed
    # "#  (project profile)" (sandbox, 2026-11-14): ``get`` defaulted only a
    # missing name, not an empty one.
    name = str(data.get("name") or "").strip() or "Untitled"
    lines = [f"# {name} ({profile_type} profile)"]
    if data.get("description"):
        lines.append(str(data["description"]))
    if data.get("industry"):
        lines.append(f"\nIndustry: {data['industry']}")
    for key, label in (
        ("goals", "Goals"),
        ("focus_areas", "Focus areas"),
        ("entity_types", "Entity types"),
    ):
        items = [str(item) for item in data.get(key) or [] if str(item).strip()]
        if items:
            lines.append(f"\n{label}:")
            lines.extend(f"  - {item}" for item in items)
    for key, label in (
        ("core_people", "Key people"),
        ("core_organizations", "Key organizations"),
        ("core_topics", "Key topics"),
    ):
        if data.get(key):
            lines.append(f"\n{label}:")
            for item in data[key]:
                if isinstance(item, dict):
                    detail = item.get("role") or item.get("type")
                    lines.append(f"  - {item.get('name', '')}" + (f" ({detail})" if detail else ""))
    if data.get("extraction_guidance"):
        lines.append(f"\nGuidance: {data['extraction_guidance']}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Knowledge base tools
# ---------------------------------------------------------------------------


@mcp.tool(**tool_surface.tool_kwargs("knowledge_base"))
async def knowledge_base(
    command: str,
    arguments: dict | None = None,
    scope: str | None = None,
    sources: SourceMode = DEFAULT_SOURCE_MODE,
) -> dict[str, Any]:
    """Read the knowledge base: the same commands Beakr's in-product agents use.

    Pass the command name as ``command`` and its options as a flat ``arguments``
    object. There is no ``search`` command: use ``sections`` or ``grep``.

    Start with orient: a project's map (card types, what a card holds, hubs, read
    limits); without scope, the projects you can read.

    Find pages:
      sections   {query, page_type?, limit?}  Semantic section search. START HERE.
      grep       {query, mode?, context_lines?, matches_per_page?, limit?}
                 mode: text (default, literal substring), regex, semantic, history.
      ls         {parent?, page_type?, sort_by?, limit?}  sort_by: title|updated_at|created_at.
    Read:
      cat        {page, section_id?, lines?, outline?, rev?}  Prefer section_id from a hit.
      hover      {page}  Type, summary, revision, counts. Cheap triage before cat.
    Graph:
      links      {page}  Backlinks.     references {page}  Links plus prose mentions.
      timeline   {timeline_query?, start_date?, end_date?, include_content?, include_approx?}
      rows       {table: facts|connections|findings, page_type?, entity?, to?, connected_to?,
                  attribute?, match?, query?, start_date?, end_date?, current_only?, as_of?,
                  changed_since?, change?, order_by?, descending?, group_by?, limit?,
                  offset?, include_evidence?}
                 A database over every map card's rows, each tagged with its card (entity):
                 use it first for every, how many, latest, largest and as-of questions.
                 as_of gives each card's value on a date; connected_to keeps cards linked
                 to a page; order_by amount or date sorts typed values. changed_since
                 (YYYY-MM-DD) keeps rows added, or ended or replaced, since that day
                 (change: added, ended or any), each marked with how it changed.
                 match: exact (the field name or an alias), similar (also names holding
                 its words) or meaning (default; also the closest name by meaning where
                 the rows index is on); the reply says which field it used.
                 include_evidence adds each row's cited passage (at most 50 rows).
      query      {spec}  Where enabled: structured filters, joins, groups and aggregates
                 over every card's rows when rows can't express it. spec is JSON, never
                 SQL: from, where (and/or/not), join (up to 2: same_card, target_card),
                 group_by, aggregate, order_by, limit (50, max 200), cursor, semantic.
                 current_only keeps the latest When per attribute; a connection's `to` is
                 an entity, so facts and connections join on it.
      ontology   {include_proposed?}   suggest_parent {page | title, content?}
    Trust and lineage:
      provenance {page}  Per-section citations with stance.
      blame      {page}  Paragraph-level attribution.
      sources    {page}  Sources behind a page (or pass a source/citation token as page).
    History:
      log {page?}   diff {page, rev, rev2?}   show {page, rev}
    Utility:
      orient {}  With scope: that project's orientation map. Without: the projects
                 you can read, the largest first.
      diagnostics {}   completions {prefix}   proposals {status?}
                 status: pending (default), accepted or dismissed.

    ``page`` accepts a slug, title, UUID, or wiki citation key such as ``wiki:8f3a0c21``.
    Results carry structured ``sources``, each with an opaque ``source_ref`` to reuse
    in knowledge_base_write citations.

    Args:
        command: One of the commands above.
        arguments: That command's options, e.g. {"query": "billing owner"}.
        scope: Optional project name or ID. Omit to read everything you can see.
            ``project`` and ``project_id`` are read as the same argument.
        sources: The Sources list closing the result. ``brief`` (default): one
            line per document, its path, cited places and source_ref, leaving
            out Knowledge pages the text already names. ``full``: every source
            with an excerpt, url and read_file id. ``none``: no list.
    """
    if command == "sections" and sources == "none" and "include_sources" not in (arguments or {}):
        # ``sources: "none"`` used to remove only this server's Sources list: the
        # reply still carried the door's "Documents these sections cite:" legend,
        # which took most of a search reply. The door leaves it out for
        # ``include_sources: false`` and gives the hits the room; the hosted
        # server sends the same field.
        arguments = {**(arguments or {}), "include_sources": False}
    # check=False: a refusal the door reports in ``outcome`` is shown to the agent.
    result = _wiki_result(
        await _call_api(
            lambda sdk: sdk.knowledge.relay_command(command, arguments, scope=scope, check=False)
        )
    )
    return {**result, SOURCE_MODE_KEY: sources}


@mcp.tool(**tool_surface.tool_kwargs("wiki_stats"))
async def wiki_stats(
    project: str | None = None,
) -> str:
    """Show knowledge base statistics, two counts: live pages and page-to-source citations.

    For what the pages are (card types, what a card holds, hubs, how reads
    behave at the project's size) use knowledge_base command='orient'.

    Args:
        project: Project name or ID to scope the stats. Omit for everything you can see.
            ``project_id`` and ``scope`` are read as it too (mcp_call_shaping), unlisted,
            as on the hosted server.
    """
    from beakr_cli import mcp_graph

    scoped = await _project_by_name_or_id(project)
    data = await _call_api(lambda sdk: sdk.knowledge.pages.stats(project_id=scoped))
    return mcp_graph.stats(data if isinstance(data, dict) else {})


@mcp.tool(**tool_surface.tool_kwargs("wiki_graph"))
async def wiki_graph(
    project: str | None = None,
) -> dict[str, Any]:
    """Get a summary of the knowledge base graph structure.

    The most linked-to pages (at most 30) of the scope's page count, the links
    among them and how many source documents they cite. Use knowledge_base
    command='links' on a specific page to explore its neighborhood.

    Args:
        project: Project name or ID to scope the graph. Omit for everything you can see.
            ``project_id`` and ``scope`` are read as it too, unlisted.
    """
    from beakr_cli import mcp_graph

    scoped = await _project_by_name_or_id(project)
    data = await _call_api(
        lambda sdk: sdk.knowledge.pages.graph(
            project_id=scoped, max_nodes=mcp_graph.GRAPH_MAX_NODES
        )
    )
    # The scope's page count, so the summary says how many of them it shows.
    counts = await _call_api(lambda sdk: sdk.knowledge.pages.stats(project_id=scoped))
    total = counts.get("pages") if isinstance(counts, dict) else None
    return mcp_graph.graph_result(
        data if isinstance(data, dict) else {},
        total_pages=total if isinstance(total, int) else None,
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Research
# ---------------------------------------------------------------------------


@mcp.tool(**tool_surface.tool_kwargs("documents"))
async def documents(
    command: str, arguments: dict[str, Any] | None = None, project: str | None = None
) -> dict:
    """Search original indexed text or read a document window, within a project."""
    scoped = await _project_by_name_or_id(project)
    data = await _call_api(
        lambda sdk: sdk.knowledge.documents(command, project_id=scoped, **(arguments or {}))
    )
    result: dict[str, Any] = {
        "content": data.get("content", ""),
        "sources": [
            _public_source(source, citation_key=key)
            for key, source in (data.get("sources") or {}).items()
        ],
        "status": "error" if data.get("is_error") else "ok",
    }
    # A search's documents, each a public record with its passages, already
    # projected and budgeted by the engine (as the hosted server passes them).
    if isinstance(data.get("results"), list):
        result["results"] = data["results"]
    if data.get("next"):
        result["next"] = list(data["next"])
    return result


@mcp.tool(**tool_surface.tool_kwargs("research"))
async def research(
    query: str,
    project: Annotated[
        str,
        Field(
            description="The project to research: its name or id from list_projects. Name it "
            "when you know which project holds the subject; a project's description says what "
            "it holds. Left out, research covers every project you can read (in a Beakr "
            "session, the session's projects less locked ones it has not touched). `scope` "
            "and `project_id` are read as the same argument."
        ),
    ] = "",
    quick: bool = True,
    sources: SourceMode = DEFAULT_SOURCE_MODE,
) -> dict:
    """Ask a question and get a cited answer from the organization's knowledge
    base and documents.

    Quick by default: one search of Knowledge and documents and a short cited
    answer within 15 seconds. ``quick=False`` runs the agentic researcher (up
    to 150 seconds), which also searches connected services (Slack, Drive,
    Gmail, Calendar, Jira, etc.): use it for questions about those services,
    exhaustive questions, or when a quick answer is thin or stopped early. Use
    this as the primary tool for answering questions about the organization.

    Preserve the user's question, and the project it is about, when delegating:
    pass their original wording, adding context only when needed. When the
    question names a program, product, customer or person and you do not know
    which project holds it, call list_projects first and pass the project whose
    description names it as ``project``. Do not silently restrict a broad
    concept to an exact taxonomy label. For counts, averages, all/none claims,
    inspect checked/not_checked coverage: citations support the listed evidence
    but do not establish that every qualifying record was found. Resolve material
    population gaps before presenting a result as exhaustive.

    Use this for questions like:
    - "What did we decide about X?"
    - "Who is working on Y?"
    - "What's the status of project Z?"
    - "What's on my calendar this week?" (quick=False: a connected service)
    - "Find everything related to topic W"

    Args:
        query: The question to answer.
        project: The project to research, by name or ID from list_projects. Left
            out, research covers every project you can read. ``scope`` and
            ``project_id`` are read as the same argument.
        quick: True (default) for a short cited answer within 15 seconds from
            one search of Knowledge and documents; False for the full
            researcher, which also reads connected services.
        sources: The Sources list under the answer: ``brief`` (default, one line
            per document with its source_ref), ``full`` (with excerpts, urls and
            read_file ids) or ``none``.
    """
    from beakr_cli.research_metadata import (
        attach_research_metadata,
        public_research,
        record_failed_research,
        with_cited_labels,
    )

    scoped = await _project_by_name_or_id(project)
    started = time.monotonic()
    try:
        data = await _call_api(
            lambda sdk: sdk.knowledge.research(query, project_id=scoped, quick=quick)
        )
    except (Exception, asyncio.CancelledError) as exc:
        record_failed_research(exc, time.monotonic() - started)
        raise

    data = with_cited_labels(public_research(data))

    citations = data.get("citations")
    if isinstance(citations, list) and isinstance(data.get("text"), str):
        return attach_research_metadata(
            _research_from_citations(data, citations, sources=sources), data
        )

    # An engine without the public answer form (no `text` / `citations`).
    # Format the response: replace {{key}} tokens with [N] numbered refs, one
    # number per cited DOCUMENT (the hosted server's formatting.research): two
    # passages of the same file share it, so the list never shows one file
    # twice (proof run 2026-10-13 listed it as [1] and [2]).
    answer = data.get("answer", "")
    sources = data.get("sources", {}) if isinstance(data.get("sources"), dict) else {}
    documents: list[str] = []
    tokens: dict[str, list[str]] = {}
    seen_keys: list[str] = []

    def _replace_token(m):
        key = m.group(1)
        src = sources.get(key) if isinstance(sources.get(key), dict) else {}
        document = _research_document(key, src)
        if document not in tokens:
            documents.append(document)
            tokens[document] = []
        if key not in tokens[document]:
            tokens[document].append(key)
        if key not in seen_keys:
            seen_keys.append(key)
        return f"[{documents.index(document) + 1}]"

    formatted_answer = re.sub(r"\{\{([^}]+)\}\}", _replace_token, answer)

    lines = []
    if formatted_answer:
        lines.append(formatted_answer)

    # Sources legend
    if documents:
        lines.append("\n---\nSources:")
        for index, document in enumerate(documents, 1):
            keys = tokens[document]
            src = sources.get(keys[0], {}) if isinstance(sources.get(keys[0]), dict) else {}
            source_type = src.get("type", keys[0].split(":")[0] if ":" in keys[0] else "unknown")
            # The tokens as well as the ordinal. [1] is readable prose but names
            # nothing outside this one answer, and the instructions above tell a
            # writer to reuse these keys in sections[].citations -- so the keys
            # have to survive the rendering that makes the answer readable.
            shown = " ".join(f"{{{{{key}}}}}" for key in keys)
            lines.append(f"  [{index}] {shown}  ({source_type}) {src.get('title', '')}")
            # The excerpt, by whose words it is, on the primary tool: research
            # answers read as authoritative prose, and Beakr's own wording must
            # not read as the source's.
            lines.extend(_source_lines(src, indent="      ", excerpt_chars=_LIST_EXCERPT_CHARS))
        lines.append(_TOKEN_SOURCE_NOTE)

    confidence = data.get("confidence", "")
    gaps = data.get("gaps", "")
    meta = []
    if confidence:
        meta.append(f"Confidence: {confidence}")
    if gaps:
        meta.append(f"Gaps: {gaps}")
    if meta:
        lines.append(f"\n{' | '.join(meta)}")

    return attach_research_metadata(
        {
            "content": "\n".join(lines),
            # Only the sources the answer cites, in citation order: the researcher
            # returns everything it read (69 records, ~16k tokens, for a two-citation
            # answer on the dogfood instance), which the [n] legend never shows.
            "sources": [
                _public_source(sources[key], citation_key=key)
                for key in seen_keys
                if isinstance(sources.get(key), dict)
            ],
            "confidence": confidence or None,
            "gaps": gaps or None,
        },
        data,
    )


def _sources_listing(citations: list[dict], *, mode: str = "full", named_in: str = "") -> list[str]:
    """``Sources (N documents):`` then one entry per cited document, within ``SOURCES_CHARS``.

    The hosted server's ``formatting._sources_listing``: the same Sources list a
    Knowledge read shows, keyed by document, with no citation tokens.
    """
    from beakr_cli import mcp_render

    block = mcp_render.sources_block(
        [_public_source(record) for record in citations], mode=mode, named_in=named_in
    )
    return ["\n---\n" + block] if block else []


def _research_from_citations(data: dict, citations: list, *, sources: str = "full") -> dict:
    """A research answer in the engine's public form, rendered as the hosted server does.

    The engine already shows each citation in ``text`` as its readable reference
    (``memo.pdf › p. 7``) and keeps one record per document in ``citations``
    (brief excerpts); ``next`` says how to read what it trimmed. With
    ``sources='full'``, byte for byte the hosted ``formatting.research``
    (tests/test_research_rendering.py); ``brief`` lists each document on one
    line and ``none`` lists nothing (:func:`beakr_cli.mcp_render.sources_block`).
    """
    lines = [data["text"]] if data["text"] else []
    if citations and sources != "none":
        listing = _sources_listing(citations, mode=sources, named_in=data["text"] or "")
        if listing:
            lines.extend(listing)
            lines.append(_SOURCE_NOTE)
    meta = [
        f"{label}: {data[k]}"
        for k, label in (("confidence", "Confidence"), ("gaps", "Gaps"))
        if data.get(k)
    ]
    if meta:
        lines.append("\n" + " | ".join(meta))
    return {
        "content": "\n".join(lines),
        "sources": [_public_source(record) for record in citations],
        "next": list(data.get("next") or []),
        "confidence": data.get("confidence") or None,
        "gaps": data.get("gaps") or None,
    }


# ---------------------------------------------------------------------------
# Proposal-based writes
# ---------------------------------------------------------------------------


@mcp.tool(**tool_surface.tool_kwargs("knowledge_base_write"))
async def knowledge_base_write(
    action: str,
    arguments: dict | None = None,
    scope: str | None = None,
) -> dict[str, Any]:
    """Propose a change to Knowledge. It is applied at once where auto-approve is on
    (the result says so), otherwise when a person accepts it; proposing never needs
    permission. page_type and sort_table apply at once.

    The description MCP clients receive is the shared one
    (``tool_surface.description("knowledge_base_write")``, the engine's text); this
    docstring summarises the actions for readers of this file.

    Pass the action as ``action`` and its fields as a flat ``arguments`` object.
    Every change except page_type needs ``rationale``; edits also take ``edit_note``.

      edit_section {page, section_id, new_section_body, citations?, section_meta?,
                    section_title?, after?}  PREFERRED for updating a page. Replaces one
                    section's whole body; a new section_id plus section_title adds one.
      add_fact     {page, attribute, value, evidence, when?, citations?}
                    One Facts row on a project-map card, merged into the live table.
                    attribute is named stably; value is the statement as the source
                    gives it, qualifiers included; when is when it happened or held
                    (YYYY-MM-DD, YYYY-MM, YYYY-Qn or YYYY).
      add_connection {page, relation, to, evidence, when?, citations?}
                    One Connections row; relation is a short verb phrase carrying any
                    detail; `to` is the other page's title.
      add_finding  {page, date, kind, text, evidence, about?, finding_scope?, supersedes?}
                    One dated Findings bullet. kind: result|lesson|decision|question|
                    correction. Your conclusions go here, not in Facts. evidence holds
                    the {{key}} token of each source. Each of the three takes
                    rows=[{...}, ...] to add several at once (items inherit evidence
                    and when). They are refused on a page that is not a card outside
                    a project map: use edit_section there.
      sort_table   {page, table: facts|connections, order_by}  e.g. 'attribute, when desc'.
                    Sorts the table and keeps it sorted on every later write.
      edit_rows    {page, table: facts|connections, old_rows, rows, reason?}  Edits,
                    merges or deletes rows already on a card. old_rows names each row
                    as the card shows it ({attribute, value} or {relation, to}); rows
                    replace them (empty deletes). A new row with no evidence keeps the
                    replaced rows' citations. reason is required to delete rows or to
                    drop a citation. Several at once: edits=[{old_rows, rows, reason}].
      new          {title, page_type, summary, sections, parent?, page_aliases?}
      edit         {page, patches | sections, title?}  patches: [{op, section?, content?,
                    find?, replace?, regex?, after?}]; sections replaces the whole page.
      find_replace {replacements: [{find, replace, regex?}]}  Needs scope.
      mv           {page | pages | moves, parent?, title?}   Same project only.
      archive      {page | pages, include_children?}
      merge        {page (the duplicate), canonical, merge_sections?}  Prefer over archive
                    for duplicates: links keep resolving.
      copy         {page | pages, include_children?, source_scope?}  scope = TARGET project.
      page_type    {key, label, description, when_to_use, ...}  Only if no type fits.

    ``sections`` is an ordered list of {title, body, id?, citations?, event_start?,
    event_end?, date_precision?}. Beakr writes the section markers; do not author
    them. Citation objects are {source_ref | key, stance, meta?}; stance is
    support, qualifies, or contradicts. Use a ``source_ref`` from a knowledge_base
    read, or for this conversation: {key: "conversation:<id>", source_type:
    "conversation", source_title, stance, meta: {excerpt}}.

    Args:
        action: One of the actions above.
        arguments: That action's fields.
        scope: Project name or ID the change belongs to.
    """
    return _wiki_result(
        await _call_api(
            lambda sdk: sdk.knowledge.relay_write(action, arguments, scope=scope, check=False)
        )
    )


@mcp.tool(**tool_surface.tool_kwargs("show_proposal"))
async def show_proposal(
    proposal_id: str,
    raw: Annotated[
        bool,
        Field(
            description="Also print the whole payload as JSON (page text, every citation's "
            "meta). Off: a summary of the sections and citations it changes."
        ),
    ] = False,
) -> str:
    """Show one wiki proposal before accepting or dismissing it.

    A summary by default: who filed it, its type, status and page, how it was
    decided, its content_hash, the sections it changes and one line per
    citation. ``raw=true`` appends the payload as JSON, as this tool used to.
    """
    from beakr_cli.proposal_view import proposal_summary_lines

    data = await _call_api(lambda sdk: sdk.knowledge.proposals.show(proposal_id))
    text = _format_proposal(data)
    payload = data.get("payload") if isinstance(data.get("payload"), dict) else {}
    if raw:
        return text + "\n\nPayload:\n" + json.dumps(data.get("payload", {}), indent=2)
    summary = proposal_summary_lines(payload)
    if summary:
        text += "\n" + "\n".join(summary)
    return text + "\n\nThe whole payload (page text, citation meta): show_proposal with raw=true."


@mcp.tool(**tool_surface.tool_kwargs("accept_proposal"))
async def accept_proposal(proposal_id: str, reviewed_hash: str = "") -> str | dict[str, Any]:
    """Accept and apply a wiki proposal.

    Only call this after the user explicitly asks to accept/apply this specific
    proposal. Do not create and accept a proposal in the same assistant step
    unless the user already explicitly requested that behavior. ``reviewed_hash``
    is the content_hash show_proposal printed for the proposal that was reviewed.
    """
    from beakr_cli.mcp_errors import ApiCallError
    from beakr_cli.proposal_accept import (
        CHANGED_FIX,
        CHANGED_MESSAGE,
        PROPOSAL_CHANGED,
        REVIEW_REQUIRED,
        REVIEW_REQUIRED_MESSAGE,
        ReviewRequired,
        accept_reviewed_async,
        accepted_text,
        checked_hash,
    )

    try:
        reviewed = checked_hash(reviewed_hash)
    except ValueError as exc:
        return {
            "status": "error",
            "error_code": "invalid_arguments",
            "message": str(exc),
            "fix": "Call show_proposal and pass its content_hash unchanged.",
        }
    # Bound to the caller's review: the hash is never taken from a read made here.
    try:
        result = await _call_api(lambda sdk: accept_reviewed_async(sdk, proposal_id, reviewed))
    except ReviewRequired:
        return {
            "status": "error",
            "error_code": REVIEW_REQUIRED,
            "message": REVIEW_REQUIRED_MESSAGE,
            "fix": "Call show_proposal, review it, then call accept_proposal again with its "
            "content_hash as reviewed_hash.",
        }
    except ApiCallError as exc:
        if exc.fields.get("error_code") != PROPOSAL_CHANGED:
            raise
        changed = ApiCallError(
            f"{CHANGED_MESSAGE} To fix: {CHANGED_FIX}",
            request=exc.request,
            response=exc.response,
        )
        changed.fields = {**exc.fields, "message": CHANGED_MESSAGE, "fix": CHANGED_FIX}
        raise changed from exc
    return accepted_text(result, proposal_id)


@mcp.tool(**tool_surface.tool_kwargs("dismiss_proposal"))
async def dismiss_proposal(proposal_id: str) -> str:
    """Dismiss a wiki proposal after the user asks to reject it."""
    data = await _call_api(lambda sdk: sdk.knowledge.proposals.dismiss(proposal_id))
    return f"Dismissed proposal {data.get('proposal_id', proposal_id)}."


# ---------------------------------------------------------------------------
# Review flags
# ---------------------------------------------------------------------------


@mcp.tool(**tool_surface.tool_kwargs("review_options"))
async def review_options(proposal_id: str) -> str | dict[str, Any]:
    """Show a review flag and Beakr's drafted resolutions, numbered, with what each changes.

    The calls are the hosted tool's (beakr-engine ``beakr/api/mcp_remote/tools.py``):
    the flag first, so a decided one says how instead of asking for options that no
    longer exist, then the drafts, then the flag again, since drafting may have
    matched an interview answer to the options as they are now. An engine that
    attaches no interview answers prints no answer lines.
    """
    from beakr_cli.review_flags import decided_text, options_text
    from beakr_cli.review_resolve import ResolveRefused, base_path, is_decided

    try:
        base = base_path(proposal_id)
    except ResolveRefused as refused:
        return refused.fields()
    flag = await _call_api(lambda sdk: sdk.request("GET", base)) or {}
    if is_decided(flag):
        return decided_text(flag)
    conflict = await _call_api(lambda sdk: sdk.request("GET", f"{base}/conflict"))
    drafted = await _call_api(lambda sdk: sdk.request("POST", f"{base}/resolutions"))
    flag = await _call_api(lambda sdk: sdk.request("GET", base)) or {}
    return options_text(conflict or {}, drafted or {}, flag)


@mcp.tool(**tool_surface.tool_kwargs("resolve_review"))
async def resolve_review(
    proposal_id: str,
    option_id: Annotated[
        str,
        Field(
            description="The drafted option the user chose (A, B, ... or its number as "
            "review_options printed it)."
        ),
    ] = "",
    section_body: Annotated[
        str,
        Field(
            description="Instead of an option: the flagged section's new Markdown, as the "
            "user wants it."
        ),
    ] = "",
    outcome: Annotated[
        Literal["keep_disputed", "adopt_disputing", "both_valid"] | None,
        Field(
            description="Instead of an option, for a contradiction between cards' rows: "
            "settle it on every card it lists."
        ),
    ] = None,
    expected_revision: Annotated[
        int | None,
        Field(
            description="The page revision review_options printed; required with option_id "
            "or section_body."
        ),
    ] = None,
) -> str | dict[str, Any]:
    """Resolve a review flag the way the user chose, pinned to the revision they chose against."""
    from beakr_cli.mcp_errors import ApiCallError
    from beakr_cli.review_flags import resolved_text
    from beakr_cli.review_resolve import (
        PERSON_ONLY_FIX,
        PERSON_ONLY_MESSAGE,
        ResolveRefused,
        base_path,
        checked_choice,
        option_request,
        page_changed,
        require_revision,
        section_request,
    )

    try:
        base = base_path(proposal_id)
        how = checked_choice(
            proposal_id,
            option_id=option_id,
            section_body=section_body,
            outcome=outcome,
            expected_revision=expected_revision,
        )
        if how == "outcome":
            path, body = "/resolve-cards", {"outcome": outcome}
        else:
            conflict = await _call_api(lambda sdk: sdk.request("GET", f"{base}/conflict")) or {}
            require_revision(proposal_id, conflict, expected_revision)
            if how == "section":
                path, body = section_request(conflict, section_body, expected_revision)
            else:
                drafted = (
                    await _call_api(lambda sdk: sdk.request("POST", f"{base}/resolutions")) or {}
                )
                require_revision(proposal_id, drafted, expected_revision)
                path, body = option_request(
                    proposal_id, conflict, drafted, option_id, expected_revision
                )
        result = await _call_api(lambda sdk: sdk.request("POST", base + path, json=body))
    except ResolveRefused as refused:
        return refused.fields()
    except ApiCallError as exc:
        code = exc.fields.get("error_code")
        if code == "person_review_required":
            return {
                **exc.fields,
                "status": "error",
                "message": PERSON_ONLY_MESSAGE,
                "fix": PERSON_ONLY_FIX,
            }
        if code == "conflict":
            return {**exc.fields, **page_changed(proposal_id).fields(), "error_code": code}
        raise
    return resolved_text(result or {})


# ---------------------------------------------------------------------------
# Version and self-update
# ---------------------------------------------------------------------------


@mcp.tool(**tool_surface.tool_kwargs("beakr_version"))
async def beakr_version() -> str:
    """Report this Beakr MCP server's version and whether a newer release exists.

    Call when the user asks about the Beakr version or updates, or when a Beakr
    tool behaves as if it is out of date.
    """
    import asyncio
    from datetime import timedelta

    info = detect_install()
    # Where this server's calls land, as the hosted tool says it; left out when
    # the API could not say (mcp_workspace).
    connected = await _connected_line()
    if await asyncio.to_thread(bundled_with_box, info):
        # Upgraded with the installation, so PyPI's latest release says nothing about it.
        from beakr_cli import installation_clients
        from beakr_cli.updates import self_hosted_build

        shipped = None
        if self_hosted_build():
            found = await asyncio.to_thread(installation_clients.expected)
            shipped = installation_clients.version_line(found)
        return "\n".join(filter(None, [box_line(__version__), shipped, connected]))
    status = await asyncio.to_thread(get_update_status, max_age=timedelta(hours=1))
    lines = [f"Installed: beakr-cli {status.current} ({info.method.value})"]
    if connected:
        lines.append(connected)
    if check_disabled():
        lines.append(CHECK_OFF)
    elif status.latest is None:
        lines.append("Latest release: unknown (PyPI could not be checked).")
    elif status.update_available:
        lines.append(f"Update available: {status.latest}.")
        if info.upgrade_command is not None:
            lines.append("update_beakr can install it; the user must then restart the client.")
        else:
            lines.append(info.instructions)
    else:
        lines.append(f"No newer release (latest release: {status.latest}).")
    return "\n".join(lines)


@mcp.tool(**tool_surface.tool_kwargs("update_beakr"))
async def update_beakr() -> str:
    """Upgrade beakr-cli to the latest release and refresh its installed skills.

    Only call this when the user has asked to update Beakr. It takes no arguments
    and only ever upgrades the beakr-cli package with the tool that installed it
    (uv or pipx). The running server keeps the old code: tell the user to restart
    Claude Code / Codex afterwards.
    """
    import asyncio
    from datetime import timedelta

    info = detect_install()
    if await asyncio.to_thread(bundled_with_box, info):
        return f"Update did not run. {box_line(__version__)}"
    status = await asyncio.to_thread(get_update_status, max_age=timedelta(0))
    if status.latest is None and check_disabled():
        fix = await asyncio.to_thread(check_off_fix)
        return f"Update did not run: {CHECK_OFF} {fix}"
    if status.latest is not None and not status.update_available:
        return f"No update needed: installed {status.current}, latest release {status.latest}."
    result = await asyncio.to_thread(run_upgrade, info, expected_version=status.latest)
    if not result.ok:
        tail = f"\n\n{result.output[-2000:]}" if result.output else ""
        return f"Update did not run: {result.message}{tail}"
    now = await asyncio.to_thread(installed_version_on_path)
    return (
        f"{result.message} beakr on PATH is now {now or 'unknown'} "
        f"(this server is still {status.current}). Restart Claude Code / Codex to load it."
    )


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------


def _refresh_update_cache() -> None:
    """Refresh the release cache in the background and note staleness on stderr.

    A self-hosted build also logs, on every start, the line saying which beakr-cli
    its installation's release ships when it is not this one (installation_clients).
    stderr is the MCP client's log, never the protocol stream. Failures are
    silent: an update check must never take the server down.
    """
    import sys

    from beakr_cli import installation_clients

    try:
        # A self-hosted build: the clients this installation's release ships.
        line = installation_clients.server_log_line()
    except Exception:
        line = None
    if line:
        print(line, file=sys.stderr)
    try:
        status = get_update_status()
    except Exception:
        return
    if status.update_available:
        print(
            f"beakr-cli {status.latest} is available (running {status.current}). "
            "Run `beakr update`.",
            file=sys.stderr,
        )


def run_server() -> None:
    """Start the MCP server on stdio."""
    import threading

    request_logs.quiet_request_logs()
    threading.Thread(target=_refresh_update_cache, name="beakr-update-check", daemon=True).start()
    mcp.run(transport="stdio")


# Platform tools (context, skills, conversations) live in their own module to keep
# this one focused. The names are bound here so the surface tests, which read this
# module's namespace, see the whole tool set.
from beakr_cli import mcp_tools_platform as _platform  # noqa: E402

context = _platform.context
skills = _platform.skills
conversations_search = _platform.conversations_search
import_conversation = _platform.import_conversation
org_audit_log = _platform.org_audit_log
read_file = _platform.read_file
workboard = _platform.workboard
integrations = _platform.integrations
discover_tools = _platform.discover_tools
_platform.register_platform_tools(mcp)

# Setting a project up: create it, its profile, its card types and existing cards, its
# files and its people.
from beakr_cli import mcp_tools_projects as _projects  # noqa: E402

_projects.register(mcp)

# The session's own tool (session_scope), listed only while a session is held.
from beakr_cli import mcp_session as _session  # noqa: E402

_session.register(mcp)
