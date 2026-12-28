"""``beakr kb search`` prints facts, and kb commands can be chained in a shell.

Root cause (benchmark audit, 2026-12-12): agents started 389 of 434 runs with a search
whose previews showed the top of a page and not the match, and today's ``kb grep``
refused ``-i``, which accounted for most of 95 command errors in 140 runs.
"""

from __future__ import annotations

import json

import httpx
import pytest
import respx
from typer.testing import CliRunner

from beakr_cli import mcp_server, tool_surface
from beakr_cli.kb_fact_lines import any_of, card_of, fact_addresses, piped_refs, reads_of, short_id
from beakr_cli.kb_search_results import result_fields
from beakr_cli.main import app

API = "https://api.test"
DOOR = f"{API}/v1/knowledge/wiki/command"
runner = CliRunner()
PROJECT = "11111111-2222-4333-8444-555555555555"
#: The rows two searches print: their card, and a check of what each says.
RENT, PIER, DEPOSIT = "aaaaaaaa:9c41d07be2", "bbbbbbbb:0123456789", "aaaaaaaa:b51e88a0f3"


def _lines(rent: str, pier: str, deposit: str) -> str:
    return (
        "== rent  (2 cards; one fact per line, best first)\n"
        f"[{rent}] Harbor lease › Annual rent: $5\n"
        f"[{pier}] Pier survey › Rent: $7\n"
        "-- [aaaaaaaa] Harbor lease also states: Deposit\n\n"
        "== deposit  (1 cards; one fact per line, best first)\n"
        f"[{deposit}] Harbor lease › Deposit: $2"
    )


REPLY = _lines(RENT, PIER, DEPOSIT)
#: The same from a server that numbers the line instead.
OLDER_REPLY = _lines("aaaaaaaa:4", "bbbbbbbb:9", "aaaaaaaa:6")


@pytest.fixture(autouse=True)
def authenticated(monkeypatch):
    monkeypatch.setenv("BEAKR_API_URL", API)
    monkeypatch.setenv("BEAKR_API_KEY", "bk_live_test")


def _reply(text: str = REPLY, code: str | None = None, **extra) -> dict:
    return {
        "content": [{"type": "text", "text": text}],
        "outcome": {"status": "error" if code else "success", "error_code": code},
        "sources": [],
        **extra,
    }


def _door(text: str = REPLY, code: str | None = None, **extra):
    return respx.post(DOOR).respond(json=_reply(text, code, **extra))


def _older_door(text: str = OLDER_REPLY):
    """A server from before ``search`` and before a row had an address of its own."""

    def answer(request):
        sent = json.loads(request.content)
        if sent["command"] == "search":
            return httpx.Response(200, json=_reply("Unknown command: search.", "unknown_command"))
        shown = f"{sent['page']} line {sent['lines']}" if sent["command"] == "cat" else text
        return httpx.Response(200, json=_reply(shown))

    return respx.post(DOOR).mock(side_effect=answer)


def _commands(route) -> list[dict]:
    return [json.loads(call.request.content) for call in route.calls]


def _sent(route) -> dict:
    return json.loads(route.calls.last.request.content)


@respx.mock
def test_search_asks_for_several_needs_in_one_call_and_prints_facts():
    route = _door()

    result = runner.invoke(app, ["kb", "search", "annual rent", "deposit", "-n", "5"])

    assert result.exit_code == 0, result.output
    assert len(route.calls) == 1
    sent = _sent(route)
    assert sent["command"] == "search"
    assert sent["queries"] == ["annual rent", "deposit"] and sent["limit"] == 5
    assert f"[{RENT}] Harbor lease › Annual rent: $5" in result.stdout


@respx.mock
def test_search_ids_alternate_between_needs():
    _door()

    result = runner.invoke(app, ["kb", "search", "--ids", "rent", "deposit"])

    assert result.stdout.split() == [RENT, DEPOSIT, PIER]


