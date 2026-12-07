"""The ``beakr auth set-org`` override is sent only to the API it was set for.

Root cause: ``set-org`` saved one ``org_id`` in ``config.json`` and every
request sent it as ``X-Org-Id`` whatever API the command talked to. Organization
ids differ per installation, so an override set against production broke every
sandbox command with ``Organization not found (unknown_organization)``, and
``beakr whoami`` printed it without noticing (2026-12-07). The override now
records ``org_api_url``; a request to another API does not send it and says so
once on stderr.
"""

from __future__ import annotations

import json

import httpx
import pytest
import respx
from typer.testing import CliRunner

from beakr_cli import config, org_override
from beakr_cli.main import app
from beakr_cli.mcp_errors import error_fields
from beakr_cli.sdk import get_async_sdk, get_sdk

SANDBOX = "https://api-sandbox.test"
PROD = "https://api-prod.test"
ME = {"user": {"display_name": "Ada"}, "personal_org": {"name": "Acme"}}
UNKNOWN_ORG = {
    "error": {
        "code": "unknown_organization",
        "message": "Organization not found",
        "fix": "The X-Org-Id header names no organization.",
    }
}


@pytest.fixture
def on_sandbox(monkeypatch):
    """A command talking to the sandbox API with an API key."""
    monkeypatch.setenv("BEAKR_BASE_URL", SANDBOX)
    monkeypatch.setenv("BEAKR_API_KEY", "bk_live_test")


@pytest.fixture
def human(monkeypatch):
    """Human output, as at a terminal, wide enough that no line wraps."""
    monkeypatch.setattr("beakr_cli.output.is_piped", lambda: False)
    monkeypatch.setenv("COLUMNS", "300")


def _saved(org_id: str, api_url: str | None) -> None:
    data = config.load()
    data["org_id"] = org_id
    if api_url is not None:
        data["org_api_url"] = api_url
    config.save(data)


def _org_header(route: respx.Route) -> str | None:
    return route.calls[0].request.headers.get("X-Org-Id")


# -- set-org / clear-org -------------------------------------------------------------


def test_set_org_records_the_api_it_was_set_for(on_sandbox):
    result = CliRunner().invoke(app, ["auth", "set-org", "org-sandbox", "--json"])

    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == {"org_id": "org-sandbox", "api_url": SANDBOX}
    assert config.get("org_id") == "org-sandbox"
    assert config.get("org_api_url") == SANDBOX


def test_set_org_normalizes_a_trailing_slash(monkeypatch, human):
    monkeypatch.setenv("BEAKR_BASE_URL", f"{SANDBOX}/")

    result = CliRunner().invoke(app, ["auth", "set-org", "org-sandbox"])

    assert result.exit_code == 0, result.output
    assert f"Org set to org-sandbox for {SANDBOX}" in result.stdout
    assert config.get("org_api_url") == SANDBOX


def test_clear_org_forgets_the_org_and_its_api(on_sandbox):
    _saved("org-sandbox", SANDBOX)

    result = CliRunner().invoke(app, ["auth", "clear-org"])

    assert result.exit_code == 0, result.output
    assert "org_id" not in config.load()
    assert "org_api_url" not in config.load()


# -- which org a request sends -------------------------------------------------------


@respx.mock
def test_an_override_for_this_api_is_sent(on_sandbox):
    _saved("org-sandbox", SANDBOX)
    me = respx.get(f"{SANDBOX}/v1/me").respond(json=ME)

    result = CliRunner().invoke(app, ["whoami"])

    assert result.exit_code == 0, result.output
    assert _org_header(me) == "org-sandbox"
    assert "Warning" not in result.stderr


@respx.mock
def test_an_override_for_another_api_is_not_sent_and_the_command_says_so(on_sandbox):
    _saved("org-prod", PROD)
    me = respx.get(f"{SANDBOX}/v1/me").respond(json=ME)

    result = CliRunner().invoke(app, ["whoami"])

    assert result.exit_code == 0, result.output
    assert _org_header(me) is None
    assert result.stderr.count("Warning: not sending the org override org-prod") == 1
    assert PROD in result.stderr and SANDBOX in result.stderr
    assert "beakr auth set-org <id>" in result.stderr
    assert "beakr auth clear-org" in result.stderr


def test_the_foreign_override_warning_prints_once_per_command(on_sandbox, capsys):
    _saved("org-prod", PROD)

    assert get_sdk().org_id is None
    assert get_sdk().org_id is None

    assert capsys.readouterr().err.count("Warning: not sending the org override") == 1


