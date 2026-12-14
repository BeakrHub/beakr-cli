"""``beakr kb log``, ``kb proposals ls`` and ``kb ls`` filtered by who wrote a change.

The REST routes these commands read take no author filter, so a command given
one reads the Knowledge door (``POST /v1/knowledge/wiki/command``) with the
door's own argument names. Without a filter each command must keep the request
and the output it had.
"""

from __future__ import annotations

import json

import pytest
import respx
from typer.testing import CliRunner

from beakr_cli.main import internal_app as app

API = "https://api.test"
PAGE_ID = "33333333-3333-3333-3333-333333333333"
PROJECT = "22222222-2222-2222-2222-222222222222"
PAGES = f"{API}/v1/knowledge/wiki/pages"
PROPOSALS = f"{API}/v1/knowledge/wiki/proposals"
COMMAND = f"{API}/v1/knowledge/wiki/command"
runner = CliRunner()

PAGE = {"id": PAGE_ID, "title": "Onboarding", "page_type": "process", "project_id": PROJECT}
HISTORY_FLAGS = [
    "--by",
    "Ali Chen",
    "--via",
    "codex",
    "--kind",
    "agent",
    "--accepted-by",
    "auto-approve",
    "--since",
    "2026-11-09",
    "--until",
    "2026-11-13",
    "--offset",
    "20",
]
HISTORY_ARGUMENTS = {
    "by": "Ali Chen",
    "via": "codex",
    "kind": "agent",
    "accepted_by": "auto-approve",
    "since": "2026-11-09",
    "until": "2026-11-13",
    "offset": 20,
}


@pytest.fixture(autouse=True)
def authenticated(monkeypatch):
    monkeypatch.setenv("BEAKR_API_URL", API)
    monkeypatch.setenv("BEAKR_API_KEY", "bk_live_test")


def _door(text: str, **extra: object) -> dict:
    return {
        "content": [{"type": "text", "text": text}],
        "outcome": {"status": "success"},
        **extra,
    }


def _envelope(rows: list[dict]) -> dict:
    return {"data": rows, "next_cursor": None, "has_more": False}


def _sent(route: respx.Route) -> dict:
    return json.loads(route.calls.last.request.content)


# ---------------------------------------------------------------------------
# kb log
# ---------------------------------------------------------------------------


@respx.mock
def test_log_filters_reach_the_door_under_its_argument_names():
    door = respx.post(COMMAND).respond(json=_door('Filters: by "Ali Chen".\nrev 4  Launch Plan'))
    result = runner.invoke(app, ["kb", "log", "--project", PROJECT, *HISTORY_FLAGS])
    assert result.exit_code == 0, result.output
    assert _sent(door) == {"command": "log", "scope": PROJECT, **HISTORY_ARGUMENTS}
    # The door's text, as the other door commands print it.
    assert 'Filters: by "Ali Chen".' in result.stdout
    assert "rev 4  Launch Plan" in result.stdout


@respx.mock
def test_log_of_one_page_with_a_filter_reads_the_door_not_the_revisions_route():
    respx.get(f"{PAGES}/{PAGE_ID}").respond(json=PAGE)
    revisions = respx.get(f"{PAGES}/{PAGE_ID}/revisions").respond(json=_envelope([]))
    door = respx.post(COMMAND).respond(json=_door("rev 2  Ali Chen via codex"))
    result = runner.invoke(app, ["kb", "log", PAGE_ID, "--project", PROJECT, "--via", "codex"])
    assert result.exit_code == 0, result.output
    assert not revisions.called
    assert _sent(door) == {"command": "log", "scope": PROJECT, "page": PAGE_ID, "via": "codex"}


@respx.mock
def test_log_of_one_page_without_a_filter_still_reads_the_revisions_route():
    respx.get(f"{PAGES}/{PAGE_ID}").respond(json=PAGE)
    revision = {"revision": 3, "compiled_by": "human:1", "summary": "Edit", "created_at": "2026"}
    revisions = respx.get(f"{PAGES}/{PAGE_ID}/revisions").respond(json=_envelope([revision]))
    door = respx.post(COMMAND).respond(json=_door("unused"))
    result = runner.invoke(app, ["kb", "log", PAGE_ID, "--project", PROJECT, "--json"])
    assert result.exit_code == 0, result.output
    assert revisions.called
    assert not door.called
    assert json.loads(result.stdout) == [revision]


