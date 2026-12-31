"""Read an agent session's own files into the steps of a full trace, helpers included.

``transcripts`` keeps what was said. This keeps every step: messages, tool calls, tool results
and what the host added, for the session and for each helper agent it started. Read by
``beakr conversations upload``; the engine's kinds are ``person``, ``host``, ``agent``,
``thinking``, ``tool_call`` and ``tool_result``.

- Claude Code: ``<session>.jsonl``, helpers in ``<session>/subagents/**/agent-*.jsonl``.
- Codex: ``rollout-*.jsonl`` or, once a session is old, ``.jsonl.zst``. Each helper has its own
  file, whose ``session_meta`` names the session it belongs to.

A user turn is ``person`` only when the host marked it as typed; every other one is ``host``.
A helper's instructions were written by the agent that started it, so they are ``agent``.
Records about the host itself (requests to the model, encrypted reasoning) are left out. What the
agent wrote, thought or called names its ``model``, and each file says what every model used. A
step's ``line`` is its line in the file, so the original can be checked.

**A session of any size fits.** Its files are read once to learn every secret and to measure
them, then again to keep the text at the first of ``_CUTS`` that fits, so a session of gigabytes
is never held whole. What a swarm is checked by goes last: its main session, and for each helper
what it was asked, each call it made to Beakr with the answer, and what it said at the end.
"""

from __future__ import annotations

import itertools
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

from beakr_cli.trace_secrets import SecretRemover, load_json
from beakr_cli.transcripts import (
    _CODEX_TAGGED,
    AUTHOR_HUMAN,
    HUMAN,
    _claude_user_author,
    _codex_text,
    classify_codex,
)

MAIN = "main"
#: What Claude Code writes as the model of a message no model wrote.
_NO_MODEL = "<synthetic>"
#: What only a model's reply holds in a Codex file, besides its words.
_CODEX_ANSWERS = ("reasoning", "function_call", "custom_tool_call", "local_shell_call")
#: The most text one trace may hold (the engine's limit).
MAX_TRACE_BYTES = 50_000_000
#: The most files, the session's own and its helpers' (the engine's limit).
MAX_FILES = 2_000


@dataclass(frozen=True)
class _Cut:
    """How much is kept: characters of a step, and of what a tool or the host said."""

    step: int
    told: int
    #: Helpers cut to what they were asked, did in Beakr and said last: ``none``, those that
    #: called no Beakr tool (``quiet``), or ``all``.
    brief: str = "none"


_CUTS = (
    _Cut(20_000, 20_000),
    _Cut(4_000, 4_000),
    _Cut(1_000, 1_000),
    _Cut(1_000, 300),
    _Cut(1_000, 300, "quiet"),
    _Cut(1_000, 300, "all"),
)
#: A save's reply names the proposal it filed; it is found by that, so it is never cut below this.
_FILED_CHARS = 1_000
_FILED = re.compile(r"Proposal id: [0-9a-f]{8}-", re.IGNORECASE)
_BEAKR_COMMAND = re.compile(r"(?:^|[\s;&|\"'/])beakr\s+[a-z]")
#: A session with files this small is cleaned once and held, not read twice.
_HELD_BYTES = 60_000_000
#: What the host added to the agent's input is kept short: it is mostly instructions.
_HOST_NOTE_CHARS = 2_000
#: Which account the host was signed in with: nothing the agent was told or did.
_ACCOUNT_NOTES = {"credential_org"}
_KEY = re.compile(r"[^A-Za-z0-9._:-]+")
_ROLLOUT = re.compile(r"rollout-(\d{4}-\d\d-\d\dT\d\d-\d\d-\d\d)-(.+?)\.jsonl(?:\.zst)?$")
_LINK = re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s<>\"')\]]+", re.IGNORECASE)


class TraceError(ValueError):
    """The session cannot be read; the message says what to do."""


class TooLargeError(TraceError):
    """The session is more than Beakr keeps."""


