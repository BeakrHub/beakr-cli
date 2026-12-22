"""What the ``integrations`` MCP tool answers, on both MCP servers.

``integrations`` reads the caller's connected integrations (Slack, Drive,
Gmail, Jira, ...) with the read-only connector tools Beakr's own agent uses,
through ``GET /v1/integrations/tools`` and
``POST /v1/integrations/tools/{tool_name}/call``. The routes decide what a call
may reach; this module only turns their answers into the text an agent reads:

- ``list``: one compact line per tool (its name, argument names and first
  sentence), grouped under the connected accounts it reads. Full descriptions
  and input schemas run to about 3,500 characters a tool, so a whole page of
  them would be cut at the text limit and skip tools; ``describe`` gives one.
- ``describe``: one tool's full description and input schema.
- ``call``: the tool's text, then a Sources list naming each item the text cites
  as ``{{key}}`` with its url and the ``source_ref`` a Knowledge write accepts.
- a refusal: the route's message, with a fix in this tool's terms (the route's
  own fixes name REST paths).

The stdio server (beakr-cli) carries a byte-for-byte copy of this file from
``COMMANDS`` down (``beakr_cli/mcp_integration_results.py``, checked by its
``tests/test_mcp_integration_results_match_engine.py``), so it imports nothing
from ``beakr``: the two servers share no package.
"""

from __future__ import annotations

import json
import re
from typing import Any

COMMANDS = ("list", "describe", "call")

#: The options that page ``list``. A connector tool takes its own ``limit`` or
#: ``cursor`` inside ``arguments``, so one given beside a call is refused rather
#: than dropped without a word.
LIST_OPTIONS = ("provider", "cursor", "limit")

#: The tool's text kept in a call result; the rest of the text limit is the
#: Sources list, which must survive a long result.
CONTENT_CHARS = 15_000
#: The Sources list stays under this; the count of the rest is named.
SOURCES_CHARS = 4_000
#: Argument names a list line shows before "+N more".
LIST_ARGUMENTS = 8
#: A list line's description: its first sentence, at most this long.
SUMMARY_CHARS = 160

_CALL_SHAPE = (
    'integrations {"command": "call", "tool": "<name from list>", '
    '"arguments": {...the tool\'s own options...}, "connector_id": "<optional>"}'
)

#: Fixes in this tool's terms for the codes the integration-tool routes answer.
FIXES: dict[str, str] = {
    "tool_not_found": (
        "Call integrations command='list' for the tools you can call, and use one of those names."
    ),
    "tool_not_read_only": (
        "Only read-only tools can be called here. Make the change in Beakr, where the "
        "person approves it."
    ),
    "integration_not_connected": (
        "Call integrations command='list' for the integrations and connector_ids you can "
        "use. For a service missing there, use your client's own connector for it, if it "
        "has one."
    ),
    # A credential without integrations:read (the stdio server's API key; the
    # hosted endpoint refuses such a call before the tool runs).
    "insufficient_scope": (
        "This credential lacks integrations:read. Use a key or sign-in granted it "
        "(Settings, Developer) to read connected services through Beakr, or read the "
        "service with your client's own connector, if it has one."
    ),
    "invalid_tool_arguments": (
        "Call integrations command='describe' with this tool for its input schema, then "
        "send `arguments` that match it."
    ),
    "unsupported_provider": (
        "Pass a provider as integrations command='list' prints it (for example "
        "slack:nango), or omit provider."
    ),
    "integration_tool_failed": (
        "Retry shortly; if it keeps failing, the integration may need to be reconnected in Beakr."
    ),
}

#: ``error_code`` of a failure the tool itself reported (the provider refused, the
#: item is outside what the integration may read).
TOOL_REPORTED_ERROR = "tool_reported_error"


def error(code: str | None, message: str, fix: str | None = None) -> dict[str, Any]:
    """A refused call, sent as ``{status, error_code, message, fix}`` marked isError."""
    return {"status": "error", "error_code": code, "message": message, "fix": fix}


def refusal(
    code: str | None, message: str, fix: str | None = None, request_id: str | None = None
) -> dict[str, Any]:
    """A route's refusal, with the fix in this tool's terms when the code has one."""
    body = error(code, message, FIXES.get(code or "") or fix)
    if request_id:
        body["request_id"] = request_id
    return body


def _given(value: Any) -> bool:
    return value not in (None, "", {}, [])


