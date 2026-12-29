"""Why a card's row is so: what ``--why`` sends, and a server that cannot keep it.

A reason goes with its row in one write (``why``, and ``why_evidence`` when something other than
the row's own evidence gives it), or to a row already on a card by that row's address
(``add_why``). The server stores it, cites the row's evidence for it when no other is named, and
prints it beside the row on every read: none of that is done here.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from beakr_sdk import KnowledgeCommandError
from beakr_sdk.errors import ValidationError

#: What a server answers to a field or an action it does not have. It wrote nothing.
_UNKNOWN = frozenset({"unknown_argument", "unknown_action"})


def reason_fields(why: str | None, why_evidence: str | None) -> dict[str, Any]:
    """``why`` and ``why_evidence`` as the write door takes them; none when no reason is given."""
    if why is None:
        if why_evidence is not None:
            raise ValidationError("--why-evidence goes with --why.")
        return {}
    if not why.strip():
        raise ValidationError("--why is empty: give the reason, or leave it out.")
    fields: dict[str, Any] = {"why": why.strip()}
    if why_evidence is not None:
        fields["why_evidence"] = _evidence(why_evidence)
    return fields


def _evidence(given: str) -> Any:
    """A reference or ``{{key}}`` token as given, or a citation object from its JSON."""
    text = given.strip()
    if not text:
        raise ValidationError("--why-evidence is empty: leave it out to cite the row's evidence.")
    if not text.startswith("{") or text.startswith("{{"):
        return text
    try:
        return json.loads(text)
    except ValueError as exc:
        raise ValidationError(f"--why-evidence is not valid JSON: {exc}") from exc


#: How the server opens its refusal of a write whose source it could not find.
_NO_SOURCE = " needs evidence:"
_HOW_TO_CITE = "a {{key}} token or the reference a read prints (memo.pdf › p. 7)"


@contextmanager
def plain_refusals(reason_sent: bool = True) -> Iterator[None]:
    """The two refusals of a row write that the server words for a tool call, in the CLI's.

    A server that cannot keep a reason, only for a call that sent one and when the refusal names
    it; and a source it could not find. ROOT CAUSE: agents gave
    a phrase ("Ana Ruiz, on the call") as the source, and the refusal named ``citations``, which
    no command has. One then cited a quote about something else.
    """
    try:
        yield
    except KnowledgeCommandError as exc:
        if exc.code == "invalid_arguments" and _NO_SOURCE in str(exc):
            raise KnowledgeCommandError(
                _no_source(str(exc)), code=exc.code, status=exc.status, result=exc.result
            ) from exc
        if not (reason_sent and exc.code in _UNKNOWN and "why" in str(exc)):
            raise
        raise ValidationError(
            "This Beakr server cannot keep a reason with a row yet. Nothing was written.",
            code="reasons_not_supported",
            fix="Send the row without --why, or try again once the server is updated. "
            "Do not add the reason as a fact of its own.",
        ) from exc


def _no_source(said: str) -> str:
    if said.startswith("`why`"):
        return (
            "--why-evidence names no source Beakr can cite. Nothing was written. Leave it out "
            "when the row's own evidence gives the reason too; otherwise pass "
            f"{_HOW_TO_CITE}, or a citation as JSON."
        )
    return (
        "--evidence names no source Beakr can cite. Nothing was written. Pass "
        f"{_HOW_TO_CITE}. For what was said in this conversation, leave it out and pass "
        "--cite-conversation LABEL --excerpt 'the words said'."
    )


__all__ = ["plain_refusals", "reason_fields"]