@dataclass
class TraceFile:
    key: str
    path: Path
    title: str | None = None
    steps: list[dict[str, Any]] = field(default_factory=list)
    removed: int = 0
    left_out: int = 0
    #: What each model used in the whole file, also in steps left out to make it fit. None: the
    #: file does not say, which is never sent as zero.
    usage: list[dict[str, Any]] | None = None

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

    @property
    def text_bytes(self) -> int:
        return sum(file.text_bytes for file in self.files)

    @property
    def shortened(self) -> int:
        return sum(1 for file in self.files for step in file.steps if step.get("cut"))

    @property
    def left_out(self) -> int:
        """Steps of helpers left out whole, so that the session fits."""
        return sum(file.left_out for file in self.files)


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
                record = load_json(raw)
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


def session_cwd(path: Path) -> str | None:
    """The folder the session started in, from its first lines."""
    for number, record in _records(path):
        body = _dict(record.get("payload")) or record
        if isinstance(body.get("cwd"), str) and body["cwd"]:
            return str(body["cwd"])
        if number >= 50:
            break
    return None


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


def _count(value: Any) -> int:
    return value if isinstance(value, int) and value > 0 else 0


class _Usage:
    """What each model used, counted from a file's records as they are read.

    A file that does not give the tokens of its replies gives no usage at all: a part of it would
    read as the whole. The last reply of a Codex turn that was stopped is told by nothing and is
    not counted.
    """

    def __init__(self) -> None:
        self._models: dict[str, dict[str, int]] = {}
        self._replies: set[str] = set()
        self._codex_model: str | None = None
        self._codex_total: Any = None
        self._answered = False
        self._unknown = False

    def _add(self, model: Any, fresh: int, cached: int, output: int) -> None:
        if not isinstance(model, str) or not model or model == _NO_MODEL:
            return
        kept = self._models.setdefault(
            model[:200],
            {"replies": 0, "input_tokens": 0, "cached_input_tokens": 0, "output_tokens": 0},
        )
        kept["replies"] += 1
        kept["input_tokens"] += fresh
        kept["cached_input_tokens"] += cached
        kept["output_tokens"] += output

    def _claude(self, record: dict[str, Any]) -> None:
        # One reply is written as a line for each of its blocks, each with the same usage.
        message = _dict(record.get("message"))
        reply, model = message.get("id"), message.get("model")
        if record.get("type") != "assistant" or model == _NO_MODEL or reply in self._replies:
            return
        if not isinstance(reply, str) or not isinstance(model, str) or not model:
            self._unknown = True
            return
        self._replies.add(reply)
        used = _dict(message.get("usage"))
        if not (
            isinstance(used.get("input_tokens"), int) and isinstance(used.get("output_tokens"), int)
        ):
            self._unknown = True
            return
        self._add(
            message.get("model"),
            _count(used.get("input_tokens")) + _count(used.get("cache_creation_input_tokens")),
            _count(used.get("cache_read_input_tokens")),
            _count(used.get("output_tokens")),
        )

    def _codex(self, record: dict[str, Any]) -> None:
        body = _dict(record.get("payload"))
        if record.get("type") == "turn_context":
            self._codex_model = body.get("model")
        if body.get("role") == "assistant" or body.get("type") in _CODEX_ANSWERS:
            self._answered = True
        if body.get("type") != "token_count":
            return
        # Told again when only the limits changed: then the total stays the same.
        info = _dict(body.get("info"))
        total, used = info.get("total_token_usage"), _dict(info.get("last_token_usage"))
        if not used or total == self._codex_total:
            return
        self._codex_total = total
        if not self._codex_model:
            self._unknown = True
        cached = _count(used.get("cached_input_tokens"))
        fresh = max(0, _count(used.get("input_tokens")) - cached)
        self._add(self._codex_model, fresh, cached, _count(used.get("output_tokens")))

    def watch(
        self, records: Iterator[tuple[int, dict[str, Any]]], client: str
    ) -> Iterator[tuple[int, dict[str, Any]]]:
        count = self._claude if client == "claude-code" else self._codex
        for line, record in records:
            count(record)
            yield line, record

    def as_list(self) -> list[dict[str, Any]] | None:
        if self._unknown or (self._answered and not self._models):
            return None
        return [{"model": model, **used} for model, used in self._models.items()][:50]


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
        by = message.get("model") if message.get("model") != _NO_MODEL else None
        content = message.get("content")
        blocks = [{"type": "text", "text": content}] if isinstance(content, str) else content
        for block in blocks if isinstance(blocks, list) else []:
            if not isinstance(block, dict):
                continue
            what = block.get("type")
            if what == "text" and kind == "assistant":
                yield _step("agent", "", line, at, model=by), block.get("text")
            elif what == "text":
                text = str(block.get("text") or "")
                typed = not item.get("isMeta") and _claude_user_author(item, text) == AUTHOR_HUMAN
                if helper and not item.get("isMeta") and not text.lstrip().startswith("<"):
                    yield _step("agent", "", line, at, name="instructions"), text
                else:
                    yield _step("person" if typed else "host", "", line, at), text
            elif what == "thinking" and block.get("thinking"):
                yield _step("thinking", "", line, at, model=by), block["thinking"]
            elif what in ("tool_use", "server_tool_use"):
                named = {"name": block.get("name"), "call_id": block.get("id"), "model": by}
                yield _step("tool_call", "", line, at, **named), block.get("input")
            elif isinstance(what, str) and what.endswith("tool_result"):
                failed = "error" if block.get("is_error") else None
                named = {"name": failed, "call_id": block.get("tool_use_id")}
                yield _step("tool_result", "", line, at, **named), block.get("content")


