"""``beakr conversations upload``: every step, cleaned, once, and only as the person agreed.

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
from beakr_sdk.errors import BeakrError
from typer.testing import CliRunner

from beakr_cli import prompts, session_trace, session_upload
from beakr_cli.main import internal_app as app
from beakr_cli.sdk import get_sdk
from beakr_cli.session_trace import SessionTrace, TraceError, TraceFile, read_trace, shorten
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


def _used(fresh: int, cached: int, output: int) -> dict:
    return {
        "input_tokens": fresh,
        "cache_creation_input_tokens": 5,
        "cache_read_input_tokens": cached,
        "output_tokens": output,
    }


def test_each_step_names_its_model_and_a_reply_is_counted_once(tmp_path):
    """Claude Code writes a reply as a line for each block, every one with the reply's usage."""

    def said(reply: str, model: str, block: dict, usage: dict) -> dict:
        turn = _turn("assistant", [block])
        turn["message"].update(id=reply, model=model, usage=usage)
        return turn

    first, second = _used(10, 900, 40), _used(1, 0, 2)
    main = _write(
        tmp_path / "claude/projects/lab" / f"{SESSION}.jsonl",
        [
            _turn("user", "Check the dose.", promptSource="typed"),
            said("m1", "model-large", {"type": "text", "text": "Looking."}, first),
            said("m1", "model-large", _call("toolu_1", {"command": "check"}), first),
            _turn("user", [_result("toolu_1", "4 mg")]),
            said("m2", "model-small", {"type": "text", "text": "4 mg."}, second),
            said("m3", "<synthetic>", {"type": "text", "text": "Stopped."}, _used(0, 0, 0)),
        ],
    )
    (file,) = read_trace(str(main), "claude-code", SecretRemover({})).files
    assert [step.get("model") for step in file.steps] == [
        None,
        "model-large",
        "model-large",
        None,
        "model-small",
        None,
    ]
    assert file.usage == [
        {
            "model": "model-large",
            "replies": 1,
            "input_tokens": 15,
            "cached_input_tokens": 900,
            "output_tokens": 40,
        },
        {
            "model": "model-small",
            "replies": 1,
            "input_tokens": 6,
            "cached_input_tokens": 0,
            "output_tokens": 2,
        },
    ]


def test_a_codex_session_counts_each_reply_once_for_the_model_of_its_turn(tmp_path):
    """Codex tells the same count again when only its limits changed."""

    def count(total: int, fresh: int, cached: int, output: int) -> dict:
        last = {"input_tokens": fresh + cached, "cached_input_tokens": cached}
        info = {
            "total_token_usage": {"total_tokens": total},
            "last_token_usage": {**last, "output_tokens": output},
        }
        return {"type": "event_msg", "payload": {"type": "token_count", "info": info}}

    def turn(model: str) -> dict:
        return {"type": "turn_context", "payload": {"model": model}}

    def said(text: str) -> dict:
        content = [{"type": "output_text", "text": text}]
        body = {"type": "message", "role": "assistant", "content": content}
        return {"type": "response_item", "payload": body}

    main = _write(
        tmp_path / "codex/sessions/2026/12/27" / f"rollout-2026-12-27T10-00-00-{ROOT}.jsonl",
        [
            {"type": "session_meta", "payload": {"id": ROOT, "originator": "codex-tui"}},
            {"type": "event_msg", "payload": {"type": "token_count", "info": None}},
            turn("model-large"),
            said("Looking."),
            count(100, 20, 70, 10),
            count(100, 20, 70, 10),
            turn("model-small"),
            said("4 mg."),
            count(130, 5, 20, 5),
        ],
    )
    (file,) = read_trace(str(main), "codex", SecretRemover({})).files
    assert [step["model"] for step in file.steps] == ["model-large", "model-small"]
    assert [tuple(used.values()) for used in file.usage] == [
        ("model-large", 1, 20, 70, 10),
        ("model-small", 1, 5, 20, 5),
    ]


