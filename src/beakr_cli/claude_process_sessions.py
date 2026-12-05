"""The session a running Claude Code process is in, from the file it keeps for its pid.

Claude Code started from a Claude Code shell (``claude -p`` run by Claude Code)
overwrites ``CLAUDE_CODE_SESSION_ID``, so the outer session cannot be read from
the environment. Every running Claude Code keeps
``~/.claude/sessions/<pid>.json`` (``$CLAUDE_CONFIG_DIR/sessions`` when set),
whose ``sessionId`` field is its current session (Claude Code 2.1.337,
2026-12-05). :mod:`beakr_cli.agent_session` reads it for an outer ``claude``
process found among the ancestors, to name that session as the parent.

Only ``<pid>.json`` is opened and only its ``sessionId`` field is used. The
``<pid>.<hash>.key`` files beside it are never read. Any failure (no file, not
JSON, no such field, too large) gives None.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

#: Larger files are not read: the record is a few hundred bytes.
MAX_FILE_BYTES = 64 * 1024


def _session_directories() -> list[Path]:
    directories = []
    configured = os.environ.get("CLAUDE_CONFIG_DIR", "").strip()
    if configured:
        directories.append(Path(configured).expanduser() / "sessions")
    directories.append(Path.home() / ".claude" / "sessions")
    return list(dict.fromkeys(directories))


def session_of_process(pid: int) -> str | None:
    """``sessionId`` from the session file of Claude Code process ``pid``; never raises."""
    if pid <= 0:
        return None
    for directory in _session_directories():
        try:
            path = directory / f"{int(pid)}.json"
            if path.stat().st_size > MAX_FILE_BYTES:
                continue
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        session = record.get("sessionId") if isinstance(record, dict) else None
        if isinstance(session, str) and session.strip():
            return session.strip()
    return None