def misuse(args: dict[str, Any]) -> dict[str, Any] | None:
    """The refusal for options that do not belong to the command, or None."""
    command = str(args.get("command") or "")
    if command not in COMMANDS:
        return error(
            "invalid_arguments",
            f"integrations has no command {command!r}.",
            f"Pass command 'list', 'describe' or 'call': {_CALL_SHAPE}",
        )
    tool = str(args.get("tool") or "").strip()
    if command == "list":
        if tool:
            return error(
                "invalid_arguments",
                "command='list' lists every tool you can call; it takes no `tool`.",
                "Pass `tool` with command='describe' for its schema, or command='call' to run it.",
            )
        if _given(args.get("arguments")):
            return error(
                "invalid_arguments",
                "command='list' takes no `arguments`: they are a called tool's own options.",
                f"Call the tool with them: {_CALL_SHAPE}",
            )
        return None
    if not tool:
        return error(
            "invalid_arguments",
            f"command='{command}' needs `tool`: a tool name from integrations command='list'.",
            f"Send the call in this shape: {_CALL_SHAPE}",
        )
    misplaced = [key for key in LIST_OPTIONS if _given(args.get(key))]
    if misplaced:
        names = ", ".join(f"`{key}`" for key in misplaced)
        return error(
            "invalid_arguments",
            f"{names} {'is' if len(misplaced) == 1 else 'are'} for command='list' only; "
            "nothing was run.",
            "Put the tool's own options (its limit, cursor, ...) inside `arguments`: "
            f"{_CALL_SHAPE}",
        )
    if command == "describe" and _given(args.get("arguments")):
        return error(
            "invalid_arguments",
            "command='describe' takes no `arguments`; nothing was run.",
            f"Run the tool with them: {_CALL_SHAPE}",
        )
    return None


def _one_line(value: Any, width: int) -> str:
    text = " ".join(str(value).split())
    return text if len(text) <= width else text[: width - 1].rstrip() + "…"


def _summary(description: Any) -> str:
    """A tool description's first sentence, on one line."""
    text = str(description or "").strip()
    first = text.split("\n", 1)[0]
    end = first.find(". ")
    return _one_line(first if end < 0 else first[: end + 1], SUMMARY_CHARS)


def _argument_names(schema: Any) -> str:
    """``{query, channel?, limit?}``: the tool's options, the optional ones marked."""
    schema = schema if isinstance(schema, dict) else {}
    properties = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
    required = set(schema.get("required") or ())
    names = [name if name in required else f"{name}?" for name in properties]
    shown = names[:LIST_ARGUMENTS]
    if len(names) > LIST_ARGUMENTS:
        shown.append(f"+{len(names) - LIST_ARGUMENTS} more")
    return "{" + ", ".join(shown) + "}"


def _connections(row: dict[str, Any]) -> str:
    connections = [c for c in row.get("connections") or [] if isinstance(c, dict)]
    labels = [
        f"{_one_line(c.get('label'), 80)} (connector_id {c.get('connector_id')})"
        if c.get("label")
        else f"connector_id {c.get('connector_id')}"
        for c in connections
    ]
    if len(labels) > 1:
        return f"{len(labels)} accounts: {'; '.join(labels)}. Pass connector_id to pick one."
    return labels[0] if labels else "no connected account"


#: How a person names the service a ``provider`` filter names: the engine's
#: ``beakr.core.providers.DB_TO_DISPLAY`` keyed without its ``:nango`` suffix,
#: plus every spelling the integration routes accept for a provider (its Nango
#: id, connect name, tool prefix and enum name), all as :func:`_slug` writes
#: them. A test walks ``beakr.core.providers.Provider`` and holds them equal.
SERVICE_NAMES: dict[str, str] = {
    "s3": "Amazon S3",
    "gdrive": "Google Drive",
    "google_drive": "Google Drive",
    "googledrive": "Google Drive",
    "drive": "Google Drive",
    "dropbox": "Dropbox",
    "notion": "Notion",
    "one_drive": "OneDrive",
    "onedrive": "OneDrive",
    "gmail": "Gmail",
    "google_mail": "Gmail",
    "gcalendar": "Google Calendar",
    "google_calendar": "Google Calendar",
    "slack": "Slack",
    "outlook": "Outlook",
    "sharepoint": "SharePoint",
    "sharepoint_online": "SharePoint",
    "github": "GitHub",
    "confluence": "Confluence",
    "jira": "Jira",
    "zotero": "Zotero",
    "overleaf": "Overleaf",
    "maximo": "IBM Maximo",
    "smartsheet": "Smartsheet",
    "box": "Box",
    "labguru": "LabGuru",
    "labarchives": "LabArchives",
    "benchling": "Benchling",
    "benchling_desktop": "Benchling",
    "benchlingdesktop": "Benchling",
    "microsoft_teams": "Microsoft Teams",
    "microsoftteams": "Microsoft Teams",
    "teams": "Microsoft Teams",
    "netsuite": "NetSuite",
    "netsuite_tba": "NetSuite",
    "linear": "Linear",
    "wandb": "Weights & Biases",
    "granola": "Granola",
}