def test_a_file_that_gives_no_tokens_is_sent_as_not_recorded_never_as_zero(tmp_path):
    """Root cause: a reply with no usage was counted as 0 tokens, and Codex with no count as []."""
    body = {"type": "message", "role": "assistant", "content": [{"type": "text", "text": "Hi"}]}
    told_nothing = {"type": "event_msg", "payload": {"type": "token_count", "info": None}}
    codex = _write(
        tmp_path / "codex/sessions/2026/12/27" / f"rollout-2026-12-27T10-00-00-{ROOT}.jsonl",
        [
            {"type": "session_meta", "payload": {"id": ROOT, "originator": "codex-tui"}},
            {"type": "turn_context", "payload": {"model": "model-large"}},
            {"type": "response_item", "payload": body},
            told_nothing,
        ],
    )
    counted, not_counted = _turn("assistant", "One."), _turn("assistant", "Two.")
    counted["message"].update(id="m1", model="model-large", usage=_used(1, 2, 3))
    not_counted["message"].update(id="m2", model="model-large")
    claude = _write(tmp_path / "claude/projects/lab" / f"{SESSION}.jsonl", [counted, not_counted])
    sent: list[dict] = []

    class Conversations:
        def add_trace(self, _conversation, batch):
            sent.append(batch)

    class Sdk:
        conversations = Conversations()

    for path, client in ((codex, "codex"), (claude, "claude-code")):
        (file,) = read_trace(str(path), client, SecretRemover({})).files
        assert file.usage is None
        assert file.steps[-1]["model"] == "model-large"  # which model is still known
        session_upload._send_file(Sdk(), "c", file, None)  # type: ignore[arg-type]
    assert len(sent) == 2 and all("usage" not in batch for batch in sent)

    # Tokens, but of which model is not said.
    not_counted["message"].update(id="m2", usage=_used(1, 2, 3))
    del not_counted["message"]["model"]
    _write(claude, [counted, not_counted])
    assert read_trace(str(claude), "claude-code", SecretRemover({})).files[0].usage is None

    # Nothing answered yet: that is known.
    _write(claude, [_turn("user", "Hello?", promptSource="typed")])
    assert read_trace(str(claude), "claude-code", SecretRemover({})).files[0].usage == []


def test_a_swarm_cut_to_fit_still_counts_all_its_models_used(tmp_path, monkeypatch):
    main = _swarm(tmp_path)
    for path in (main.with_suffix("") / "subagents").glob("*.jsonl"):
        records = [json.loads(line) for line in path.read_text().splitlines()]
        for place, record in enumerate(records):
            if record["type"] == "assistant":
                record["message"].update(id=f"m{place}", model="model-small", usage=_used(1, 2, 3))
        _write(path, records)
    whole = read_trace(str(main), "claude-code", SecretRemover({}))
    monkeypatch.setattr(session_trace, "MAX_TRACE_BYTES", 6_000)
    cut = read_trace(str(main), "claude-code", SecretRemover({}))
    assert cut.left_out > 0
    assert [file.usage for file in cut.files] == [file.usage for file in whole.files]
    assert any(file.usage for file in cut.files)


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
    assert trace.shortened == 1 and trace.files[0].steps[0]["cut"] == 11_000
    monkeypatch.setattr(session_trace, "MAX_TRACE_BYTES", 100)
    with pytest.raises(TraceError, match="Beakr keeps at most"):
        read_trace(SESSION, "claude-code", SecretRemover({}))


def test_more_helpers_than_beakr_keeps_is_refused_before_any_is_read(tmp_path, monkeypatch):
    main = _claude_session(tmp_path)

    class Untouched(SecretRemover):
        def clean_data(self, value, field=""):
            raise AssertionError("cleaned")

    monkeypatch.setattr(session_trace, "MAX_FILES", 1)
    with pytest.raises(TraceError, match="1 helper agents"):
        read_trace(str(main), "claude-code", Untouched({}))


FILED = "Proposed a fact.\nProposal id: 85204013-0e87-4bc3-8407-418ead8ca515\n"


def _swarm(tmp_path) -> Path:
    main = _claude_session(tmp_path)
    helpers = main.with_suffix("") / "subagents"
    work = []
    for number in range(30):
        work += [
            _turn("assistant", [_call(f"toolu_w{number}", {"command": f"look {number}"})]),
            _turn("user", [_result(f"toolu_w{number}", "x " * 700)]),
        ]
    save = {"type": "tool_use", "id": "toolu_save", "name": "mcp__beakr__write", "input": {"a": 1}}
    _write(
        helpers / "agent-saver.jsonl",
        [
            _turn("user", "Measure the pH."),
            *work,
            _turn("assistant", [save]),
            _turn("user", [_result("toolu_save", FILED + "more " * 100)]),
            _turn("assistant", "Saved 7.4."),
        ],
    )
    _write(
        helpers / "agent-quiet.jsonl",
        [_turn("user", "Read the notes."), *work, _turn("assistant", "Nothing there.")],
    )
    return main


