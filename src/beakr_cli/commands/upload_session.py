"""``beakr conversations upload``: keep a session's whole record, once a person agreed."""

from __future__ import annotations

import contextlib
import json
import math
import os
from pathlib import Path
from typing import Any

import typer
from beakr_sdk.errors import BeakrError

from beakr_cli import output as _output
from beakr_cli.agent_session import AGENTS, running_agent
from beakr_cli.output import console, emit, err_console
from beakr_cli.prompts import person_agrees
from beakr_cli.sdk import get_sdk
from beakr_cli.session_retries import forget
from beakr_cli.session_trace import SessionTrace, TraceError, find_session, read_trace, session_cwd
from beakr_cli.session_upload import (
    CLIENTS,
    agreed_destination,
    full_enabled,
    one_at_a_time,
    send,
)


def _size(count: int) -> str:
    return f"{count / 1_000_000:.1f} MB" if count >= 100_000 else f"{math.ceil(count / 1000)} KB"


def _describe(trace: SessionTrace, org: str) -> list[str]:
    main, helpers = trace.files[0], trace.files[1:]
    lines = [
        f"Session: {trace.title or trace.session_id} ({trace.client})",
        f"In full: {_size(trace.text_bytes)} of text, {len(main.steps)} steps",
    ]
    if helpers:
        steps = sum(len(file.steps) for file in helpers)
        lines[-1] += (
            f", and {steps} steps from {len(helpers)} helper agent{'s' if len(helpers) > 1 else ''}"
        )
    lines.append("It holds what was typed, what the agent wrote, every tool call and its result.")
    if trace.shortened:
        lines.append(f"Cut short: {trace.shortened} long steps (each says how much is missing).")
    if trace.left_out:
        lines.append(
            f"Left out so that it fits: {trace.left_out} steps of helper agents. Kept for each: "
            "what it was asked, every call it made to Beakr, and what it said at the end."
        )
    if trace.removed:
        kinds = ", ".join(f"{count} {kind}" for kind, count in sorted(trace.removed.items()))
        lines.append(f"Taken out as likely secrets: {kinds}.")
    else:
        lines.append("Taken out as likely secrets: nothing.")
    lines.append("Secrets can be missed. To read exactly what would be sent, use --preview FILE.")
    lines.append(f"Goes to: {org}. Only you can open it there. It is not added to Knowledge.")
    return lines


def _write_preview(trace: SessionTrace, path: Path) -> None:
    payload: dict[str, Any] = {
        "client": trace.client,
        "session_id": trace.session_id,
        "title": trace.title,
        "files": [
            {"file": file.key, "title": file.title, "steps": file.steps} for file in trace.files
        ],
    }
    # Readable by this person alone: it is the session's text.
    handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(handle, "w", encoding="utf-8") as out:
        json.dump(payload, out, ensure_ascii=False, indent=1)


def _this_session(client: str | None) -> tuple[str, str]:
    """The agent session this command runs in."""
    here = {
        agent.slug: session
        for agent in AGENTS
        if agent.slug in CLIENTS and (session := agent.session_from_environment())
    }
    running = running_agent()
    slug = client or (running.slug if running and running.slug in here else next(iter(here), None))
    if slug is None or slug not in here:
        err_console.print(
            "Name the session: beakr conversations upload SESSION. "
            "It can be left out only inside a Claude Code or Codex session."
        )
        raise typer.Exit(2)
    return here[slug], slug


def upload(
    session: str | None = typer.Argument(
        None, help="The session's id, or its file. Default: the agent session this runs in."
    ),
    client: str | None = typer.Option(
        None, "--client", "-c", help="Which agent it ran in: claude-code (default) or codex."
    ),
    preview: Path | None = typer.Option(
        None, "--preview", help="Write exactly what would be sent to this new file, and stop."
    ),
    json_out: bool = typer.Option(False, "--json", "-j", help="Output JSON."),
) -> None:
    """Keep a session's whole record in Beakr: every step, and its helper agents'.

    Private to you, searchable by you, and never added to Knowledge. Run it again to add what is
    new. What looks like a secret is taken out first. It asks before sending, unless you agreed for
    the session's repository with `beakr hooks capture full`; an agent cannot agree for you.
    """
    if client is not None and client not in CLIENTS:
        err_console.print(f"Invalid --client '{client}'. Choose: {', '.join(CLIENTS)}.")
        raise typer.Exit(2)
    if session is None:
        session, client = _this_session(client)
    client = client or "claude-code"
    try:
        main = find_session(session, client)
        cwd = session_cwd(main)
        agreed = full_enabled(cwd)
        if preview is None and not agreed and not _output.is_interactive():
            err_console.print(
                "Nothing was sent: the person has not agreed to it. Ask them to run one of these "
                "in a terminal:\n"
                f"  beakr conversations upload {session} --client {client}   (this session)\n"
                "  beakr hooks capture full   (in the repository: every session, from now on)",
                markup=False,
                soft_wrap=True,
            )
            raise typer.Exit(2)
        err_console.print("Reading the session and its helper agents. A large one takes a while.")
        # Never held while the person reads and answers: a hook would wait on them.
        with one_at_a_time() if agreed and preview is None else contextlib.nullcontext():
            trace = read_trace(str(main), client)
            if preview is not None:
                _write_preview(trace, preview)
                err_console.print(f"Wrote what would be sent to {preview}. Nothing was sent.")
                return
            _send_agreed(trace, cwd, agreed=agreed, json_out=json_out)
            forget(main)
    except FileExistsError as exc:
        err_console.print(f"{preview} already exists. Name a new file.", markup=False)
        raise typer.Exit(2) from exc
    except (TraceError, OSError) as exc:
        err_console.print(str(exc), markup=False)
        raise typer.Exit(2) from exc


def _send_agreed(trace: SessionTrace, cwd: str | None, *, agreed: bool, json_out: bool) -> None:
    from beakr_cli.compounding import pinned_org

    with get_sdk() as sdk:
        for line in _describe(trace, str(sdk.base_url)):
            err_console.print(line, markup=False)
        if not agreed and not person_agrees("Send it?"):
            err_console.print("Nothing was sent.")
            raise typer.Exit(1)
        # Only what the person agreed to says where it belongs; else it has no project.
        destination = agreed_destination(sdk, cwd) if agreed else None
        if agreed and destination is None:
            err_console.print(
                "Nothing was sent: the organization you are signed in to is not the one agreed to "
                "for this repository, or could not be checked. See `beakr hooks capture status`."
            )
            raise typer.Exit(1)
        try:
            alone = contextlib.nullcontext() if agreed else one_at_a_time()
            with alone, pinned_org(sdk, destination.org if destination else None):
                sent = send(sdk, trace, project_id=destination.project_id if destination else None)
        except BeakrError as exc:
            if exc.status == 404:
                err_console.print("Full sessions are not turned on for this organization.")
                raise typer.Exit(1) from exc
            raise
    emit(
        sent.as_dict(),
        json_out=json_out,
        render=lambda r: console.print(
            f"Sent {r['new_steps']} new steps ({r['steps']} in all). "
            f"Conversation {r['conversation_id']}."
            if r["new_steps"]
            else f"Nothing new: Beakr has all {r['steps']} steps. "
            f"Conversation {r['conversation_id']}.",
            markup=False,
        ),
    )