def test_the_override_is_compared_by_origin_not_spelling(monkeypatch):
    monkeypatch.setenv("BEAKR_BASE_URL", "https://API-sandbox.test:443/")
    _saved("org-sandbox", SANDBOX)

    assert get_sdk().org_id == "org-sandbox"


async def test_the_mcp_servers_async_client_follows_the_same_rule(on_sandbox):
    _saved("org-prod", PROD)
    async with get_async_sdk() as sdk:
        assert sdk.org_id is None
    _saved("org-sandbox", SANDBOX)
    async with get_async_sdk() as sdk:
        assert sdk.org_id == "org-sandbox"


@respx.mock
def test_beakr_org_id_wins_over_any_saved_override(on_sandbox, monkeypatch):
    monkeypatch.setenv("BEAKR_ORG_ID", "org-env")
    _saved("org-prod", PROD)
    me = respx.get(f"{SANDBOX}/v1/me").respond(json=ME)

    result = CliRunner().invoke(app, ["whoami"])

    assert result.exit_code == 0, result.output
    assert _org_header(me) == "org-env"
    assert "Warning" not in result.stderr


def test_an_explicit_org_id_is_kept(on_sandbox):
    _saved("org-prod", PROD)
    from beakr_cli._private_api import PrivateBeakr

    assert PrivateBeakr(org_id="org-explicit").org_id == "org-explicit"


# -- an override an older CLI saved without its API --------------------------------------


@respx.mock
def test_a_legacy_override_is_still_sent(on_sandbox):
    _saved("org-legacy", None)
    me = respx.get(f"{SANDBOX}/v1/me").respond(json=ME)

    result = CliRunner().invoke(app, ["whoami"])

    assert result.exit_code == 0, result.output
    assert _org_header(me) == "org-legacy"


@respx.mock
def test_unknown_organization_from_a_legacy_override_names_clear_org(on_sandbox):
    _saved("org-legacy", None)
    respx.get(f"{SANDBOX}/v1/projects").respond(404, json=UNKNOWN_ORG)

    result = CliRunner().invoke(app, ["projects", "ls"])

    assert result.exit_code == 4, result.output
    assert "unknown_organization" in result.stderr
    assert "org-legacy" in result.stderr
    assert "probably from another environment" in result.stderr
    assert "beakr auth clear-org" in result.stderr


@respx.mock
def test_unknown_organization_under_json_carries_the_cli_fix(on_sandbox):
    _saved("org-legacy", None)
    respx.get(f"{SANDBOX}/v1/projects").respond(404, json=UNKNOWN_ORG)

    result = CliRunner().invoke(app, ["projects", "ls", "--json"])

    error = json.loads(result.stdout)["error"]
    assert error["code"] == "unknown_organization"
    assert "beakr auth clear-org" in error["fix"]


@respx.mock
def test_unknown_organization_from_beakr_org_id_names_the_variable(on_sandbox, monkeypatch):
    monkeypatch.setenv("BEAKR_ORG_ID", "org-typo")
    respx.get(f"{SANDBOX}/v1/projects").respond(404, json=UNKNOWN_ORG)

    result = CliRunner().invoke(app, ["projects", "ls"])

    assert "BEAKR_ORG_ID (org-typo) names no organization" in result.stderr


def test_the_mcp_error_for_unknown_organization_names_the_cli_setting():
    _saved("org-legacy", None)
    request = httpx.Request("GET", f"{SANDBOX}/v1/projects")
    response = httpx.Response(404, json=UNKNOWN_ORG, request=request)

    fields = error_fields(response)

    assert fields["error_code"] == "unknown_organization"
    assert "beakr auth clear-org" in fields["fix"]
    assert SANDBOX in fields["fix"]


def test_the_mcp_error_keeps_the_api_fix_when_the_cli_sent_no_override():
    request = httpx.Request("GET", f"{SANDBOX}/v1/projects")
    response = httpx.Response(404, json=UNKNOWN_ORG, request=request)

    assert error_fields(response)["fix"] == "The X-Org-Id header names no organization."


# -- whoami and auth status ----------------------------------------------------------


@respx.mock
def test_whoami_says_an_override_for_another_api_is_ignored_here(on_sandbox):
    _saved("org-prod", PROD)
    respx.get(f"{SANDBOX}/v1/me").respond(json=ME)

    result = CliRunner().invoke(app, ["whoami"])

    assert f"Org override: org-prod (set for {PROD}; ignored here)" in result.stdout


