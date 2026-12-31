"""Keep a session's whole record in Beakr: the one way it is sent, by a person, agent or hook.

**Once.** The engine keeps one record for a session. For each file it says how many steps it
holds and the hash this module gave for them, so a later upload sends only what follows. A file
whose earlier steps now read differently (a secret found later, a swarm cut shorter to fit) is
sent again from its start. A run that stops half way is picked up by the next: the session's
own files are the source, so nothing is queued.

**Saved only.** Nothing sent here is compounded into Knowledge or read by personal learning.

**Agreed once.** ``beakr hooks capture full`` records, on this machine and for one repository,
that its sessions may be sent whole without asking each time. It is not kept in the
repository's ``.beakr/project.json``: that file can be committed, and one person's yes is not
their teammates'. It holds only while the repository is bound to the same project, API and
organization, as a queued import does.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import time
from collections.abc import Iterator, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from beakr_sdk.credentials import beakr_home
from beakr_sdk.errors import BeakrError

from beakr_cli._private_api import PrivateBeakr
from beakr_cli.hook_runtime import log_hook, read_state, write_state
from beakr_cli.project_binding import (
    binding_applies,
    credential_org_id,
    find_binding,
    read_binding,
)
from beakr_cli.session_retries import due, forget, forget_repository, note_failed, reason, waiting
from beakr_cli.session_trace import (
    SessionTrace,
    TooLargeError,
    TraceError,
    TraceFile,
    read_trace,
    session_cwd,
)

CLIENTS = ("claude-code", "codex")
AGREED_FILE = "full_sessions.json"
SENT_FILE = "full_sessions_state.json"
#: How often a session still going on is sent by the hook that runs after every turn, and how
#: many times longer than its last upload took that wait is at least.
MIN_INTERVAL_SECONDS = 900
_TIMES_LONGER = 20
#: Under the engine's limits for one request (500 steps, 4 MB of text).
BATCH_STEPS = 200
BATCH_BYTES = 1_500_000


# -- Agreed once ---------------------------------------------------------------


def _bound_to(binding: dict[str, Any]) -> dict[str, Any]:
    return {name: binding.get(name) for name in ("project_id", "base_url", "org_id")}


def full_enabled(cwd: str | Path | None) -> bool:
    """Whether the person agreed that sessions run in ``cwd`` are sent whole, unasked."""
    if not cwd:
        return False
    path, binding = find_binding(Path(cwd)), read_binding(Path(cwd))
    if path is None or not binding or not all(_bound_to(binding).values()):
        return False
    return read_state(AGREED_FILE).get(str(path)) == _bound_to(binding) and binding_applies(binding)


def agreed_to(cwd: str | Path | None) -> dict[str, Any] | None:
    """The project, API and organization the person agreed to for the repository of ``cwd``."""
    path = find_binding(Path(cwd)) if cwd else None
    agreed = read_state(AGREED_FILE).get(str(path)) if path else None
    return agreed if isinstance(agreed, dict) else None


def set_full(cwd: Path, enabled: bool) -> Path:
    """Record or withdraw it for the repository of ``cwd``; LookupError when it is not bound."""
    path, binding = find_binding(cwd), read_binding(cwd)
    if path is None or not binding or not binding.get("project_id"):
        raise LookupError(f"{cwd} is not bound to a Beakr project; run `beakr init` there first.")
    if enabled and not all(_bound_to(binding).values()):
        raise LookupError(
            "This repository's binding does not say which organization it is for. "
            "Run `beakr init` there again first."
        )
    before = agreed_to(cwd)
    agreed = {key: value for key, value in read_state(AGREED_FILE).items() if key != str(path)}
    if enabled:
        agreed[str(path)] = _bound_to(binding)
    write_state(AGREED_FILE, agreed)
    if before != agreed.get(str(path)):
        forget_repository(path)
    return path


@dataclass(frozen=True)
class Destination:
    """Where the person agreed a repository's sessions go."""

    project_id: str
    org: str


def agreed_destination(sdk: PrivateBeakr, cwd: str | Path | None) -> Destination | None:
    """Where to send a session of ``cwd`` unasked, or None when nothing may be sent.

    Asked right before sending, not only before reading: a large session takes minutes to read,
    and the person can withdraw or bind the repository elsewhere meanwhile. The organization
    must be known and be the one agreed to; an unknown one counts as another.
    """
    if not cwd or not full_enabled(cwd):
        return None
    # Read again, so checked again: this is the binding that decides where it goes.
    binding = read_binding(Path(cwd)) or {}
    if read_state(AGREED_FILE).get(str(find_binding(Path(cwd)))) != _bound_to(binding):
        return None
    from beakr_cli.compounding import current_identity

    identity = current_identity(sdk)
    if identity is None:
        return None
    # An API key names no organization itself, and always acts in its own.
    org = identity.org or credential_org_id()
    if org is None or org != str(binding["org_id"]):
        return None
    return Destination(project_id=str(binding["project_id"]), org=org)


