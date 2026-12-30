"""A wiki proposal's payload as a person reads it at a terminal.

``beakr kb proposals show`` (and the review step of ``accept``) used to dump the
payload as indented JSON: an edit arrived as two full copies of the page with
``\\n`` escapes, and the content hash a reviewer must copy was printed above it
and scrolled away. Here a content change is a unified diff, page text is shown
as text, and every other field is a labelled line. ``--json`` still prints the
payload unchanged.
"""

from __future__ import annotations

import difflib
import json
import re
from typing import Any

#: One rendered line and its Rich style (None for plain text).
Line = tuple[str, str | None]

#: Top-level payload keys the proposal header already shows, or bookkeeping a
#: reviewer does not act on.
_HEADER_KEYS = frozenset({"type", "summary", "page_title", "group_id", "project_id"})

#: Keys rendered as part of a content change rather than as their own lines.
_CHANGE_KEYS = frozenset({"current_content", "proposed_content", "current_title", "proposed_title"})

#: Lines of unchanged text kept around each changed hunk.
_DIFF_CONTEXT = 2

_DIFF_STYLES = {"+": "green", "-": "red", "@": "cyan"}


def _label(key: str) -> str:
    return key.replace("_", " ").capitalize()


def _empty(value: Any) -> bool:
    return value is None or value == "" or value == [] or value == {}


def _is_change(item: dict[str, Any]) -> bool:
    return isinstance(item.get("current_content"), str) and isinstance(
        item.get("proposed_content"), str
    )


def _diff_lines(current: str, proposed: str, indent: str) -> list[Line]:
    lines: list[Line] = []
    diff = difflib.unified_diff(
        current.splitlines(), proposed.splitlines(), lineterm="", n=_DIFF_CONTEXT
    )
    for line in diff:
        if line.startswith(("---", "+++")):
            continue  # file headers: there are no files here
        lines.append((f"{indent}{line}", _DIFF_STYLES.get(line[:1])))
    return lines or [(f"{indent}(no text change)", "dim")]


def _change_lines(item: dict[str, Any], indent: str) -> list[Line]:
    lines: list[Line] = []
    old_title, new_title = item.get("current_title"), item.get("proposed_title")
    if new_title and new_title != old_title:
        lines.append((f"{indent}Title: {old_title} -> {new_title}", None))
    lines.append((f"{indent}Changes:", "bold"))
    lines.extend(_diff_lines(item["current_content"], item["proposed_content"], indent + "  "))
    return lines


def _text_lines(text: str, indent: str) -> list[Line]:
    return [(f"{indent}{line}", None) for line in text.splitlines()] or [(indent, None)]


def _field_lines(key: str, value: Any, indent: str) -> list[Line]:
    label = _label(key)
    if isinstance(value, dict):
        return [(f"{indent}{label}:", "bold"), *_object_lines(value, indent + "  ")]
    if isinstance(value, list):
        lines: list[Line] = [(f"{indent}{label}:", "bold")]
        for entry in value:
            if isinstance(entry, dict):
                body = _object_lines(entry, indent + "    ")
                if body:
                    first, style = body[0]
                    lines.append((f"{indent}  - {first.lstrip()}", style))
                    lines.extend(body[1:])
            else:
                lines.append((f"{indent}  - {entry}", None))
        return lines
    if isinstance(value, bool):
        return [(f"{indent}{label}: {'yes' if value else 'no'}", None)]
    text = str(value)
    if "\n" in text:
        return [(f"{indent}{label}:", "bold"), *_text_lines(text, indent + "  ")]
    return [(f"{indent}{label}: {text}", None)]


def _object_lines(
    item: dict[str, Any], indent: str, *, skip: frozenset[str] = frozenset()
) -> list[Line]:
    lines: list[Line] = []
    change = _is_change(item)
    for key, value in item.items():
        if key in skip or _empty(value) or (change and key in _CHANGE_KEYS):
            continue
        lines.extend(_field_lines(key, value, indent))
    if change:
        lines.extend(_change_lines(item, indent))
    return lines


