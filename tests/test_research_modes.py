"""`beakr research --mode` and `--have`: the list and evidence modes from the terminal.

``POST /v1/knowledge/research`` takes ``mode`` ("list" or "evidence") for a
question whose answer is a list of items, and ``have`` for what the caller
already holds. Both commands (`beakr research`, `beakr kb research`) send them,
refuse the combinations the API refuses before any request is made, wait as long
as a mode can run, and print what the rows carry beyond the answer's table.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
import respx
from typer.testing import CliRunner

from beakr_cli import research_modes
from beakr_cli.cited_answer import research_lines
from beakr_cli.kb_shell_next import next_steps
from beakr_cli.main import app

API = "https://api.test"
COMMANDS = [["research"], ["kb", "research"]]


def _rows() -> dict:
    return {
        "text": "| Card | Fits |\n| --- | --- |\n| NW-217 | lead compound |",
        "citations": [],
        "engine": "research_evidence",
        "checked": "12 searches; 40 cards screened; 6 sources read.",
        "not_checked": "3 sources were not read.",
        "stopped_early": True,
        "evidence": [
            {
                "title": "NW-217",
                "page_id": "p1",
                "fits": "lead compound",
                "source_name": "march-review.pdf",
                "finding": "Selected as lead.",
                "quote": "NW-217 was selected.",
                "quote_verified": True,
                "disputed": ["Potency: 4 nM", "Status: paused"],
                "flags": [
                    {"kind": "contradiction", "reason": "Two reports give\n different potency."},
                    {"kind": "notable", "reason": "A second arm also worked."},
                ],
            },
            {"title": "NW-300", "page_id": "p2", "fits": "backup", "quote_verified": False},
            {"title": "NW-412", "page_id": "p3", "fits": "backup", "sources": ["a.pdf"]},
        ],
    }


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("BEAKR_API_URL", API)
    monkeypatch.setenv("BEAKR_API_KEY", "bk_live_test")
    with respx.mock:
        yield respx.post(f"{API}/v1/knowledge/research").respond(200, json=_rows())


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize(
    ("flags", "sent"),
    [
        (["--mode", "list"], {"query": "Which leads?", "mode": "list"}),
        (
            ["--mode", "evidence", "--have", "NW-217", "--have", "memo.pdf"],
            {"query": "Which leads?", "mode": "evidence", "have": ["NW-217", "memo.pdf"]},
        ),
        (["--mode", "challenge"], {"query": "Which leads?", "mode": "challenge"}),
        # --quick is the default and says nothing: mode takes its place.
        (["--mode", "list", "--quick"], {"query": "Which leads?", "mode": "list"}),
    ],
)
def test_a_mode_is_sent_without_quick(api, command, flags, sent) -> None:
    result = CliRunner().invoke(app, [*command, "Which leads?", *flags, "--json"])

    assert result.exit_code == 0, result.output
    # The engine answers 422 mode_conflicts_with_quick when both are sent.
    assert json.loads(api.calls.last.request.content) == sent
    assert json.loads(result.stdout)["evidence"][0]["title"] == "NW-217"


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize(
    ("flags", "says"),
    [
        (["--have", "NW-217"], "--have is only read together with --mode"),
        (["--mode", "list", "--deep"], "--mode and --deep cannot be used together"),
        (["--mode", "table"], "--mode must be one of: list, evidence, challenge"),
        # The API answers 422 have_not_read_by_mode.
        (["--mode", "challenge", "--have", "NW-217"], "--have is not read by --mode challenge"),
        (["--mode", "list", "--have", "x" * 301], "at most 300"),
    ],
)
def test_a_combination_the_api_refuses_fails_before_any_request(api, command, flags, says) -> None:
    result = CliRunner().invoke(app, [*command, "Which leads?", *flags])

    assert result.exit_code == 2, result.output
    assert says in " ".join(result.output.replace("│", " ").split())
    assert not api.called


def test_a_mode_call_waits_as_long_as_a_mode_can_run(api, monkeypatch) -> None:
    # A mode runs for up to 150 seconds; the CLI's usual client gives up at 60.
    from beakr_cli import sdk as cli_sdk

    waits: list[float] = []
    real = cli_sdk.get_sdk

    def get_sdk(**kwargs):
        waits.append(kwargs.get("timeout", 60.0))
        return real(**kwargs)

    monkeypatch.setattr(cli_sdk, "get_sdk", get_sdk)

    assert CliRunner().invoke(app, ["research", "Which leads?", "--mode", "list"]).exit_code == 0
    assert CliRunner().invoke(app, ["research", "Which leads?"]).exit_code == 0

    assert waits == [research_modes.MODE_TIMEOUT, 60.0]
    assert research_modes.MODE_TIMEOUT >= 150


def test_an_sdk_that_takes_mode_is_called_with_it() -> None:
    calls: list[dict] = []

    def research(query, *, project_id=None, quick=True, mode=None, have=None):
        calls.append({"query": query, "project_id": project_id, "mode": mode, "have": have})
        return {"text": "ok"}

    sdk = SimpleNamespace(knowledge=SimpleNamespace(research=research))

    research_modes.run_mode(sdk, "q", project_id="p", mode="list", have=[])

    assert calls == [{"query": "q", "project_id": "p", "mode": "list", "have": None}]


def test_what_the_rows_carry_beyond_the_table_is_printed() -> None:
    lines = research_lines(_rows())

    start = lines.index("Disputed values and review flags on the rows:")
    assert lines[start + 1 : start + 7] == [
        "NW-217 (march-review.pdf)",
        "  disputed: Potency: 4 nM; Status: paused",
        "  flag contradiction: Two reports give different potency.",
        "  flag notable: A second arm also worked.",
        "NW-300",
        "  quote not found in the source text that was read",
    ]
    # A row with nothing to add is not repeated: the table already shows it.
    assert not any(line.startswith("NW-412") for line in lines)
    assert "Checked: 12 searches; 40 cards screened; 6 sources read." in lines
    assert "Not checked: 3 sources were not read." in lines
    assert "Research stopped early; coverage is incomplete." in lines


def test_an_answer_without_rows_prints_no_row_block() -> None:
    assert research_modes.row_notes({"text": "A prose answer."}) == []
    assert research_modes.row_notes({"evidence": [{"title": "NW-412", "fits": "backup"}]}) == []


def test_the_human_output_shows_the_table_and_the_row_block(api, monkeypatch) -> None:
    monkeypatch.setattr("beakr_cli.output.is_piped", lambda: False)

    result = CliRunner().invoke(app, ["research", "Which leads?", "--mode", "evidence"])

    assert result.exit_code == 0, result.output
    assert "NW-217" in result.output and "lead compound" in result.output
    assert "flag notable: A second arm also worked." in result.output
    assert "Not checked: 3 sources were not read." in result.output


def test_a_next_call_naming_a_mode_is_spelled_as_the_command() -> None:
    steps = next_steps(
        [
            {
                "tool": "research",
                "arguments": {"query": "Which leads?", "mode": "list", "have": ["NW-217", "a b"]},
            }
        ],
        tool="research",
    )

    assert steps is not None
    assert [step.command for step in steps] == [
        "beakr research 'Which leads?' --mode list --have NW-217 --have 'a b'"
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("arguments", "sent"),
    [
        ({"mode": "list"}, {"query": "Which leads?", "mode": "list"}),
        (
            {"mode": "evidence", "have": ["NW-217"]},
            {"query": "Which leads?", "mode": "evidence", "have": ["NW-217"]},
        ),
        # Left to the API, which answers have_needs_mode with its fix.
        ({"have": ["NW-217"]}, {"query": "Which leads?", "have": ["NW-217"]}),
        ({}, {"query": "Which leads?", "quick": True}),
    ],
)
async def test_the_stdio_research_tool_passes_mode_and_have(api, arguments, sent) -> None:
    # The tool's shared description tells an agent to pass mode; the tool has to take it.
    from beakr_cli import mcp_server

    result = await mcp_server.research("Which leads?", **arguments)

    assert json.loads(api.calls.last.request.content) == sent
    assert "NW-217" in result["content"]
    assert "Checked: 12 searches" in result["content"]


def _challenge() -> dict:
    return {
        "text": "Claim: NW-217 potency is 4 nM\n\n**For, on the claim's card (1)**",
        "citations": [],
        "engine": "research_challenge",
        "not_checked": "Only Facts rows were judged; no source document was opened.",
        "contradiction_flags": [{"title": "NW-217", "page_id": "p1", "reason": "4 nM vs 9 nM."}],
        "evidence": [
            {
                "title": "NW-217",
                "page_id": "p1",
                "stance": "for",
                "on_claim_card": True,
                "field": "Potency",
                "value": "4 nM",
                "date": "2026-03-02",
                "quote": "IC50 of\n 4 nM.",
            },
            {
                "title": "Screen 12",
                "page_id": "p9",
                "stance": "against",
                "on_claim_card": False,
                "field": "Potency",
                "value": "9 nM",
                "quote": "IC50 was 9 nM.",
            },
            # No quote on the card: the table already says all there is.
            {"title": "NW-217", "page_id": "p1", "stance": "against", "on_claim_card": True},
        ],
    }


def test_a_claim_check_prints_the_quote_behind_each_row() -> None:
    # The answer's own text holds the for and against tables and the open
    # contradiction flags; what it leaves out is each row's quoted passage.
    lines = research_lines(_challenge())

    assert lines[0].startswith("Claim: NW-217 potency is 4 nM")
    start = lines.index("Quoted passages behind the rows:")
    assert lines[start + 1 : start + 5] == [
        "for: NW-217 (2026-03-02) | Potency: 4 nM",
        "  quote: IC50 of 4 nM.",
        "against, on another card: Screen 12 | Potency: 9 nM",
        "  quote: IC50 was 9 nM.",
    ]
    assert not lines[start + 5].startswith("against: NW-217")
    assert "Not checked: Only Facts rows were judged; no source document was opened." in lines
    assert "Disputed values and review flags on the rows:" not in lines


@pytest.mark.parametrize("command", COMMANDS)
def test_web_is_sent_without_quick_and_only_when_asked(api, command) -> None:
    # The API refuses web_search beside quick, so the quick default must not go with it.
    result = CliRunner().invoke(app, [*command, "Which dose?", "--web", "--json"])
    assert result.exit_code == 0, result.output
    assert json.loads(api.calls.last.request.content) == {
        "query": "Which dose?",
        "web_search": True,
    }
    assert api.calls.last.request.extensions["timeout"]["read"] >= 150

    CliRunner().invoke(app, [*command, "Which dose?", "--json"])
    assert json.loads(api.calls.last.request.content) == {"query": "Which dose?", "quick": True}


@pytest.mark.parametrize("command", COMMANDS)
def test_web_with_a_mode_fails_before_any_request(api, command) -> None:
    result = CliRunner().invoke(app, [*command, "Which leads?", "--web", "--mode", "list"])

    assert result.exit_code == 2, result.output
    assert "--web and --mode cannot be used together" in " ".join(
        result.output.replace("│", " ").split()
    )
    assert not api.called


def test_an_sdk_that_takes_web_search_is_called_with_it() -> None:
    calls: list[dict] = []

    def research(query, *, project_id=None, quick=True, web_search=False):
        calls.append({"query": query, "project_id": project_id, "web_search": web_search})
        return {"text": "ok"}

    sdk = SimpleNamespace(knowledge=SimpleNamespace(research=research))

    research_modes.run_web(sdk, "q", project_id="p")

    assert calls == [{"query": "q", "project_id": "p", "web_search": True}]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("arguments", "sent"),
    [
        ({}, {}),
        ({"quick": True}, {}),
        # Left to the API, which answers web_search_needs_full_research with its fix.
        ({"mode": "list"}, {"mode": "list"}),
    ],
)
async def test_the_stdio_research_tool_passes_web_search(api, arguments, sent) -> None:
    from beakr_cli import mcp_server

    await mcp_server.research("Which dose?", web_search=True, **arguments)

    request = api.calls.last.request
    assert json.loads(request.content) == {"query": "Which dose?", "web_search": True, **sent}
    assert request.extensions["timeout"]["read"] >= 150


@pytest.mark.asyncio
@pytest.mark.parametrize("value", ["yes", "true", 1, "1"])
async def test_the_stdio_research_tool_refuses_a_web_search_that_is_not_a_boolean(
    api, value
) -> None:
    # Root cause: the tool's web_search was a lax pydantic bool, which reads
    # "yes", "true" and 1 as true, so a malformed call searched the public web.
    # The API refuses anything but a JSON boolean (invalid_web_search); the
    # local server now does too, before any request.
    from tests import mcp_client

    result = await mcp_client.call_tool("research", {"query": "Which dose?", "web_search": value})

    assert result.is_error
    assert "web_search" in json.dumps([c.model_dump() for c in result.content])
    assert not api.called


@pytest.mark.asyncio
async def test_the_stdio_research_tool_still_takes_a_real_boolean_web_search(api) -> None:
    from tests import mcp_client

    result = await mcp_client.call_tool("research", {"query": "Which dose?", "web_search": True})

    assert not result.is_error
    assert json.loads(api.calls.last.request.content)["web_search"] is True