@respx.mock
def test_log_without_a_page_or_filter_sends_the_door_no_filter_argument():
    door = respx.post(COMMAND).respond(json=_door("rev 4  Launch Plan"))
    result = runner.invoke(app, ["kb", "log", "--project", PROJECT])
    assert result.exit_code == 0, result.output
    assert _sent(door) == {"command": "log", "scope": PROJECT}


@respx.mock
def test_a_filtered_log_as_json_is_the_doors_reply_with_its_coverage():
    reply = _door(
        'Filters: via "codex" (client or agent prefix).',
        coverage={"returned": 20, "complete": False, "next_offset": 20},
        next=[{"command": "log", "arguments": {"via": "codex", "offset": 20}}],
    )
    respx.post(COMMAND).respond(json=reply)
    result = runner.invoke(app, ["kb", "log", "--project", PROJECT, "--via", "codex", "--json"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == reply


@respx.mock
def test_a_refused_filter_prints_the_doors_reason_and_fails():
    reply = {
        "content": [{"type": "text", "text": "log: more than one person matches 'Ali'."}],
        "outcome": {"status": "error", "error_code": "person_ambiguous"},
    }
    respx.post(COMMAND).respond(json=reply)
    result = runner.invoke(app, ["kb", "log", "--project", PROJECT, "--by", "Ali"])
    assert result.exit_code == 1
    assert "more than one person matches" in result.stdout


# ---------------------------------------------------------------------------
# kb proposals ls
# ---------------------------------------------------------------------------


@respx.mock
def test_proposals_filters_reach_the_door_with_status_and_limit():
    listing = respx.get(PROPOSALS).respond(json=_envelope([]))
    door = respx.post(COMMAND).respond(json=_door('Filters: filed by "Ali Chen".\n1 proposal'))
    result = runner.invoke(
        app,
        [
            "kb",
            "proposals",
            "ls",
            "--project",
            PROJECT,
            "--status",
            "accepted",
            "--limit",
            "5",
            *HISTORY_FLAGS,
        ],
    )
    assert result.exit_code == 0, result.output
    assert not listing.called
    assert _sent(door) == {
        "command": "proposals",
        "scope": PROJECT,
        "status": "accepted",
        "limit": 5,
        **HISTORY_ARGUMENTS,
    }
    assert 'Filters: filed by "Ali Chen".' in result.stdout


@respx.mock
def test_filtered_proposals_without_a_project_are_not_scoped_like_the_unfiltered_listing():
    # The unfiltered listing names no project unless one is passed; the filtered
    # one must cover the same proposals, not the directory's default project.
    door = respx.post(COMMAND).respond(json=_door("No matching proposals."))
    result = runner.invoke(app, ["kb", "proposals", "ls", "--via", "codex"])
    assert result.exit_code == 0, result.output
    assert _sent(door) == {
        "command": "proposals",
        "status": "pending",
        "limit": 50,
        "via": "codex",
    }


@respx.mock
def test_proposals_without_a_filter_still_read_the_list_route():
    listing = respx.get(PROPOSALS).respond(json=_envelope([]))
    door = respx.post(COMMAND).respond(json=_door("unused"))
    result = runner.invoke(app, ["kb", "proposals", "ls", "--project", PROJECT, "--json"])
    assert result.exit_code == 0, result.output
    assert not door.called
    params = listing.calls[0].request.url.params
    assert dict(params) == {"status": "pending", "limit": "50", "project_id": PROJECT}
    assert json.loads(result.stdout) == []


@respx.mock
def test_filtered_proposals_refuse_a_cursor():
    door = respx.post(COMMAND).respond(json=_door("unused"))
    result = runner.invoke(app, ["kb", "proposals", "ls", "--by", "me", "--cursor", "abc"])
    assert result.exit_code == 2
    assert "--offset" in result.output
    assert not door.called


# ---------------------------------------------------------------------------
# kb ls
# ---------------------------------------------------------------------------


@respx.mock
def test_ls_filters_reach_the_door_under_its_argument_names():
    pages = respx.get(PAGES).respond(json=_envelope([]))
    door = respx.post(COMMAND).respond(
        json=_door('1 matching page(s):\nFilters: created by "Ali".')
    )
    result = runner.invoke(
        app,
        [
            "kb",
            "ls",
            "--project",
            PROJECT,
            "--type",
            "decision",
            "--limit",
            "40",
            "--after-title",
            "Launch Plan",
            "--created-by",
            "Ali Chen",
            "--created-via",
            "claude-code",
            "--created-since",
            "2026-11-01",
            "--changed-by",
            "me",
            "--changed-via",
            "codex",
            "--changed-since",
            "2026-11-09T14:00:00-05:00",
        ],
    )
    assert result.exit_code == 0, result.output
    assert not pages.called
    assert _sent(door) == {
        "command": "ls",
        "scope": PROJECT,
        "page_type": "decision",
        "limit": 40,
        "after_title": "Launch Plan",
        "created_by": "Ali Chen",
        "created_via": "claude-code",
        "created_since": "2026-11-01",
        "changed_by": "me",
        "changed_via": "codex",
        "changed_since": "2026-11-09T14:00:00-05:00",
    }
    assert 'Filters: created by "Ali".' in result.stdout


@respx.mock
def test_filtered_ls_under_a_parent_sends_the_parents_id():
    respx.get(f"{PAGES}/by-title").respond(json=PAGE)
    door = respx.post(COMMAND).respond(json=_door("No matching pages."))
    result = runner.invoke(
        app, ["kb", "ls", "--project", PROJECT, "--parent", "Onboarding", "--changed-via", "codex"]
    )
    assert result.exit_code == 0, result.output
    assert _sent(door) == {
        "command": "ls",
        "scope": PROJECT,
        "parent": PAGE_ID,
        "changed_via": "codex",
    }


@respx.mock
def test_filtered_ls_across_all_scopes_names_no_project():
    door = respx.post(COMMAND).respond(json=_door("No matching pages."))
    result = runner.invoke(app, ["kb", "ls", "--project", PROJECT, "--all", "--changed-by", "me"])
    assert result.exit_code == 0, result.output
    assert _sent(door) == {"command": "ls", "changed_by": "me"}


@respx.mock
def test_ls_without_a_filter_still_reads_the_pages_route():
    pages = respx.get(PAGES).respond(json=_envelope([PAGE]))
    door = respx.post(COMMAND).respond(json=_door("unused"))
    result = runner.invoke(app, ["kb", "ls", "--project", PROJECT, "--json"])
    assert result.exit_code == 0, result.output
    assert not door.called
    assert pages.calls[0].request.url.params["project_id"] == PROJECT
    assert json.loads(result.stdout) == [PAGE]


@pytest.mark.parametrize("flags", [["--roots"], ["--cursor", "abc"], ["--json", "--envelope"]])
@respx.mock
def test_filtered_ls_refuses_the_options_only_the_pages_route_has(flags):
    door = respx.post(COMMAND).respond(json=_door("unused"))
    result = runner.invoke(app, ["kb", "ls", "--project", PROJECT, "--created-by", "me", *flags])
    assert result.exit_code == 2
    assert "author filter" in result.output
    assert not door.called


@respx.mock
def test_after_title_without_a_filter_is_a_usage_error():
    pages = respx.get(PAGES).respond(json=_envelope([]))
    result = runner.invoke(app, ["kb", "ls", "--project", PROJECT, "--after-title", "Launch"])
    assert result.exit_code == 2
    assert "--cursor" in result.output
    assert not pages.called


# ROOT CAUSE (live check 2026-11-13, capture cli/12_log_alpha.txt): `kb log
# <page>` without a filter reads the revisions route and printed each row's
# storage stamp (`by=proposal:<uuid>`, `by=api:<uuid>:beakr-cli`), while the
# filtered form, which is the door's text, named the person and their agent.
# The route's rows carry the same facts as `writer` and `attribution`.
_STAMPED_REVISIONS = [
    {
        "revision": 6,
        "compiled_by": "api:92f34b40-9d0c-429e-8e7a-e260c8998df3:beakr-cli",
        "writer": "Blake Rivers via beakr-cli (applied directly)",
        "attribution": {"kind": "agent", "person": "Blake Rivers", "agent": "beakr-cli"},
        "created_at": "2026-11-10T23:30:00",
    },
    {
        "revision": 5,
        "compiled_by": "health_agent",
        "attribution": {"kind": "beakr", "process": "health_agent"},
        "created_at": "2026-11-09T12:00:00",
    },
    {
        "revision": 4,
        "compiled_by": "gpt-6-luna",
        "attribution": {
            "kind": "beakr",
            "model": "gpt-6-luna",
            "person": "Blake Rivers",
            "client": "codex/1.4",
        },
        "created_at": "2026-11-07T12:00:00",
    },
    {
        "revision": 3,
        "compiled_by": "proposal:179c343c-9f18-4653-a76b-7d80b3126281",
        "writer": "Avery Stone via codex/1.4 (proposal 179c343c, accepted by auto-approve)",
        "attribution": {"kind": "agent", "person": "Avery Stone", "agent": "codex/1.4"},
        "created_at": "2026-11-05T12:00:00",
    },
    {
        # An engine that sends the structured attribution and no sentence.
        "revision": 2,
        "compiled_by": "proposal:d9811dd7-75e3-45e8-8cff-0492bd875812",
        "attribution": {
            "kind": "agent",
            "person": "Avery Stone",
            "client": "beakr-mcp/0.4.0",
            "agent": "claude-code/2.1",
            "accepted_by": "Avery Stone",
        },
        "created_at": "2026-11-03T12:00:00",
    },
    {
        "revision": 1,
        "compiled_by": "human:92f34b40-9d0c-429e-8e7a-e260c8998df3",
        "editor_name": "Avery Stone",
        "attribution": {"kind": "person", "person": "Avery Stone"},
        "created_at": "2026-11-01T12:00:00",
    },
    # No attribution at all (an older engine): the stamp is all there is.
    {"revision": 0, "compiled_by": "system", "created_at": "2026-10-31T12:00:00"},
]


@respx.mock
def test_unfiltered_log_names_the_person_and_agent_not_the_storage_stamp() -> None:
    respx.get(f"{PAGES}/{PAGE_ID}").respond(json=PAGE)
    respx.get(f"{PAGES}/{PAGE_ID}/revisions").respond(
        json={"data": _STAMPED_REVISIONS, "has_more": False, "next_cursor": None, "total": 7}
    )

    result = runner.invoke(app, ["kb", "log", PAGE_ID, "--project", PROJECT])

    assert result.exit_code == 0, result.output
    writers = [
        line.split("\t")[2] for line in result.stdout.splitlines() if line.startswith("rev=")
    ]
    assert writers == [
        "by=Blake Rivers via beakr-cli (applied directly)",
        "by=health_agent",
        "by=gpt-6-luna (for Blake Rivers via codex/1.4)",
        "by=Avery Stone via codex/1.4 (proposal 179c343c, accepted by auto-approve)",
        "by=Avery Stone via claude-code/2.1 (accepted by Avery Stone)",
        "by=Avery Stone",
        "by=system",
    ]
    assert "proposal:" not in result.stdout and "api:" not in result.stdout


# Root cause (sandbox, 2026-11-15): `beakr kb log` had --offset but no --limit,
# although the door's `log` takes one and every other listing has the flag, so
# an agent could not ask for fewer or more revisions, and a cut reply's
# continuation carrying a limit could not be spelled as `kb log`.
@respx.mock
def test_log_limit_reaches_the_door():
    door = respx.post(COMMAND).respond(json=_door("rev 4  Launch Plan"))
    result = runner.invoke(app, ["kb", "log", "--project", PROJECT, "--limit", "5"])
    assert result.exit_code == 0, result.output
    assert _sent(door) == {"command": "log", "scope": PROJECT, "limit": 5}


@respx.mock
def test_log_of_one_page_with_a_limit_reads_the_door_not_the_revisions_route():
    respx.get(f"{PAGES}/{PAGE_ID}").respond(json=PAGE)
    revisions = respx.get(f"{PAGES}/{PAGE_ID}/revisions").respond(json=_envelope([]))
    door = respx.post(COMMAND).respond(json=_door("rev 2  Ali Chen via codex"))
    result = runner.invoke(app, ["kb", "log", PAGE_ID, "--project", PROJECT, "-n", "3"])
    assert result.exit_code == 0, result.output
    assert not revisions.called
    assert _sent(door) == {"command": "log", "scope": PROJECT, "page": PAGE_ID, "limit": 3}


# ---------------------------------------------------------------------------
# --run, --parent-session, --view and --session current (who did what)
# ---------------------------------------------------------------------------
# The Knowledge door's `log` and `proposals` take `run`, `parent_session` and
# `view: "sessions"`; the CLI passes them through. `current` is this agent's own
# session, the one the CLI sends as X-Beakr-Session.

WHO_COMMANDS = [["kb", "log"], ["kb", "proposals", "ls"]]


@respx.mock
@pytest.mark.parametrize("command", WHO_COMMANDS)
def test_run_and_parent_session_are_passed_to_the_door(command) -> None:
    door = respx.post(COMMAND).respond(json=_door("none"))
    argv = [
        *command,
        "--run",
        "01a24790-dcf3-7b53-8f48-8d106d737d15",
        "--parent-session",
        "421a41f6-c0cd-4b40-b390-7f1eca784966",
    ]

    result = runner.invoke(app, argv)

    assert result.exit_code == 0, result.output
    sent = _sent(door)
    assert sent["command"] == command[1]
    assert sent["run"] == "01a24790-dcf3-7b53-8f48-8d106d737d15"
    assert sent["parent_session"] == "421a41f6-c0cd-4b40-b390-7f1eca784966"


@respx.mock
def test_view_sessions_is_passed_to_the_door_on_log() -> None:
    door = respx.post(COMMAND).respond(json=_door("none"))

    result = runner.invoke(app, ["kb", "log", "--view", "sessions", "--since", "7d"])

    assert result.exit_code == 0, result.output
    assert _sent(door)["view"] == "sessions"


def test_proposals_ls_has_no_view_option() -> None:
    # The door's `view: "sessions"` is on `log` only.
    result = runner.invoke(app, ["kb", "proposals", "ls", "--view", "sessions"])

    assert result.exit_code == 2


@respx.mock
@pytest.mark.parametrize("command", WHO_COMMANDS)
def test_session_current_is_sent_for_the_door_to_resolve_exactly(monkeypatch, command) -> None:
    # The door resolves `current` from X-Beakr-Session exactly; a full key
    # would match as a prefix.
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "421a41f6-c0cd-4b40-b390-7f1eca784966")
    door = respx.post(COMMAND).respond(json=_door("none"))

    result = runner.invoke(app, [*command, "--session", "current"])

    assert result.exit_code == 0, result.output
    assert _sent(door)["session"] == "current"
    assert door.calls.last.request.headers["x-beakr-session"] == (
        "421a41f6-c0cd-4b40-b390-7f1eca784966"
    )


@respx.mock
@pytest.mark.parametrize("command", WHO_COMMANDS)
def test_parent_session_current_is_this_agents_full_session(monkeypatch, command) -> None:
    # parent_session takes full keys only, so `current` is resolved here.
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "421a41f6-c0cd-4b40-b390-7f1eca784966")
    door = respx.post(COMMAND).respond(json=_door("none"))

    result = runner.invoke(app, [*command, "--parent-session", "current"])

    assert result.exit_code == 0, result.output
    assert _sent(door)["parent_session"] == "421a41f6-c0cd-4b40-b390-7f1eca784966"


