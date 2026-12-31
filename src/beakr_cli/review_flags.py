"""What ``review_options`` and ``resolve_review`` print, and how an option is chosen.

A review flag (a ``review`` proposal) marks a page section where Knowledge found a
concern it could not settle. ``review_options`` reads the flag
(``GET .../conflict``) and Beakr's drafted resolutions (``POST .../resolutions``)
and prints each option with what it changes; ``resolve_review`` applies one. An
option is applied by the route that fits it: a card-table option (it carries a
``row_operation``) with ``POST .../resolve-rows``, any other as a section rewrite
with ``POST .../resolve``. Both are pinned to the revision the options were
drafted against.

A flag an interview asked about carries its answers (``interview_answers`` on
the proposal read): ``review_options`` prints each one (who, when, their words,
decisive or not, the option it points to, the transcript file it quotes), one
line when the decisive answers agree or disagree, and, for a flag Beakr already
resolved from a person's own answer, what was applied and whose answer it was.
``resolve_review`` says when the row or section it left now cites an answer.

The ``beakr-cli`` stdio server and ``beakr kb review`` print the same text from
their own copy (``beakr_cli/review_flags.py``). Like ``render``, this module
imports nothing from ``beakr``.
"""

from __future__ import annotations

from typing import Any

#: How much of an option's new section text is shown when it has no targeted edits.
_BODY_CHARS = 1200
#: How much of one targeted edit's old or new text is shown.
_EDIT_CHARS = 300
#: How much of one interview answer's words is shown.
_ANSWER_CHARS = 220
#: Interview answers listed at most (the newest).
_ANSWERS_LISTED = 8
#: The outcomes that answer a review by one of its ``choices``.
CHOICES = (
    "newer_replaced",
    "newer_wrong",
    "first_right",
    "second_right",
    "third_right",
    "fourth_right",
    "fifth_right",
    "sixth_right",
    "both_right",
)


def _short(value: Any, width: int) -> str:
    text = str(value or "").strip()
    return text if len(text) <= width else text[: width - 3].rstrip() + "..."


def is_row_option(option: dict[str, Any]) -> bool:
    """Whether the option is a row operation on a card table (applied with resolve-rows)."""
    return isinstance(option.get("row_operation"), dict)


def find_option(options: list[dict[str, Any]], option_id: str) -> dict[str, Any] | None:
    """The drafted option by its id (A, B, ...) or its 1-based number, else None."""
    wanted = str(option_id or "").strip()
    for option in options:
        if str(option.get("id") or "").strip().casefold() == wanted.casefold():
            return option
    if wanted.isdigit() and 1 <= int(wanted) <= len(options):
        return options[int(wanted) - 1]
    return None


def _row_lines(option: dict[str, Any]) -> list[str]:
    operation = option.get("row_operation") or {}
    lines = [
        f"   Row change: {operation.get('kind')} on {operation.get('table')} "
        f"(rows {', '.join(operation.get('row_ids') or []) or 'new'})"
    ]
    row = operation.get("row")
    if isinstance(row, dict):
        cells = ", ".join(f"{key}={value}" for key, value in row.items() if key != "evidence")
        if cells:
            lines.append(f"   New row: {_short(cells, _EDIT_CHARS)}")
    if operation.get("reason"):
        lines.append(f"   Reason: {_short(operation['reason'], _EDIT_CHARS)}")
    for change in option.get("table_changes") or []:
        lines.extend(_rows_changed(change))
    return lines


