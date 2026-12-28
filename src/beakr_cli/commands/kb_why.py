"""``beakr kb add-why``: the reason for a row already on a card, named by its address."""

from __future__ import annotations

import typer
from beakr_sdk.errors import ValidationError

from beakr_cli.commands.kb import app as kb_app
from beakr_cli.commands.kb_cards import (
    _cited,
    _conversation_opt,
    _evidence_opt,
    _excerpt_opt,
    _json_opt,
    _print_result,
    _rationale_opt,
    _record_id_opt,
    _record_opt,
    _record_system_opt,
    _scope,
    _scope_opt,
    _source_title_opt,
)
from beakr_cli.kb_fact_lines import is_row_check, row_addresses
from beakr_cli.kb_reasons import plain_refusals, reason_fields
from beakr_cli.kb_shell_hints import DoorCall
from beakr_cli.sdk import get_sdk


def add_why(
    row: list[str] = typer.Argument(
        ...,
        help="The row's address, which `beakr kb search` prints in brackets before the row: "
        "2ea42e2f:9c41d07be2. "
        "Several when one reason explains them all; they must be on one card.",
    ),
    why: str = typer.Option(
        ...,
        "--why",
        help="The reason alone, without the value, as its source or a person gave it. "
        "Never a guess. Name the person when it is theirs.",
    ),
    evidence: str | None = _evidence_opt,
    when: str | None = typer.Option(
        None, "--when", help="When the reason held: YYYY-MM-DD, YYYY-MM, YYYY-Qn or YYYY."
    ),
    cite_conversation: str | None = _conversation_opt,
    cite_record: str | None = _record_opt,
    record_system: str | None = _record_system_opt,
    record_id: str | None = _record_id_opt,
    excerpt: str | None = _excerpt_opt,
    source_title: str | None = _source_title_opt,
    rationale: str = _rationale_opt,
    scope: str | None = _scope_opt,
    json_out: bool = _json_opt,
) -> None:
    """Propose why a Facts or Connections row already on a card is so.

    The reason is tied to that exact row, and reads print it beside the row. A row can have
    several, each with its own source. For a row you are adding now, use --why on
    `kb add-fact` or `kb add-connection`. A finding says why in its own text.
    """
    addresses = row_addresses(" ".join(row))
    if not addresses or not all(is_row_check(address) for address in addresses):
        raise ValidationError(
            f"Not a row address: {' '.join(row)}. A row is named by its address, never by its "
            "name, which several rows can share.",
            fix="Find it with `beakr kb search '<words>'` and copy the text in brackets before "
            "it, such as 2ea42e2f:9c41d07be2.",
        )
    cited, citations = _cited(
        evidence, cite_conversation, excerpt, source_title, cite_record, record_system, record_id
    )
    with get_sdk() as sdk, plain_refusals():
        result = sdk.knowledge.write(
            "add_why",
            row=", ".join(addresses),
            **reason_fields(why, None),
            evidence=cited,
            citations=citations,
            when=when,
            rationale=rationale,
            scope=(project := _scope(scope)),
        )
    _print_result(result, json_out=json_out, call=DoorCall("add_why", {"scope": project}))


def register(root: typer.Typer) -> None:
    """Attach the command to ``beakr kb`` (the root is unused)."""
    kb_app.command("add-why")(add_why)
