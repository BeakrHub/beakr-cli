import pytest
import respx
from typer.testing import CliRunner

from beakr_cli.main import app


def test_whoami_reports_environment_scope_over_stored_config(monkeypatch) -> None:
    monkeypatch.setenv("BEAKR_ORG_ID", "org-from-env")
    monkeypatch.setenv("BEAKR_PROJECT_ID", "project-from-env")
    monkeypatch.setattr(
        "beakr_cli.commands.auth._me_and_active_org",
        lambda: (
            {
                "user": {"display_name": "Sarah Chen"},
                "personal_org": {"name": "Example University"},
            },
            None,
        ),
    )
    monkeypatch.setattr("beakr_cli.commands.auth.config.get", lambda _key: "stale-config")

    result = CliRunner().invoke(app, ["auth", "whoami"])

    assert result.exit_code == 0
    assert "Org override: org-from-env" in result.output
    assert "Scope: project project-from-env" in result.output
    assert "Scope: none" not in result.output


@respx.mock
@pytest.mark.parametrize("command", [["whoami"], ["auth", "whoami"]])
def test_whoami_exits_with_the_auth_code_when_the_credential_is_refused(
    monkeypatch, command: list[str]
) -> None:
    # Root cause: _whoami turned every failure into exit 1, so an expired or
    # revoked token was indistinguishable from an outage; the documented
    # authentication exit code is 3.
    monkeypatch.setenv("BEAKR_API_URL", "https://api.test")
    monkeypatch.setenv("BEAKR_API_KEY", "bk_revoked")
    respx.get("https://api.test/v1/me").respond(
        401, json={"error": {"code": "unauthorized", "message": "The API key was revoked."}}
    )

    result = CliRunner().invoke(app, command)

    assert result.exit_code == 3, result.output
    assert "revoked" in result.output


def test_whoami_without_any_credential_exits_with_the_auth_code() -> None:
    result = CliRunner().invoke(app, ["whoami"])

    assert result.exit_code == 3, result.output


@respx.mock
def test_whoami_still_exits_1_when_the_api_fails(monkeypatch) -> None:
    monkeypatch.setenv("BEAKR_API_URL", "https://api.test")
    monkeypatch.setenv("BEAKR_API_KEY", "bk_live")
    respx.get("https://api.test/v1/me").respond(500, json={"detail": "boom"})
    monkeypatch.setattr("time.sleep", lambda _s: None)

    result = CliRunner().invoke(app, ["whoami"])

    assert result.exit_code == 1, result.output


@respx.mock
@pytest.mark.parametrize("json_out", [False, True])
def test_whoami_names_the_org_requests_act_in_not_the_personal_org(
    monkeypatch, json_out: bool
) -> None:
    # Root cause: whoami printed /v1/me's personal_org, but a sign-in's requests
    # act in its active org, which follows the web app. After an org switch in
    # the web app whoami still said the personal org while every command read
    # another one (sandbox QA, 20 Dec 2026).
    monkeypatch.setenv("BEAKR_API_URL", "https://api.test")
    monkeypatch.setenv("BEAKR_API_KEY", "bk_live")
    respx.get("https://api.test/v1/me").respond(
        json={"user": {"display_name": "Sarah Chen"}, "personal_org": {"name": "Personal Lab"}}
    )
    respx.get("https://api.test/v1/me/organization").respond(
        json={"id": "org-2", "name": "Example University"}
    )

    result = CliRunner().invoke(app, ["whoami", *(["--json"] if json_out else [])])

    assert result.exit_code == 0, result.output
    if json_out:
        assert '"active_org"' in result.output
        assert "Example University" in result.output
    else:
        assert "Org:   Example University" in result.output
        assert "Personal Lab" not in result.output


@respx.mock
def test_whoami_falls_back_to_the_personal_org_when_the_active_org_is_not_answered(
    monkeypatch,
) -> None:
    monkeypatch.setenv("BEAKR_API_URL", "https://api.test")
    monkeypatch.setenv("BEAKR_API_KEY", "bk_live")
    monkeypatch.setattr("time.sleep", lambda _s: None)
    respx.get("https://api.test/v1/me").respond(
        json={"user": {"display_name": "Sarah Chen"}, "personal_org": {"name": "Personal Lab"}}
    )
    respx.get("https://api.test/v1/me/organization").respond(404, json={"detail": "Not Found"})

    result = CliRunner().invoke(app, ["whoami"])

    assert result.exit_code == 0, result.output
    assert "Org:   Personal Lab" in result.output
