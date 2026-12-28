"""``beakr conversations send-trace``: every step, cleaned, and sent only on the person's yes.

Every session here is made up.
"""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

import httpx
import pytest
import respx
from typer.testing import CliRunner

from beakr_cli import prompts, session_trace
from beakr_cli.commands import send_trace as command
from beakr_cli.main import internal_app as app
from beakr_cli.session_trace import TraceError, read_trace, shorten
from beakr_cli.trace_secrets import SecretRemover

API = "https://api.test"
SESSION = "11111111-2222-4333-8444-555555555555"
ROOT = "019b0000-0000-7000-8000-000000000001"
HELPER = "019b0000-0000-7000-8000-000000000002"


@pytest.fixture(autouse=True)
def _home(monkeypatch, tmp_path):
    monkeypatch.setenv("BEAKR_API_URL", API)
    monkeypatch.setenv("BEAKR_API_KEY", "bk_live_test")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))


def _write(path: Path, records: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(record) + "\n" for record in records))
    return path


def _turn(role: str, content, **more) -> dict:
    return {
        "type": role,
        "sessionId": SESSION,
        "timestamp": "2026-12-27T10:00:00Z",
        "message": {"role": role, "content": content},
        **more,
    }


def _call(call_id: str, tool_input: dict) -> dict:
    return {"type": "tool_use", "id": call_id, "name": "Bash", "input": tool_input}


def _result(call_id: str, content) -> dict:
    return {"type": "tool_result", "tool_use_id": call_id, "content": content}


def _claude_session(tmp_path) -> Path:
    main = _write(
        tmp_path / "claude/projects/lab" / f"{SESSION}.jsonl",
        [
            {"type": "api-request", "body": "noise"},
            _turn("user", "Check the dose.", promptSource="typed"),
            _turn(
                "assistant",
                [
                    {"type": "thinking", "thinking": "I should look."},
                    {"type": "text", "text": "Looking."},
                    _call("toolu_1", {"command": "check", "password": "Maple42!x"}),
                ],
            ),
            _turn("user", [_result("toolu_1", [{"type": "text", "text": "4 mg, Maple42!x"}])]),
            _turn("user", "<task-notification>done</task-notification>"),
        ],
    )
    helper = main.with_suffix("") / "subagents" / "agent-a1.jsonl"
    _write(helper, [_turn("user", "Read the label."), _turn("assistant", "It says 4 mg.")])
    helper.with_name("agent-a1.meta.json").write_text('{"description": "Label reader"}')
    return main


def _kinds(file) -> list[tuple[str, str]]:
    return [(step["kind"], step["text"]) for step in file.steps]


def test_a_claude_session_keeps_every_step_and_its_helpers(tmp_path):
    _claude_session(tmp_path)
    trace = read_trace(SESSION, "claude-code", SecretRemover({}))
    main, helper = trace.files
    hidden = "[removed: named secret]"
    assert _kinds(main) == [
        ("person", "Check the dose."),
        ("thinking", "I should look."),
        ("agent", "Looking."),
        ("tool_call", json.dumps({"command": "check", "password": hidden})),
        # The same value again, with nothing beside it to name it.
        ("tool_result", "4 mg, [removed: repeat of a secret]"),
        ("host", "<task-notification>done</task-notification>"),
    ]
    assert [step["line"] for step in main.steps] == [2, 3, 3, 3, 4, 5]
    assert main.steps[3]["call_id"] == main.steps[4]["call_id"] == "toolu_1"
    assert (helper.key, helper.title) == ("agent-a1", "Label reader")
    # The agent that started a helper wrote its instructions; no person did.
    assert _kinds(helper) == [("agent", "Read the label."), ("agent", "It says 4 mg.")]


def test_what_the_host_adds_about_the_persons_account_is_not_sent(tmp_path):
    """Root cause: Claude Code writes the signed-in person's email into its own context note."""

    def note(**body) -> dict:
        return {"type": "attachment", "sessionId": SESSION, "attachment": body}

    _write(
        tmp_path / "claude/projects/lab" / f"{SESSION}.jsonl",
        [
            note(type="session_context", context={"userEmail": "It is lab.person@example.test."}),
            note(type="credential_org", organizationUuid=ROOT),
            _turn("assistant", "Wrote to team@example.test."),
        ],
    )
    trace = read_trace(SESSION, "claude-code", SecretRemover({}))
    context, said = trace.files[0].steps
    assert context["name"] == "session_context" and "lab.person" not in context["text"]
    assert trace.removed == {"email address": 1}
    assert said["text"] == "Wrote to team@example.test."  # the work itself is kept


