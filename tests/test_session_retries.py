# ruff: noqa: F401, F811 - `lab` is a fixture shared with the hook tests
"""A session a hook could not save is told to the person and tried again.

Root cause: the failure was one line in ~/.beakr/hooks.log, and nothing sent the session later.
Every session here is made up.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import httpx
import pytest
import respx
from typer.testing import CliRunner

from beakr_cli import session_retries
from beakr_cli.hook_runtime import read_state, write_state
from beakr_cli.main import internal_app as app
from beakr_cli.session_retries import FAILED_FILE, failed_in, failed_notice
from beakr_cli.session_trace import TooLargeError
from beakr_cli.session_upload import set_full
from tests.test_upload_session import API, SESSION, Stored, _turn, _write
from tests.test_upload_session_hooks import PROJECT, _hook, _session, lab

STARTS = f"{API}/v1/conversations/traces"
OTHER = "22222222-2222-4333-8444-555555555555"


@pytest.fixture
def clock(monkeypatch):
    """Moves this module's clock, and so when a failed session is due again."""
    real, moved = session_retries.time.time, [0.0]

    class Clock:
        time = staticmethod(lambda: real() + moved[0])

    monkeypatch.setattr(session_retries, "time", Clock)
    return lambda seconds: moved.__setitem__(0, moved[0] + seconds)


def _other(tmp_path: Path, lab: Path) -> Path:
    turn = {**_turn("user", "Check K-4.", promptSource="typed", cwd=str(lab)), "sessionId": OTHER}
    return _write(tmp_path / "claude/projects/lab" / f"{OTHER}.jsonl", [turn])


def _start(lab: Path) -> dict:
    args = ["context", "--format", "claude_md", "--project", "auto", "--hook"]
    result = CliRunner().invoke(app, args, input=json.dumps({"cwd": str(lab)}))
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout) if result.stdout.strip() else {}


def _refuse(status: int = 403):
    return respx.post(STARTS).mock(return_value=httpx.Response(status, text="<html>no</html>"))


@respx.mock
def test_a_refused_session_is_told_at_the_next_start_and_sent_by_a_later_hook(
    tmp_path,
    lab,
    clock,
):
    set_full(lab, True)
    failed, other = _session(tmp_path, lab), _other(tmp_path, lab)
    _refuse()
    _hook(failed, lab, "--force")
    respx.get(url__regex=".*context.*").respond(200, json={"content": "Facts."})
    respx.post(url__regex=".*context.*").respond(200, json={"content": "Facts."})
    told = _start(lab)
    assert "HTTP 403" in told["systemMessage"]
    assert told["systemMessage"] in told["hookSpecificOutput"]["additionalContext"]
    status = CliRunner().invoke(app, ["hooks", "capture", "status", "--json"])
    assert [s["transcript"] for s in json.loads(status.stdout)["not_saved"]] == [str(failed)]

    stored = Stored()
    _hook(other, lab, "--force")  # too soon for the failed one
    assert len(stored.starts) == 1
    clock(session_retries.FIRST_WAIT_SECONDS + 1)
    _hook(other, lab, "--force")
    assert [start["session_id"] for start in stored.starts][-1] == SESSION
    assert failed_in(lab) == [] and "systemMessage" not in _start(lab)


@respx.mock
def test_the_person_is_told_even_when_beakr_is_unreachable(tmp_path, lab):
    set_full(lab, True)
    respx.route().mock(side_effect=httpx.ConnectError("offline"))
    _hook(_session(tmp_path, lab), lab, "--force")
    assert "could not be reached" in _start(lab)["systemMessage"]


@respx.mock
def test_a_failed_session_is_not_sent_again_after_every_turn(tmp_path, lab, clock):
    set_full(lab, True)
    path, refused = _session(tmp_path, lab), _refuse()
    _hook(path, lab)
    tries = refused.call_count
    _hook(path, lab)
    assert refused.call_count == tries
    clock(session_retries.FIRST_WAIT_SECONDS + 1)
    _hook(path, lab)
    assert refused.call_count == 2 * tries
    clock(session_retries.FIRST_WAIT_SECONDS + 1)  # the second wait is longer
    _hook(path, lab)
    assert refused.call_count == 2 * tries