@pytest.mark.parametrize("held", [True, False])
def test_a_swarm_too_large_keeps_what_each_helper_was_asked_did_in_beakr_and_said(
    tmp_path, monkeypatch, held
):
    main = _swarm(tmp_path)
    if not held:
        monkeypatch.setattr(session_trace, "_HELD_BYTES", 0)
    whole = read_trace(str(main), "claude-code", SecretRemover({}))
    assert whole.left_out == 0
    monkeypatch.setattr(session_trace, "MAX_TRACE_BYTES", 6_000)
    trace = read_trace(str(main), "claude-code", SecretRemover({}))
    assert trace.text_bytes <= 6_000 and trace.left_out == 120
    files = {file.key: file for file in trace.files}
    note = ("host", "[60 steps left out here so that the whole session fits.]")
    assert _kinds(files["agent-quiet"]) == [
        ("agent", "Read the notes."),
        note,
        ("agent", "Nothing there."),
    ]
    asked, gap, call, filed, said = files["agent-saver"].steps
    assert asked["text"] == "Measure the pH." and (gap["kind"], gap["text"]) == note
    assert gap["name"] == "left_out" and call["call_id"] == filed["call_id"] == "toolu_save"
    assert filed["text"].startswith(FILED) and said["text"] == "Saved 7.4."
    assert _kinds(files["main"]) == _kinds(whole.files[0])
    # The same secrets are counted, however the files were read.
    assert trace.removed == whole.removed == {"named secret": 1, "repeat of a secret": 1}


def test_helpers_that_saved_nothing_are_cut_before_one_that_did(tmp_path, monkeypatch):
    main = _swarm(tmp_path)
    monkeypatch.setattr(session_trace, "MAX_TRACE_BYTES", 14_000)
    files = {f.key: f for f in read_trace(str(main), "claude-code", SecretRemover({})).files}
    assert files["agent-quiet"].left_out == 60 and files["agent-saver"].left_out == 0


def test_a_session_read_twice_gives_the_same_steps(tmp_path, monkeypatch):
    """A digest of the steps says what is stored already, so reading must not vary."""
    main = _swarm(tmp_path)
    held = read_trace(str(main), "claude-code", SecretRemover({}))
    monkeypatch.setattr(session_trace, "_HELD_BYTES", 0)
    again = read_trace(str(main), "claude-code", SecretRemover({}))
    assert [file.steps for file in again.files] == [file.steps for file in held.files]