def _codex_session(tmp_path) -> Path:
    day = tmp_path / "codex/sessions/2026/12/27"
    item = {
        "type": "McpToolCall",
        "id": "exec-1",
        "server": "beakr",
        "tool": "knowledge_base_write",
        "arguments": {"action": "add_fact"},
        "result": {"content": [{"type": "text", "text": "Filed."}]},
    }

    def message(role: str, text: str) -> dict:
        body = {"type": "message", "role": role, "content": [{"type": "input_text", "text": text}]}
        return {"type": "response_item", "payload": body}

    def meta(**more) -> dict:
        return {"type": "session_meta", "payload": {"originator": "codex-tui", **more}}

    main = _write(
        day / f"rollout-2026-12-27T10-00-00-{ROOT}.jsonl",
        [
            meta(id=ROOT, session_id=ROOT, source="cli"),
            message("user", "<environment_context>x</environment_context>"),
            message("user", "Save the dose."),
            {"type": "event_msg", "payload": {"type": "item_completed", "item": item}},
        ],
    )
    spawn = {"subagent": {"thread_spawn": {"parent_thread_id": ROOT, "agent_nickname": "Ada"}}}
    _write(
        day / f"rollout-2026-12-27T10-05-00-{HELPER}.jsonl",
        [
            meta(id=HELPER, session_id=ROOT, parent_thread_id=ROOT, source=spawn),
            message("user", "Read."),
        ],
    )
    other = "019b0000-0000-7000-8000-000000000003"
    _write(
        day / f"rollout-2026-12-27T10-06-00-{other}.jsonl",
        [meta(id=other, session_id=other, source="cli"), message("user", "Another session.")],
    )
    return main


def test_a_codex_session_keeps_its_mcp_calls_and_only_its_own_helpers(tmp_path):
    _codex_session(tmp_path)
    trace = read_trace(ROOT, "codex", SecretRemover({}))
    assert trace.session_id == ROOT
    assert [(file.key, file.title) for file in trace.files] == [("main", None), (HELPER, "Ada")]
    main = trace.files[0]
    assert [step["kind"] for step in main.steps] == ["host", "person", "tool_call", "tool_result"]
    assert main.steps[2]["name"] == "beakr.knowledge_base_write"
    assert main.steps[2]["call_id"] == "exec-1" and main.steps[3]["text"] == "Filed."


def test_a_compressed_codex_session_reads_the_same(tmp_path):
    main = _codex_session(tmp_path)
    plain = read_trace(ROOT, "codex", SecretRemover({}))
    try:
        subprocess.run(["zstd", "-q", "--rm", str(main)], check=True)
    except FileNotFoundError:
        pytest.skip("zstd is not installed")
    packed = read_trace(ROOT, "codex", SecretRemover({}))
    assert [_kinds(file) for file in packed.files] == [_kinds(file) for file in plain.files]


def test_a_helpers_file_is_refused_with_the_session_to_give(tmp_path):
    _codex_session(tmp_path)
    with pytest.raises(TraceError, match=ROOT):
        read_trace(HELPER, "codex", SecretRemover({}))


def test_a_session_too_large_is_cut_harder_and_then_refused(tmp_path, monkeypatch):
    _write(
        tmp_path / "claude/projects/lab" / f"{SESSION}.jsonl",
        [_turn("assistant", "word " * 3000)],
    )
    monkeypatch.setattr(session_trace, "MAX_TRACE_BYTES", 5_000)
    trace = read_trace(SESSION, "claude-code", SecretRemover({}))
    assert trace.step_chars == 4_000 and trace.shortened == 1
    assert trace.files[0].steps[0]["cut"] == 11_000
    monkeypatch.setattr(session_trace, "MAX_TRACE_BYTES", 100)
    with pytest.raises(TraceError, match="Beakr keeps at most"):
        read_trace(SESSION, "claude-code", SecretRemover({}))