def _slug(provider: str) -> str:
    """``Google-Drive:nango`` and ``gdrive_connector`` as :data:`SERVICE_NAMES` keys them."""
    slug = provider.split(":", 1)[0].strip().lower().replace("-", "_").replace(" ", "_")
    return slug.removesuffix("_connector")


def _service(provider: str | None) -> str:
    """The service a ``provider`` filter names, as a person says it (``gdrive`` is Google Drive)."""
    given = _one_line(str(provider or "").split(":", 1)[0], 40).strip()
    return SERVICE_NAMES.get(_slug(given), given) if given else ""


def nothing_connected(provider: str | None = None, connector_id: str | None = None) -> str:
    """What ``list`` answers when no connected service is readable here (Octant R6).

    The agent is told where else to read the service, never sent to connect it
    in Beakr first: an agent that did sent a person off to connect Slack in
    Beakr to read one Slack DM her client could already read. A ``connector_id``
    filter that matches nothing says only that, since other accounts may be
    readable.
    """
    service = _service(provider)
    if connector_id:
        return (
            f"No integration tools for connector_id {_one_line(connector_id, 80)}: it "
            f"names no {service or 'connected'} account this credential may read. Call "
            "integrations command='list' without connector_id for the accounts you can use."
        )
    # Neutral about who holds the credential: a service account's key has no person.
    if service:
        return (
            f"No {service} tools: {service} is not connected in Beakr, or this credential "
            f"may not read it. Read {service} with your client's own {service} connector, "
            "if it has one."
        )
    return (
        "No integration tools: nothing is connected in Beakr that this credential may "
        "read. To read Slack, Drive, Gmail or another service, use your client's own "
        "connector for it, if it has one."
    )


def tool_list(
    rows: list[dict[str, Any]],
    provider: str | None = None,
    *,
    connector_id: str | None = None,
    first_page: bool = True,
) -> str:
    """One page of ``GET /v1/integrations/tools``, a line per tool under its integration.

    ``provider`` and ``connector_id`` are the filters the page was asked with,
    and ``first_page`` whether it was the first: they word an empty page.
    """
    if not rows:
        if not first_page:
            return "No more integration tools."
        return nothing_connected(provider, connector_id)
    lines = ["Integration tools you can call (read-only), by connected integration:"]
    current = None
    for row in rows:
        if row.get("provider") != current:
            current = row.get("provider")
            lines.append(f"\n{current} -- {_connections(row)}")
        lines.append(
            f"- {row.get('name')} {_argument_names(row.get('input_schema'))}: "
            f"{_summary(row.get('description'))}"
        )
    lines.append(
        "\nCall one with command='call', its name as `tool` and its options in `arguments`; "
        "command='describe' with `tool` gives its full description and input schema."
    )
    return "\n".join(lines)


def find(rows: list[dict[str, Any]], tool: str) -> dict[str, Any] | None:
    """The listed tool named ``tool``, or None."""
    return next((row for row in rows if row.get("name") == tool), None)


def not_listed(tool: str) -> dict[str, Any]:
    """``describe`` for a tool none of the caller's connected integrations has."""
    return error(
        "tool_not_found",
        f"No integration tool named {tool!r} is available to you: none of the integrations "
        "you may read here has it.",
        FIXES["tool_not_found"],
    )


def tool_detail(row: dict[str, Any]) -> dict[str, Any]:
    """``describe``: one tool's full description, connections and input schema."""
    schema = row.get("input_schema") if isinstance(row.get("input_schema"), dict) else {}
    text = "\n".join(
        [
            f"{row.get('name')} ({row.get('provider')})",
            f"Connections: {_connections(row)}",
            "",
            str(row.get("description") or "").strip(),
            "",
            "input_schema: " + json.dumps(schema, separators=(",", ":"), ensure_ascii=False),
            "",
            f"Run it: integrations command='call' tool='{row.get('name')}' "
            "arguments={...options from input_schema...}",
        ]
    )
    return {"content": text, "tool": row.get("name"), "provider": row.get("provider")}


def _source_line(source: dict[str, Any]) -> str:
    location = source.get("location") if isinstance(source.get("location"), dict) else {}
    parts = [_one_line(source.get("name") or source.get("filename") or "source", 160)]
    for value in (source.get("provider"), location.get("url")):
        if value:
            parts.append(str(value))
    if source.get("source_ref"):
        parts.append(f"source_ref {source['source_ref']}")
    held = source.get("knowledge_reference")
    if isinstance(held, str) and held.strip():
        # Knowledge already cites it: the source_ref above is one a write accepts.
        parts.append(f"in Knowledge ({_one_line(held, 160)}): cite by its source_ref")
    # No ``{{key}}`` token at the head: an outside caller cannot cite by it, and
    # the line already names the item (``_strip_citation_tokens``).
    return "- " + " · ".join(parts)


