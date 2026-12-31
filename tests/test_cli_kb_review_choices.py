"""Answering a review of two values, often on two cards, with one of its ``choices``.

ROOT CAUSE (28 Dec 2026): ``kb review`` knew only the three older outcomes, so for such a review
``options`` advised writing the section, which cannot settle it. The replies are an engine's own.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import respx

from tests.test_cli_kb_review import _invoke, _sent, _tool, authenticated  # noqa: F401

REVIEWS = json.loads((Path(__file__).parent / "fixtures/reasons_and_choices.json").read_text())[
    "reviews"
]
API = "https://api.test/v1/knowledge/wiki/proposals"


class Review:
    def __init__(self, name: str) -> None:
        self.told = json.loads(json.dumps(REVIEWS[name]))
        self.conflict = self.told["conflict"]
        self.id = self.conflict["proposal_id"]
        self.version = self.conflict["choices_version"]
        self.base = f"{API}/{self.id}"

    def serve(self, status: int = 200, body: dict | None = None):
        flag = {"id": self.id, "proposal_type": "review", "status": "pending"}
        respx.get(self.base).respond(200, json=flag)
        respx.get(f"{self.base}/conflict").respond(200, json=self.conflict)
        respx.post(f"{self.base}/resolutions").respond(200, json=self.told["drafted"])
        return respx.post(f"{self.base}/resolve-cards").respond(
            status, json=body or self.told["done"]
        )

    def resolve(self, outcome: str, *more: str, version: str | None = None):
        given = () if version == "" else ("--choices-version", version or self.version)
        return _invoke(
            "kb", "review", "resolve", self.id, "--outcome", outcome, *given, *more, "--yes"
        )


@respx.mock
def test_options_lists_each_answer_with_what_it_does_and_the_command() -> None:
    review = Review("dated")
    review.serve()
    result = _invoke("kb", "review", "options", review.id)
    assert result.exit_code == 0, result.output
    out = result.stdout
    assert (
        f"Answer it with `beakr kb review resolve {review.id} --outcome <outcome> "
        f"--choices-version {review.version}`" in out
    )
    assert "- newer_replaced: 165 C is right, not 180 C" in out
    assert "Temperature: 180 C (2026-11-05), now 2026-11-05 to 2026-12-07" in out
    assert "- both_right" in out
    # Writing a section settles nothing here, and a terminal has no resolve_review.
    assert "--edit" not in out and "resolve_review(" not in out


@respx.mock
def test_options_says_which_answer_needs_a_date() -> None:
    review = Review("month")
    review.serve()
    out = _invoke("kb", "review", "options", review.id).stdout
    assert "--end-date is its last day" in out
    assert "Needs --end-date, from 2026-11-05 to 2026-12-31: ask the user for it." in out


@respx.mock
def test_an_answer_is_sent_with_the_version_it_was_chosen_at() -> None:
    review = Review("dated")
    sent = review.serve()
    result = review.resolve("newer_replaced")
    assert result.exit_code == 0, result.output
    assert _sent(sent) == {"outcome": "newer_replaced", "expected_version": review.version}
    assert "Ended: " in result.stdout and "180 C (2026-11-05 to 2026-12-07)" in result.stdout


@respx.mock
def test_the_end_date_is_sent_only_where_it_is_needed() -> None:
    review = Review("month")
    sent = review.serve()
    missing = review.resolve("newer_replaced")
    assert missing.exit_code != 0 and "2026-11-05 to 2026-12-31" in missing.output
    extra = review.resolve("both_right", "--end-date", "2026-12-07")
    assert extra.exit_code != 0 and "takes no end date" in extra.output
    assert not sent.called
    assert review.resolve("newer_replaced", "--end-date", "2026-12-07").exit_code == 0
    assert _sent(sent)["end_date"] == "2026-12-07"


@respx.mock
def test_nothing_is_sent_for_a_review_that_changed_or_an_answer_it_does_not_offer() -> None:
    review = Review("dated")
    sent = review.serve()
    old = review.resolve("newer_replaced", version="0" * 16)
    assert old.exit_code == 5 and "changed since you chose" in old.output
    other = review.resolve("first_right")
    assert other.exit_code == 5 and "does not offer first_right" in other.output
    none = review.resolve("newer_replaced", version="")
    assert none.exit_code != 0 and "--choices-version is required" in none.output
    assert not sent.called


@respx.mock
def test_a_change_between_the_check_and_the_answer_is_told_the_same() -> None:
    review = Review("dated")
    status, body = review.told["stale"]
    review.serve(status, body)
    result = review.resolve("newer_replaced")
    assert result.exit_code == 5, result.output
    assert "The review or its cards changed since you chose. Nothing was applied." in result.output


@respx.mock
def test_a_server_from_before_choices_is_named_plainly() -> None:
    review = Review("dated")
    del review.conflict["choices"], review.conflict["choices_version"]
    sent = review.serve()
    result = review.resolve("newer_replaced", version="x")
    assert result.exit_code != 0
    assert "cannot answer a review this way yet. Nothing was applied." in result.output
    assert not sent.called


@respx.mock
def test_an_end_date_is_refused_with_an_outcome_that_ends_nothing() -> None:
    review = Review("dated")
    sent = review.serve()
    result = _invoke(
        "kb", "review", "resolve", review.id, "--outcome", "both_valid",
        "--end-date", "2026-12-07", "--yes",
    )  # fmt: skip
    assert result.exit_code != 0 and "goes with a choice" in result.output
    assert not sent.called


@respx.mock
def test_the_stdio_tool_answers_the_same_way() -> None:
    review = Review("month")
    sent = review.serve()
    listed = _tool("review_options", proposal_id=review.id)
    assert f"choices_version='{review.version}'" in listed and "Needs end_date" in listed
    unread = _tool("resolve_review", proposal_id=review.id, outcome="newer_replaced")
    assert "choices_version is required" in unread
    stale = _tool(
        "resolve_review", proposal_id=review.id, outcome="newer_replaced", choices_version="0"
    )
    assert "changed since the user saw them" in stale and "review_options" in stale
    undated = _tool(
        "resolve_review",
        proposal_id=review.id,
        outcome="newer_replaced",
        choices_version=review.version,
    )
    assert "end_date_required" in undated
    assert not sent.called
    done = _tool(
        "resolve_review",
        proposal_id=review.id,
        outcome="newer_replaced",
        choices_version=review.version,
        end_date="2026-12-07",
    )
    assert "Ended: " in done
    assert _sent(sent) == {
        "outcome": "newer_replaced",
        "expected_version": review.version,
        "end_date": "2026-12-07",
    }


def _older_outcomes() -> Review:
    """A contradiction no choice settles: its outcomes are in ``removed_values``."""
    review = Review("dated")
    value = {"page_title": "Dryer 3", "field": "Temperature", "value": "180 C", "when": None}
    review.conflict |= {"choices": [], "removed_values": {"adopt_disputing": [value]}}
    review.told["drafted"] |= {"no_draft_reason": "not_draftable", "options": []}
    return review


@respx.mock
def test_an_older_outcome_is_listed_and_sent_with_the_version_shown() -> None:
    # ROOT CAUSE (31 Dec 2026): the CLI refused --choices-version with these outcomes and never
    # listed them, and the API refuses an answer without it once a value has another date.
    review = _older_outcomes()
    sent = review.serve()
    out = _invoke("kb", "review", "options", review.id).stdout
    assert (
        f"`beakr kb review resolve {review.id} --outcome <outcome> "
        f"--choices-version {review.version}`" in out
    )
    assert "- adopt_disputing removes Dryer 3, Temperature: 180 C (undated)" in out
    assert "resolve_review(" not in out
    assert review.resolve("adopt_disputing").exit_code == 0
    want = {"outcome": "adopt_disputing", "expected_version": review.version}
    assert _sent(sent) == want

    listed = _tool("review_options", proposal_id=review.id)
    assert f"choices_version='{review.version}'" in listed
    _tool(
        "resolve_review",
        proposal_id=review.id,
        outcome="adopt_disputing",
        choices_version=review.version,
    )
    assert sent.call_count == 2 and _sent(sent) == want


@respx.mock
@pytest.mark.parametrize("through", ["tool", "command"])
def test_the_third_of_several_values_can_be_the_right_one(through: str) -> None:
    # ROOT CAUSE (31 Dec 2026): the tool's list of outcomes stopped at second_right.
    review = Review("dated")
    choice = {**review.conflict["choices"][0], "outcome": "third_right", "needs_date": False}
    review.conflict["choices"] = [choice]
    sent = review.serve()
    if through == "command":
        assert review.resolve("third_right").exit_code == 0
    else:
        _tool(
            "resolve_review",
            proposal_id=review.id,
            outcome="third_right",
            choices_version=review.version,
        )
    assert _sent(sent) == {"outcome": "third_right", "expected_version": review.version}


def test_the_tool_takes_every_outcome_a_review_can_offer() -> None:
    from typing import get_args, get_type_hints

    from beakr_cli.mcp_server import resolve_review
    from beakr_cli.review_flags import CHOICES
    from beakr_cli.review_resolve import OUTCOMES

    literal = get_args(get_type_hints(resolve_review)["outcome"])[0]
    assert get_args(literal) == (*OUTCOMES, *CHOICES)
