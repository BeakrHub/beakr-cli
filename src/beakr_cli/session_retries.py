"""Whole sessions a hook could not save: remembered, told to the person, and tried again.

A hook runs detached, so its failure used to be one line in ``~/.beakr/hooks.log`` that nobody
reads. Each failed session is kept here by its file until it is saved. The next session in that
repository starts by saying so, ``beakr hooks capture status`` lists them, and later hook runs
try them again, waiting longer each time. Nothing of a session's text is kept: its own file is
the source. A session is only ever tried where its repository had agreed to send it when it
failed: withdrawing that, or agreeing to another project or organization, drops it.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from beakr_sdk.errors import BeakrError

from beakr_cli.hook_runtime import read_state, write_state
from beakr_cli.project_binding import find_binding

FAILED_FILE = "full_sessions_failed.json"
FIRST_WAIT_SECONDS = 900
MAX_WAIT_SECONDS = 86_400
#: After this long without being saved, a session is no longer tried or mentioned.
KEEP_SECONDS = 30 * 86_400
#: How many failed sessions one hook run tries: reading a large one takes minutes.
RETRIES_PER_RUN = 3


def reason(exc: BaseException) -> str:
    """Why a send failed, in words a person can act on; never the session's or server's text."""
    status = exc.status if isinstance(exc, BeakrError) else None
    if status == 401:
        return "you are not signed in to Beakr (run `beakr auth login`)"
    if status == 403:
        return "Beakr or its firewall refused it (HTTP 403)"
    if status is not None:
        return f"Beakr answered HTTP {status}"
    if isinstance(exc, BeakrError):
        return "Beakr could not be reached"
    return f"an unexpected problem ({type(exc).__name__})"


def _entries() -> dict[str, dict[str, Any]]:
    now = time.time()
    return {
        path: entry
        for path, entry in read_state(FAILED_FILE).items()
        if isinstance(entry, dict)
        and now - float(entry.get("first") or 0) < KEEP_SECONDS
        and Path(path).is_file()
    }


def note_failed(
    transcript: Path,
    client: str,
    cwd: str | Path | None,
    why: str,
    *,
    agreed: dict[str, Any] | None,
    again: bool = True,
    seen: float | None = None,
) -> None:
    """Remember that ``transcript`` was not saved.

    ``agreed`` is where its repository had agreed to send it; ``again``, whether trying again
    could help. When only a changed session could be saved, ``seen`` is when its file last changed
    before it was read.
    """
    entries, now = _entries(), time.time()
    before = entries.get(str(transcript), {})
    entries[str(transcript)] = {
        "client": client,
        "agreed": agreed,
        "cwd": str(cwd) if cwd else None,
        "first": before.get("first") or now,
        "at": now,
        "tries": int(before.get("tries") or 0) + 1,
        "why": why,
        "again": again,
        "seen": seen,
    }
    write_state(FAILED_FILE, entries)


def forget(transcript: Path) -> None:
    """``transcript`` was saved, or its repository no longer agrees."""
    if str(transcript) in read_state(FAILED_FILE):
        write_state(
            FAILED_FILE, {path: e for path, e in _entries().items() if path != str(transcript)}
        )


def forget_repository(binding: Path) -> None:
    """The person withdrew or changed what they agreed to for the repository of ``binding``."""
    entries = _entries()
    kept = {
        path: entry
        for path, entry in entries.items()
        if not entry.get("cwd") or find_binding(Path(entry["cwd"])) != binding
    }
    if kept != entries:
        write_state(FAILED_FILE, kept)


def _due(path: str, entry: dict[str, Any]) -> bool:
    waited = time.time() - float(entry.get("at") or 0)
    doubled = FIRST_WAIT_SECONDS * 2 ** min(int(entry.get("tries") or 1) - 1, 10)
    if waited < min(doubled, MAX_WAIT_SECONDS):
        return False
    return bool(entry.get("again")) or Path(path).stat().st_mtime != entry.get("seen")


def waiting(transcript: Path) -> bool:
    """Whether ``transcript`` failed too recently to try again after this turn."""
    entry = _entries().get(str(transcript))
    return entry is not None and not _due(str(transcript), entry)


def due(*, but: Path) -> list[tuple[Path, dict[str, Any]]]:
    """The failed sessions to try now, longest untried first, other than ``but``."""
    entries = [(p, e) for p, e in _entries().items() if p != str(but) and _due(p, e)]
    entries.sort(key=lambda item: float(item[1].get("at") or 0))
    return [(Path(path), entry) for path, entry in entries[:RETRIES_PER_RUN]]


def failed_in(cwd: str | Path | None) -> list[dict[str, Any]]:
    """The sessions of the repository of ``cwd`` that are not saved."""
    here = find_binding(Path(cwd)) if cwd else None
    if here is None:
        return []
    return [
        {
            "transcript": path,
            "client": entry.get("client"),
            "why": entry.get("why"),
            "again": entry.get("again"),
            "tries": entry.get("tries"),
        }
        for path, entry in _entries().items()
        if entry.get("cwd") and find_binding(Path(entry["cwd"])) == here
    ]


def failed_notice(cwd: str | Path | None) -> str | None:
    """One sentence or two for the person, or None when every session was saved."""
    failed = failed_in(cwd)
    if not failed:
        return None
    count = len(failed)
    what = f"{count} earlier session{'s' if count > 1 else ''} in this repository"
    why = "; ".join(sorted({str(entry["why"]) for entry in failed}))
    then = (
        "Beakr tries again by itself."
        if all(entry["again"] for entry in failed)
        else "One that is too large is tried again once it changes."
    )
    return f"Beakr could not save {what} in full: {why}. {then} See `beakr hooks capture status`."