@respx.mock
def test_nothing_is_tried_again_once_the_yes_is_withdrawn(tmp_path, lab, clock):
    set_full(lab, True)
    failed = _session(tmp_path, lab)
    _refuse()
    _hook(failed, lab, "--force")
    set_full(lab, False)
    clock(session_retries.FIRST_WAIT_SECONDS + 1)
    calls = len(respx.calls)
    from beakr_cli.sdk import get_sdk
    from beakr_cli.session_upload import retry_failed

    with get_sdk() as sdk:
        retry_failed(sdk, but=tmp_path / "none.jsonl")
    assert len(respx.calls) == calls and failed_in(lab) == []


@respx.mock
def test_sending_it_by_hand_clears_it(tmp_path, lab):
    set_full(lab, True)
    path = _session(tmp_path, lab)
    _refuse()
    _hook(path, lab, "--force")
    assert failed_notice(lab)
    Stored()
    assert CliRunner().invoke(app, ["conversations", "upload", SESSION]).exit_code == 0
    assert failed_notice(lab) is None


@respx.mock
def test_a_session_too_large_is_told_but_never_tried_again(
    tmp_path,
    lab,
    clock,
    monkeypatch,
):
    set_full(lab, True)

    def large(*_args):
        raise TooLargeError("too large")

    monkeypatch.setattr("beakr_cli.session_upload.read_trace", large)
    _hook(_session(tmp_path, lab), lab, "--force")
    clock(10 * 86_400)
    assert "too large" in failed_notice(lab)
    assert session_retries.due(but=tmp_path) == []
    clock(session_retries.KEEP_SECONDS)
    assert failed_notice(lab) is None


@respx.mock
def test_another_repository_is_not_told_and_no_text_is_kept(tmp_path, lab):
    set_full(lab, True)
    _refuse()
    _hook(_session(tmp_path, lab), lab, "--force")
    (tmp_path / "elsewhere").mkdir()
    assert failed_notice(tmp_path / "elsewhere") is None
    from beakr_sdk.credentials import beakr_home

    kept = (beakr_home() / FAILED_FILE).read_text()
    assert "Check the dose" not in kept and "<html>" not in kept


@respx.mock
@pytest.mark.parametrize("through_the_command", [True, False])
def test_a_session_is_never_sent_to_a_project_agreed_to_after_it_failed(
    tmp_path, lab, clock, through_the_command
):
    """Root cause: only the current yes was asked, so a repository bound and agreed to anew sent
    there what had failed under the old one."""
    set_full(lab, True)
    failed, other = _session(tmp_path, lab), _other(tmp_path, lab)
    _refuse()
    _hook(failed, lab, "--force")
    binding = lab / ".beakr/project.json"
    binding.write_text(binding.read_text().replace(PROJECT, PROJECT.replace("a", "b")))
    before = read_state(FAILED_FILE)
    set_full(lab, True)
    assert read_state(FAILED_FILE) == {}
    if not through_the_command:  # a hook that was running wrote it after that
        write_state(FAILED_FILE, before)
    stored = Stored()
    clock(session_retries.FIRST_WAIT_SECONDS + 1)
    _hook(other, lab, "--force")
    assert [start["session_id"] for start in stored.starts] == [OTHER]
    assert failed_in(lab) == []


@respx.mock
def test_a_session_that_crashes_the_reader_is_told_to_the_person(tmp_path, lab, monkeypatch):
    """Root cause: only a failed send was remembered. A session whose reading failed in a way
    nobody foresaw was a line in ~/.beakr/hooks.log, and nothing else said so."""
    set_full(lab, True)

    def broken(*_args):
        raise UnicodeEncodeError("utf-8", "\ud83d", 0, 1, "surrogates not allowed")

    monkeypatch.setattr("beakr_cli.session_upload.read_trace", broken)
    _hook(_session(tmp_path, lab), lab, "--force")
    assert "an unexpected problem (UnicodeEncodeError)" in failed_notice(lab)
    assert failed_in(lab)[0]["again"]