@respx.mock
def test_current_follows_beakr_session(monkeypatch) -> None:
    monkeypatch.setenv("BEAKR_SESSION", "nightly-7")
    door = respx.post(COMMAND).respond(json=_door("none"))

    result = runner.invoke(app, ["kb", "log", "--parent-session", "current"])

    assert result.exit_code == 0, result.output
    assert _sent(door)["parent_session"] == "nightly-7"


@respx.mock
@pytest.mark.parametrize("command", WHO_COMMANDS)
def test_current_without_an_agent_session_is_refused(command) -> None:
    door = respx.post(COMMAND).respond(json=_door("none"))

    result = runner.invoke(app, [*command, "--session", "current"])

    assert result.exit_code == 2, result.output
    assert "no agent session is known" in result.output
    assert not door.called


@respx.mock
def test_a_printed_session_label_is_passed_as_given() -> None:
    # The engine prints a UUIDv7 session by its random tail and accepts it back.
    door = respx.post(COMMAND).respond(json=_door("none"))

    result = runner.invoke(app, ["kb", "log", "--session", "8d106d737d15"])

    assert result.exit_code == 0, result.output
    assert _sent(door)["session"] == "8d106d737d15"


def test_the_help_names_the_session_forms_and_the_examples() -> None:
    for command in WHO_COMMANDS:
        output = runner.invoke(app, [*command, "--help"]).output
        # Rich wraps option help inside a box; drop the box to read it as prose.
        text = " ".join(output.translate({ord(c): " " for c in "│╭╮╰╯─"}).split())
        assert "a full id, the label as printed, or `current` for this agent's own session" in text
        assert "a name, email, user id or me" in text
        assert "--session current" in text
        assert "--parent-session current" in text
        assert "--by sarah --kind agent" in text


@respx.mock
@pytest.mark.parametrize("command", WHO_COMMANDS)
def test_the_new_arguments_are_sent_only_when_their_flag_is_used(command) -> None:
    # An engine older than these arguments refuses them, so a command that
    # does not use them must not send them.
    door = respx.post(COMMAND).respond(json=_door("none"))

    result = runner.invoke(app, [*command, "--by", "me", "--session", "1f7a2c3e"])

    assert result.exit_code == 0, result.output
    sent = _sent(door)
    assert sent["session"] == "1f7a2c3e"
    assert not {"run", "parent_session", "view"} & set(sent)
