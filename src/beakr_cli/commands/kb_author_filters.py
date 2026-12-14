"""The author filters of ``beakr kb log``, ``kb proposals ls`` and ``kb ls``.

The Knowledge door's ``log`` and ``proposals`` take ``by``, ``via``,
``session``, ``run``, ``parent_session``, ``kind``, ``accepted_by``,
``since``, ``until`` and ``offset`` (``log`` also ``view``); its ``ls`` takes
``created_by``, ``created_via``, ``created_since``, ``changed_by``,
``changed_via`` and ``changed_since``. The REST routes those three commands
read without a filter take none of them, so a command given any filter reads
the door instead. This module holds the flags and turns them into the door's
arguments; an empty result means no filter was given and the command keeps its
unfiltered path.
"""

from __future__ import annotations

import typer

#: The ``--session`` / ``--parent-session`` value meaning this agent's own
#: session: the one the CLI sends as ``X-Beakr-Session`` (sdk.session_header).
CURRENT_SESSION = "current"

by_opt = typer.Option(
    None, "--by", help="Only changes by this person: a name, email, user id or me."
)
via_opt = typer.Option(
    None, "--via", help="Only changes made through this client or agent (prefix), e.g. codex."
)
session_opt = typer.Option(
    None,
    "--session",
    help=(
        "Only changes from this agent session: a full id, the label as printed, "
        "or `current` for this agent's own session."
    ),
)
run_opt = typer.Option(
    None, "--run", help="Only changes from this run (X-Beakr-Run: BEAKR_RUN, a Codex subagent)."
)
parent_session_opt = typer.Option(
    None,
    "--parent-session",
    help=(
        "Only changes from agent sessions started by this one (a swarm's workers): "
        "its full id, or `current` for this agent's own session."
    ),
)
view_opt = typer.Option(
    None,
    "--view",
    help="sessions: one row per person, agent and session instead of one per revision.",
)
kind_opt = typer.Option(
    None, "--kind", help="Only changes by this kind of writer: person, agent, beakr or system."
)
accepted_by_opt = typer.Option(
    None, "--accepted-by", help="Only changes accepted by this person, or by auto-approve."
)
since_opt = typer.Option(
    None,
    "--since",
    help="Only changes on or after this date (YYYY-MM-DD, UTC), ISO time, or 24h, 7d, 2w ago.",
)
until_opt = typer.Option(
    None,
    "--until",
    help="Only changes on or before this date (YYYY-MM-DD, UTC), ISO time, or 24h, 7d, 2w ago.",
)

created_by_opt = typer.Option(
    None, "--created-by", help="Only pages this person created: a name, email, user id or me."
)
created_via_opt = typer.Option(
    None, "--created-via", help="Only pages created through this client or agent (prefix)."
)
created_since_opt = typer.Option(
    None, "--created-since", help="Only pages created on or after this date or ISO time."
)
changed_by_opt = typer.Option(
    None, "--changed-by", help="Only pages this person changed: a name, email, user id or me."
)
changed_via_opt = typer.Option(
    None, "--changed-via", help="Only pages changed through this client or agent (prefix)."
)
changed_since_opt = typer.Option(
    None, "--changed-since", help="Only pages changed on or after this date or ISO time."
)


def _given(options: dict[str, str | None]) -> dict[str, object]:
    """The options that carry a value, trimmed, under the door's argument names."""
    return {name: value.strip() for name, value in options.items() if value and value.strip()}


def history_arguments(
    *,
    by: str | None,
    via: str | None,
    kind: str | None,
    accepted_by: str | None,
    since: str | None,
    until: str | None,
    offset: int | None,
    session: str | None = None,
    limit: int | None = None,
    run: str | None = None,
    parent_session: str | None = None,
    view: str | None = None,
) -> dict[str, object]:
    """The door arguments of a filtered ``log`` or ``proposals``; empty when none is given.

    ``current`` as ``session`` or ``parent_session`` is this agent's own session,
    resolved here; with none detected it is refused (:class:`NoCurrentSession`).
    """
    arguments = _given(
        {
            "by": by,
            "via": via,
            # The door resolves `current` for `session` exactly, from the
            # X-Beakr-Session this CLI sends; `parent_session` takes full keys only.
            "session": _resolve_current(session, "--session", send_literal=True),
            "run": run,
            "parent_session": _resolve_current(parent_session, "--parent-session"),
            "view": view,
            "kind": kind,
            "accepted_by": accepted_by,
            "since": since,
            "until": until,
        }
    )
    if offset:
        # Offset 0 is the first window, which the unfiltered read already is.
        arguments["offset"] = offset
    if limit is not None:
        arguments["limit"] = limit
    return arguments


class NoCurrentSession(ValueError):
    """``current`` was given, and no agent session is known for this command."""


def _resolve_current(value: str | None, flag: str, *, send_literal: bool = False) -> str | None:
    """``value``, with ``current`` replaced by the session this CLI sends.

    With ``send_literal`` the word ``current`` itself is sent, for the door to
    resolve exactly from ``X-Beakr-Session`` (a full key would match as a
    prefix). Either way ``current`` with no agent session known is refused here.
    """
    if value is None or value.strip().lower() != CURRENT_SESSION:
        return value
    # Self-hosted: the session this CLI sends as X-Beakr-Session (sdk.session_header),
    # none outside a joined agent session.
    from beakr_cli.sdk import session_header

    session = session_header()
    if not session:
        raise NoCurrentSession(
            f"{flag} current: no agent session is known here. Run it from an agent "
            "(Claude Code, Codex, Antigravity, Cursor) or set BEAKR_SESSION."
        )
    return CURRENT_SESSION if send_literal else session


def page_arguments(
    *,
    created_by: str | None,
    created_via: str | None,
    created_since: str | None,
    changed_by: str | None,
    changed_via: str | None,
    changed_since: str | None,
) -> dict[str, object]:
    """The door arguments of an ``ls`` filtered by author; empty when none is given."""
    return _given(
        {
            "created_by": created_by,
            "created_via": created_via,
            "created_since": created_since,
            "changed_by": changed_by,
            "changed_via": changed_via,
            "changed_since": changed_since,
        }
    )
