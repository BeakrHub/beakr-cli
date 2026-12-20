"""``beakr integrations``, ``beakr usage`` and ``beakr trace`` (mocked engine routes)."""

from __future__ import annotations

import json

import httpx
import pytest
import respx
from typer.testing import CliRunner

from beakr_cli.main import internal_app as app

API = "https://api.test"
runner = CliRunner()


@pytest.fixture(autouse=True)
def authenticated(monkeypatch):
    monkeypatch.setenv("BEAKR_API_URL", API)
    monkeypatch.setenv("BEAKR_API_KEY", "bk_live_test")


@pytest.fixture
def rendered(monkeypatch):
    """Render tables, as in a terminal, instead of JSON for a pipe."""
    monkeypatch.setattr("beakr_cli.output.is_piped", lambda: False)


@respx.mock
def test_integrations_ls_lists_connections():
    respx.get(f"{API}/v1/integrations").respond(
        200,
        json={
            "data": [
                {
                    "id": "c1",
                    "provider": "gdrive:nango",
                    "label": "Work",
                    "scope": "user",
                    "health_status": "healthy",
                    "projects": [{"project_id": "p1"}],
                }
            ]
        },
    )
    result = runner.invoke(app, ["integrations", "ls", "--json"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["data"][0]["id"] == "c1"


@respx.mock
def test_integrations_connect_prints_the_link_without_opening_when_asked(monkeypatch):
    opened = []
    monkeypatch.setattr("webbrowser.open", lambda url: opened.append(url) or True)
    route = respx.post(f"{API}/v1/integrations/slack/connect").respond(
        200, json={"provider": "slack", "connect_url": "https://connect.example/x"}
    )
    result = runner.invoke(app, ["integrations", "connect", "slack", "--org", "--no-browser"])
    assert result.exit_code == 0, result.output
    assert "https://connect.example/x" in result.output
    assert opened == []
    assert json.loads(route.calls.last.request.content) == {"scope": "org"}


@respx.mock
def test_integrations_coverage_renders_reasons(rendered):
    respx.get(f"{API}/v1/integrations/c1/coverage").respond(
        200,
        json={
            "known": 10,
            "indexed": 8,
            "compiled": 6,
            "not_readable": 1,
            "removed": 0,
            "not_compiled": {"skipped": {"duplicate_content": 2}},
        },
    )
    result = runner.invoke(app, ["integrations", "coverage", "c1"])
    assert result.exit_code == 0, result.output
    assert "compiled 6" in result.output and "duplicate_content" in result.output


@respx.mock
def test_integrations_sync_passes_the_project():
    route = respx.post(f"{API}/v1/integrations/c1/sync").respond(
        202, json={"results": [{"project_id": "p1", "name": "Assays", "status": "queued"}]}
    )
    result = runner.invoke(app, ["integrations", "sync", "c1", "--project", "p1"])
    assert result.exit_code == 0, result.output
    assert route.calls.last.request.url.params["project_id"] == "p1"
    assert "queued" in result.output


@respx.mock
def test_integrations_rm_requires_yes_when_not_interactive():
    route = respx.delete(f"{API}/v1/integrations/c1").respond(200, json={"ok": True})
    refused = runner.invoke(app, ["integrations", "rm", "c1"])
    assert refused.exit_code != 0 and not route.called
    done = runner.invoke(app, ["integrations", "rm", "c1", "--yes"])
    assert done.exit_code == 0 and route.called


@respx.mock
def test_integrations_scope_refusal_maps_to_an_auth_exit_code():
    respx.get(f"{API}/v1/integrations").respond(
        403,
        json={
            "detail": {"code": "insufficient_scope", "message": "lacks integrations:read"},
            "error": {"code": "insufficient_scope", "message": "lacks integrations:read"},
        },
    )
    result = runner.invoke(app, ["integrations", "ls"])
    assert result.exit_code == 3


def _usage_page(rows, *, cursor=None, total=None):
    return {
        "group_by": "user,project",
        "dimensions": ["user", "project"],
        "from": "2026-09-01T00:00:00+00:00",
        "to": "2026-10-01T00:00:00+00:00",
        "scope": "org",
        "data": rows,
        "next_cursor": cursor,
        "has_more": cursor is not None,
        "total": total
        or {
            "active_users": 2,
            "reads": {"searches": 5, "page_views": 3, "research_runs": 1},
            "writes": {"proposals": 4, "facts_added": 2, "accepts": 1, "edits": 0},
            "calls": 3,
            "tokens": 900,
            "cost_usd": 1.5,
        },
    }


def _usage_row(name, project, searches):
    return {
        "user": "u-" + name,
        "user_name": name,
        "user_email": f"{name}@example.com",
        "project": "p1",
        "project_name": project,
        "active_users": 1,
        "reads": {"searches": searches, "page_views": 1, "research_runs": 0},
        "writes": {"proposals": 2, "facts_added": 1, "accepts": 0, "edits": 0},
        "calls": 1,
        "tokens": 300,
        "cost_usd": 0.5,
    }


@respx.mock
def test_usage_groups_by_person_and_project_and_follows_the_cursor(rendered):
    route = respx.get(f"{API}/v1/usage").mock(
        side_effect=[
            httpx.Response(200, json=_usage_page([_usage_row("Ada", "Assays", 3)], cursor="c2")),
            httpx.Response(200, json=_usage_page([_usage_row("Lin", "Assays", 2)])),
        ]
    )
    result = runner.invoke(
        app, ["usage", "--group-by", "user,project", "--org", "--from", "2026-09-01"]
    )
    assert result.exit_code == 0, result.output
    assert "Ada" in result.output and "Lin" in result.output and "Assays" in result.output
    assert "Total: 2 active, 5 searches" in result.output
    first, second = (call.request.url.params for call in route.calls)
    assert first["group_by"] == "user,project" and first["scope"] == "org"
    assert first["from"] == "2026-09-01" and "cursor" not in first
    assert second["cursor"] == "c2"


@respx.mock
def test_usage_says_what_your_own_report_leaves_out(rendered):
    # `usage -P <project>` showed $32.02 of a project's $60.56 with no word that
    # other people and Beakr's own upkeep were not counted.
    page = _usage_page([_usage_row("Ada", "Assays", 3)])
    respx.get(f"{API}/v1/usage").mock(
        side_effect=[
            httpx.Response(
                200,
                json={**page, "scope": "self", "not_included": ["other_people", "beakr_upkeep"]},
            ),
            # A server from before the field.
            httpx.Response(200, json={**page, "scope": "self"}),
            httpx.Response(200, json={**page, "scope": "org", "not_included": []}),
        ]
    )
    mine = runner.invoke(app, ["usage"])
    older = runner.invoke(app, ["usage"])
    everyone = runner.invoke(app, ["usage", "--org"])
    for result in (mine, older):
        text = " ".join(result.output.split())
        assert "This is your own usage. It never counts other people's usage" in text
        assert "--org" in text
    assert "your own usage" not in everyone.output


@respx.mock
def test_usage_csv_writes_the_export(tmp_path):
    body = "user,user_name\r\nu-Ada,Ada\r\n"
    route = respx.get(f"{API}/v1/usage").respond(
        200, text=body, headers={"content-type": "text/csv"}
    )
    target = tmp_path / "usage.csv"
    result = runner.invoke(app, ["usage", "-g", "user", "--org", "--csv", "--output", str(target)])
    assert result.exit_code == 0, result.output
    assert target.read_bytes() == body.encode()
    assert route.calls.last.request.url.params["format"] == "csv"


@respx.mock
def test_usage_csv_to_a_pipe_is_the_bytes_the_server_sent():
    body = "user,user_name\r\nu-Ada,Ada\r\n"
    respx.get(f"{API}/v1/usage").respond(200, text=body, headers={"content-type": "text/csv"})
    result = runner.invoke(app, ["usage", "-g", "user", "--org", "--csv"])
    assert result.exit_code == 0, result.output
    assert result.stdout_bytes == body.encode()


def test_usage_tells_two_people_with_one_name_apart():
    # The table wraps names, so this checks the label each row gets.
    from beakr_cli.commands.usage import _label

    ada, other = _usage_row("Ada", "Assays", 1), _usage_row("Ada", "Assays", 2)
    other["user"], other["user_email"] = "u-ada2", "ada2@example.com"
    shared = frozenset({"Ada"})
    assert _label(ada, "user", shared_names=shared) == "Ada <Ada@example.com>"
    assert _label(other, "user", shared_names=shared) == "Ada <ada2@example.com>"
    assert _label(other, "user") == "Ada"


@respx.mock
def test_usage_refuses_a_page_that_says_more_follow_without_a_cursor():
    respx.get(f"{API}/v1/usage").respond(
        200, json={**_usage_page([_usage_row("Ada", "Assays", 1)]), "has_more": True}
    )
    result = runner.invoke(app, ["usage", "-g", "user", "--org"])
    assert result.exit_code != 0
    assert "no cursor" in result.output


@respx.mock
def test_usage_stops_on_a_repeated_cursor():
    page = _usage_page([_usage_row("Ada", "Assays", 1)], cursor="same")
    route = respx.get(f"{API}/v1/usage").respond(200, json=page)
    result = runner.invoke(app, ["usage", "-g", "user", "--org"])
    assert result.exit_code != 0
    assert "repeated" in result.output
    assert route.call_count == 2


@respx.mock
def test_usage_keeps_a_name_on_one_line(rendered):
    row = _usage_row("Ada", "Assays", 1)
    row["user_name"] = "Ada\nFAKE ROW 9999"
    respx.get(f"{API}/v1/usage").respond(200, json=_usage_page([row]))
    result = runner.invoke(app, ["usage", "-g", "user", "--org"])
    assert result.exit_code == 0, result.output
    # The name's newline became a space: "Ada" and "FAKE" share a line.
    assert "Ada FAKE" in result.output


def test_usage_takes_csv_or_json_not_both():
    result = runner.invoke(app, ["usage", "--csv", "--json"])
    assert result.exit_code == 2


def test_usage_rejects_an_unknown_grouping():
    result = runner.invoke(app, ["usage", "--group-by", "week"])
    assert result.exit_code == 2
    result = runner.invoke(app, ["usage", "--group-by", "user,week"])
    assert result.exit_code == 2


@respx.mock
def test_trace_shows_inputs_and_actors(rendered):
    respx.get(f"{API}/v1/trace/page/p1").respond(
        200,
        json={
            "kind": "page",
            "id": "p1",
            "title": "Pump",
            "inputs": [{"source_type": "artifact", "title": "assay.pdf"}],
            "runs": [{"id": "e1", "type": "compile", "status": "completed"}],
            "versions": [{"revision": 1}],
            "actors": [{"user_id": "u1", "roles": ["proposed"]}],
        },
    )
    result = runner.invoke(app, ["trace", "page", "p1"])
    assert result.exit_code == 0, result.output
    assert "assay.pdf" in result.output and "u1: proposed" in result.output


def test_trace_rejects_an_unknown_kind():
    assert runner.invoke(app, ["trace", "thread", "x"]).exit_code == 2


@respx.mock
def test_trace_not_found_maps_to_exit_code_4():
    respx.get(f"{API}/v1/trace/run/r9").mock(
        return_value=httpx.Response(404, json={"detail": "Run not found"})
    )
    assert runner.invoke(app, ["trace", "run", "r9"]).exit_code == 4


# SPEC-360: `beakr trace <id>` finds the kind itself.


@respx.mock
def test_trace_with_only_an_id_finds_its_kind(rendered):
    respx.get(f"{API}/v1/trace/page/x1").respond(404, json={"detail": "not found"})
    respx.get(f"{API}/v1/trace/output/x1").respond(
        200, json={"kind": "output", "id": "x1", "title": "Q3 report", "inputs": []}
    )
    respx.get(f"{API}/v1/trace/run/x1").respond(404, json={"detail": "not found"})
    result = runner.invoke(app, ["trace", "x1"])
    assert result.exit_code == 0, result.output
    assert "Q3 report" in result.output


@respx.mock
def test_trace_with_an_ambiguous_id_names_the_candidates():
    respx.get(f"{API}/v1/trace/page/x2").respond(200, json={"kind": "page", "id": "x2"})
    respx.get(f"{API}/v1/trace/output/x2").respond(404, json={"detail": "not found"})
    respx.get(f"{API}/v1/trace/run/x2").respond(200, json={"kind": "run", "id": "x2"})
    result = runner.invoke(app, ["trace", "x2"])
    assert result.exit_code == 2
    assert "page, run" in result.output


@respx.mock
def test_trace_with_an_unknown_id_is_not_found():
    for kind in ("page", "output", "run"):
        respx.get(f"{API}/v1/trace/{kind}/x3").respond(404, json={"detail": "not found"})
    assert runner.invoke(app, ["trace", "x3"]).exit_code == 4


# C087: a kind the credential may not trace is skipped, not fatal.


def _scope_refusal(scope: str) -> dict:
    return {
        "error": {
            "code": "insufficient_scope",
            "message": f"This needs {scope}",
            "required_scope": scope,
        }
    }


@respx.mock
def test_trace_by_id_refused_for_every_kind_reports_the_scope_not_found():
    respx.get(f"{API}/v1/trace/page/x3").respond(404, json={"detail": "not found"})
    respx.get(f"{API}/v1/trace/output/x3").respond(403, json=_scope_refusal("outputs:read"))
    respx.get(f"{API}/v1/trace/run/x3").respond(403, json=_scope_refusal("agent:run"))
    result = runner.invoke(app, ["trace", "x3"])
    assert result.exit_code == 3, result.output
    assert "outputs:read" in result.output


@respx.mock
def test_trace_by_id_does_not_hide_a_session_requirement():
    respx.get(f"{API}/v1/trace/page/x4").respond(
        403, json={"error": {"code": "session_required", "message": "Sign in in a browser"}}
    )
    respx.get(f"{API}/v1/trace/output/x4").respond(200, json={"kind": "output", "id": "x4"})
    result = runner.invoke(app, ["trace", "x4"])
    assert result.exit_code == 3, result.output


@respx.mock
def test_trace_by_id_does_not_hide_an_authentication_failure():
    respx.get(f"{API}/v1/trace/page/x5").respond(
        401, json={"error": {"code": "unauthorized", "message": "Invalid key"}}
    )
    result = runner.invoke(app, ["trace", "x5"])
    assert result.exit_code == 3, result.output