#: Fields a provider tool's JSON carries for Ask's citation tokens. Ask cites an
#: item by ``{{key}}``; an outside caller cannot (a write refuses the token with
#: citation_not_citeable), so its copy of the result leaves them out and the
#: Sources list names each item by title and url instead (direct MCP audit,
#: 2026-11-13: results told agents to "use each item's citation token inline").
_TOKEN_FIELDS = frozenset({"cite", "citation", "USE_CITATION", "NOTE"})
_TOKEN = re.compile(r"\s*\{\{[a-z_]+:[A-Za-z0-9_.:\-]+\}\}")


def _strip_citation_tokens(value: Any) -> Any:
    """``value`` without Ask's citation-token fields and inline ``{{key}}`` tokens."""
    if isinstance(value, dict):
        return {
            key: _strip_citation_tokens(item)
            for key, item in value.items()
            if not (key in _TOKEN_FIELDS and isinstance(item, str) and _is_token_text(key, item))
        }
    if isinstance(value, list):
        return [_strip_citation_tokens(item) for item in value]
    if isinstance(value, str):
        return _TOKEN.sub("", value)
    return value


def _is_token_text(key: str, text: str) -> bool:
    # ``NOTE`` is dropped only when it is the citation instruction, never a real note.
    return key != "NOTE" or "citation" in text


def readable_tool_text(content: Any) -> str:
    """A tool's result as an outside caller reads it: no citation tokens."""
    if isinstance(content, str):
        stripped = content.strip()
        if stripped[:1] in "{[":
            try:
                parsed = json.loads(stripped)
            except ValueError:
                return _TOKEN.sub("", stripped)
            return json.dumps(_strip_citation_tokens(parsed), ensure_ascii=False, indent=2)
        return _TOKEN.sub("", stripped)
    return json.dumps(_strip_citation_tokens(content), ensure_ascii=False)


def sources_block(sources: list[Any]) -> str:
    """``Sources (N):`` then a line per item: its citation key, name, provider, url, source_ref."""
    records = [source for source in sources if isinstance(source, dict)]
    if not records:
        return ""
    lines = [
        # A write accepts an item's source_ref only when Knowledge already cites the
        # item, which the line marks (``in Knowledge``); any other item is cited as
        # an outside record, which keeps the service and the item's id, where a web
        # source drops both, and a later write cites it again as ``Service › id``.
        f"Sources ({len(records)}). To cite one in a Knowledge write: an item marked "
        "'in Knowledge' by its source_ref; any other as an outside record "
        "{source_type: external_record, url, title, meta: {system: the service, "
        "record_id: the item's own id in the result (a Slack ts, a Jira key), excerpt: the "
        "passage you quote}} with (Service › record_id) as the evidence:",
    ]
    used = len(lines[0])
    shown = 0
    for record in records:
        line = _source_line(record)
        if shown and used + len(line) + 1 > SOURCES_CHARS:
            break
        lines.append(line)
        used += len(line) + 1
        shown += 1
    if shown < len(records):
        lines.append(f"+{len(records) - shown} more sources not listed.")
    return "\n".join(lines)


def call_result(data: dict[str, Any]) -> dict[str, Any]:
    """``call``: the tool's text, cut to leave room for its Sources, then the Sources."""
    content = data.get("content")
    text = readable_tool_text(content)
    if data.get("is_error"):
        return error(
            TOOL_REPORTED_ERROR,
            text or f"{data.get('tool')} reported a failure.",
            "Read the message: change the arguments, or pick an item the integration may read.",
        )
    sources = [source for source in data.get("sources") or [] if isinstance(source, dict)]
    coverage: dict[str, Any] = {}
    hints: list[str] = []
    if len(text) > CONTENT_CHARS:
        cut = len(text) - CONTENT_CHARS
        text = text[:CONTENT_CHARS].rstrip() + f"\n\n[cut: {cut:,} more characters of the result]"
        coverage.update(complete=False, truncated=True)
        hints.append(
            f"The tool's text was cut at {CONTENT_CHARS:,} characters: call it again asking "
            "for less (a smaller limit, a narrower query or date range)."
        )
    listing = sources_block(sources)
    return {
        "content": (text or "(the tool returned no text)") + (f"\n\n{listing}" if listing else ""),
        "coverage": coverage,
        "next": hints,
        "tool": data.get("tool"),
        "provider": data.get("provider"),
        "connector_ids": list(data.get("connector_ids") or []),
        "is_error": False,
        "sources": sources,
    }