@respx.mock
def test_a_hook_sends_a_session_with_half_an_emoji(tmp_path, lab):
    set_full(lab, True)
    path = _session(tmp_path, lab, _turn("assistant", "cut here \ud83d"))
    stored = Stored()
    _hook(path, lab, "--force")
    assert [e["text"] for e in stored.files["main"]["events"]][-1] == "cut here \ufffd"
    assert failed_notice(lab) is None


@respx.mock
def test_a_session_beakr_has_no_room_for_is_told_but_not_tried_again(tmp_path, lab, clock):
    """Root cause: a 413 was tried again for 30 days, though the same session is refused again."""
    set_full(lab, True)
    stored = Stored()
    stored.limit = 5
    _hook(_session(tmp_path, lab), lab, "--force")
    clock(10 * 86_400)
    assert "it is too large" in failed_notice(lab)
    assert session_retries.due(but=tmp_path) == []


@respx.mock
@pytest.mark.parametrize("by", ["its own next turn", "a hook of another session"])
def test_a_session_too_large_is_tried_again_once_it_has_changed(tmp_path, lab, clock, by):
    """Root cause: one marked too large was only ever sent by its own end, however it changed. A
    session that goes on is cut harder, or compacted, and can fit."""
    set_full(lab, True)
    path, other = _session(tmp_path, lab), _other(tmp_path, lab)
    stored = Stored()
    stored.limit = 5
    _hook(path, lab)
    trigger = path if by == "its own next turn" else other
    if trigger is other:
        _hook(other, lab, "--force")  # so that later only ``path`` is left to try
    tries = len(stored.starts)

    clock(session_retries.MAX_WAIT_SECONDS + 1)
    _hook(path, lab)  # unchanged, so refused for certain
    assert len(stored.starts) == tries

    _session(tmp_path, lab, _turn("assistant", "Anything else?"))
    os.utime(path, (time.time() + 60, time.time() + 60))
    stored.limit = 50_000_000
    _hook(trigger, lab, *(["--force"] if trigger is other else []))
    assert SESSION in [start["session_id"] for start in stored.starts[tries:]]
    assert failed_notice(lab) is None


@respx.mock
def test_a_changed_session_too_large_still_waits_between_tries(tmp_path, lab, clock):
    """Reading a large session takes minutes, and it changes with every turn."""
    set_full(lab, True)
    path, stored = _session(tmp_path, lab), Stored()
    stored.limit = 5
    _hook(path, lab)
    os.utime(path, (time.time() + 60, time.time() + 60))
    _hook(path, lab)
    assert len(stored.starts) == 1
    clock(session_retries.FIRST_WAIT_SECONDS + 1)
    _hook(path, lab)
    assert len(stored.starts) == 2


@respx.mock
@pytest.mark.parametrize(
    "refusal",
    [
        {"text": "<html><title>413 Request Entity Too Large</title></html>"},
        {
            "json": {
                "detail": "Too big",
                "error": {"code": "payload_too_large", "message": "Too big"},
            }
        },
        {"text": ""},
    ],
)
def test_a_413_that_is_not_the_sessions_limit_is_tried_again(tmp_path, lab, clock, refusal):
    """Root cause: every 413 was taken for the session's own limit. A proxy or a limit on one
    request says nothing about the session, and can be put right."""
    set_full(lab, True)
    path, stored = _session(tmp_path, lab), Stored()
    adding = respx.post(f"{API}/v1/conversations/conv-1/trace")
    adding.mock(return_value=httpx.Response(413, **refusal))
    _hook(path, lab, "--force")
    assert failed_in(lab)[0]["again"] and "HTTP 413" in failed_notice(lab)
    adding.mock(side_effect=stored._add)
    clock(session_retries.FIRST_WAIT_SECONDS + 1)
    _hook(path, lab)  # nothing about the session changed
    assert failed_notice(lab) is None and "main" in stored.files
