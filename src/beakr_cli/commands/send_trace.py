"""``beakr conversations send-trace``: keep a session's whole record, after a look at it."""

from __future__ import annotations

import json
import math
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import typer
from beakr_sdk._paths import segment
from beakr_sdk.errors import BeakrError

from beakr_cli.output import console, emit, err_console
from beakr_cli.prompts import person_agrees
from beakr_cli.sdk import get_sdk
from beakr_cli.session_trace import SessionTrace, TraceError, TraceFile, read_trace

CLIENTS = ("claude-code", "codex")
#: Under the engine's limits for one request (500 steps, 4 MB of text).
_BATCH_STEPS = 200
_BATCH_BYTES = 1_500_000


def _size(count: int) -> str:
    return f"{count / 1_000_000:.1f} MB" if count >= 100_000 else f"{math.ceil(count / 1000)} KB"


def _describe(trace: SessionTrace, org: str) -> list[str]:
    main, helpers = trace.files[0], trace.files[1:]
    lines = [
        f"Session: {trace.title or trace.session_id} ({trace.client})",
        f"To send: {_size(trace.text_bytes)} of text, {len(main.steps)} steps",
    ]
    if helpers:
        steps = sum(len(file.steps) for file in helpers)
        lines[-1] += (
            f", and {steps} steps from {len(helpers)} helper agent{'s' if len(helpers) > 1 else ''}"
        )
    lines.append("It holds what was typed, what the agent wrote, every tool call and its result.")
    if trace.shortened:
        lines.append(f"Cut short: {trace.shortened} long steps (each says how much is missing).")
    if trace.removed:
        kinds = ", ".join(f"{count} {kind}" for kind, count in sorted(trace.removed.items()))
        lines.append(f"Taken out as likely secrets: {kinds}.")
    else:
        lines.append("Taken out as likely secrets: nothing.")
    lines.append("Secrets can be missed. To read exactly what would be sent, use --preview FILE.")
    lines.append(f"Goes to: {org}. Only you can open it there.")
    return lines


def _payload(trace: SessionTrace) -> dict[str, Any]:
    return {
        "client": trace.client,
        "session_id": trace.session_id,
        "title": trace.title,
        "files": [
            {"file": file.key, "title": file.title, "steps": file.steps} for file in trace.files
        ],
    }


def _write_preview(trace: SessionTrace, path: Path) -> None:
    # Readable by this person alone: it is the session's text.
    handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(handle, "w", encoding="utf-8") as out:
        json.dump(_payload(trace), out, ensure_ascii=False, indent=1)


def _batches(file: TraceFile) -> Iterator[tuple[int, list[dict[str, Any]]]]:
    start, size = 0, 0
    batch: list[dict[str, Any]] = []
    for index, step in enumerate(file.steps):
        length = len(step["text"].encode())
        if batch and (len(batch) >= _BATCH_STEPS or size + length > _BATCH_BYTES):
            yield start, batch
            start, batch, size = index, [], 0
        batch.append(step)
        size += length
    yield start, batch


def _send(sdk: Any, trace: SessionTrace) -> str:
    # Not an import: that changes a session imported before, even with no messages.
    kept = sdk.request(
        "POST",
        "/v1/conversations/traces",
        json={"client": trace.client, "session_id": trace.session_id, "title": trace.title},
    )
    conversation = str(kept["conversation_id"])
    path = f"/v1/conversations/{segment(conversation)}/trace"
    for file in trace.files:
        for start, steps in _batches(file):
            sdk.request(
                "POST",
                path,
                json={
                    "file": file.key,
                    "helper": file.helper,
                    "title": file.title,
                    "start": start,
                    "events": steps,
                    "removed": file.removed,
                },
            )
    return conversation


def send_trace(
    session: str = typer.Argument(..., help="The session's id, or its file."),
    client: str = typer.Option(
        "claude-code", "--client", "-c", help="Which agent it ran in: claude-code or codex."
    ),
    preview: Path | None = typer.Option(
        None, "--preview", help="Write exactly what would be sent to this new file, and stop."
    ),
    json_out: bool = typer.Option(False, "--json", "-j", help="Output JSON."),
) -> None:
    """Keep a session's whole record in Beakr: every step, and its helper agents'.

    Private to you. What looks like a secret is taken out first, then you see what is left and
    say yes: it asks at a terminal, so an agent cannot send one by itself. Knowledge the session
    wrote then opens at the step that wrote it. Run it again to update a session that went on.
    """
    if client not in CLIENTS:
        err_console.print(f"Invalid --client '{client}'. Choose: {', '.join(CLIENTS)}.")
        raise typer.Exit(2)
    err_console.print("Reading the session and its helper agents. A large one takes a while.")
    try:
        trace = read_trace(session, client)
        if preview is not None:
            _write_preview(trace, preview)
            err_console.print(f"Wrote what would be sent to {preview}. Nothing was sent.")
            return
    except FileExistsError as exc:
        err_console.print(f"{preview} already exists. Name a new file.", markup=False)
        raise typer.Exit(2) from exc
    except (TraceError, OSError) as exc:
        err_console.print(str(exc), markup=False)
        raise typer.Exit(2) from exc
    with get_sdk() as sdk:
        for line in _describe(trace, str(sdk.base_url)):
            err_console.print(line, markup=False)
        if not person_agrees("Send it?"):
            err_console.print("Nothing was sent.")
            raise typer.Exit(1)
        try:
            conversation = _send(sdk, trace)
        except BeakrError as exc:
            if exc.status == 404:
                err_console.print("Full traces are not turned on for this organization.")
                raise typer.Exit(1) from exc
            raise
    result = {
        "conversation_id": conversation,
        "session_id": trace.session_id,
        "files": len(trace.files),
        "steps": sum(len(file.steps) for file in trace.files),
        "text_bytes": trace.text_bytes,
        "removed": sum(trace.removed.values()),
    }
    emit(
        result,
        json_out=json_out,
        render=lambda r: console.print(
            f"Sent {r['steps']} steps. Conversation {r['conversation_id']}.", markup=False
        ),
    )