def test_what_can_never_fit_is_refused_before_it_is_cleaned(tmp_path, monkeypatch):
    """Root cause: a session of gigabytes was cleaned and held whole, and only then refused."""
    main = _claude_session(tmp_path)

    class Untouched(SecretRemover):
        def clean_data(self, value, field=""):
            raise AssertionError("cleaned")

    monkeypatch.setattr(session_trace, "MAX_TRACE_BYTES", 10)
    with pytest.raises(TraceError, match="too large"):
        read_trace(str(main), "claude-code", Untouched({}))
    monkeypatch.setattr(session_trace, "MAX_FILES", 1)
    with pytest.raises(TraceError, match="1 helper agents"):
        read_trace(str(main), "claude-code", Untouched({}))


@pytest.mark.parametrize(
    ("at", "title"),
    [
        ("2026-12-27T10:00:00.123Z", "Claude Code session, 2026-12-27 10:00 UTC"),
        ("2026-12-27T10:00:00+02:00", "Claude Code session, 2026-12-27 08:00 UTC"),
        ("not a time", "Claude Code session"),
    ],
)
def test_a_session_nobody_typed_in_is_titled_by_its_agent_and_start(tmp_path, at, title):
    turn = _turn("user", "Read the card.", promptSource="sdk", timestamp=at)
    path = _write(tmp_path / "claude/projects/lab" / f"{SESSION}.jsonl", [turn])
    assert read_trace(str(path), "claude-code", SecretRemover({})).title == title


def test_a_cut_keeps_both_ends_and_says_how_much_is_missing():
    text, cut = shorten("a" * 50 + "b" * 50, 20)
    assert text.startswith("a" * 15) and text.endswith("b" * 5) and cut == 80
    assert "80 characters left out" in text


_KEY = "Zx8Kq2Lm9Pv4Rt7Ws3Yb6Nc1"
_HEX = "9f86d081884c7d659a2feaa0c55ad015"


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        (f"AWS_SECRET_ACCESS_KEY={_KEY}Ab3+/Xy9\nREGION=x", _KEY),
        (f"git clone https://ghp_{_KEY}@example.test/a.git", _KEY),
        ("postgres://admin:Riv3rStone@db.example.test/x", "Riv3rStone"),
        (f"DATADOG_API_KEY: {_HEX}", _HEX),
        (f"Cookie: sid={_KEY}; a=b", _KEY),
        (f"second line of the csv: {_KEY}Ab3xY9qL", _KEY),
        ("the password is Tiger77!", "Tiger77!"),
        ("the password for the lab server is Tiger77!", "Tiger77!"),
        (f"mysql -u root -p{_KEY} app", _KEY),
        (f"tool --api-key {_KEY} run", _KEY),
        (f"curl -u admin:{_KEY} https://example.test", _KEY),
        (f"ghp_{_KEY[:14]}\\\n{_KEY[14:]}", _KEY[14:]),
        ("sshpass -p 'S3cretpw9' ssh a", "S3cretpw9"),
        (f"glpat-{_KEY[:20]}", _KEY[:20]),
        (f"eyJ{_KEY}.{_KEY}.{_KEY}", _KEY),
        ("x" * 200 + "_password=Tiger77!", "Tiger77!"),
        # A value that only starts like a placeholder is still a password.
        ("password=string-Horse7", "Horse7"),
        ("password=nonesuch99", "nonesuch99"),
        ("password: $ecret99", "ecret99"),
        ("password = 12345678", "12345678"),
        # JSON inside a shell command or a log line, escaped once or twice.
        ('curl -d "{\\"password\\": \\"Tiger77!x\\"}"', "Tiger77!x"),
        ('log: {\\\\"api_key\\\\": \\\\"Tiger77!x\\\\"}', "Tiger77!x"),
        ("{'password': 'Tig er,77;x'}", "77;x"),
        ("PASSWORD=Tiger,77x", "77x"),
        # A URL with no user name, and a password with a slash or an @ in it.
        ("redis://:Riv3rStone@cache.example.test:6379/0", "Riv3rStone"),
        ("amqp://lab:Riv3r/Stone@mq.example.test", "Stone"),
        ("amqp://lab:Riv3r@Stone@mq.example.test", "Stone"),
        (f"Authorization: Basic {_KEY}", _KEY),
        (f"-----BEGIN RSA PRIVATE KEY-----\n{_KEY}\n-----END RSA PRIVATE KEY-----", _KEY),
    ],
)
def test_a_planted_secret_is_taken_out(text, secret):
    remover = SecretRemover({})
    assert secret not in remover.clean(text)
    assert sum(remover.removed.values()) >= 1


