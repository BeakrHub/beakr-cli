"""Setting Beakr up from an agent: ``setup``, ``connect_integration``, ``billing``, ``invitations``.

The hosted MCP server has the same four tools (beakr-engine
``beakr/api/mcp_remote/setup_tools.py`` and ``account_tools.py``), and both take
each description and tier from the shared agent tool surface
(:mod:`beakr_cli.tool_surface`) and their text from :mod:`beakr_cli.setup_text`.

``setup`` answers where the person stands (account, organization, invitations,
projects, connected services, plan) and the guide the engine serves
(``GET /v1/agent/setup-guide``), so this server reads the current version too.
The other three never change anything outside Beakr by themselves:
``connect_integration`` and ``billing`` answer links the person opens (approving
a connection at the service, paying at Stripe), and ``invitations`` answers the
link where the person accepts an invitation, never accepting it for them: the
names in an invitation are written by whoever sent it. Each call is the
signed-in person's own request; the route's scope and the organization's
``agent_self_serve_setup`` flag decide it.

Calls go through ``mcp_tools_platform.call_api`` (looked up at call time) so the
engine's cross-server contract test can answer them at the same seam as the
platform tools.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal
from urllib.parse import quote

from pydantic import Field

from beakr_cli import mcp_tools_platform as _platform
from beakr_cli import setup_text
from beakr_cli.mcp_errors import ApiCallError

Client = Literal["claude_code", "codex", "cursor", "claude", "chatgpt", "other"]

#: The web page Stripe sends the person to after Checkout (beakr-web ``app/done``).
DONE_PATH = "/done"


def _error(code: str, message: str, fix: str | None = None) -> dict[str, Any]:
    return {"status": "error", "error_code": code, "message": message, "fix": fix}


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _uuid(value: str | None) -> str | None:
    from uuid import UUID

    try:
        return str(UUID(str(value or "").strip()))
    except ValueError:
        return None


async def _call(request: Any) -> Any:
    return await _platform.call_api(request)


async def _line(label: str, request: Any, render: Any) -> str:
    try:
        return render(await _call(request))
    except ApiCallError as exc:
        return setup_text.refused_line(
            label, exc.fields.get("error_code"), str(exc.fields.get("message") or exc)
        )


# --- setup ------------------------------------------------------------------------


async def _plan_line() -> str:
    try:
        status = await _call(lambda sdk: sdk.billing.status())
    except ApiCallError as exc:
        return setup_text.refused_line(
            "Plan", exc.fields.get("error_code"), str(exc.fields.get("message") or exc)
        )
    try:
        credits = await _call(lambda sdk: sdk.billing.credits())
    except ApiCallError:
        credits = None
    return setup_text.plan_line(status, credits)


async def setup(
    client: Annotated[
        Client | None,
        Field(
            description=(
                "The app you are running in: claude_code, codex, cursor, claude (Claude on "
                "the web or desktop), chatgpt, or other. Tailors the step that gives you "
                "standing instructions."
            )
        ),
    ] = None,
    purpose: Annotated[
        Literal["setup", "join"] | None,
        Field(
            description=(
                "setup (the default) to set Beakr up; join when the person was shared a "
                "project (they followed https://docs.thebeakr.com/join) and only wants to "
                "start using it."
            )
        ),
    ] = None,
) -> str | dict[str, Any]:
    """Where the person stands, then the setup guide (described in the shared surface)."""
    try:
        me = await _call(lambda sdk: sdk.me.get())
    except ApiCallError as exc:
        account = setup_text.refused_line(
            "Account", exc.fields.get("error_code"), str(exc.fields.get("message") or exc)
        )
    else:
        # Every other read is refused until the person has an access code, so the
        # answer is that one step, not a status of refusals and a guide.
        if setup_text.awaiting_access(me):
            guide = await _call(lambda sdk: sdk.setup.guide(client=client, purpose=purpose))
            return setup_text.activate_text(me, guide)
        account = setup_text.account_line(me)
    lines = [
        account,
        await _line("Organization", lambda sdk: sdk.me.active_org(), setup_text.organization_line),
        await _line("Invitations", lambda sdk: sdk.invitations.mine(), setup_text.invitations_line),
        await _line("Projects", lambda sdk: sdk.projects.list(), setup_text.projects_line),
        await _line(
            "Connected services", lambda sdk: sdk.integrations.list(), setup_text.connections_line
        ),
        await _plan_line(),
    ]
    guide = await _call(lambda sdk: sdk.setup.guide(client=client, purpose=purpose))
    return setup_text.setup_text(lines, guide)


# --- connect_integration ----------------------------------------------------------


async def connect_integration(
    provider: Annotated[
        str,
        Field(
            description=(
                "The service to connect: slack, google-drive, google-mail, google-calendar, "
                "notion, linear, jira, github, confluence, box, dropbox, one-drive, "
                "sharepoint-online, outlook, microsoft-teams or netsuite-tba."
            )
        ),
    ],
) -> str | dict[str, Any]:
    """A link that connects one of the person's own accounts (described in the shared surface)."""
    name = str(provider or "").strip()
    if not name or "/" in name or name in (".", ".."):
        return _error(
            "invalid_arguments",
            f"{provider!r} is not a service Beakr connects through a link.",
            "Pass the service's name, for example slack or google-drive.",
        )
    answer = await _call(lambda sdk: sdk.integrations.connect_own(name))
    return setup_text.connect_text(name, answer)