@respx.mock
def test_a_server_that_calls_it_find_is_asked_by_that_name():
    route = _older_door()

    result = runner.invoke(app, ["kb", "search", "annual rent", "-n", "5"])

    assert result.exit_code == 0, result.output
    assert [sent["command"] for sent in _commands(route)] == ["search", "find"]
    assert _sent(route)["queries"] == ["annual rent"] and _sent(route)["limit"] == 5
    assert "[aaaaaaaa:4] Harbor lease › Annual rent: $5" in result.stdout


@respx.mock
def test_a_cut_line_names_the_command_that_opens_it():
    # ROOT CAUSE (agents' runs, 2026-12-19): a value was cut without saying so, and the way
    # to read the rest was the whole card, about twenty times the size of the row.
    cut = (
        "== rent  (1 of 9 matching lines in the 3 closest cards, best first; more: raise "
        "limit, or name a page)\n[aaaaaaaa:9c41d07be2] Harbor lease › Findings: … [cut: cat {row: "
        '"aaaaaaaa:9c41d07be2"}]'
    )
    _door(cut)

    plain = runner.invoke(app, ["kb", "search", "rent"])
    scoped = runner.invoke(app, ["kb", "search", "rent", "-P", PROJECT])

    assert f"[cut: beakr kb cat --row {RENT}]" in plain.stdout
    assert "raise --limit, or name one card with --card)" in plain.stdout
    assert f"[cut: beakr kb cat --row {RENT} --project {PROJECT}]" in scoped.stdout


CARD = "aaaaaaaa-1111-4222-8333-444444444444"


@respx.mock
def test_the_also_states_trailer_names_a_command_that_runs():
    # ROOT CAUSE (sandbox QA, 20 Dec 2026): the "also states" line closes with the search that
    # opens a card's rows by field name, which the server spells as an MCP call
    # (search {query: "...", page: "<id>"}). The CLI passed it through, and a terminal cannot
    # run it.
    _door(
        "== rent  (1 cards; one fact per line, best first)\n"
        f"[{RENT}] Harbor lease › Annual rent: $5\n"
        "-- [aaaaaaaa] Harbor lease also states: Tenant's deposit x2, and 3 more fields "
        f'[open by field name: search {{query: "Tenant\'s deposit", page: "{CARD}"}}]'
    )

    plain = runner.invoke(app, ["kb", "search", "rent"])
    scoped = runner.invoke(app, ["kb", "search", "rent", "-P", PROJECT])

    assert plain.exit_code == 0, plain.output
    assert "search {query" not in plain.stdout
    assert (
        f"[open by field name: beakr kb search 'Tenant'\"'\"'s deposit' --card {CARD}]"
        in plain.stdout
    )
    assert f"--card {CARD} --project {PROJECT}]" in scoped.stdout


@respx.mock
def test_an_empty_search_names_commands_that_run():
    _door(
        "== tide table\nNo line matched. Say it in other words, look for an exact name or id with "
        'grep {query: "tide table"}, or see which fields cards record with '
        'rows {view: "fields", query: "tide table"}.'
    )

    result = runner.invoke(app, ["kb", "search", "tide table"])

    assert "`beakr kb grep 'tide table'`" in result.stdout
    assert "`beakr kb rows --view fields --query 'tide table'`" in result.stdout


@respx.mock
def test_search_json_prints_one_whole_result_per_line():
    # ROOT CAUSE (review, 2026-12-19): the results as data were the reply's text, which the
    # response limit cuts inside a string. They come beside it now.
    values = {"need": "rent", "address": RENT, "value": 'five "dollars"\u202e ' * 200}
    records = [{**dict.fromkeys(result_fields()), **values}]
    route = _door(results=records, coverage={"total": 9, "returned": 1})

    result = runner.invoke(app, ["kb", "search", "rent", "--json"])

    assert result.exit_code == 0, result.output
    assert "output" not in _sent(route)
    assert [json.loads(line) for line in result.stdout.splitlines()] == records
    assert "1 of 9 matching lines" in result.stderr