@respx.mock
def test_whoami_names_the_api_an_applying_override_was_set_for(on_sandbox):
    _saved("org-sandbox", SANDBOX)
    respx.get(f"{SANDBOX}/v1/me").respond(json=ME)

    result = CliRunner().invoke(app, ["whoami"])

    assert f"Org override: org-sandbox (set for {SANDBOX})" in result.stdout


@respx.mock
def test_whoami_json_reports_the_saved_override_and_what_is_sent(on_sandbox):
    _saved("org-prod", PROD)
    respx.get(f"{SANDBOX}/v1/me").respond(json=ME)

    result = CliRunner().invoke(app, ["whoami", "--json"])

    data = json.loads(result.stdout)
    assert data["org_override"] is None
    assert data["org_override_source"] is None
    assert data["saved_org_override"] == {"org_id": "org-prod", "api_url": PROD, "applies": False}


def test_auth_status_shows_the_overrides_api_and_whether_it_applies(on_sandbox, human):
    _saved("org-prod", PROD)

    text = CliRunner().invoke(app, ["auth", "status"]).stdout
    data = json.loads(CliRunner().invoke(app, ["auth", "status", "--json"]).stdout)

    assert f"Org:       org-prod (set for {PROD}; ignored here)" in text
    assert data["org_override"] is None
    assert data["saved_org_override"]["applies"] is False


def test_auth_status_shows_a_legacy_override_as_sent_everywhere(on_sandbox, human):
    _saved("org-legacy", None)

    text = CliRunner().invoke(app, ["auth", "status"]).stdout

    assert "Org:       org-legacy (saved without its API, so sent to every API" in text


def test_auth_status_names_beakr_org_id(on_sandbox, monkeypatch):
    monkeypatch.setenv("BEAKR_ORG_ID", "org-env")

    data = json.loads(CliRunner().invoke(app, ["auth", "status", "--json"]).stdout)

    assert data["org_override"] == "org-env"
    assert data["org_override_source"] == "env"


# -- changing the API the CLI uses ---------------------------------------------------


@respx.mock
def test_login_to_another_api_binds_a_legacy_override_to_the_api_it_was_used_with():
    config.set_key("api_url", PROD)
    _saved("org-legacy", None)
    me = respx.get(f"{SANDBOX}/v1/me").respond(json=ME)

    result = CliRunner().invoke(
        app, ["auth", "login", "--with-api-key", "--api-url", SANDBOX], input="bk_live_k\n"
    )

    assert result.exit_code == 0, result.output
    assert config.get("api_url") == SANDBOX
    assert config.get("org_api_url") == PROD
    assert _org_header(me) is None
    assert f"now applies only to {PROD}" in result.stderr


@respx.mock
def test_login_keeps_an_override_recorded_for_another_api():
    config.set_key("api_url", PROD)
    _saved("org-prod", PROD)
    me = respx.get(f"{SANDBOX}/v1/me").respond(json=ME)

    result = CliRunner().invoke(
        app, ["auth", "login", "--with-api-key", "--api-url", SANDBOX], input="bk_live_k\n"
    )

    assert result.exit_code == 0, result.output
    assert config.get("org_id") == "org-prod"
    assert config.get("org_api_url") == PROD
    assert _org_header(me) is None


@respx.mock
def test_login_to_the_same_api_leaves_a_legacy_override_unbound():
    config.set_key("api_url", SANDBOX)
    _saved("org-legacy", None)
    me = respx.get(f"{SANDBOX}/v1/me").respond(json=ME)

    result = CliRunner().invoke(
        app, ["auth", "login", "--with-api-key", "--api-url", SANDBOX], input="bk_live_k\n"
    )

    assert result.exit_code == 0, result.output
    assert config.get("org_api_url") is None
    assert _org_header(me) == "org-legacy"


def test_logout_keeps_an_override_saved_for_another_api(monkeypatch):
    monkeypatch.setenv("BEAKR_BASE_URL", SANDBOX)
    _saved("org-prod", PROD)

    result = CliRunner().invoke(app, ["auth", "logout"])

    assert result.exit_code == 0, result.output
    assert config.get("org_id") == "org-prod"


def test_logout_clears_the_override_for_this_api(monkeypatch):
    monkeypatch.setenv("BEAKR_BASE_URL", SANDBOX)
    _saved("org-sandbox", SANDBOX)

    result = CliRunner().invoke(app, ["auth", "logout"])

    assert result.exit_code == 0, result.output
    assert config.get("org_id") is None
    assert config.get("org_api_url") is None


def test_org_for_without_any_override_is_none(on_sandbox):
    assert org_override.org_for(SANDBOX) is None