def _rows_changed(change: dict[str, Any]) -> list[str]:
    """Each row one table's change deletes or adds, with its card, field, value and date."""

    def told(row: dict[str, Any]) -> str:
        when = (row.get("cells") or {}).get("when") or "undated"
        value = _short(row.get("value"), _EDIT_CHARS)
        return f"{change.get('entity')}, {row.get('field')}: {value} ({when})"

    deleted = [told(row) for row in change.get("removed") or []]
    added = [told(row) for row in change.get("added") or []]
    sources = []
    for row in change.get("changed") or []:
        before, after = told(row["before"]), told(row["after"])
        if set(row.get("changed_cells") or []) == {"evidence"}:
            sources.append(after)
        else:
            deleted.append(before)
            added.append(after)
    return [
        *(f"   Deletes: {row}" for row in deleted),
        *(f"   Adds: {row}" for row in added),
        *(f"   Changes the sources of: {row}" for row in sources),
    ]


def _change_lines(option: dict[str, Any]) -> list[str]:
    """What an option changes: its row operation, its edits, or its new section text."""
    if is_row_option(option):
        return _row_lines(option)
    edits = option.get("edits")
    if isinstance(edits, list) and edits:
        lines = []
        for edit in edits:
            lines.append(f"   - replace: {_short(edit.get('old_text'), _EDIT_CHARS)}")
            new_text = str(edit.get("new_text") or "")
            lines.append(
                f"     with:    {_short(new_text, _EDIT_CHARS)}" if new_text else "     (deleted)"
            )
        return lines
    body = _short(option.get("new_section_body"), _BODY_CHARS)
    return ["   New section text:", *(f"     {line}" for line in body.splitlines())]


def _day(value: Any) -> str:
    return str(value or "")[:10]


def answer_lines(flag: dict[str, Any] | None) -> list[str]:
    """The interview answers attached to a flag, one line each, and whether they agree.

    ``flag`` is the proposal read. Unanswered questions are left out. Each line:
    who, when, their own words (else Beakr's summary of them), decisive or not,
    the option the answer points to, and the transcript file that holds it
    (``read_file`` opens it by that id).
    """
    answers = [a for a in (flag or {}).get("interview_answers") or [] if a.get("answered")]
    if not answers:
        return []
    lines = ["Interview answers:"]
    for answer in answers[-_ANSWERS_LISTED:]:
        said = _short(answer.get("excerpt") or answer.get("answer"), _ANSWER_CHARS)
        parts = [
            f'- {answer.get("answered_by") or "A participant"}, {_day(answer.get("answered_at"))}: "{said}"'
        ]
        if answer.get("stale"):
            parts.append("About text that has since changed.")
        else:
            parts.append("Decisive." if answer.get("decisive") else "Not decisive.")
            option = answer.get("points_to_option") or answer.get("suggested_option_id")
            if option:
                parts.append(f"Points to option {option}.")
        outcome = answer.get("auto_resolution") or {}
        if outcome.get("status") == "applied":
            parts.append(f"Beakr applied option {outcome.get('option')} from this answer.")
        source = answer.get("source") or {}
        if source.get("artifact_id"):
            parts.append(
                f"Source: {source.get('reference') or 'the interview transcript'} "
                f"(file {source['artifact_id']})."
            )
        lines.append(" ".join(parts))
    if (flag or {}).get("interview_answers_note"):
        lines.append(str(flag["interview_answers_note"]))
    return lines


def decided_text(flag: dict[str, Any]) -> str:
    """A flag that is no longer open: how it was decided, and the answers it holds."""
    proposal_id = flag.get("id") or flag.get("proposal_id")
    lines = [f"Review flag {proposal_id} is {flag.get('status')}: there is nothing to resolve."]
    record = (flag.get("payload") or {}).get("resolved_by_change") or {}
    if record.get("approval") == "interview_answer":
        label = f" ({record['option_label']})" if record.get("option_label") else ""
        lines.append(
            f"Beakr applied option {record.get('option')}{label} from the interview answer of "
            f"{record.get('answered_by')} ({_day(record.get('answered_at'))}) in "
            f'"{record.get("interview_title")}".'
        )
    joined = (flag.get("payload") or {}).get("resolved_with") or {}
    if joined.get("proposal_id"):
        lines.append(f"Closed with review flag {joined['proposal_id']}, about the same dispute.")
    if closed := (flag.get("payload") or {}).get("answered_by_compile"):
        dropped = "no longer has" in str(closed.get("reason"))
        lines.append(
            "Beakr closed it while reading a new version of the file, which no longer has the other "
            "value. No person decided it."
            if dropped
            else "Beakr raised it while reading a file and answered it itself in the same read: the "
            "card says which value replaced the other. No person decided it."
        )
    lines.extend(answer_lines(flag))
    return "\n".join(lines)