def _codex_steps(
    records: Iterator[tuple[int, dict[str, Any]]], helper: bool
) -> Iterator[tuple[dict[str, Any], Any]]:
    person = False
    by: Any = None
    seen: set[str] = set()
    for line, item in records:
        at = item.get("timestamp")
        body = _dict(item.get("payload")) or item
        kind = body.get("type")
        call = str(body.get("call_id") or body.get("id") or "")
        if item.get("type") == "session_meta":
            person = classify_codex(body.get("originator"), body.get("source")) == HUMAN
        elif item.get("type") == "turn_context":
            by = body.get("model")
        elif kind == "message":
            text = _codex_text(body.get("content"))
            role = body.get("role")
            if role == "assistant":
                yield _step("agent", "", line, at, model=by), text
            elif role == "user" and person and not helper and not _CODEX_TAGGED.match(text):
                yield _step("person", "", line, at), text
            else:
                yield _step("host", "", line, at), text
        elif kind == "agent_message" and item.get("type") == "response_item":
            # One agent's message to another: a helper's instructions, or its report.
            said = _codex_text(body.get("content"))  # never the encrypted part of it
            yield _step("agent", "", line, at, name=body.get("author")), said
        elif kind == "reasoning":
            yield _step("thinking", "", line, at, model=by), _as_text(body.get("summary") or None)
        elif kind in ("function_call", "custom_tool_call", "local_shell_call"):
            seen.add(call)
            sent = body.get("arguments", body.get("input", body.get("action")))
            named = {"name": body.get("name") or "shell", "call_id": call, "model": by}
            yield _step("tool_call", "", line, at, **named), sent
        elif kind in ("function_call_output", "custom_tool_call_output"):
            yield _step("tool_result", "", line, at, call_id=call), body.get("output")
        elif kind in ("item_completed", "mcp_tool_call_end"):
            yield from _codex_item(body, call, seen, line, at, by)


