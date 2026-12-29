"""How a new fact stands to the card's other values of its name: ``--also-true``, ``--replaces``.

The server takes one note, ``other_values``: "also true" when the value stands beside the others,
or "replaces" and the address of each old row it takes the place of. It checks that each row is on
the card and keeps the old value, so only the form of an address is checked here.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager

from beakr_sdk import KnowledgeCommandError
from beakr_sdk.errors import ValidationError

from beakr_cli.kb_fact_lines import is_row_check, row_addresses

_FIELD = "other_values"
#: What a server says when it does not have the field, or has it turned off for the
#: organization. It wrote nothing.
_UNKNOWN = "unknown_argument"
_TURNED_OFF = "is not available here"


def other_values_field(also_true: bool, replaces: Sequence[str] | None) -> dict[str, str]:
    """``other_values`` as the write door takes it; nothing when neither option is given."""
    if replaces is None or not len(replaces):
        return {_FIELD: "also true"} if also_true else {}
    if also_true:
        raise ValidationError(
            "Give --also-true or --replaces, not both: a value stands beside the others, or takes "
            "the place of the rows you name."
        )
    given = " ".join(replaces)
    addresses = row_addresses(given)
    if not addresses or not all(is_row_check(address) for address in addresses):
        raise ValidationError(
            f"--replaces is not a row address: {given}. An old value is named by its address, "
            "never by its text, which several rows can share.",
            fix="Find it with `beakr kb search '<words>'` and copy the text in brackets before "
            "it, such as 2ea42e2f:9c41d07be2.",
        )
    return {_FIELD: "replaces " + ", ".join(addresses)}


@contextmanager
def plain_other_values_refusal(sent: bool) -> Iterator[None]:
    """A server that does not take the note yet, said in the CLI's words."""
    try:
        yield
    except KnowledgeCommandError as exc:
        refused = exc.code == _UNKNOWN or _TURNED_OFF in str(exc)
        if not (sent and refused and _FIELD in str(exc)):
            raise
        raise ValidationError(
            "--also-true and --replaces are not available on this Beakr server for your "
            "organization yet. Nothing was written.",
            code="other_values_not_supported",
            fix="Send the fact without it, with --when if its source gives a date.",
        ) from exc


__all__ = ["other_values_field", "plain_other_values_refusal"]
