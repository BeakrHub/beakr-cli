"""``beakr kb search`` prints facts, and kb commands can be chained in a shell.

Root cause (benchmark audit, 2026-12-12): agents started 389 of 434 runs with a search
whose previews showed the top of a page and not the match, and today's ``kb grep``
refused ``-i``, which accounted for most of 95 command errors in 140 runs.
"""

from __future__ import annotations

import json

import pytest
import respx
from typer.testing import CliRunner

from beakr_cli.kb_fact_lines import any_of, card_of, fact_addresses, piped_cards, short_id
from beakr_cli.main import app

API = "https://api.test"
DOOR = f"{API}/v1/knowledge/wiki/command"
runner = CliRunner()
REPLY = (
    "== rent  (2 cards; one fact per line, best first)\n"
    "[aaaaaaaa:4] Harbor lease › Annual rent: $5\n"
    "[bbbbbbbb:9] Pier survey › Rent: $7\n"
    "-- [aaaaaaaa] Harbor lease also states: Deposit\n\n"
    "== deposit  (1 cards; one fact per line, best first)\n"
    "[aaaaaaaa:6] Harbor lease › Deposit: $2"
)


@pytest.fixture(autouse=True)
def authenticated(monkeypatch):
    monkeypatch.setenv("BEAKR_API_URL", API)
    monkeypatch.setenv("BEAKR_API_KEY", "bk_live_test")


def _door(text: str = REPLY, code: str | None = None):
    return respx.post(DOOR).respond(
        json={
            "content": [{"type": "text", "text": text}],
            "outcome": {"status": "error" if code else "success", "error_code": code},
            "sources": [],
        }
    )


def _sent(route) -> dict:
    return json.loads(route.calls.last.request.content)


@respx.mock
def test_search_asks_for_several_needs_in_one_call_and_prints_facts():
    route = _door()

    result = runner.invoke(app, ["kb", "search", "annual rent", "deposit", "-n", "5"])

    assert result.exit_code == 0, result.output
    assert len(route.calls) == 1
    sent = _sent(route)
    assert sent["command"] == "find"
    assert sent["queries"] == ["annual rent", "deposit"] and sent["limit"] == 5
    assert "[aaaaaaaa:4] Harbor lease › Annual rent: $5" in result.stdout


@respx.mock
def test_search_ids_alternate_between_needs():
    _door()

    result = runner.invoke(app, ["kb", "search", "--ids", "rent", "deposit"])

    assert result.stdout.split() == ["aaaaaaaa:4", "aaaaaaaa:6", "bbbbbbbb:9"]


@respx.mock
def test_a_server_without_find_still_answers_with_pages(monkeypatch):
    monkeypatch.setattr("beakr_cli.output.is_piped", lambda: True)
    _door("Unknown command: find.", "unknown_command")
    respx.get(f"{API}/v1/knowledge/wiki/search").respond(
        json={"data": [{"id": "p1", "title": "Helios"}], "next_cursor": None, "has_more": False}
    )

    result = runner.invoke(app, ["kb", "search", "Helios"])

    assert result.exit_code == 0, result.output
    assert result.stdout.startswith("p1\tHelios")


@respx.mock
def test_search_json_keeps_the_page_list_scripts_read():
    respx.get(f"{API}/v1/knowledge/wiki/search").respond(
        json={"data": [{"id": "p1", "title": "Helios"}], "next_cursor": None, "has_more": False}
    )

    result = runner.invoke(app, ["kb", "search", "Helios", "--json"])

    assert [row["id"] for row in json.loads(result.stdout)] == ["p1"]


@respx.mock
@pytest.mark.parametrize(
    ("arguments", "query", "mode"),
    [
        (["rent", "-i"], "rent", None),
        (["rent|deposit"], "rent|deposit", "regex"),
        (["v1.2|v1.3"], r"v1\.2|v1\.3", "regex"),
        (["rent|deposit", "-F"], "rent|deposit", None),
        (["| Status |"], "| Status |", None),
    ],
)
def test_grep_takes_the_flags_and_patterns_agents_type(arguments, query, mode):
    route = _door("no matches")

    result = runner.invoke(app, ["kb", "grep", *arguments])

    assert result.exit_code == 0, result.output
    assert (_sent(route)["query"], _sent(route).get("mode")) == (query, mode)


