"""Read an agent session's own files into the steps of a full trace, helpers included.

``transcripts`` keeps what was said. This keeps every step: messages, tool calls, tool results
and what the host added, for the session and for each helper agent it started. Read by
``beakr conversations send-trace``; the engine's kinds are ``person``, ``host``, ``agent``,
``thinking``, ``tool_call`` and ``tool_result``.

- Claude Code: ``<session>.jsonl``, helpers in ``<session>/subagents/**/agent-*.jsonl``.
- Codex: ``rollout-*.jsonl`` or, once a session is old, ``.jsonl.zst``. Each helper has its own
  file, whose ``session_meta`` names the session it belongs to.

A user turn is ``person`` only when the host marked it as typed; every other one is ``host``.
A helper's instructions were written by the agent that started it, so they are ``agent``.
Records about the host itself (requests to the model, token counts, encrypted reasoning) are
left out. A step's ``line`` is its line in the file, so the original can be checked.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import IO, Any

from beakr_cli.trace_secrets import SecretRemover
from beakr_cli.transcripts import (
    _CODEX_TAGGED,
    AUTHOR_HUMAN,
    HUMAN,
    _claude_user_author,
    _codex_text,
    classify_codex,
)

MAIN = "main"
#: The most text one trace may hold (the engine's limit), and how much of one step is kept:
#: the first that makes the trace fit.
MAX_TRACE_BYTES = 50_000_000
STEP_CHARS = (20_000, 4_000, 1_000)
#: The most files, the session's own and its helpers' (the engine's limit).
MAX_FILES = 500
#: What the host added to the agent's input is kept short: it is mostly instructions.
_HOST_NOTE_CHARS = 2_000
#: Which account the host was signed in with: nothing the agent was told or did.
_ACCOUNT_NOTES = {"credential_org"}
_KEY = re.compile(r"[^A-Za-z0-9._:-]+")
_ROLLOUT = re.compile(r"rollout-(\d{4}-\d\d-\d\dT\d\d-\d\d-\d\d)-(.+?)\.jsonl(?:\.zst)?$")


class TraceError(ValueError):
    """The session cannot be read; the message says what to do."""


@dataclass
class TraceFile:
    key: str
    path: Path
    title: str | None = None
    steps: list[dict[str, Any]] = field(default_factory=list)
    removed: int = 0

    @property
    def helper(self) -> bool:
        return self.key != MAIN

    @property
    def text_bytes(self) -> int:
        return sum(len(step["text"].encode()) for step in self.steps)


@dataclass
class SessionTrace:
    client: str
    session_id: str
    title: str | None
    files: list[TraceFile]
    removed: dict[str, int]
    #: How many characters of one step were kept, and how many steps were longer.
    step_chars: int = STEP_CHARS[0]

    @property
    def text_bytes(self) -> int:
        return sum(file.text_bytes for file in self.files)

    @property
    def shortened(self) -> int:
        return sum(1 for file in self.files for step in file.steps if step.get("cut"))


# -- Files ---------------------------------------------------------------------


@contextmanager
def _open_lines(path: Path) -> Iterator[IO[bytes]]:
    """The file's lines, unpacked when it is a ``.zst``."""
    if path.suffix != ".zst":
        with path.open("rb") as handle:
            yield handle
        return
    if sys.version_info >= (3, 14):
        from compression import zstd

        with zstd.open(path, "rb") as handle:
            yield handle
        return
    program = shutil.which("zstd")
    if program is None:
        raise TraceError(f"{path.name} is compressed. Install zstd, then run this again.")
    # Its errors are dropped: closing the pipe early, after the first lines, makes it complain.
    with subprocess.Popen(
        [program, "-dcq", str(path)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
    ) as process:
        assert process.stdout is not None
        try:
            yield process.stdout
        finally:
            process.stdout.close()


def _records(path: Path) -> Iterator[tuple[int, dict[str, Any]]]:
    with _open_lines(path) as handle:
        for number, raw in enumerate(handle, start=1):
            try:
                record = json.loads(raw)
            except ValueError:
                continue
            if isinstance(record, dict):
                yield number, record


def _codex_meta(path: Path) -> dict[str, Any]:
    for number, record in _records(path):
        if record.get("type") == "session_meta" and isinstance(record.get("payload"), dict):
            return record["payload"]
        if number >= 5:
            break
    return {}


def _claude_root() -> Path:
    configured = os.environ.get("CLAUDE_CONFIG_DIR", "").strip()
    return Path(configured).expanduser() if configured else Path.home() / ".claude"


def _codex_root() -> Path:
    configured = os.environ.get("CODEX_HOME", "").strip()
    return Path(configured).expanduser() if configured else Path.home() / ".codex"


def _one(session: str, found: list[Path]) -> Path:
    if not found:
        raise TraceError(
            f"No session file for {session} on this machine. Give the file itself instead."
        )
    return max(found, key=lambda path: path.stat().st_mtime)


def find_session(session: str, client: str) -> Path:
    """The main file of ``session``, which is its id or already a path."""
    path = Path(session).expanduser()
    if path.is_file():
        return path
    if not re.fullmatch(r"[A-Za-z0-9._-]+", session):
        raise TraceError(f"No such file: {session}")
    if client == "claude-code":
        return _one(session, list((_claude_root() / "projects").glob(f"*/{session}.jsonl")))
    root = _codex_root()
    found = [
        path
        for folder in ("sessions", "archived_sessions")
        for path in (root / folder).rglob(f"rollout-*{session}.jsonl*")
    ]
    return _one(session, [path for path in found if _ROLLOUT.search(path.name)])


def _codex_family(main: Path, session_id: str) -> list[Path]:
    """The helper files of a Codex session: started while it ran, and naming it."""
    named = _ROLLOUT.search(main.name)
    if named is None:
        return []
    started = datetime.strptime(named[1], "%Y-%m-%dT%H-%M-%S")
    # A compressed file keeps its own time; a day covers the clock and the zone.
    ended = datetime.fromtimestamp(main.stat().st_mtime) + timedelta(days=1)
    found = []
    for path in main.parent.parent.parent.parent.rglob("rollout-*.jsonl*"):
        name = _ROLLOUT.search(path.name)
        if name is None or path == main:
            continue
        if started <= datetime.strptime(name[1], "%Y-%m-%dT%H-%M-%S") <= ended:
            found.append((name[1], path))
    known = {session_id}
    family = []
    for _, path in sorted(found):
        meta = _codex_meta(path)
        if meta.get("session_id") == session_id or meta.get("parent_thread_id") in known:
            known.add(str(meta.get("id")))
            family.append(path)
    return family


# -- Steps ---------------------------------------------------------------------


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _as_text(value: Any) -> str:
    """A tool's input or result as text; blocks of text joined, pictures named."""
    if isinstance(value, str):
        return value
    if isinstance(value, list) and value and all(isinstance(item, dict) for item in value):
        parts = []
        for item in value:
            if isinstance(item.get("text"), str):
                parts.append(item["text"])
            elif item.get("type") in ("image", "input_image"):
                parts.append("[picture, not kept]")
            else:
                parts.append(json.dumps(item, ensure_ascii=False))
        return "\n".join(parts)
    return "" if value is None else json.dumps(value, ensure_ascii=False)


def _step(kind: str, text: str, line: int, at: Any, **more: Any) -> dict[str, Any]:
    step: dict[str, Any] = {"kind": kind, "text": text, "line": line}
    if isinstance(at, str) and at:
        step["at"] = at[:40]
    step.update({key: str(value)[:200] for key, value in more.items() if value})
    return step


def _claude_steps(
    records: Iterator[tuple[int, dict[str, Any]]], helper: bool
) -> Iterator[tuple[dict[str, Any], Any]]:
    """Each step with its text still as the file has it: a string, or decoded JSON."""
    for line, item in records:
        kind, at = item.get("type"), item.get("timestamp")
        if kind == "attachment":
            note = item.get("attachment")
            name = note.get("type") if isinstance(note, dict) else None
            if name in _ACCOUNT_NOTES:
                continue
            yield _step("host", "", line, at, name=name), note
            continue
        if kind == "system" and item.get("content"):
            yield _step("host", "", line, at, name=item.get("subtype")), item["content"]
            continue
        message = item.get("message")
        if kind not in ("user", "assistant") or not isinstance(message, dict):
            continue
        content = message.get("content")
        blocks = [{"type": "text", "text": content}] if isinstance(content, str) else content
        for block in blocks if isinstance(blocks, list) else []:
            if not isinstance(block, dict):
                continue
            what = block.get("type")
            if what == "text" and kind == "assistant":
                yield _step("agent", "", line, at), block.get("text")
            elif what == "text":
                text = str(block.get("text") or "")
                typed = not item.get("isMeta") and _claude_user_author(item, text) == AUTHOR_HUMAN
                if helper and not item.get("isMeta") and not text.lstrip().startswith("<"):
                    yield _step("agent", "", line, at, name="instructions"), text
                else:
                    yield _step("person" if typed else "host", "", line, at), text
            elif what == "thinking" and block.get("thinking"):
                yield _step("thinking", "", line, at), block["thinking"]
            elif what in ("tool_use", "server_tool_use"):
                named = {"name": block.get("name"), "call_id": block.get("id")}
                yield _step("tool_call", "", line, at, **named), block.get("input")
            elif isinstance(what, str) and what.endswith("tool_result"):
                failed = "error" if block.get("is_error") else None
                named = {"name": failed, "call_id": block.get("tool_use_id")}
                yield _step("tool_result", "", line, at, **named), block.get("content")


def _codex_steps(
    records: Iterator[tuple[int, dict[str, Any]]], helper: bool
) -> Iterator[tuple[dict[str, Any], Any]]:
    person = False
    seen: set[str] = set()
    for line, item in records:
        at = item.get("timestamp")
        body = _dict(item.get("payload")) or item
        kind = body.get("type")
        call = str(body.get("call_id") or body.get("id") or "")
        if item.get("type") == "session_meta":
            person = classify_codex(body.get("originator"), body.get("source")) == HUMAN
        elif kind == "message":
            text = _codex_text(body.get("content"))
            role = body.get("role")
            if role == "assistant":
                yield _step("agent", "", line, at), text
            elif role == "user" and person and not helper and not _CODEX_TAGGED.match(text):
                yield _step("person", "", line, at), text
            else:
                yield _step("host", "", line, at), text
        elif kind == "agent_message" and item.get("type") == "response_item":
            # One agent's message to another: a helper's instructions, or its report.
            said = _codex_text(body.get("content"))  # never the encrypted part of it
            yield _step("agent", "", line, at, name=body.get("author")), said
        elif kind == "reasoning":
            yield _step("thinking", "", line, at), _as_text(body.get("summary") or None)
        elif kind in ("function_call", "custom_tool_call", "local_shell_call"):
            seen.add(call)
            sent = body.get("arguments", body.get("input", body.get("action")))
            named = {"name": body.get("name") or "shell", "call_id": call}
            yield _step("tool_call", "", line, at, **named), sent
        elif kind in ("function_call_output", "custom_tool_call_output"):
            yield _step("tool_result", "", line, at, call_id=call), body.get("output")
        elif kind in ("item_completed", "mcp_tool_call_end"):
            yield from _codex_item(body, call, seen, line, at)


def _codex_item(
    body: dict[str, Any], call: str, seen: set[str], line: int, at: Any
) -> Iterator[tuple[dict[str, Any], Any]]:
    """A tool the agent ran from inside another (its code): recorded only as a finished item."""
    item = _dict(body.get("item"))
    sent: Any
    if not item:
        invocation = _dict(body.get("invocation"))
        what, sent = "McpToolCall", invocation.get("arguments")
        name = f"{invocation.get('server')}.{invocation.get('tool')}"
        result = body.get("result")
        result = result.get("Ok", result) if isinstance(result, dict) else result
    else:
        call, what = str(item.get("id") or ""), str(item.get("type"))
        if what == "McpToolCall":
            name = f"{item.get('server')}.{item.get('tool')}"
            sent, result = item.get("arguments"), item.get("result")
        elif what == "CommandExecution":
            name, sent, result = "shell", item.get("command"), item.get("aggregated_output")
        elif what == "Extension":
            name, sent = str(item.get("kind") or "extension"), item.get("query")
            result = item.get("results")
        else:
            return
    if call in seen:
        return
    seen.add(call)
    if isinstance(result, dict) and isinstance(result.get("content"), list):
        result = result["content"]
    sent = " ".join(map(str, sent)) if what == "CommandExecution" and sent else sent
    yield _step("tool_call", "", line, at, name=name, call_id=call), sent
    yield _step("tool_result", "", line, at, call_id=call), result


def shorten(text: str, limit: int) -> tuple[str, int]:
    """``text`` within ``limit``: its start and its end, and how many characters are left out."""
    if len(text) <= limit:
        return text, 0
    head, tail = limit * 3 // 4, limit // 4
    left_out = len(text) - head - tail
    note = f"\n[... {left_out} characters left out ...]\n"
    return text[:head] + note + text[-tail:], left_out


def _refuse_if_far_too_large(paths: list[Path], client: str) -> None:
    """Refuse at once what no cut would make fit, before the slow part and before holding it all.

    Counts each step at the shortest it could be cut to, and stops at twice the limit: cleaning
    makes some text shorter, so nearer than that is decided on the real text.
    """
    if len(paths) > MAX_FILES:
        raise TraceError(
            f"This session has {len(paths) - 1} helper agents. "
            f"Beakr keeps at most {MAX_FILES - 1} with a session."
        )
    read = _claude_steps if client == "claude-code" else _codex_steps
    size = 0
    for path in paths:
        for _, raw in read(_records(path), path != paths[0]):
            size += min(len(_as_text(raw)), STEP_CHARS[-1])
            if size > 2 * MAX_TRACE_BYTES:
                raise TraceError(
                    "This session is too large even with long steps cut short. "
                    f"Beakr keeps at most {MAX_TRACE_BYTES // 1_000_000} MB."
                )


def _read_file(
    path: Path, client: str, key: str, secrets: SecretRemover
) -> tuple[TraceFile, list[Any]]:
    """The file's steps, and each one's cleaned content, still to be made its text."""
    file, contents = TraceFile(key=key, path=path), []
    before = sum(secrets.removed.values())
    read = _claude_steps if client == "claude-code" else _codex_steps
    for step, raw in read(_records(path), key != MAIN):
        file.steps.append(step)
        contents.append(secrets.clean_data(raw))
    file.removed = sum(secrets.removed.values()) - before
    return file, contents


def _fill(file: TraceFile, contents: list[Any], secrets: SecretRemover) -> None:
    """Each step's text, once every file was read and every secret in them is known.

    Copies of a secret are taken out of the whole content, and only then is it cut: a cut can
    leave half of a secret, which matches nothing.
    """
    before = sum(secrets.removed.values())
    steps = []
    for step, content in zip(file.steps, secrets.clean_repeats(contents), strict=True):
        text = _as_text(content).replace("\x00", "")
        if step["kind"] == "host":
            text = secrets.clean_addresses(text)
        text, cut = shorten(
            text,
            _HOST_NOTE_CHARS if step["kind"] == "host" else STEP_CHARS[0],
        )
        if not text.strip() and step["kind"] not in ("tool_call", "tool_result"):
            continue
        step["text"] = text
        if cut:
            step["cut"] = cut
        steps.append(step)
    file.steps = steps
    file.title = secrets.clean_repeats(secrets.clean(file.title or ""))[:300] or None
    file.removed += sum(secrets.removed.values()) - before


def _claude_title(path: Path) -> str | None:
    try:
        about = json.loads(path.with_suffix("").with_suffix(".meta.json").read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(about, dict):
        return None
    return str(about.get("description") or about.get("name") or "") or None


def _plain_title(client: str, main: TraceFile) -> str:
    """For a session a script started, where nobody typed: the agent and when it began."""
    name = {"claude-code": "Claude Code", "codex": "Codex"}[client] + " session"
    at = next((step["at"] for step in main.steps if step.get("at")), "")
    try:
        began = datetime.fromisoformat(at.replace("Z", "+00:00"))
    except ValueError:
        return name
    if began.tzinfo is None:
        return name
    return f"{name}, {began.astimezone(timezone.utc):%Y-%m-%d %H:%M} UTC"


def read_trace(session: str, client: str, secrets: SecretRemover | None = None) -> SessionTrace:
    """The whole trace of ``session`` (its id, or its file), cleaned and cut to fit."""
    secrets = secrets or SecretRemover()
    main = find_session(session, client)
    titles: dict[Path, str | None] = {}
    if client == "claude-code":
        if "subagents" in main.parts:
            raise TraceError("That is a helper agent's file. Give the session it belongs to.")
        session_id = next(
            (r["sessionId"] for _, r in _records(main) if isinstance(r.get("sessionId"), str)),
            main.stem,
        )
        folder = main.with_suffix("") / "subagents"
        helpers = sorted(folder.rglob("agent-*.jsonl"), key=lambda path: path.stat().st_mtime)
        titles = {path: _claude_title(path) for path in helpers}
        keys = {path: path.stem for path in helpers}
    else:
        meta = _codex_meta(main)
        session_id = str(meta.get("id") or "")
        if not session_id:
            raise TraceError(f"{main.name} is not a Codex session file.")
        parent = meta.get("parent_thread_id")
        if parent:
            root = meta.get("session_id") or parent
            raise TraceError(f"That is a helper agent's file. Give its session: {root}")
        helpers = _codex_family(main, session_id)
        keys = {}
        for path in helpers:
            about = _codex_meta(path)
            keys[path] = str(about.get("id"))
            source = _dict(about.get("source")).get("subagent")
            name = _dict(_dict(source).get("thread_spawn")).get("agent_nickname") or source
            titles[path] = name if isinstance(name, str) else None
    _refuse_if_far_too_large([main, *helpers], client)
    read = [_read_file(main, client, MAIN, secrets)]
    for path in helpers:
        read.append(_read_file(path, client, _KEY.sub("-", keys[path])[:200], secrets))
        read[-1][0].title = titles[path]
    for file, contents in read:
        _fill(file, contents, secrets)
    files = [file for file, _ in read if file.steps or not file.helper]
    if not files[0].steps:
        raise TraceError(f"{main.name} has no steps this version can read.")
    asked = next((s["text"] for s in files[0].steps if s["kind"] == "person"), None)
    trace = SessionTrace(
        client=client,
        session_id=session_id,
        title=" ".join(asked.split())[:120] if asked else _plain_title(client, files[0]),
        files=files,
        removed=dict(secrets.removed),
    )
    for limit in STEP_CHARS[1:]:
        if trace.text_bytes <= MAX_TRACE_BYTES:
            break
        trace.step_chars = limit
        for file in files:
            for step in file.steps:
                step["text"], more = shorten(step["text"], limit)
                if more:
                    step["cut"] = step.get("cut", 0) + more
    if trace.text_bytes > MAX_TRACE_BYTES:
        raise TraceError(
            f"This session is {trace.text_bytes // 1_000_000} MB even with long steps cut short. "
            f"Beakr keeps at most {MAX_TRACE_BYTES // 1_000_000} MB."
        )
    return trace
