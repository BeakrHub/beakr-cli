"""Why a row is so: ``--why`` with a new row, ``kb add-why`` for one already there.

The replies are an engine's own (``fixtures/reasons_and_choices.json``, made-up cards), so what a
person reads here is what a server sends.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
import respx
from typer.testing import CliRunner

from beakr_cli.main import internal_app as app

API = "https://api.test"
WRITE = f"{API}/v1/knowledge/wiki/write"
COMMAND = f"{API}/v1/knowledge/wiki/command"
REPLIES = json.loads((Path(__file__).parent / "fixtures/reasons_and_choices.json").read_text())
ADDRESS = REPLIES["address"]
FACT = ("add-fact", "Rotor MX", "--attribute", "Maximum speed", "--value", "12,000 rpm")
LINK = ("add-connection", "Rotor MX", "--relation", "Owned by", "--to", "Mei Tanaka")
CITED = ("--evidence", "{{doc:1}}", "--rationale", "In the spec")


@pytest.fixture(autouse=True)
def api_env(monkeypatch):
    monkeypatch.setenv("BEAKR_API_URL", API)
    monkeypatch.setenv("BEAKR_API_KEY", "bk_live_test")
    monkeypatch.delenv("BEAKR_PROJECT_ID", raising=False)


def _kb(*args: str, mode: str = "human"):
    return CliRunner().invoke(app, ["kb", *args], env={"BEAKR_OUTPUT": mode, "COLUMNS": "400"})


def _write(reply: dict | None = None):
    return respx.post(WRITE).mock(
        return_value=httpx.Response(200, json=reply or REPLIES["add_why"])
    )


def _sent(route) -> dict:
    return json.loads(route.calls.last.request.content)


@respx.mock
@pytest.mark.parametrize("row", [FACT, LINK], ids=["fact", "connection"])
def test_a_reason_goes_with_its_row_and_the_server_picks_its_source(row) -> None:
    route = _write()
    result = _kb(*row, *CITED, "--why", " The old rotor cracked ")
    assert result.exit_code == 0, result.output
    sent = _sent(route)
    assert sent["why"] == "The old rotor cracked"
    # Without one, the engine cites the row's evidence for the reason: never copied here.
    assert "why_evidence" not in sent
    assert sent["evidence"] == "{{doc:1}}"
    assert route.call_count == 1


@respx.mock
def test_a_row_without_a_reason_sends_none() -> None:
    route = _write()
    assert _kb(*FACT, *CITED).exit_code == 0
    assert not {"why", "why_evidence"} & set(_sent(route))


@respx.mock
def test_what_gives_the_reason_is_a_reference_or_a_citation() -> None:
    route = _write()
    said = {"key": "conversation:call", "source_type": "conversation", "meta": {"excerpt": "x"}}
    for given, sent in (
        ("memo.pdf › p. 7", "memo.pdf › p. 7"),
        ("{{doc:2}}", "{{doc:2}}"),
        (json.dumps(said), said),
    ):
        result = _kb(*FACT, *CITED, "--why", "It cracked", "--why-evidence", given)
        assert result.exit_code == 0, result.output
        assert _sent(route)["why_evidence"] == sent


@respx.mock
@pytest.mark.parametrize(
    ("extra", "said"),
    [
        (("--why-evidence", "{{doc:2}}"), "--why-evidence goes with --why"),
        (("--why", "  "), "--why is empty"),
        (("--why", "w", "--why-evidence", " "), "--why-evidence is empty"),
        (("--why", "w", "--why-evidence", '{"key"'), "not valid JSON"),
    ],
)
def test_half_a_reason_is_refused_before_anything_is_sent(extra, said) -> None:
    route = _write()
    result = _kb(*FACT, *CITED, *extra)
    assert result.exit_code != 0
    assert said in result.output
    assert not route.called


@respx.mock
@pytest.mark.parametrize("row", [FACT, LINK], ids=["fact", "connection"])
def test_what_gives_the_reason_is_never_the_rows_evidence(row) -> None:
    route = _write()
    result = _kb(*row, "--rationale", "r", "--why", "w", "--why-evidence", "{{doc:2}}")
    assert result.exit_code != 0
    assert "Pass --evidence" in result.output
    assert not route.called


@respx.mock
def test_a_link_with_a_label_in_a_reason_is_sent_as_written() -> None:
    route = _write()
    why = "[[Mei Tanaka|Mei]] designed it"
    assert _kb(*FACT, *CITED, "--why", why).exit_code == 0
    assert _sent(route)["why"] == why


@respx.mock
@pytest.mark.parametrize("given", [(ADDRESS,), (f"[{ADDRESS}]",)])
def test_add_why_names_the_row_by_its_address(given) -> None:
    route = _write()
    result = _kb(
        "add-why", *given, "--why", "The vendor limits it", "--when", "2026-05",
        "--cite-conversation", "vendor", "--excerpt", "we limit it", "--rationale", "Said so",
    )  # fmt: skip
    assert result.exit_code == 0, result.output
    sent = _sent(route)
    assert (sent["action"], sent["row"], sent["when"]) == ("add_why", ADDRESS, "2026-05")
    assert sent["why"] == "The vendor limits it"
    assert sent["evidence"] == "{{conversation:vendor}}"
    assert sent["citations"][0]["meta"] == {"excerpt": "we limit it"}
    assert "page" not in sent
    assert "Add why: The vendor limits it" in result.output


@respx.mock
def test_one_reason_can_explain_several_rows() -> None:
    route = _write()
    result = _kb("add-why", ADDRESS, "4c9bbf21:0123456789", *CITED, "--why", "w")
    assert result.exit_code == 0, result.output
    assert _sent(route)["row"] == f"{ADDRESS}, 4c9bbf21:0123456789"


@respx.mock
@pytest.mark.parametrize("given", ["Maximum speed", "Rotor MX", "2ea42e2f:31", "2ea42e2f"])
def test_add_why_takes_no_name_card_or_line_number(given) -> None:
    route = _write()
    result = _kb("add-why", given, *CITED, "--why", "w")
    assert result.exit_code != 0
    assert "Not a row address" in result.output and "beakr kb search" in result.output
    assert not route.called


@respx.mock
@pytest.mark.parametrize("call", [FACT, LINK, ("add-why", ADDRESS)], ids=["fact", "link", "why"])
@pytest.mark.parametrize("code", ["unknown_argument", "unknown_action"])
def test_a_server_that_cannot_keep_a_reason_is_named_plainly(call, code) -> None:
    old = REPLIES["old_server"]
    _write({**old, "outcome": {**old["outcome"], "error_code": code}})
    result = _kb(*call, *CITED, "--why", "w")
    assert result.exit_code not in (0, None)
    assert "cannot keep a reason with a row yet. Nothing was written." in result.output
    assert "knowledge_base_write" not in result.output


@respx.mock
def test_any_other_refusal_keeps_the_servers_words() -> None:
    _write(REPLIES["gone"])
    result = _kb("add-why", ADDRESS, *CITED, "--why", "w")
    assert result.exit_code != 0
    assert "no row here now" in result.output and "cannot keep" not in result.output


@respx.mock
@pytest.mark.parametrize("mode", ["human", "compact"])
@pytest.mark.parametrize(
    ("reply", "args"),
    [
        ("search", ("search", "maximum speed")),
        ("cat_row", ("cat", "--row", ADDRESS)),
        ("rows", ("rows", "--entity", "Rotor MX")),
    ],
)
def test_reads_print_each_reason_with_its_row_source_and_giver(reply, args, mode) -> None:
    respx.post(COMMAND).mock(return_value=httpx.Response(200, json=REPLIES[reply]))
    result = _kb(*args, mode=mode)
    assert result.exit_code == 0, result.output
    said = " ".join(result.output.split())
    for words, source in (
        ("The old rotor cracked at 15,000 rpm", "review"),
        ("The vendor limits it", "vendor"),
    ):
        [told] = [part for part in said.split(" why [")[1:] if words in part.split(" why [")[0]][:1]
        assert told.index(words) < told.index("written by an agent: Alice")
        if reply != "rows":  # That table has a column of its own for sources.
            assert f"from ({source}): {words}" in told


@respx.mock
@pytest.mark.parametrize(
    ("call", "extra", "said"),
    [
        (FACT, ("--why", "w", "--why-evidence", "Ana, on the call"), "`why`"),
        (FACT, (), "add_fact"),
        (LINK, (), "add_connection"),
        (("add-why", ADDRESS), ("--why", "w"), "add_why"),
    ],
)
def test_a_source_that_cannot_be_cited_is_told_with_the_options_that_can(call, extra, said) -> None:
    """ROOT CAUSE: agents gave a phrase as the source, and the
    refusal named the tool's ``citations``, which no command has."""
    text = REPLIES["no_evidence"]["content"][0]["text"].replace("add_why", said, 1)
    _write({**REPLIES["no_evidence"], "content": [{"type": "text", "text": text}]})
    result = _kb(*call, *CITED, *extra)
    shown = " ".join(result.output.split())
    assert result.exit_code == 2, shown
    assert "names no source Beakr can cite. Nothing was written." in shown
    assert ("--why-evidence names" in shown) == (said == "`why`")
    assert ("--cite-conversation LABEL --excerpt" in shown) == (said != "`why`")
    assert "`citations`" not in shown
