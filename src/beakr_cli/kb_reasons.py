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


@contextmanager
def reasons_supported(sent: bool = True) -> Iterator[None]:
    """Say plainly that this server cannot keep a reason, when that is why it refused.

    Only for a call that ``sent`` one, and only when the refusal names it: any other unknown
    field keeps the server's own words.
    """
    try:
        yield
    except KnowledgeCommandError as exc:
        if not (sent and exc.code in _UNKNOWN and "why" in str(exc)):
            raise
        raise ValidationError(
            "This Beakr server cannot keep a reason with a row yet. Nothing was written.",
            code="reasons_not_supported",
            fix="Send the row without --why, or try again once the server is updated. "
            "Do not add the reason as a fact of its own.",
        ) from exc


__all__ = ["reason_fields", "reasons_supported"]