@pytest.mark.parametrize(
    ("at", "title"),
    [
        ("2026-12-27T10:00:00.123Z", "Claude Code session, 2026-12-27 10:00 UTC"),
        ("2026-12-27T10:00:00+02:00", "Claude Code session, 2026-12-27 08:00 UTC"),
        ("not a time", "Claude Code session"),
    ],
)
def test_a_session_with_no_prompt_is_titled_by_its_agent_and_start(tmp_path, at, title):
    turn = _turn("assistant", "Ready.", timestamp=at)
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
    keep = session_trace._CUTS[0].step * 3 // 4
    long = "a " * ((keep - 6) // 2) + secret + " b" * 10_000
    _write(
        tmp_path / "claude/projects/lab" / f"{SESSION}.jsonl",
        [_turn("assistant", long), _turn("assistant", f"password={secret}")],
    )
    trace = read_trace(SESSION, "claude-code", SecretRemover({}))
    assert trace.files[0].steps[0]["cut"] and "Maple" not in trace.files[0].steps[0]["text"]


def _text_bytes(events: list[dict]) -> int:
    return sum(len(event["text"].encode()) for event in events)


class Stored:
    """What the engine keeps of one session, by its rules for a batch."""

    def __init__(self) -> None:
        self.files: dict[str, dict] = {}
        self.batches: list[dict] = []
        self.starts: list[dict] = []
        self.limit = 50_000_000
        respx.post(f"{API}/v1/conversations/traces").mock(side_effect=self._start)
        respx.post(f"{API}/v1/conversations/conv-1/trace").mock(side_effect=self._add)

    def _start(self, request: httpx.Request) -> httpx.Response:
        self.starts.append(json.loads(request.content))
        files = [
            {"file": key, "event_count": len(file["events"]), "digest": file["digest"]}
            for key, file in self.files.items()
        ]
        created = len(self.starts) == 1
        body = {"conversation_id": "conv-1", "created": created, "files": files}
        return httpx.Response(200, json=body)

    def _add(self, request: httpx.Request) -> httpx.Response:
        batch = json.loads(request.content)
        kept = self.files.get(batch["file"], {"events": []})["events"][: batch["start"]]
        others = [f["events"] for key, f in self.files.items() if key != batch["file"]]
        if sum(_text_bytes(some) for some in (*others, kept, batch["events"])) > self.limit:
            detail = {"code": "trace_too_large", "message": "A trace holds at most 50 MB of text."}
            return httpx.Response(413, json={"detail": detail, "error": detail})
        file = self.files.setdefault(batch["file"], {"events": [], "digest": None})
        assert batch["start"] <= len(file["events"])
        file["events"] = file["events"][: batch["start"]] + batch["events"]
        file["digest"] = batch["digest"]
        self.batches.append(batch)
        count = len(file["events"])
        body = {"conversation_id": "conv-1", "file": batch["file"], "event_count": count}
        return httpx.Response(200, json=body)

    def sent(self) -> list[tuple[str, int, int]]:
        """Each batch since the last look: its file, first step and how many."""
        found = [(b["file"], b["start"], len(b["events"])) for b in self.batches]
        self.batches = []
        return found


@pytest.fixture
def at_a_terminal(monkeypatch):
    monkeypatch.setattr(prompts._output, "is_interactive", lambda: True)
    monkeypatch.setattr(prompts.typer, "confirm", lambda *_a, **_k: True)


def _run(*args: str, **more):
    return CliRunner().invoke(app, list(args), **more)


@respx.mock
def test_yes_sends_each_file_cleaned_and_no_message_text_beside_it(
    tmp_path, monkeypatch, at_a_terminal
):
    _claude_session(tmp_path)
    stored = Stored()
    monkeypatch.setattr(session_upload, "BATCH_STEPS", 4)
    result = _run("conversations", "upload", SESSION, "--json")
    assert result.exit_code == 0, result.output
    assert stored.sent() == [("main", 0, 4), ("main", 4, 2), ("agent-a1", 0, 2)]
    everything = b"".join(call.request.content for call in respx.calls)
    assert b"Maple42" not in everything
    # Never an import: one with no messages still changes a session that is already there.
    assert {call.request.url.path for call in respx.calls} == {
        "/v1/conversations/traces",
        "/v1/conversations/conv-1/trace",
    }


@respx.mock
def test_sent_again_only_what_is_new_goes(tmp_path, at_a_terminal):
    main = _claude_session(tmp_path)
    stored = Stored()
    assert _run("conversations", "upload", SESSION).exit_code == 0
    stored.sent()
    again = _run("conversations", "upload", SESSION)
    assert again.exit_code == 0 and "new_steps=0" in again.output and stored.sent() == []
    with main.open("a") as out:
        out.write(json.dumps(_turn("assistant", "It is 4 mg.")) + "\n")
    assert _run("conversations", "upload", SESSION).exit_code == 0
    assert stored.sent() == [("main", 6, 1)]
    assert [step["text"] for step in stored.files["main"]["events"]][-1] == "It is 4 mg."


@respx.mock
def test_a_step_that_reads_differently_now_sends_its_file_again_whole(tmp_path, at_a_terminal):
    """A secret named only later is taken out of what was stored before, too."""
    turns = [_turn("assistant", "Use Maple42xRiver."), _turn("assistant", "Done.")]
    path = tmp_path / "claude/projects/lab" / f"{SESSION}.jsonl"
    _write(path, turns)
    stored = Stored()
    assert _run("conversations", "upload", SESSION).exit_code == 0
    stored.sent()
    _write(path, [*turns, _turn("assistant", "password=Maple42xRiver")])
    assert _run("conversations", "upload", SESSION).exit_code == 0
    assert stored.sent() == [("main", 0, 3)]
    assert "Maple42" not in json.dumps(stored.files)


@respx.mock
def test_a_stopped_upload_goes_on_from_its_last_batch(tmp_path, monkeypatch, at_a_terminal):
    _claude_session(tmp_path)
    stored = Stored()
    monkeypatch.setattr(session_upload, "BATCH_STEPS", 4)
    refuse = httpx.Response(400, json={"detail": "stopped"})
    respx.post(f"{API}/v1/conversations/conv-1/trace").mock(
        side_effect=lambda request: stored._add(request) if not stored.batches else refuse
    )
    assert _run("conversations", "upload", SESSION).exit_code != 0
    assert stored.sent() == [("main", 0, 4)]
    respx.post(f"{API}/v1/conversations/conv-1/trace").mock(side_effect=stored._add)
    assert _run("conversations", "upload", SESSION).exit_code == 0
    assert stored.sent() == [("main", 4, 2), ("agent-a1", 0, 2)]


@respx.mock
def test_a_no_sends_nothing(tmp_path, monkeypatch, at_a_terminal):
    _claude_session(tmp_path)
    monkeypatch.setattr(prompts.typer, "confirm", lambda *_a, **_k: False)
    result = _run("conversations", "upload", SESSION)
    assert result.exit_code == 1 and "Nothing was sent" in result.output
    assert not respx.calls


@respx.mock
def test_an_agent_cannot_agree_and_is_told_what_to_ask_the_person(tmp_path, monkeypatch):
    _claude_session(tmp_path)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SESSION)
    result = _run("conversations", "upload")
    assert result.exit_code == 2
    assert f"beakr conversations upload {SESSION} --client claude-code" in result.output
    assert "beakr hooks capture full" in result.output
    assert not respx.calls