# -- Sending -------------------------------------------------------------------


@dataclass(frozen=True)
class Uploaded:
    conversation_id: str
    session_id: str
    files: int
    steps: int
    #: The steps this run sent: 0 when Beakr already had them all.
    new_steps: int
    removed: int
    left_out: int

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


class _Digest:
    """The hash of a file's steps up to each place asked for, going forward only."""

    def __init__(self, steps: list[dict[str, Any]]) -> None:
        self._steps, self._at, self._hash = steps, 0, hashlib.sha256()

    def upto(self, end: int) -> str:
        for step in self._steps[self._at : end]:
            self._hash.update(json.dumps(step, sort_keys=True).encode() + b"\n")
        self._at = max(self._at, end)
        return f"v1:{self._hash.hexdigest()}"


def _batches(steps: list[dict[str, Any]], start: int) -> Iterator[tuple[int, int]]:
    size, first = 0, start
    for index in range(start, len(steps)):
        length = len(steps[index]["text"].encode())
        if index > first and (index - first >= BATCH_STEPS or size + length > BATCH_BYTES):
            yield first, index
            first, size = index, 0
        size += length
    if first < len(steps):
        yield first, len(steps)


def _send_file(
    sdk: PrivateBeakr, conversation: str, file: TraceFile, stored: Mapping[str, Any] | None
) -> int:
    """Send what Beakr does not have of ``file``; returns how many steps that was."""
    held = int((stored or {}).get("event_count") or 0)
    digest = _Digest(file.steps)
    start = 0
    if stored and held <= len(file.steps) and stored.get("digest") == digest.upto(held):
        start = held
    else:
        digest = _Digest(file.steps)
    for first, end in _batches(file.steps, start):
        sdk.conversations.add_trace(
            conversation,
            {
                "file": file.key,
                "helper": file.helper,
                "title": file.title,
                "start": first,
                "events": file.steps[first:end],
                "removed": file.removed,
                **({} if file.usage is None else {"usage": file.usage}),
                "digest": digest.upto(end),
            },
        )
    return len(file.steps) - start


def _over_limit(exc: Exception) -> bool:
    """Whether Beakr refused more than it keeps of one session.

    Told by its code: a proxy, or a limit on one request, answers 413 too, without it.
    """
    return isinstance(exc, BeakrError) and exc.status == 413 and exc.code == "trace_too_large"


def send(sdk: PrivateBeakr, trace: SessionTrace, *, project_id: str | None = None) -> Uploaded:
    """Send what is new of ``trace``."""
    # Not an import: that changes a session imported before, even with no messages.
    kept = sdk.conversations.start_trace(
        client=trace.client, session_id=trace.session_id, title=trace.title, project_id=project_id
    )
    conversation = str(kept["conversation_id"])
    stored = {str(file["file"]): file for file in kept.get("files") or []}
    new = 0
    # Beakr counts what it holds, so a file can be refused until another, now cut shorter, has
    # taken the place of its longer text. It waits for the rest; one that still does not fit then
    # never will.
    files = trace.files
    while files:
        refused: list[TraceFile] = []
        for file in files:
            try:
                new += _send_file(sdk, conversation, file, stored.get(file.key))
            except BeakrError as exc:
                if not _over_limit(exc) or len(refused) == len(files) - 1:
                    raise
                refused.append(file)
        files = refused
    return Uploaded(
        conversation_id=conversation,
        session_id=trace.session_id,
        files=len(trace.files),
        steps=sum(len(file.steps) for file in trace.files),
        new_steps=new,
        removed=sum(trace.removed.values()),
        left_out=trace.left_out,
    )


@contextlib.contextmanager
def one_at_a_time() -> Iterator[None]:
    """One upload at a time on this machine: two would send the same steps twice."""
    try:
        import fcntl
    except ImportError:  # pragma: no cover - Windows has no flock
        yield
        return
    path = beakr_home() / "full_sessions.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


# -- From a hook ---------------------------------------------------------------