# --- billing ----------------------------------------------------------------------


def done_url(what: str, org_id: str | None = None) -> str:
    """Where Stripe sends the person afterwards: the web app's "go back to your chat" page."""
    from beakr_cli.app_url import resolve_app_url

    url = f"{resolve_app_url().rstrip('/')}{DONE_PATH}?what={what}"
    if org_id:
        url += f"&checkout_org_id={quote(org_id, safe='')}&session_id={{CHECKOUT_SESSION_ID}}"
    return url


async def billing(
    command: Annotated[
        Literal["status", "upgrade", "manage"],
        Field(
            description=(
                "status: the plan and credits; upgrade: a Stripe Checkout link for Pro; "
                "manage: the billing portal link."
            )
        ),
    ] = "status",
    annual: Annotated[
        bool, Field(description="With upgrade: pay yearly instead of monthly.")
    ] = False,
) -> str | dict[str, Any]:
    """The person's plan, or a Stripe link (described in the shared surface)."""
    if command == "status":
        status = await _call(lambda sdk: sdk.billing.status())
        credits = await _call(lambda sdk: sdk.billing.credits())
        return setup_text.billing_status_text(status, credits)
    if command == "upgrade":
        org = await _call(lambda sdk: sdk.me.active_org())
        org_id = str(_dict(org).get("id") or "") or None
        success, cancel = done_url("upgraded", org_id), done_url("upgrade_cancelled")
        answer = await _call(
            lambda sdk: sdk.billing.upgrade(annual=annual, success_url=success, cancel_url=cancel)
        )
        return setup_text.checkout_text(answer, annual=annual)
    if command == "manage":
        answer = await _call(lambda sdk: sdk.billing.portal())
        return setup_text.portal_text(answer)
    return _error(
        "invalid_arguments",
        f"command {command!r} is not a billing command.",
        "Pass command='status', 'upgrade' or 'manage'.",
    )


# --- invitations ------------------------------------------------------------------


async def invitations(
    command: Annotated[
        Literal["list", "accept", "decline"],
        Field(
            description=(
                "list the invitations sent to the person; accept: the link where the person "
                "accepts one; decline: decline one."
            )
        ),
    ] = "list",
    invitation_id: Annotated[
        str | None,
        Field(description="With accept or decline: the id invitations list printed."),
    ] = None,
) -> str | dict[str, Any]:
    """The person's own invitations (described in the shared surface)."""
    if command == "list":
        rows = await _call(lambda sdk: sdk.invitations.mine())
        return setup_text.invitations_text(rows)
    if command not in ("accept", "decline"):
        return _error(
            "invalid_arguments",
            f"command {command!r} is not an invitations command.",
            "Pass command='list', 'accept' or 'decline'.",
        )
    invitation = _uuid(invitation_id)
    if invitation is None:
        return _error(
            "invalid_arguments",
            "Name the invitation by its invitation_id, a UUID.",
            "Pass invitation_id exactly as invitations command='list' prints it.",
        )
    if command == "accept":
        rows = await _call(lambda sdk: sdk.invitations.mine())
        return setup_text.accept_link_text(rows, invitation)
    await _call(lambda sdk: sdk.invitations.decline(invitation))
    return setup_text.DECLINED_TEXT


ACCOUNT_TOOLS = (setup, connect_integration, billing, invitations)


def register(server: Any) -> None:
    """Register this module's tools on ``server``, each from the shared tool surface."""
    from beakr_cli import tool_surface

    for tool in ACCOUNT_TOOLS:
        server.tool(**tool_surface.tool_kwargs(tool.__name__))(tool)