def payload_lines(payload: dict[str, Any], *, raw: bool = False) -> list[Line]:
    """The payload's fields, a content change last as a diff, for a terminal.

    Page text is shown as a page read shows it (:func:`readable_payload`);
    ``raw`` keeps it as stored, section markers and citation tokens included.
    """
    shown = payload if raw else readable_payload(payload)
    return _object_lines(shown, "", skip=_HEADER_KEYS)


# ---------------------------------------------------------------------------
# Page text as a read shows it
# ---------------------------------------------------------------------------

#: The payload fields that hold page text as it is stored.
_PAGE_TEXT_KEYS = frozenset(
    {"content", "current_content", "proposed_content", "body", "new_section_body"}
)
_SECTION_MARKER = re.compile(r"[ \t]*<!--\s*sec:[^>\n]*-->[ \t]*\n?")
_CITATION_TOKEN = re.compile(r"\{\{([^{}\n]+)\}\}")


def _cited_titles(value: Any, titles: dict[str, str]) -> None:
    """Every citation key the payload declares, with the title of what it cites."""
    if isinstance(value, list):
        for item in value:
            _cited_titles(item, titles)
    elif isinstance(value, dict):
        key, title = value.get("key"), value.get("source_title")
        if isinstance(key, str) and isinstance(title, str) and title.strip():
            titles.setdefault(key.strip(), " ".join(title.split()))
        for item in value.values():
            _cited_titles(item, titles)


def readable_text(text: str, titles: dict[str, str]) -> str:
    """Stored page text as a page read prints it.

    A ``<!-- sec:id -->`` marker is dropped (the section's id is on its own
    line of the payload), and a ``{{key}}`` citation token reads as the
    reference a read prints: the cited source's title in parentheses where the
    payload declares it, else the key.
    """

    def cited(match: re.Match[str]) -> str:
        key = match[1].strip()
        return f"({titles.get(key, key)})"

    return _CITATION_TOKEN.sub(cited, _SECTION_MARKER.sub("", text))


def readable_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """``payload`` with its page text readable; every other field as it is.

    ``beakr kb proposals show`` printed the stored text, with its section
    markers and ``{{conversation:label}}`` tokens (sandbox run, 2026-11-14),
    where every page read prints references a reader can follow.
    """
    titles: dict[str, str] = {}
    _cited_titles(payload, titles)

    def walk(value: Any, key: str | None = None) -> Any:
        if isinstance(value, dict):
            return {name: walk(item, name) for name, item in value.items()}
        if isinstance(value, list):
            return [walk(item, key) for item in value]
        if isinstance(value, str) and key in _PAGE_TEXT_KEYS:
            return readable_text(value, titles)
        return value

    return walk(payload)


def filed_by_line(proposal: dict[str, Any]) -> str | None:
    """Who filed the proposal, e.g. ``Filed by Dana Reyes via claude-code/2.1``.

    The engine's ``filed_by.text`` names the person and the agent (else the
    client) that filed it; an engine without it gives no line.
    """
    filed_by = proposal.get("filed_by")
    text = filed_by.get("text") if isinstance(filed_by, dict) else None
    if not isinstance(text, str) or not text.strip():
        return None
    text = text.strip()
    return text[:1].upper() + text[1:]


def staged_proposal_lines(result: dict[str, Any]) -> list[str]:
    """What a write that staged a proposal adds below its text: the content hash.

    The text already names the proposal id; ``kb proposals accept --reviewed-hash``
    takes this hash back, as the MCP servers print it (``mcp_render.render``).
    """
    proposal = result.get("proposal") if isinstance(result, dict) else None
    if isinstance(proposal, dict) and proposal.get("content_hash"):
        return [f"content_hash: {proposal['content_hash']}"]
    return []


#: show_proposal's line for a proposal only a person may accept: the engine's
#: ``proposal_text.NEEDS_A_PERSON_LINE``, which the hosted server prints too.
NEEDS_A_PERSON_LINE = (
    "Needs a person to accept: this project requires a person to accept proposals. "
    "Ask the user to accept it in Beakr; an agent's accept_proposal is refused."
)


