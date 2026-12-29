"""How a new fact stands to the card's other values: ``kb add-fact --also-true`` and ``--replaces``.

Root cause: the server takes ``other_values`` and the CLI had no option for it, so a person or
agent on the CLI could add a second role or a newer value but not say which of the two it was.
"""

from __future__ import annotations

import json

import httpx
import pytest
import respx
from typer.testing import CliRunner

from beakr_cli.main import internal_app as app

API = "https://api.test"
WRITE = f"{API}/v1/knowledge/wiki/write"
OLD, OLDER = "2ea42e2f:9c41d07be2", "2ea42e2f:1111111111"
FACT = ("add-fact", "Ana Ruiz", "--attribute", "Role", "--value", "Safety officer")
CITED = ("--evidence", "{{doc:1}}", "--rationale", "On the team page")


@pytest.fixture(autouse=True)
def api_env(monkeypatch):
    monkeypatch.setenv("BEAKR_API_URL", API)
    monkeypatch.setenv("BEAKR_API_KEY", "bk_live_test")
    monkeypatch.delenv("BEAKR_PROJECT_ID", raising=False)


def _kb(*args: str):
    return CliRunner().invoke(app, ["kb", *args], env={"BEAKR_OUTPUT": "human", "COLUMNS": "400"})


def _reply(*, error: str | None = None, text: str = "Proposed."):
    status = "error" if error else "success"
    outcome = {"status": status, "error_code": error, "message": text if error else None}
    body = {
        "outcome": outcome,
        "content": [{"type": "text", "text": text}],
        "structured_content": None,
        "is_error": bool(error),
    }
    return respx.post(WRITE).mock(return_value=httpx.Response(200, json=body))


@respx.mock
@pytest.mark.parametrize(
    ("given", "sent"),
    [
        (("--also-true",), "also true"),
        (("--replaces", OLD), f"replaces {OLD}"),
        (("--replaces", OLD, "--replaces", OLDER), f"replaces {OLD}, {OLDER}"),
        (("--replaces", f"[{OLD}]"), f"replaces {OLD}"),
    ],
    ids=["also-true", "one", "two", "as-printed"],
)
def test_a_new_value_says_how_it_stands_to_the_others(given, sent) -> None:
    route = _reply()
    result = _kb(*FACT, *CITED, *given)
    assert result.exit_code == 0, result.output
    assert json.loads(route.calls.last.request.content)["other_values"] == sent


@respx.mock
def test_nothing_is_said_of_the_others_unless_asked() -> None:
    route = _reply()
    assert _kb(*FACT, *CITED).exit_code == 0
    assert "other_values" not in json.loads(route.calls.last.request.content)


@respx.mock
@pytest.mark.parametrize(
    ("given", "said"),
    [
        (("--also-true", "--replaces", OLD), "not both"),
        (("--replaces", "Assay lead"), "not a row address"),
        (("--replaces", " "), "not a row address"),
        (("--replaces", OLD, "--replaces", "Assay lead"), "not a row address"),
    ],
)
def test_a_note_that_cannot_be_read_is_refused_before_anything_is_sent(given, said) -> None:
    route = _reply()
    result = _kb(*FACT, *CITED, *given)
    assert result.exit_code != 0
    assert said in result.output
    assert not route.called


@respx.mock
@pytest.mark.parametrize(
    ("error", "text"),
    [
        ("unknown_argument", "add_fact does not take `other_values`."),
        ("invalid_arguments", "`other_values` is not available here. Send the fact without it."),
    ],
    ids=["older-server", "turned-off"],
)
def test_a_server_without_the_note_is_named_as_the_reason(error, text) -> None:
    _reply(error=error, text=text)
    result = _kb(*FACT, *CITED, "--also-true")
    assert result.exit_code != 0
    assert "--also-true and --replaces are not available" in result.output
    assert "Nothing was written." in result.output


@respx.mock
def test_any_other_refusal_keeps_the_servers_words() -> None:
    _reply(error="invalid_arguments", text=f"`other_values` {OLD}: no fact on this card.")
    result = _kb(*FACT, *CITED, "--replaces", OLD)
    assert result.exit_code != 0
    assert "no fact on this card" in result.output