@pytest.mark.parametrize(
    "text",
    [
        "commit 7db5ebc0a1b2c3d4e5f60718293a4b5c6d7e8f90",
        "Proposal id: 85204013-0e87-4bc3-8407-418ead8ca515",
        "/Users/x/Projects/Active/some-long-directory-name/File2ForTest.py",
        "Data/Smith_J_Annual_Report_2019_Final_v2_Reviewed_By_KL.doc",
        "tools.run({max_output_tokens: 12000})",
        "input_tokens: 820524, output_tokens: 1200000",
        "token = get_token(request)",
        "api_key: str | None = None",
        "the password is required for sign-in",
        "PWD=/Users/x/Projects/lab OLDPWD=/Users/x/Projects",
        "DB_PASSWORD=$DB_PASSWORD run, or ${DB_PASSWORD}, or password=<your-password>",
        "password = os.environ.get('DB_PASSWORD')",
        '{"tokenizer": "cl100k_base", "token_count": 120000}',
        "open http://localhost:8080/users/a@example.test",
        "mkdir -p some/long/folder && mysql --version",
    ],
)
def test_what_a_reader_needs_is_kept(text):
    assert SecretRemover({}).clean(text) == text


_LONG = 1_000_000


@pytest.mark.parametrize(
    "unit",
    [
        "Zx8Kq2Lm9Pv4Rt7Ws3Yb6Nc1",
        "a",
        "-a",
        "secret_",
        "://a:",
        "://a:b@",
        "--",
        "--secret-",
        "eyJhbGciOi-",
        "mysql ",
        "sshpass ",
        "curl -u a ",
        "password ",
        "password is ",
        "a.b@c.",
        "password=",
        "password=..",
        '\\"token\\":',
        "secret: '",
        ".",
        "\\",
        "-----BEGIN ",
    ],
)
def test_long_unbroken_text_takes_no_longer_than_its_size(unit):
    """Root cause: open-ended repeats on both sides of a name, tried again from every letter.

    A picture in one tool result, about 1 MB of base64, looked like a hang.
    """
    text = unit * (_LONG // len(unit))
    started = time.process_time()
    remover = SecretRemover({})
    remover.clean_addresses(remover.clean(text))
    # About a second at most on a laptop; before, 20,000 characters of some took over 5.
    assert time.process_time() - started < 15


def test_a_secret_of_this_shell_is_taken_out_where_nothing_names_it():
    remover = SecretRemover({"LAB_API_KEY": _HEX, "EDITOR": "vim-9000-long"})
    assert remover.clean_repeats(f"use {_HEX} in vim-9000-long") == (
        "use [removed: repeat of a secret] in vim-9000-long"
    )


def test_a_field_with_a_secrets_name_hides_all_that_is_under_it():
    remover = SecretRemover({})
    cleaned = remover.clean_data(
        {
            "db_passwd": "maple",
            "credentials": {"user": "lab", "parts": ["ab1", {"more": "cd2"}]},
            "password": 12345678,
            "token_count": 120000,
            "password=Tiger77!": "x",
        }
    )
    text = json.dumps(cleaned)
    for secret in ("maple", "lab", "ab1", "cd2", "12345678", "Tiger77"):
        assert secret not in text, secret
    assert cleaned["token_count"] == 120000


@pytest.mark.parametrize("secret", ['Maple42!\\x"y', "M\u00e4ple42!x"])
def test_a_copy_is_found_however_it_is_written(secret):
    remover = SecretRemover({"LAB_PASSWORD": secret})
    once = json.dumps({"note": secret})
    for text in (secret, once, json.dumps({"log": once}), json.dumps(secret, ensure_ascii=False)):
        assert "42" not in remover.clean_repeats(text), text


def test_a_copy_that_a_cut_would_split_is_taken_out_first(tmp_path):
    """Root cause: text was cut to size before the copies of a known secret were looked for.

    The secret is named only in the last step, and the first step's cut falls inside its copy.
    """
    secret = "Maple42xRiver"
    keep = session_trace.STEP_CHARS[0] * 3 // 4
    long = "a " * ((keep - 6) // 2) + secret + " b" * 10_000
    _write(
        tmp_path / "claude/projects/lab" / f"{SESSION}.jsonl",
        [_turn("assistant", long), _turn("assistant", f"password={secret}")],
    )
    trace = read_trace(SESSION, "claude-code", SecretRemover({}))
    assert trace.files[0].steps[0]["cut"] and "Maple" not in trace.files[0].steps[0]["text"]


def _routes() -> respx.Route:
    respx.post(f"{API}/v1/conversations/traces").respond(
        200, json={"conversation_id": "conv-1", "created": True}
    )
    return respx.post(f"{API}/v1/conversations/conv-1/trace").respond(
        200, json={"conversation_id": "conv-1", "file": "main", "event_count": 1}
    )


@pytest.fixture
def at_a_terminal(monkeypatch):
    monkeypatch.setattr(prompts._output, "is_interactive", lambda: True)


@respx.mock
def test_yes_sends_each_file_cleaned_and_no_message_text_beside_it(
    tmp_path, monkeypatch, at_a_terminal
):
    _claude_session(tmp_path)
    route = _routes()
    monkeypatch.setattr(prompts.typer, "confirm", lambda *_a, **_k: True)
    monkeypatch.setattr(command, "_BATCH_STEPS", 4)
    result = CliRunner().invoke(app, ["conversations", "send-trace", SESSION, "--json"])
    assert result.exit_code == 0, result.output
    sent = [json.loads(call.request.content) for call in route.calls]
    assert [(b["file"], b["helper"], b["start"], len(b["events"])) for b in sent] == [
        ("main", False, 0, 4),
        ("main", False, 4, 2),
        ("agent-a1", True, 0, 2),
    ]
    everything = b"".join(call.request.content for call in respx.calls)
    assert b"Maple42" not in everything
    # Never an import: one with no messages still changes a session that is already there.
    assert {call.request.url.path for call in respx.calls} == {
        "/v1/conversations/traces",
        "/v1/conversations/conv-1/trace",
    }


@respx.mock
@pytest.mark.parametrize("terminal", [True, False])
def test_without_a_yes_nothing_is_sent(tmp_path, monkeypatch, request, terminal):
    _claude_session(tmp_path)
    _routes()
    if terminal:
        request.getfixturevalue("at_a_terminal")
        monkeypatch.setattr(prompts.typer, "confirm", lambda *_a, **_k: False)
    result = CliRunner().invoke(app, ["conversations", "send-trace", SESSION])
    assert result.exit_code == (1 if terminal else 2)
    assert "Nothing was sent" in result.output
    assert not respx.calls


@respx.mock
def test_preview_writes_what_would_be_sent_for_this_person_alone(tmp_path):
    _claude_session(tmp_path)
    out = tmp_path / "look.json"
    args = ["conversations", "send-trace", SESSION, "--preview", str(out)]
    assert CliRunner().invoke(app, args).exit_code == 0
    assert out.stat().st_mode & 0o777 == 0o600
    assert "Maple42" not in out.read_text() and "Check the dose." in out.read_text()
    assert CliRunner().invoke(app, args).exit_code == 2  # never over a file already there
    assert not respx.calls


@respx.mock
def test_an_organization_without_the_feature_is_told_so(tmp_path, monkeypatch, at_a_terminal):
    _claude_session(tmp_path)
    _routes()
    respx.post(f"{API}/v1/conversations/traces").mock(
        return_value=httpx.Response(404, json={"detail": "Full traces are not turned on"})
    )
    monkeypatch.setattr(prompts.typer, "confirm", lambda *_a, **_k: True)
    result = CliRunner().invoke(app, ["conversations", "send-trace", SESSION])
    assert result.exit_code == 1 and "not turned on" in result.output