@respx.mock
def test_cat_reads_the_cards_another_command_printed():
    route = _door("card text")

    result = runner.invoke(app, ["kb", "cat", "-"], input=REPLY)

    assert result.exit_code == 0, result.output
    pages = [json.loads(call.request.content)["page"] for call in route.calls]
    assert pages == ["aaaaaaaa", "bbbbbbbb"]


@respx.mock
def test_cat_for_a_need_reads_only_that_card():
    route = _door()

    result = runner.invoke(app, ["kb", "cat", "aaaaaaaa:4", "--for", "annual rent"])

    assert result.exit_code == 0, result.output
    sent = _sent(route)
    assert (sent["command"], sent["page"], sent["query"]) == ("find", "aaaaaaaa", "annual rent")


@respx.mock
def test_cat_opens_the_card_an_address_names():
    route = _door("card text")

    result = runner.invoke(app, ["kb", "cat", "aaaaaaaa:4", "--outline"])

    assert result.exit_code == 0, result.output
    assert _sent(route)["page"] == "aaaaaaaa"


@respx.mock
@pytest.mark.parametrize("written", ["aaaaaaaa", "[aaaaaaaa]", "wiki:aaaaaaaa"])
def test_cat_opens_a_card_by_its_short_id(written):
    # Agents keep the card from a fact's address and drop the line.
    route = _door("card text")

    result = runner.invoke(app, ["kb", "cat", written])

    assert result.exit_code == 0, result.output
    assert "card text" in result.stdout
    assert _sent(route)["page"] == "aaaaaaaa"


@respx.mock
def test_a_command_that_needs_the_full_id_takes_a_short_one():
    uuid = "aaaaaaaa-1111-4222-8333-444444444444"
    pages = f"{API}/v1/knowledge/wiki/pages"
    respx.get(url__regex=rf"{pages}/by-title.*").respond(404, json={"detail": "not found"})
    respx.get(f"{pages}/{uuid}").respond(json={"id": uuid, "title": "Harbor lease"})
    door = respx.post(DOOR).respond(
        json={
            "content": [{"type": "text", "text": "Harbor lease"}],
            "outcome": {"status": "success", "error_code": None},
            "sources": [{"source_ref": f"beakr-source:v1:wiki:{uuid}"}],
        }
    )

    result = runner.invoke(app, ["kb", "sources", "aaaaaaaa"])

    assert result.exit_code == 0, result.output
    assert json.loads(door.calls[0].request.content)["command"] == "hover"


def test_cat_with_nothing_on_stdin_says_so():
    result = runner.invoke(app, ["kb", "cat", "-"], input="")

    assert result.exit_code == 2
    assert "Nothing came in on stdin" in result.output


def test_addresses_and_patterns():
    assert fact_addresses("No card states this.") == []
    assert card_of("aaaaaaaa:4") == "aaaaaaaa" and card_of("[aaaaaaaa:4]") == "aaaaaaaa"
    assert card_of("Harbor lease: 2024") == "Harbor lease: 2024"
    for written in ("aaaaaaaa", "[aaaaaaaa]", "wiki:aaaaaaaa", "{{wiki:aaaaaaaa}}", "aaaaaaaa:4"):
        assert short_id(written) == "aaaaaaaa"
    assert short_id("Harbor lease") is None and short_id("aaaaaaaab") is None
    uuid = "aaaaaaaa-1111-2222-3333-444444444444"
    assert piped_cards([f"{uuid}\tHarbor lease\ttype=contract", "Pier survey", ""]) == [
        uuid,
        "Pier survey",
    ]
    assert any_of("rent") is None and any_of("a | b") is None and any_of("|a") is None