_ELSEWHERE = (
    "the organization you are signed in to is not the one you agreed to for this repository, or "
    "could not be checked"
)
#: The same, as the person is told it.
_UNCHECKED = "your sign-in is for another organization, or Beakr could not be reached to check it"
_TOO_LARGE = "it is too large"


def upload_from_hook(
    sdk: PrivateBeakr,
    transcript: Path,
    client: str,
    *,
    cwd: str | None,
    force: bool,
    only_to: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Send the session of ``transcript`` when its repository agreed to that; None when not.

    None leaves the session to the messages-only import. ``force`` is the session's end: it
    sends whatever the wait between uploads left. ``only_to`` is what the repository had agreed
    to when an earlier try failed: it is sent there or nowhere. When nothing was sent,
    ``full_session`` says why, and ``again`` whether a later run could send it; the person is
    told of it (:mod:`beakr_cli.session_retries`).
    """
    if client not in CLIENTS:
        return None
    where = session_cwd(transcript) or cwd
    if not full_enabled(where):
        return None
    agreed = agreed_to(where)
    if only_to is not None and only_to != agreed:
        return None
    from beakr_cli.compounding import pinned_org

    with one_at_a_time():
        last = read_state(SENT_FILE).get(str(transcript))
        last = last if isinstance(last, dict) else {}
        wait = max(MIN_INTERVAL_SECONDS, _TIMES_LONGER * float(last.get("took") or 0))
        started = time.time()
        if not force and started - float(last.get("at") or 0) < wait:
            return {"full_session": "sent recently", "again": True}
        if not force and waiting(transcript):
            return {"full_session": "could not be sent; tried again later", "again": True}
        elsewhere = {"full_session": _ELSEWHERE, "again": True}
        if agreed_destination(sdk, where) is None:
            log_hook(f"full session not sent: {_ELSEWHERE}")
            note_failed(transcript, client, where, _UNCHECKED, agreed=agreed)
            return elsewhere
        seen = transcript.stat().st_mtime
        try:
            trace = read_trace(str(transcript), client)
        except TraceError as exc:
            log_hook(f"full session not sent: {exc}")
            if isinstance(exc, TooLargeError):
                note_failed(
                    transcript, client, where, _TOO_LARGE, agreed=agreed, again=False, seen=seen
                )
            return {"full_session": str(exc), "again": False}
        except Exception as exc:
            note_failed(transcript, client, where, reason(exc), agreed=agreed)
            raise
        destination = agreed_destination(sdk, where)
        if destination is None or agreed_to(where) != agreed:
            log_hook(f"full session not sent: {_ELSEWHERE}")
            return elsewhere
        try:
            with pinned_org(sdk, destination.org):
                sent = send(sdk, trace, project_id=destination.project_id)
        except Exception as exc:
            if _over_limit(exc):
                log_hook("full session not sent: Beakr has no room for all of it")
                note_failed(
                    transcript, client, where, _TOO_LARGE, agreed=agreed, again=False, seen=seen
                )
                return {"full_session": _TOO_LARGE, "again": False}
            if not isinstance(exc, BeakrError) or exc.status != 404:
                note_failed(transcript, client, where, reason(exc), agreed=agreed)
                raise
            log_hook("full session not sent: not turned on for this organization")
            off = "it is not turned on for your organization"
            note_failed(transcript, client, where, off, agreed=agreed)
            return {"full_session": "not turned on for this organization", "again": True}
        forget(transcript)
        now = time.time()
        recent = {
            path: entry
            for path, entry in read_state(SENT_FILE).items()
            if isinstance(entry, dict) and now - float(entry.get("at") or 0) < 30 * 86_400
        }
        write_state(
            SENT_FILE, {**recent, str(transcript): {"at": now, "took": round(now - started, 1)}}
        )
    return sent.as_dict()


def retry_failed(sdk: PrivateBeakr, *, but: Path) -> None:
    """Try again the sessions earlier hooks could not send; ``but`` is this hook's own."""
    for transcript, entry in due(but=but):
        client, cwd, only_to = str(entry["client"]), entry.get("cwd"), entry.get("agreed") or {}
        try:
            sent = upload_from_hook(sdk, transcript, client, cwd=cwd, force=True, only_to=only_to)
        except Exception as exc:  # noqa: BLE001 - one session's failure must not stop the others
            log_hook(f"full session still not sent: {reason(exc)}")
            continue
        if sent is None:  # its repository no longer agrees to that
            forget(transcript)
        elif "conversation_id" in sent:
            log_hook(f"full session sent on a later try: {sent['conversation_id']}")