def outcome_lines(
    proposal_id: Any, removes: dict[str, list[dict[str, Any]]], version: str | None = None
) -> list[str]:
    """What each outcome of a contradiction between card rows removes, with each value's date.

    ``removes`` is outcome -> the values it deletes (``wiki_conflict_told``), each told with its
    card, since a dispute can be on several; empty for a flag no outcome settles. ``version`` names
    the dispute as shown: sent without it, an answer is refused once a row was given another day.
    """
    if not any(removes.values()):
        return []
    shown = f", choices_version='{version}'" if version else ""
    lines = [
        "",
        f"Or settle it on every card with resolve_review(proposal_id='{proposal_id}', "
        f"outcome='<outcome>'{shown}), only after the user chooses:",
    ]
    for outcome, values in removes.items():
        named = dict.fromkeys(
            f"{value['page_title']}, {value['field']}: {value['value']} "
            f"({value['when'] or 'undated'})"
            for value in values
        )
        if named or outcome == "both_valid":
            lines.append(f"- {outcome} removes {'; '.join(named) or 'nothing'}")
    return lines


def choice_lines(proposal_id: Any, choices: list[dict[str, Any]], version: str | None) -> list[str]:
    """The answers a review of two values takes, each with what it does to every row.

    ``version`` names the review as shown: a card that joins it later is not changed unseen.
    """
    if not choices:
        return []
    lines = [
        "",
        f"Answer it with resolve_review(proposal_id='{proposal_id}', outcome='<outcome>', "
        f"choices_version='{version}'), only after the user chooses:",
    ]
    for choice in choices:
        right, other = choice.get("right"), choice.get("other")
        about = f": {right} is right, not {other}" if right and other else ""
        if choice["outcome"] == "both_right":
            cards = choice.get("cards") or []
            kept = [row.get("value") for card in cards for row in card.get("kept") or []]
            if len(values := list(dict.fromkeys(kept))) > 2:
                about = f": all of them are right ({', '.join(map(str, values))})"
        lines.append(f"- {choice['outcome']}{about}")
        for card in choice.get("cards") or []:
            for row in card.get("ended") or []:
                last = f"now {row['when']}" if row.get("when") else "end_date is its last day"
                lines.append(f"   Ends: {_card_row(card, row, 'when_before')}, {last}")
            for row in card.get("removed") or []:
                lines.append(f"   Deletes: {_card_row(card, row, 'when')}")
        if choice.get("needs_date"):
            lines.append(
                f"   Needs end_date, from {choice.get('end_date_from')} to "
                f"{choice.get('end_date_to')}: ask the user for it."
            )
    return lines


def _card_row(card: dict[str, Any], row: dict[str, Any], when: str) -> str:
    return (
        f"{card.get('page_title')}, {row.get('field')}: {_short(row.get('value'), _EDIT_CHARS)} "
        f"({row.get(when) or 'undated'})"
    )