def test_outside_an_agent_the_session_has_to_be_named():
    result = _run("conversations", "upload")
    assert result.exit_code == 2 and "Name the session" in result.output


@respx.mock
def test_preview_writes_what_would_be_sent_for_this_person_alone(tmp_path):
    _claude_session(tmp_path)
    out = tmp_path / "look.json"
    args = ["conversations", "upload", SESSION, "--preview", str(out)]
    assert _run(*args).exit_code == 0
    assert out.stat().st_mode & 0o777 == 0o600
    assert "Maple42" not in out.read_text() and "Check the dose." in out.read_text()
    assert _run(*args).exit_code == 2  # never over a file already there
    assert not respx.calls


@respx.mock
def test_an_organization_without_the_feature_is_told_so(tmp_path, at_a_terminal):
    _claude_session(tmp_path)
    respx.post(f"{API}/v1/conversations/traces").respond(404, json={"detail": "Not turned on"})
    result = _run("conversations", "upload", SESSION)
    assert result.exit_code == 1 and "not turned on" in result.output


def test_a_session_a_script_started_is_titled_by_its_prompt_without_secrets(tmp_path):
    """Root cause: only typed text named a session, so a swarm's were all "Claude Code session"."""
    turns = [
        {"type": "attachment", "attachment": {"type": "hook_context", "content": "Facts."}},
        _turn("user", "<note>Set up.</note>", isMeta=True),
        _turn("user", "Check rotor\n R-17. password: Maple42!x", promptSource="sdk"),
        _turn("assistant", "It holds."),
        _turn("user", "Now R-18.", promptSource="sdk"),
    ]
    path = _write(tmp_path / "claude/projects/lab" / f"{SESSION}.jsonl", turns)
    trace = read_trace(str(path), "claude-code", SecretRemover({}))
    assert trace.title.startswith("Check rotor R-17.") and "Maple42" not in trace.title
    # Naming it so does not say that a person typed it.
    assert "person" not in {step["kind"] for step in trace.files[0].steps}


def test_a_codex_run_is_titled_by_its_prompt_not_codex_s_own_instructions(tmp_path):
    def said(role: str, text: str) -> dict:
        content = [{"type": "input_text", "text": text}]
        return {
            "type": "response_item",
            "payload": {"type": "message", "role": role, "content": content},
        }

    meta = {"id": ROOT, "session_id": ROOT, "source": "exec", "originator": "codex_exec"}
    path = _write(
        tmp_path / "codex/sessions/2026/12/27" / f"rollout-2026-12-27T10-00-00-{ROOT}.jsonl",
        [
            {"type": "session_meta", "payload": meta},
            said("developer", "Work in the sandbox."),
            said("user", "# AGENTS.md instructions for /lab"),
            said("user", "<environment_context>lab</environment_context>"),
            said("user", "Check rotor R-17."),
            said("assistant", "It holds."),
        ],
    )
    assert read_trace(str(path), "codex", SecretRemover({})).title == "Check rotor R-17."


@pytest.mark.parametrize("source", ["typed", "sdk"])
def test_a_session_is_named_without_the_links_of_its_prompt(tmp_path, source):
    """Root cause: the firewall refuses a session named with a link to a numeric address, so
    none of it was sent. The step itself keeps the link."""
    asked = "Check http://127.0.0.1:8000/health, then (http://localhost:3000)."
    turn = _turn("user", asked, promptSource=source)
    path = _write(tmp_path / "claude/projects/lab" / f"{SESSION}.jsonl", [turn])
    trace = read_trace(str(path), "claude-code", SecretRemover({}))
    assert "://" not in trace.title and trace.title.startswith("Check (link)")
    assert trace.files[0].steps[0]["text"] == asked


