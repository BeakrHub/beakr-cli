"""Whole sessions sent by the hooks: agreed once by a person, saved only, never twice.

Every session here is made up.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import httpx
import pytest
import respx
from typer.testing import CliRunner

from beakr_cli import project_binding, prompts, session_upload
from beakr_cli.commands import codex_wrapper, memory, upload_session
from beakr_cli.main import internal_app as app
from beakr_cli.project_binding import capture_enabled
from beakr_cli.session_upload import full_enabled, set_full
from tests.test_upload_session import API, ROOT, SESSION, Stored, _turn, _write

PROJECT = "aaaaaaaa-0000-4000-8000-000000000001"
ORG = "cccccccc-0000-4000-8000-000000000001"


@pytest.fixture(autouse=True)
def lab(monkeypatch, tmp_path) -> Path:
    """A repository bound to a project, with the session started in it."""
    monkeypatch.setenv("BEAKR_API_URL", API)
    monkeypatch.setenv("BEAKR_API_KEY", "bk_live_test")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))
    lab = tmp_path / "lab"
    (lab / ".beakr").mkdir(parents=True)
    binding = {"project_id": PROJECT, "name": "Lab", "base_url": API, "capture": True}
    binding["org_id"] = ORG
    for module in (project_binding, session_upload):
        monkeypatch.setattr(module, "credential_org_id", lambda: ORG)
    (lab / ".beakr/project.json").write_text(json.dumps(binding))
    monkeypatch.chdir(lab)
    return lab


def _session(tmp_path, lab, *more: dict) -> Path:
    asked = _turn("user", "Check the dose.", promptSource="typed", cwd=str(lab))
    turns = [asked, _turn("assistant", "4 mg."), *more]
    return _write(tmp_path / "claude/projects/lab" / f"{SESSION}.jsonl", turns)


def _hook(path: Path, lab: Path, *more: str):
    payload = {"transcript_path": str(path), "cwd": str(lab), "session_id": SESSION}
    args = ["compound", "--hook", "--client", "claude-code", *more]
    result = CliRunner().invoke(app, args, input=json.dumps(payload))
    assert result.exit_code == 0, result.output


def _paths() -> set[str]:
    return {call.request.url.path for call in respx.calls}


_TRACE_ONLY = {"/v1/conversations/traces", "/v1/conversations/conv-1/trace"}


@respx.mock
def test_the_hook_saves_the_whole_session_and_imports_and_compounds_nothing(tmp_path, lab):
    set_full(lab, True)
    path = _session(tmp_path, lab)
    stored = Stored()
    _hook(path, lab)
    assert stored.sent() == [("main", 0, 2)]
    assert stored.starts[0]["project_id"] == PROJECT
    _session(tmp_path, lab, _turn("assistant", "Anything else?"))
    _hook(path, lab)  # after every turn, but not sent every time
    assert stored.sent() == []
    _hook(path, lab, "--force")  # the end of the session
    assert stored.sent() == [("main", 2, 1)]
    assert _paths() == _TRACE_ONLY


@respx.mock
def test_a_session_sent_by_hook_and_by_hand_is_one_record(tmp_path, lab):
    set_full(lab, True)
    path = _session(tmp_path, lab)
    stored = Stored()
    _hook(path, lab, "--force")
    stored.sent()
    # The person agreed for the repository, so an agent there may send it, unasked.
    result = CliRunner().invoke(app, ["conversations", "upload", SESSION, "--json"])
    assert result.exit_code == 0, result.output
    assert stored.sent() == [] and '"new_steps": 0' in result.output


@respx.mock
def test_without_that_yes_the_hook_imports_messages_as_before(tmp_path, lab, monkeypatch):
    path = _session(tmp_path, lab)
    imported = respx.post(f"{API}/v1/conversations/import").respond(
        200, json={"conversation_id": "conv-1", "created": True, "message_count": 2}
    )
    respx.route().respond(200, json={})
    _hook(path, lab, "--force")
    assert imported.called and not _paths() & _TRACE_ONLY


@respx.mock
def test_where_it_is_not_turned_on_nothing_is_sent_instead(tmp_path, lab):
    set_full(lab, True)
    path = _session(tmp_path, lab)
    respx.post(f"{API}/v1/conversations/traces").respond(404, json={"detail": "off"})
    _hook(path, lab, "--force")
    assert _paths() == {"/v1/conversations/traces"}


def test_only_a_person_at_a_terminal_can_agree(lab, monkeypatch):
    assert CliRunner().invoke(app, ["hooks", "capture", "full"]).exit_code == 2
    assert not full_enabled(lab)
    monkeypatch.setattr(prompts._output, "is_interactive", lambda: True)
    monkeypatch.setattr(prompts.typer, "confirm", lambda *_a, **_k: False)
    assert CliRunner().invoke(app, ["hooks", "capture", "full"]).exit_code == 1
    assert not full_enabled(lab)
    monkeypatch.setattr(prompts.typer, "confirm", lambda *_a, **_k: True)
    result = CliRunner().invoke(app, ["hooks", "capture", "full", "--json"])
    assert result.exit_code == 0 and json.loads(result.stdout)["full"] is True
    assert full_enabled(lab)
    # Not in the file a team can commit: one person's yes is not another's.
    assert "full" not in (lab / ".beakr/project.json").read_text()


@pytest.mark.parametrize(("state", "messages"), [("on", True), ("off", False)])
def test_on_and_off_both_end_it(lab, state, messages):
    set_full(lab, True)
    assert CliRunner().invoke(app, ["hooks", "capture", state]).exit_code == 0
    assert not full_enabled(lab) and capture_enabled(lab) is messages


def test_a_repository_bound_to_another_project_needs_a_new_yes(lab):
    set_full(lab, True)
    file = lab / ".beakr/project.json"
    file.write_text(file.read_text().replace(PROJECT, PROJECT.replace("a", "b")))
    assert not full_enabled(lab)


@respx.mock
@pytest.mark.parametrize("org", [None, "cccccccc-0000-4000-8000-000000000002"])
def test_another_or_an_unknown_organization_gets_nothing(tmp_path, lab, monkeypatch, org):
    """Root cause: an organization that could not be looked up passed as the agreed one."""
    set_full(lab, True)
    path = _session(tmp_path, lab)
    monkeypatch.setattr(session_upload, "credential_org_id", lambda: org)
    _hook(path, lab, "--force")
    result = CliRunner().invoke(app, ["conversations", "upload", SESSION])
    assert result.exit_code == 1 and "Nothing was sent" in result.output
    assert not respx.calls


@respx.mock
@pytest.mark.parametrize("by_hook", [True, False])
def test_a_yes_withdrawn_while_the_session_is_read_stops_it(tmp_path, lab, monkeypatch, by_hook):
    """Root cause: the yes was looked up once, before minutes of reading."""
    set_full(lab, True)
    path = _session(tmp_path, lab)
    module = session_upload if by_hook else upload_session
    read = module.read_trace

    def withdrawn(*args):
        set_full(lab, False)
        return read(*args)

    monkeypatch.setattr(module, "read_trace", withdrawn)
    if by_hook:
        _hook(path, lab, "--force")
    else:
        assert CliRunner().invoke(app, ["conversations", "upload", SESSION]).exit_code == 1
    assert not respx.calls


def test_a_binding_that_names_no_organization_cannot_be_agreed_to(lab):
    file = lab / ".beakr/project.json"
    file.write_text(file.read_text().replace(f'"{ORG}"', "null"))
    with pytest.raises(LookupError, match="beakr init"):
        set_full(lab, True)


@respx.mock
def test_the_agent_is_told_the_session_is_kept_in_full(lab):
    set_full(lab, True)
    respx.route().respond(200, json={"content": "Facts."})
    args = ["context", "--format", "claude_md", "--project", "auto", "--hook"]
    result = CliRunner().invoke(app, args, input=json.dumps({"cwd": str(lab)}))
    assert (
        memory.CAPTURE_FULL_NOTICE
        in json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]
    )


@respx.mock
def test_a_codex_run_saves_its_session_whole_and_tries_again_when_it_could_not(tmp_path, lab):
    set_full(lab, True)
    said = {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Hi."}]}
    meta = {"id": ROOT, "session_id": ROOT, "source": "cli", "cwd": str(lab)}
    _write(
        tmp_path / "codex/sessions/2026/12/27" / f"rollout-2026-12-27T10-00-00-{ROOT}.jsonl",
        [
            {"type": "session_meta", "payload": meta},
            {"type": "response_item", "payload": said},
        ],
    )
    off = respx.post(f"{API}/v1/conversations/traces").mock(
        return_value=httpx.Response(404, json={"detail": "off"})
    )
    assert codex_wrapper.capture_codex_sessions(lab, time.time()) == 0 and off.called
    stored = Stored()
    assert codex_wrapper.capture_codex_sessions(lab, time.time()) == 1
    assert stored.sent() == [("main", 0, 1)]
    assert codex_wrapper.capture_codex_sessions(lab, time.time()) == 0
    assert _paths() == _TRACE_ONLY


def test_batches_stay_under_a_request_and_a_digest_names_the_steps_before_it():
    steps = [{"kind": "agent", "text": "x" * 600_000} for _ in range(5)]
    assert list(session_upload._batches(steps, 1)) == [(1, 3), (3, 5)]
    forward = session_upload._Digest(steps)
    forward.upto(2)
    assert forward.upto(5) == session_upload._Digest(steps).upto(5)
    assert session_upload._Digest(steps).upto(4) != forward.upto(5)