def _codex_item(
    body: dict[str, Any], call: str, seen: set[str], line: int, at: Any, by: Any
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
    yield _step("tool_call", "", line, at, name=name, call_id=call, model=by), sent
    yield _step("tool_result", "", line, at, call_id=call), result


def shorten(text: str, limit: int) -> tuple[str, int]:
    """``text`` within ``limit``: its start and its end, and how many characters are left out."""
    if len(text) <= limit:
        return text, 0
    head, tail = limit * 3 // 4, limit // 4
    left_out = len(text) - head - tail
    note = f"\n[... {left_out} characters left out ...]\n"
    return text[:head] + note + text[-tail:], left_out


def _is_beakr(step: dict[str, Any], text: str) -> bool:
    """Whether a call was to Beakr: its own tools under any server name, or its command."""
    return "beakr" in str(step.get("name")).lower() or _BEAKR_COMMAND.search(text) is not None


def _kept_chars(step: dict[str, Any], text: str, cut: _Cut) -> int:
    limit = cut.told if step["kind"] in ("host", "thinking", "tool_result") else cut.step
    if step["kind"] == "host":
        return min(limit, _HOST_NOTE_CHARS)
    if step["kind"] == "tool_result" and _FILED.search(text):
        return max(limit, _FILED_CHARS)
    return limit


@dataclass
class _Source:
    """One session file, read and cleaned again each time its steps are wanted."""

    file: TraceFile
    client: str
    held: list[tuple[dict[str, Any], Any]] | None = None
    #: The text it would have at each of ``_CUTS``.
    sizes: list[int] = field(default_factory=lambda: [0] * len(_CUTS))
    calls_beakr: bool = False

    def _clean(self, secrets: SecretRemover) -> Iterator[tuple[dict[str, Any], Any]]:
        read = _claude_steps if self.client == "claude-code" else _codex_steps
        usage = _Usage()
        records = usage.watch(_records(self.file.path), self.client)
        for step, raw in read(records, self.file.helper):
            yield step, secrets.clean_data(raw)
        self.file.usage = usage.as_list()

    def measure(self, secrets: SecretRemover, hold: bool) -> None:
        """Learn its secrets and how large it is. Held content is not cleaned a second time."""
        before = sum(secrets.removed.values())
        content = self._clean(secrets)
        if hold:
            self.held = list(content)
            self.file.removed = sum(secrets.removed.values()) - before
            content = iter(self.held)
        brief: list[dict[str, Any]] = []
        for step, value in content:
            text = _as_text(value)
            self.calls_beakr |= step["kind"] == "tool_call" and _is_beakr(step, text)
            for place, cut in enumerate(_CUTS):
                if cut.brief == "none" or not self.file.helper:
                    self.sizes[place] += _size_of(text, _kept_chars(step, text, cut))
            if self.file.helper:
                brief.append({**step, "text": shorten(text, _FILED_CHARS)[0]})
        if self.file.helper:
            short, _ = _brief(brief)
            for place, cut in enumerate(_CUTS):
                if cut.brief == "all" or (cut.brief == "quiet" and not self.calls_beakr):
                    self.sizes[place] = sum(
                        _size_of(kept["text"], _kept_chars(kept, kept["text"], cut))
                        for kept in short
                    )
                elif cut.brief == "quiet":
                    self.sizes[place] = self.sizes[place - 1]

    def fill(self, secrets: SecretRemover, cut: _Cut) -> None:
        """Set the file's steps. A copy of a secret is taken out of a whole text, then it is cut:
        a cut can leave half of one, which matches nothing."""
        before = sum(secrets.removed.values())
        steps: list[dict[str, Any]] = []
        for found, value in self.held if self.held is not None else self._clean(secrets):
            text = _as_text(secrets.clean_repeats(value)).replace("\x00", "")
            step = dict(found)
            if step["kind"] == "host":
                text = secrets.clean_addresses(text)
            text, missing = shorten(text, _kept_chars(step, text, cut))
            if not text.strip() and step["kind"] not in ("tool_call", "tool_result"):
                continue
            step["text"] = text
            if missing:
                step["cut"] = missing
            steps.append(step)
        self.file.left_out = 0
        if self.file.helper and (
            cut.brief == "all" or (cut.brief == "quiet" and not self.calls_beakr)
        ):
            steps, self.file.left_out = _brief(steps)
        self.file.steps = steps
        taken = sum(secrets.removed.values()) - before
        self.file.removed = taken + (self.file.removed if self.held is not None else 0)


def _size_of(text: str, limit: int) -> int:
    return len(text.encode()) if len(text) <= limit else len(shorten(text, limit)[0].encode())


def _brief(steps: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """A helper's steps cut to what it was asked, its Beakr calls and answers, and its last word.

    A note stands where steps are left out, so nobody reads the rest as all it did.
    """
    said = [place for place, step in enumerate(steps) if step["kind"] == "agent"]
    keep = {said[0], said[-1]} if said else set()
    calls = {
        step.get("call_id")
        for step in steps
        if step["kind"] == "tool_call" and _is_beakr(step, step["text"])
    } - {None}
    for place, step in enumerate(steps):
        if step.get("call_id") in calls or (
            step["kind"] == "tool_result" and _FILED.search(step["text"])
        ):
            keep.add(place)
    kept: list[dict[str, Any]] = []
    gap: list[dict[str, Any]] = []
    left_out = 0
    for place, step in [*enumerate(steps), (-1, {})]:
        if step and place not in keep:
            gap.append(step)
            continue
        if gap:
            many = "step" if len(gap) == 1 else "steps"
            note = f"[{len(gap)} {many} left out here so that the whole session fits.]"
            kept.append(_step("host", note, gap[0]["line"], gap[0].get("at"), name="left_out"))
            left_out += len(gap)
            gap = []
        if step:
            kept.append(step)
    return kept, left_out


def _claude_title(path: Path) -> str | None:
    try:
        about = load_json(path.with_suffix("").with_suffix(".meta.json").read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(about, dict):
        return None
    return str(about.get("description") or about.get("name") or "") or None


def _asked(client: str, main: TraceFile) -> str | None:
    """What the session was asked to do: by a person, or else by the script that started it.

    A script's prompt is a ``host`` step, as are the notes an agent's app adds. Those are named
    or tagged. Codex puts its own instructions before the prompt, so there it is the last one.
    """
    typed = next((step["text"] for step in main.steps if step["kind"] == "person"), None)
    if typed:
        return typed
    before = itertools.takewhile(lambda step: step["kind"] == "host", main.steps)
    prompts = [
        step["text"]
        for step in before
        if not step.get("name") and not step["text"].lstrip().startswith("<")
    ]
    if not prompts:
        return None
    return prompts[0] if client == "claude-code" else prompts[-1]


def _short(asked: str) -> str:
    """A name from a prompt: one line, without its links.

    A link says little in a list of sessions, and Beakr's firewall refuses a request that names a
    session with one to this machine or to a numeric address.
    """
    return " ".join(_LINK.sub("(link)", asked).split())[:120]


def _plain_title(client: str, main: TraceFile) -> str:
    """For a session with no prompt to name it by: the agent and when it began."""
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
    if len(helpers) >= MAX_FILES:
        raise TooLargeError(
            f"This session has {len(helpers)} helper agents. "
            f"Beakr keeps at most {MAX_FILES - 1} with a session."
        )
    sources = [_Source(TraceFile(key=MAIN, path=main), client)]
    for path in helpers:
        helper = TraceFile(_KEY.sub("-", keys[path])[:200], path, titles[path])
        sources.append(_Source(helper, client))
    hold = sum(path.stat().st_size for path in (main, *helpers)) <= _HELD_BYTES
    for source in sources:
        source.measure(secrets, hold)
    if not hold:
        secrets.removed.clear()  # cleaned, and counted, again as it is filled
    counted = secrets.removed.copy()
    files: list[TraceFile] = []
    for place, cut in enumerate(_CUTS):
        # Measured before copies of secrets came out, which can make text a little longer or
        # shorter: a near miss is filled too, and the filled text decides.
        if sum(source.sizes[place] for source in sources) > 1.02 * MAX_TRACE_BYTES:
            continue
        secrets.removed.clear()
        secrets.removed.update(counted)
        removed = [source.file.removed for source in sources]
        for source in sources:
            source.fill(secrets, cut)
            title = source.file.title or ""
            source.file.title = secrets.clean_repeats(secrets.clean(title))[:300] or None
        files = [source.file for source in sources if source.file.steps or not source.file.helper]
        if sum(file.text_bytes for file in files) <= MAX_TRACE_BYTES:
            break
        for source, before in zip(sources, removed, strict=True):
            source.file.removed, source.file.steps = before, []
        files = []
    if not files:
        raise TooLargeError(
            "This session is too large even with long steps cut short. "
            f"Beakr keeps at most {MAX_TRACE_BYTES // 1_000_000} MB."
        )
    if not files[0].steps:
        raise TraceError(f"{main.name} has no steps this version can read.")
    asked = _asked(client, files[0])
    return SessionTrace(
        client=client,
        session_id=session_id,
        title=_short(asked) if asked else _plain_title(client, files[0]),
        files=files,
        removed=dict(secrets.removed),
    )