@respx.mock
def test_half_an_emoji_is_replaced_and_the_session_is_sent(tmp_path, at_a_terminal):
    """Root cause: a tool that cuts its output by UTF-16 units can leave half of a surrogate pair,
    which is valid in JSON but cannot be written as UTF-8, so measuring the session crashed."""
    inside = '{"out": "cut \\ud83d", "password": "Maple42\\ud83dxRiver"}'
    main = _write(
        tmp_path / "claude/projects/lab" / f"{SESSION}.jsonl",
        [
            _turn("user", "Whole \U0001f600.", promptSource="typed"),
            _turn("assistant", [{**_call("toolu_1", {"a\ude00": "b"}), "name": "Ba\ud83dsh"}]),
            _turn("user", [_result("toolu_1", [{"type": "text", "text": "cut here \ud83d"}])]),
            _turn("user", [_result("toolu_2", inside)]),  # JSON inside the text, with its own
        ],
    )
    helper = main.with_suffix("") / "subagents" / "agent-a1.jsonl"
    _write(helper, [_turn("assistant", "Done.")])
    helper.with_name("agent-a1.meta.json").write_text('{"description": "Reader \\ud83d"}')
    stored = Stored()
    result = _run("conversations", "upload", SESSION)
    assert result.exit_code == 0, result.output
    asked, call, plain, nested = stored.files["main"]["events"]
    assert asked["text"] == "Whole \U0001f600."  # both halves are there: kept
    assert (call["name"], call["text"]) == ("Ba\ufffdsh", '{"a\ufffd": "b"}')
    assert plain["text"] == "cut here \ufffd"
    assert json.loads(nested["text"]) == {
        "out": "cut \ufffd",
        "password": "[removed: named secret]",
    }
    assert {batch["title"] for batch in stored.batches} == {None, "Reader \ufffd"}


@respx.mock
def test_a_session_that_grows_past_the_limit_is_sent_with_its_helpers_cut_shorter(
    tmp_path, monkeypatch, at_a_terminal
):
    """Root cause: the main file's new steps went first, while Beakr still counted the helpers at
    the longer text sent before, so every try was refused with 413."""
    main = _swarm(tmp_path)
    stored = Stored()
    stored.limit = 26_000
    monkeypatch.setattr(session_trace, "MAX_TRACE_BYTES", stored.limit)
    assert _run("conversations", "upload", SESSION).exit_code == 0
    before = {key: len(file["events"]) for key, file in stored.files.items()}
    assert sum(_text_bytes(file["events"]) for file in stored.files.values()) > 20_000
    stored.sent()
    with main.open("a") as out:
        for _ in range(8):
            out.write(json.dumps(_turn("assistant", "More. " * 150)) + "\n")
    result = _run("conversations", "upload", SESSION)
    assert result.exit_code == 0, result.output
    # The main file's old steps are not sent again; the cut helper takes the place of the old one.
    assert stored.sent() == [("agent-quiet", 0, 3), ("main", before["main"], 8)]
    assert len(stored.files["agent-quiet"]["events"]) == 3


@respx.mock
def test_a_file_that_grew_is_sent_once_another_has_shrunk():
    """Root cause as above, when the first file sent again is itself longer than it was."""

    def trace(**lengths: int) -> SessionTrace:
        files = [
            TraceFile(key, Path(key), steps=[{"kind": "agent", "text": letter * size, "line": 1}])
            for key, size in lengths.items()
            for letter in [str(size % 10)]
        ]
        return SessionTrace("claude-code", SESSION, "Lab", files, {})

    stored = Stored()
    stored.limit = 1_000
    with get_sdk() as sdk:
        session_upload.send(sdk, trace(main=101, first=202, second=603))
        session_upload.send(sdk, trace(main=101, first=604, second=205))
        assert {k: _text_bytes(f["events"]) for k, f in stored.files.items()} == {
            "main": 101,
            "first": 604,
            "second": 205,
        }
        with pytest.raises(BeakrError) as refused:  # one that cannot fit is still refused
            session_upload.send(sdk, trace(main=101, first=706, second=307))
    assert refused.value.code == "trace_too_large"
    assert _text_bytes(stored.files["second"]["events"]) == 205  # and nothing kept is lost