@respx.mock
def test_search_json_from_an_older_server_has_the_same_fields():
    _older_door()

    result = runner.invoke(app, ["kb", "search", "rent", "deposit", "--json"])

    rows = [json.loads(line) for line in result.stdout.splitlines()]
    assert [list(row) for row in rows] == [result_fields()] * 3
    assert rows[0]["need"] == "rent" and rows[2]["need"] == "deposit"
    assert rows[0]["value"] == "Harbor lease › Annual rent: $5"
    assert "may be cut" in result.stderr


@respx.mock
def test_search_json_with_no_result_prints_nothing_to_stdout():
    _door("== tide table\nNo line matched. Say it in other words.", results=[])

    result = runner.invoke(app, ["kb", "search", "tide table", "--json"])

    assert result.exit_code == 0 and result.stdout == ""
    assert "No line matched" in result.stderr


@respx.mock
def test_search_options_are_the_ones_every_door_takes():
    """The contract the engine, the MCP servers and Ask share, vendored with the tools."""
    route = _door()
    contract = tool_surface.document()["knowledge_search"]

    result = runner.invoke(
        app,
        ["kb", "search", "rent", "--card", "Harbor lease", "--type", "contract"]
        + ["--limit", "5", "--per-card", "2", "--json"],
    )

    assert result.exit_code == 0, result.output
    sent = _sent(route)
    assert sent.pop("command") == contract["command"]
    assert set(sent) == set(contract["arguments"]) - {"query"}
    assert contract["open_with"] == {"command": "cat", "argument": "row"}
    help_text = runner.invoke(app, ["kb", "search", "--help"]).stdout
    help_text = " ".join(help_text.replace("│", " ").split())
    for option in ("limit", "per_card"):
        spec = contract["arguments"][option]
        assert f"at most {spec['max']}" in help_text
        # The contract gives no default where the ranking picks its own.
        if "default" in spec:
            assert f"default {spec['default']}, at most {spec['max']}" in help_text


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
def test_the_page_list_is_still_there_as_json():
    respx.get(f"{API}/v1/knowledge/wiki/search").respond(
        json={"data": [{"id": "p1", "title": "Helios"}], "next_cursor": None, "has_more": False}
    )

    result = runner.invoke(app, ["kb", "search", "Helios", "--pages", "--json"])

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
def test_cat_reads_the_rows_another_command_printed():
    route = _door("the rows")

    result = runner.invoke(app, ["kb", "cat", "-"], input=REPLY)

    assert result.exit_code == 0, result.output
    assert [sent["row"] for sent in _commands(route)] == [f"{RENT}, {PIER}, {DEPOSIT}"]


@respx.mock
def test_cat_for_a_need_reads_the_cards_of_piped_addresses():
    route = _door()

    result = runner.invoke(app, ["kb", "cat", "-", "--for", "annual rent"], input=REPLY)

    assert result.exit_code == 0, result.output
    assert [sent["page"] for sent in _commands(route)] == ["aaaaaaaa", "bbbbbbbb"]


@respx.mock
def test_cat_opens_just_the_rows_at_the_addresses_given():
    # ROOT CAUSE (agents' runs, 2026-12-19): an address lost its line and opened the card.
    route = _door("the rows")

    one = runner.invoke(app, ["kb", "cat", "--row", RENT])
    several = runner.invoke(app, ["kb", "cat", "--row", f"{RENT},{PIER}", "--row", f"[{DEPOSIT}]"])

    assert one.exit_code == several.exit_code == 0, several.output
    sent = [{k: v for k, v in call.items() if k in ("page", "row")} for call in _commands(route)]
    assert sent == [{"row": RENT}, {"row": f"{RENT}, {PIER}, {DEPOSIT}"}]


