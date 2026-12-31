"""Re-read a cited text-connector source through the provider's own read tool.

File connectors are re-read by a caller-scoped download handle
(``wiki_tools._caller_fetch_handle``). Text connectors have no download tool:
``granola_get_note`` takes a ``not_...`` note id, ``gmail_get_thread`` a thread
id, ``gcalendar_get_event`` a calendar and an event id. A cited Granola note used
to render with only its share link, the agent passed that link's uuid to
``granola_get_note``, Granola rejected it, and the run stopped without ever
reading the note it was asked to check (prod thread 271bb242, 2026-11-04).

The input is the user-independent ``provider_item_ref`` that
:mod:`beakr.services.units.native_item_refs` derives from the unit's identity
(``note:not_...``, ``gcal_event:<calendar>:<event>``). This module maps it to
an exact tool name and arguments; the caller check (does this caller have a
connector for the provider?) stays with the handle minting it mirrors.

Every argument here is one the tool's schema names. An unknown ref shape yields
``None`` -- an absent fetch line is honest, a guessed one costs a failed call.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from beakr.engines.tools.graph.slack_cited_message import cited_slack_message

__all__ = [
    "NATIVE_FETCH_TOOLS",
    "NativeFetchCall",
    "native_fetch_call",
    "public_native_call",
    "reads_whole_item",
]

#: How long after a message known only to the minute the listing still reads, in
#: seconds. A listing returns the newest 25 messages before ``latest``, so a wide
#: margin could push that message off it in a busy channel.
_SLACK_AFTER_SECONDS = 120

_GMAIL_LINK = re.compile(r"https://mail\.google\.com/mail/[^#]*#all/(?P<id>[A-Za-z0-9]+)")
_GRANOLA_NOTE_ID = re.compile(r"not_[A-Za-z0-9_-]+")


@dataclass(frozen=True, slots=True)
class NativeFetchCall:
    tool: str
    arguments: dict[str, Any]

    def instruction(self) -> str:
        """``granola_get_note with note_id=not_abc`` -- the rendered fetch line."""
        args = ", ".join(f"{name}={value}" for name, value in self.arguments.items())
        return f"{self.tool} with {args}"


def native_fetch_call(
    provider: str | None, item_ref: str | None, source: Mapping[str, Any] | None = None
) -> NativeFetchCall | None:
    """The exact read call for a text-connector item, or ``None``.

    ``source`` is the citation the call is printed for. A Slack channel or an
    email thread is one item, so only its citation says which message to read.
    """
    if not provider or not item_ref:
        return None
    kind, _, rest = item_ref.partition(":")
    if not rest:
        return None
    slug = provider.split(":", 1)[0]
    if (slug, kind) == ("slack", "channel"):
        return _slack_channel(rest, source)
    if (slug, kind) == ("gmail", "thread"):
        return _gmail_thread(rest, source)
    builder = _BUILDERS.get((slug, kind))
    return builder(rest) if builder else None


def _granola_note(rest: str) -> NativeFetchCall | None:
    # granola_get_note validates this exact shape and rejects anything else.
    if not _GRANOLA_NOTE_ID.fullmatch(rest):
        return None
    return NativeFetchCall("granola_get_note", {"note_id": rest})


def _gmail_thread(rest: str, source: Mapping[str, Any] | None) -> NativeFetchCall | None:
    # ``thread:<thread>``, or a message / attachment unit beneath it
    # (``thread:<thread>:<message>[:attachment:<id>]``). The thread is the
    # readable unit in every case: it carries the message and names the
    # attachment.
    thread_id = rest.split(":", 1)[0]
    if not thread_id:
        return None
    # ROOT CAUSE (2026-12-30): a thread read returns a snippet of each email
    # unless asked for bodies, and with bodies a long thread is cut before its
    # later emails, so the printed call never returned the cited text.
    if message_id := _cited_email_id(source, thread_id):
        return NativeFetchCall("gmail_get_thread", {"message_id": message_id})
    return NativeFetchCall("gmail_get_thread", {"thread_id": thread_id})


def _cited_email_id(source: Mapping[str, Any] | None, thread_id: str) -> str | None:
    """The email a citation's own link opens, or None when it names only the thread.

    A thread has the id of its first email, so a link to that id is an email's
    only when the citation also recorded the time it was sent.
    """
    meta = (source or {}).get("meta")
    if not isinstance(meta, Mapping):
        return None
    match = _GMAIL_LINK.fullmatch(str(meta.get("web_view_url") or ""))
    if match is None:
        return None
    if match["id"] == thread_id and not meta.get("source_recorded_at"):
        return None
    return match["id"]


def _gcalendar_event(rest: str) -> NativeFetchCall | None:
    # Event ids never contain a colon; the calendar id (an address) is
    # everything before the last one.
    calendar_id, _, event_id = rest.rpartition(":")
    if not calendar_id or not event_id:
        return None
    return NativeFetchCall(
        "gcalendar_get_event", {"calendar_id": calendar_id, "event_id": event_id}
    )


def _github_owner_repo(rest: str, *, parts: int) -> list[str] | None:
    pieces = rest.split("/", parts - 1)
    if len(pieces) != parts or not all(pieces):
        return None
    return pieces


def _github_issue(rest: str) -> NativeFetchCall | None:
    pieces = _github_owner_repo(rest, parts=3)
    if pieces is None or not pieces[2].isdigit():
        return None
    owner, repo, number = pieces
    return NativeFetchCall(
        "github_get_issue", {"owner": owner, "repo": repo, "issue_number": int(number)}
    )


def _github_pull_request(rest: str) -> NativeFetchCall | None:
    pieces = _github_owner_repo(rest, parts=3)
    if pieces is None or not pieces[2].isdigit():
        return None
    owner, repo, number = pieces
    return NativeFetchCall(
        "github_get_pull_request", {"owner": owner, "repo": repo, "pull_number": int(number)}
    )


def _github_file(rest: str) -> NativeFetchCall | None:
    pieces = _github_owner_repo(rest, parts=3)
    if pieces is None:
        return None
    owner, repo, path = pieces
    return NativeFetchCall("github_get_file", {"owner": owner, "repo": repo, "path": path})


def _slack_channel(rest: str, source: Mapping[str, Any] | None) -> NativeFetchCall | None:
    # ``channel:<C>`` is the channel unit; ``channel:<C>:<ts>`` one message,
    # read with its thread.
    channel_id, _, ts = rest.partition(":")
    if not channel_id:
        return None
    if ts:
        return NativeFetchCall("slack_get_thread", {"channel_id": channel_id, "thread_ts": ts})
    # ROOT CAUSE (search test, 2026-12-30): the call named the channel alone, and
    # a listing returns its newest 25 messages. Run as printed it reached the
    # cited message for 0 of 20 citations drawn from a synced workspace.
    message = cited_slack_message(source, channel_id)
    if message is None:
        return NativeFetchCall("slack_list_messages", {"channel_id": channel_id})
    if message.exact:
        # A thread read returns the message's whole text and its replies, also for
        # a message with none. A channel listing holds no reply and only a preview
        # of each text: it missed the cited words of 4 of 9 messages it listed.
        return NativeFetchCall(
            "slack_get_thread",
            {"channel_id": channel_id, "thread_ts": message.thread_ts or message.ts},
        )
    latest = int(message.ts.split(".", 1)[0]) + _SLACK_AFTER_SECONDS
    return NativeFetchCall("slack_list_messages", {"channel_id": channel_id, "latest": str(latest)})


def _linear_issue(rest: str) -> NativeFetchCall | None:
    # linear_get_issue accepts the issue uuid the unit is keyed by.
    if ":" in rest:
        return None
    return NativeFetchCall("linear_get_issue", {"issue_id": rest})


_BUILDERS = {
    ("granola", "note"): _granola_note,
    ("gcalendar", "gcal_event"): _gcalendar_event,
    ("github", "issue"): _github_issue,
    ("github", "pr"): _github_pull_request,
    ("github", "file"): _github_file,
    ("linear", "issue"): _linear_issue,
}

#: Every provider read tool a native fetch call can name. The public source
#: contract forwards a ``retrieval`` only for these, with scalar arguments, so
#: nothing else a source record happens to carry reaches an outside caller.
NATIVE_FETCH_TOOLS = frozenset(
    {
        "granola_get_note",
        "gmail_get_thread",
        "gcalendar_get_event",
        "github_get_issue",
        "github_get_pull_request",
        "github_get_file",
        "slack_get_thread",
        "slack_list_messages",
        "linear_get_issue",
    }
)


def reads_whole_item(tool: Any, arguments: Mapping[str, Any]) -> bool | None:
    """Whether a call reads a whole channel or email thread rather than one cited message.

    None for a tool whose items hold no separately cited messages.
    """
    if tool in ("slack_get_thread", "slack_list_messages"):
        return not (arguments.get("thread_ts") or arguments.get("latest"))
    if tool == "gmail_get_thread":
        return not arguments.get("message_id")
    return None


def public_native_call(tool: Any, arguments: Any) -> dict[str, Any] | None:
    """A native fetch call in its public form, or ``None`` when it is not one.

    Outside agents read a cited Granola note, email thread or Slack thread
    through ``integrations command='call'``, which takes the provider tool's
    name and its own arguments. Research and Knowledge reads over MCP listed
    such a source by its share link only, so a caller passed the link's uuid to
    ``granola_get_note`` and was refused three times in one session (agent
    diary KBID-20261112-01a1d20c-006..008).
    """
    if not isinstance(tool, str) or tool not in NATIVE_FETCH_TOOLS:
        return None
    if not isinstance(arguments, dict) or not arguments:
        return None
    clean: dict[str, Any] = {}
    for name, value in arguments.items():
        if not isinstance(name, str) or isinstance(value, bool):
            return None
        if not isinstance(value, (str, int)) or value == "":
            return None
        clean[name] = value
    return {"tool": tool, "arguments": clean}