def options_text(
    conflict: dict[str, Any],
    drafted: dict[str, Any],
    flag: dict[str, Any] | None = None,
    removes: dict[str, list[dict[str, Any]]] | None = None,
) -> str:
    """The flag, the interview answers on it, and its drafted options with how to apply one.

    ``removes`` is what each outcome of a contradiction between card rows deletes.
    """
    proposal_id = drafted.get("proposal_id") or conflict.get("proposal_id")
    revision = drafted.get("current_revision", conflict.get("current_revision"))
    lines = [f"Review flag {proposal_id}"]
    if conflict.get("page_title"):
        lines.append(f"Page: {conflict['page_title']}")
    section = conflict.get("section_title") or conflict.get("section_id")
    if section:
        lines.append(f"Section: {section}")
    if conflict.get("reason"):
        lines.append(f"Why flagged: {conflict['reason']}")
    if conflict.get("is_stale"):
        lines.append("The flagged text changed since it was flagged; the concern may be settled.")
    lines.append(f"Page revision: {revision}")
    answers = answer_lines(flag)
    if answers:
        lines.extend(["", *answers])
    options = drafted.get("options") or []
    if drafted.get("no_draft_reason") == "answer_with_choices":
        choices = conflict.get("choices") or []
        lines.extend(choice_lines(proposal_id, choices, conflict.get("choices_version")))
        if not choices:
            lines.append(
                "It cannot be answered here: correct the cards it names, or dismiss it. Only "
                "after the user chooses."
            )
        return "\n".join(lines)
    if not options:
        reason = drafted.get("no_draft_reason") or "no options"
        lines.append(f"No drafted options ({reason}). Resolve it with your own section text.")
        lines.extend(outcome_lines(proposal_id, removes or {}, conflict.get("choices_version")))
        return "\n".join(lines)
    lines.append("")
    for number, option in enumerate(options, start=1):
        label = option.get("label") or ""
        lines.append(f"{number}. Option {option.get('id')}: {label}".rstrip(": "))
        if option.get("summary"):
            lines.append(f"   {option['summary']}")
        lines.extend(_change_lines(option))
    lines.append("")
    lines.append(
        f"Apply one with resolve_review(proposal_id='{proposal_id}', option_id='<id>', "
        f"expected_revision={revision}), only after the user chooses it."
    )
    lines.extend(outcome_lines(proposal_id, removes or {}, conflict.get("choices_version")))
    if answers:
        lines.append(
            "Applying the option an answer points to makes the row or section it leaves cite "
            "that answer."
        )
    return "\n".join(lines)


def resolved_text(result: dict[str, Any]) -> str:
    """The answer of resolve, resolve-rows or resolve-cards, in one or a few lines."""
    proposal_id = result.get("proposal_id")
    if "updated" in result:
        updated = result.get("updated") or []
        skipped = result.get("skipped") or []
        if result.get("status") == "partly_resolved":
            head = (
                f"Changed {len(updated)} card(s) of review {proposal_id}, which is still pending "
                "for the skipped ones."
            )
        elif result.get("status") != "resolved":
            head = f"Review {proposal_id} is still pending: no card changed."
        else:
            head = f"Resolved review {proposal_id} on {len(updated)} card(s)."
        lines = [head]
        for card in updated:
            if card.get("ended") is None:
                lines.append(f"Updated: {card.get('page_title') or card.get('page_id')}")
                continue
            for row in card.get("ended") or []:
                lines.append(f"Ended: {_card_row(card, row, 'when')}")
            for row in card.get("removed") or []:
                lines.append(f"Deleted: {_card_row(card, row, 'when')}")
        for card in skipped:
            name = card.get("page_title") or card.get("page_id")
            lines.append(
                f"Skipped: {name} ({card.get('reason')})" if name else str(card.get("message"))
            )
        return "\n".join(lines)
    text = (
        f"Resolved review flag {proposal_id}: section {result.get('section_id')} changed; "
        f"the page is now at revision {result.get('new_revision')}."
    )
    cited = [a for a in result.get("cited_answers") or [] if isinstance(a, dict)]
    if cited:
        names = ", ".join(
            dict.fromkeys(str(a.get("answered_by") or "a participant") for a in cited)
        )
        files = ", ".join(
            dict.fromkeys(str(a.get("file_name")) for a in cited if a.get("file_name"))
        )
        text += f" It now cites the interview answer of {names}" + (
            f" ({files})." if files else "."
        )
    if note := result.get("note"):
        text += f" {note}"
    return text