@respx.mock
def test_a_page_titled_like_an_address_is_read_by_its_title():
    # ROOT CAUSE (review, 2026-12-19): an address was accepted where a page goes, so a title
    # of that shape could no longer be read, or opened another card's row.
    uuid = "cccccccc-1111-4222-8333-444444444444"
    titled = respx.get(url__regex=rf"{API}/v1/knowledge/wiki/pages/by-title.*").respond(
        json={"id": uuid, "title": RENT}
    )
    route = _door("the page")

    read = runner.invoke(app, ["kb", "cat", RENT])
    titled.respond(404, json={"error": {"message": "x", "details": {"suggestions": []}}})
    missing = runner.invoke(app, ["kb", "cat", RENT])

    assert read.exit_code == 0 and _sent(route)["page"] == uuid and len(route.calls) == 1
    assert missing.exit_code == 4
    assert f"beakr kb cat --row {RENT}" in " ".join(str(missing.output).split())


@pytest.mark.parametrize(
    "arguments",
    [["--row", "Harbor lease"], ["Harbor lease", "--row", RENT], ["--row", RENT, "--outline"], []],
)
def test_cat_refuses_what_a_row_cannot_go_with(arguments):
    assert runner.invoke(app, ["kb", "cat", *arguments]).exit_code == 2


@respx.mock
def test_the_calls_a_reply_of_rows_names_run_in_a_shell():
    _door(
        f"[{RENT}] Harbor lease › Findings\nText: the yard…\n[900 more characters of this row: "
        'search {queries: ["<words>"], page: "aaaaaaaa"} prints the part around your words]\n\n'
        f'[2 more did not fit: cat {{row: "{PIER}, {DEPOSIT}"}}]'
    )

    result = runner.invoke(app, ["kb", "cat", "--row", f"{RENT},{PIER},{DEPOSIT}", "-P", PROJECT])

    within = f"--project {PROJECT}"
    assert f"[2 more did not fit: beakr kb cat --row {PIER},{DEPOSIT} {within}]" in result.stdout
    assert f"beakr kb search '<words>' --card aaaaaaaa {within} prints" in result.stdout


@respx.mock
def test_an_older_server_is_asked_for_the_line():
    route = _older_door()

    result = runner.invoke(app, ["kb", "cat", "--row", "aaaaaaaa:4,bbbbbbbb:9"])

    assert result.exit_code == 0, result.output
    assert [(sent["page"], sent.get("lines")) for sent in _commands(route)] == [
        ("aaaaaaaa", "4"),
        ("bbbbbbbb", "9"),
    ]
    assert "aaaaaaaa line 4" in result.stdout and "bbbbbbbb line 9" in result.stdout


def test_a_long_pipe_is_read_in_batches_and_says_what_it_left():
    reads, left = reads_of([f"aaaaaaaa:{line:010x}" for line in range(70)])
    assert [read["row"].count(":") for read in reads] == [12, 12, 12, 12, 12] and left == 10
    reads, left = reads_of([f"Card {n}" for n in range(11)])
    assert len(reads) == 10 and left == 1
    reads, _left = reads_of([RENT, "Pier survey", PIER, "aaaaaaaa:4"])
    assert reads == [
        {"row": RENT},
        {"page": "Pier survey"},
        {"row": PIER},
        {"page": "aaaaaaaa", "lines": "4"},
    ]


@respx.mock
async def test_the_mcp_server_asks_an_older_server_too(monkeypatch):
    route = _older_door()

    found = await mcp_server.knowledge_base("search", {"queries": ["rent"]})

    assert "Harbor lease" in str(found)
    assert [sent["command"] for sent in _commands(route)] == ["search", "find"]


@respx.mock
def test_cat_for_a_need_reads_only_that_card():
    route = _door()

    result = runner.invoke(app, ["kb", "cat", "aaaaaaaa:4", "--for", "annual rent"])

    assert result.exit_code == 0, result.output
    sent = _sent(route)
    assert (sent["command"], sent["page"], sent["query"]) == ("search", "aaaaaaaa", "annual rent")


@respx.mock
def test_an_option_for_part_of_a_page_reads_the_card_of_an_address():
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
    assert piped_refs([f"{uuid}\tHarbor lease\ttype=contract", "Pier survey", ""]) == [
        uuid,
        "Pier survey",
    ]
    assert any_of("rent") is None and any_of("a | b") is None and any_of("|a") is None