def decided_line(proposal: dict[str, Any]) -> str | None:
    """``Decided: accepted by Dana Reyes at <time>``, for a proposal already decided.

    The engine's proposal read and its repeated accept name who decided it
    (``reviewed_by_name``, a person, or None), when (``reviewed_at``) and whether
    auto-approve applied it (``auto_approved``). An engine without these fields,
    or a pending proposal, gives no line.
    """
    at = proposal.get("reviewed_at")
    by = proposal.get("reviewed_by_name")
    auto = proposal.get("auto_approved") is True
    if not (at or by or auto):
        return None
    when = f" at {at}" if at else ""
    if auto:
        return f"Decided: applied by auto-approve{when}"
    status = str(proposal.get("status") or "decided")
    who = f" by {by}" if by else ""
    return f"Decided: {status}{who}{when}"


#: A citation's quoted text in a proposal summary, before it is cut.
_QUOTE_CHARS = 160


def _short(value: Any, width: int = _QUOTE_CHARS) -> str:
    text = " ".join(str(value).split())
    return text if len(text) <= width else text[: width - 3].rstrip() + "..."


def _proposed_sections(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """The sections a payload writes: ``sections``, or the one an edit_section names."""
    sections = [item for item in payload.get("sections") or [] if isinstance(item, dict)]
    if sections:
        return sections
    if payload.get("section_id"):
        return [
            {
                "id": payload["section_id"],
                "title": payload.get("section_title"),
                "citations": payload.get("citations") or [],
            }
        ]
    return []


def _section_label(section: dict[str, Any]) -> str:
    ident, title = section.get("id"), section.get("title")
    if ident and title:
        return f"{title} ({ident})"
    return str(title or ident or "(untitled section)")


def _citation_line(citation: dict[str, Any]) -> str:
    """``- <key> · <stance> · "<quote>"``, the excerpt only when it says something else."""
    meta = citation.get("meta") if isinstance(citation.get("meta"), dict) else {}
    key = (
        citation.get("key")
        or citation.get("source_ref")
        or citation.get("reference")
        or meta.get("citation_key")
        or "source"
    )
    parts = [str(key)]
    if citation.get("source_title"):
        parts.append(_short(citation["source_title"], 80))
    if citation.get("stance"):
        parts.append(str(citation["stance"]))
    quote = meta.get("quote") or citation.get("quote")
    excerpt = meta.get("excerpt") or citation.get("excerpt")
    if quote:
        parts.append(f'"{_short(quote)}"')
    if excerpt and " ".join(str(excerpt).split()) != " ".join(str(quote or "").split()):
        parts.append(f'excerpt: "{_short(excerpt)}"')
    return "  - " + " · ".join(parts)


#: What a stored citation's ``meta`` holds beside what it says.
_FILING_META = frozenset({"section_body_hash", "filed_by", "created_by_user_id"})


def changed_rows_citations_only(data: dict[str, Any]) -> dict[str, Any]:
    """The payload without a card table's citations that this proposal leaves as they are.

    ROOT CAUSE (2026-12-30): a one-row save carries its whole table, so its summary listed
    every citation of the table. An agent took them for rows it had not asked for, and would
    not accept its own save. One is left out only when it is on the card already, word for
    word, and no changed row names it, and the summary says how many were. A section whose
    row changes are not fully known keeps them all.
    """
    payload = data.get("payload") if isinstance(data.get("payload"), dict) else {}
    if data.get("table_changes_complete") is not True:
        return payload
    changes: dict[Any, set[str]] = {}
    for change in data.get("table_changes") or []:
        if isinstance(change, dict) and change.get("complete") is True:
            named = changes.setdefault(change.get("section_id"), set())
            named.update(_citation_keys_in(change))
    on_card = {
        (item.get("section_id"), *_citation_words(item))
        for item in data.get("page_citations") or []
        if isinstance(item, dict)
    }
    sections, left_out = [], 0
    for section in _proposed_sections(payload):
        ident, cited = section.get("id"), section.get("citations") or []
        if ident in changes:
            shown = [
                item
                for item in cited
                if not isinstance(item, dict)
                or not _citation_key(item)
                or _citation_key(item) in changes[ident]
                or (ident, *_citation_words(item)) not in on_card
            ]
            left_out += len(cited) - len(shown)
            section = {**section, "citations": shown}
        sections.append(section)
    if not left_out:
        return payload
    return {**payload, "sections": sections, "citations_left_out": left_out}


def reviewed_payload(data: dict[str, Any]) -> dict[str, Any]:
    """The payload ``kb proposals show`` prints: only the citations its changed rows name.

    The page text is made readable first, since it takes each source's title from the
    citations, those left out included.
    """
    payload = data.get("payload") if isinstance(data.get("payload"), dict) else {}
    shown = changed_rows_citations_only({**data, "payload": readable_payload(payload)})
    left_out = shown.pop("citations_left_out", 0) if shown is not payload else 0
    if left_out:
        shown["citations_of_rows_this_does_not_change"] = f"{left_out}, not listed (--raw has them)"
    return shown


def _citation_key(citation: dict[str, Any]) -> Any:
    meta = citation.get("meta") if isinstance(citation.get("meta"), dict) else {}
    return citation.get("key") or meta.get("citation_key")


def _citation_words(citation: dict[str, Any]) -> tuple[str, ...]:
    """All a citation is and says, apart from who filed it and the hash of the text it is on."""
    meta = citation.get("meta") if isinstance(citation.get("meta"), dict) else {}
    kept = {name: said for name, said in meta.items() if name not in _FILING_META}
    named = ("source_type", "source_id", "source_title", "source_ref", "stance", "quote", "excerpt")
    return (
        str(_citation_key(citation) or ""),
        *(str(citation.get(name) or "") for name in named),
        json.dumps(kept, sort_keys=True, default=str),
    )


def _citation_keys_in(value: Any) -> set[str]:
    """Every ``citation_key`` named anywhere in a table's row changes."""
    if isinstance(value, dict):
        own = value.get("citation_key")
        found = {own} if isinstance(own, str) else set()
        return found.union(*(_citation_keys_in(item) for item in value.values()))
    if isinstance(value, list):
        return set().union(*(_citation_keys_in(item) for item in value))
    return set()


def proposal_summary_lines(payload: dict[str, Any]) -> list[str]:
    """What a proposal changes, without its payload: sections, then one line per citation.

    The stdio ``show_proposal`` used to append the whole payload as indented
    JSON: page text twice (current and proposed), and every conversation
    citation with the same text in ``meta.quote`` and ``meta.excerpt`` plus its
    own ``filed_by`` block. The filer is printed once, above; the payload stays
    one ``raw=true`` away.
    """
    lines: list[str] = []
    sections = _proposed_sections(payload)
    if sections:
        lines.append(f"Sections changed ({len(sections)}):")
        lines.extend(f"  - {_section_label(section)}" for section in sections)
    patches = [item for item in payload.get("patches") or [] if isinstance(item, dict)]
    if patches:
        lines.append(f"Patches ({len(patches)}):")
        for patch in patches:
            target = patch.get("section") or patch.get("find") or ""
            shown = f" {_short(target, 80)}" if target else ""
            lines.append(f"  - {patch.get('op') or 'patch'}{shown}")
    citations = [
        citation
        for section in sections
        for citation in section.get("citations") or []
        if isinstance(citation, dict)
    ]
    if not sections:
        citations = [item for item in payload.get("citations") or [] if isinstance(item, dict)]
    if citations:
        lines.append(f"Citations ({len(citations)}):")
        lines.extend(_citation_line(citation) for citation in citations)
    if left_out := payload.get("citations_left_out"):
        lines.append(
            f"Citations of rows this does not change: {left_out}, not listed (raw=true has them)."
        )
    return lines
