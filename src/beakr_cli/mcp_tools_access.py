"""Which organization the agent acts in, and who can open a project.

``organizations`` and ``project_access``, the stdio halves of beakr-engine's
``org_tools.py`` and ``project_tools.py``: descriptions come from the shared tool
surface and the text from :mod:`beakr_cli.setup_text`, so both servers answer
alike. Neither lets anyone new in: ``organizations`` answers a link where an
organization admin confirms an invitation, and :func:`confirm_outside_share`
(used by ``add_project_member``) one where the person confirms sharing a project
outside their organization.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Annotated, Any, Literal
from urllib.parse import urlencode

from pydantic import Field

from beakr_cli import mcp_tools_platform as _platform
from beakr_cli import setup_text
from beakr_cli.mcp_errors import ApiCallError
from beakr_cli.setup_text import sender_text

#: The web page where a person confirms a share or an invitation (beakr-web
#: ``app/confirm-invite``).
CONFIRM_INVITE_PATH = "/confirm-invite"

_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def _error(code: str, message: str, fix: str | None = None) -> dict[str, Any]:
    return {"status": "error", "error_code": code, "message": message, "fix": fix}


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _rows(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, dict):
        value = value.get("data")
    return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []


async def _call(request: Callable[[Any], Any]) -> Any:
    return await _platform.call_api(request)


def looks_like_email(value: str) -> bool:
    return _EMAIL.fullmatch(value) is not None


def confirm_invite_url(*, org_id: str, email: str, role: str, project_id: str | None = None) -> str:
    """Where the person confirms the invitation; without ``project_id``, to the organization."""
    from beakr_cli.app_url import resolve_app_url

    params = {"org": org_id, "email": email, "role": role}
    if project_id:
        params["project"] = project_id
    return f"{resolve_app_url().rstrip('/')}{CONFIRM_INVITE_PATH}?{urlencode(params)}"


async def confirm_outside_share(
    project_id: str, person: str, role: str | None
) -> str | dict[str, Any]:
    """A link where the person confirms sharing the project outside the organization."""
    wanted = role or "viewer"
    if wanted not in setup_text.OUTSIDE_ROLES:
        return _error(
            "invalid_arguments",
            f"{person} is outside this organization, so they can be a viewer or a member "
            f"(who can edit), not {wanted}.",
            "Pass role='viewer' or role='member'.",
        )
    if not looks_like_email(person):
        return _error("invalid_arguments", f"{person!r} is not an email address.", "Pass person.")
    org = await _call(lambda sdk: sdk.me.active_org())
    url = confirm_invite_url(
        org_id=str(_dict(org).get("id")), email=person, role=wanted, project_id=project_id
    )
    return setup_text.confirm_share_text(url, person, wanted)


# --- organizations ----------------------------------------------------------------


def _kind(row: dict[str, Any]) -> str:
    if row.get("seat_type") == "guest":
        # A guest reaches only the projects shared with them; the name is the
        # host organization's own, written by its members.
        return "guest: only the projects shared with you"
    return "personal workspace" if row.get("is_personal") else "team organization"


def _line(row: dict[str, Any], active_id: str | None) -> str:
    marker = " (this connection acts here)" if str(row.get("id")) == active_id else ""
    name = sender_text(row.get("name")) if row.get("seat_type") == "guest" else row.get("name")
    return f"- {name}, slug {row.get('slug')}: {_kind(row)}{marker}"


def find_organizations(rows: list[dict[str, Any]], wanted: str) -> list[dict[str, Any]]:
    """Every organization ``wanted`` could mean: by id, slug, or (never a guest's) name.

    A host organization writes its own name and slug, so one the person is only
    a guest of could call itself what their own organization is called. Its name
    never matches, and a value that fits two organizations in different fields
    answers both, for the caller to refuse rather than pick.
    """
    key = wanted.strip().casefold()
    by_id = [row for row in rows if str(row.get("id") or "").casefold() == key]
    if by_id:
        return by_id[:1]
    return [
        row
        for row in rows
        if str(row.get("slug") or "").casefold() == key
        or (row.get("seat_type") != "guest" and str(row.get("name") or "").casefold() == key)
    ]


def _pinned_org() -> str | None:
    """The organization this machine's CLI is set to act in, whatever the person switches to."""
    from beakr_sdk.credentials import resolve_base_url

    from beakr_cli import org_override

    return org_override.org_for(resolve_base_url(), warn=False)


async def _list_organizations() -> str:
    rows = _rows(await _call(lambda sdk: sdk.organizations.list()))
    active_id = str(_dict(await _call(lambda sdk: sdk.me.active_org())).get("id") or "") or None
    if not rows:
        return "You belong to no organization this connection can see."
    pinned = _pinned_org()
    tail = (
        f"\nThis connection is pinned to {pinned}; it always acts there."
        if pinned
        else "\nSwitch with organizations command='switch' and the slug."
    )
    return "Your organizations:\n" + "\n".join(_line(row, active_id) for row in rows) + tail


async def _switch(organization: str | None) -> str | dict[str, Any]:
    wanted = str(organization or "").strip()
    if not wanted:
        return _error(
            "invalid_arguments",
            "Name the organization to switch to.",
            "Pass organization: its slug, as organizations command='list' prints it.",
        )
    pinned = _pinned_org()
    if pinned:
        return _error(
            "connection_pinned",
            f"This connection is pinned to the organization {pinned}, so it cannot switch.",
            "Run `beakr auth clear-org` (and unset BEAKR_ORG_ID) to follow the person's "
            "choice, or `beakr auth set-org <slug>` to pin another.",
        )
    found = find_organizations(_rows(await _call(lambda sdk: sdk.organizations.list())), wanted)
    if len(found) > 1:
        listed = "; ".join(f"{_line(row, None)[2:]}, id {row.get('id')}" for row in found)
        return _error(
            "organization_ambiguous",
            f"{wanted!r} could be more than one organization: {listed}.",
            "Ask the person which one they mean, then pass its id.",
        )
    if not found:
        return _error(
            "organization_not_found",
            f"You do not belong to an organization named {wanted!r}.",
            "Pass a slug exactly as organizations command='list' prints it.",
        )
    target = found[0]
    await _call(lambda sdk: sdk.setup.switch_org(str(target["id"])))
    return (
        f"This connection now acts in {_line(target, str(target['id']))[2:]}. "
        "The web app's organization switcher follows the same choice."
    )


async def _invite(person: str | None) -> str | dict[str, Any]:
    email = str(person or "").strip()
    if not looks_like_email(email):
        return _error("invalid_arguments", "Name the person: an email address.", "Pass person.")
    org = _dict(await _call(lambda sdk: sdk.me.active_org()))
    if org.get("is_personal"):
        return _error(
            "personal_workspace_has_one_member",
            "This connection acts in a personal workspace, which has one member.",
            "Share a project with them instead (add_project_member), or switch to a team "
            "organization first.",
        )
    url = confirm_invite_url(org_id=str(org.get("id")), email=email, role="member")
    return setup_text.confirm_org_invite_text(url, email, org.get("name"))


async def organizations(
    command: Annotated[
        Literal["list", "switch", "invite"],
        Field(
            description=(
                "list: the person's organizations and which one this connection acts in; "
                "switch: act in another one; invite: the link where an organization admin "
                "confirms inviting someone to all of it."
            )
        ),
    ] = "list",
    organization: Annotated[
        str | None, Field(description="With switch: the organization's slug from list.")
    ] = None,
    person: Annotated[
        str | None, Field(description="With invite: the email address to invite.")
    ] = None,
) -> str | dict[str, Any]:
    """The person's organizations (described in the shared surface)."""
    if command == "list":
        return await _list_organizations()
    if command == "switch":
        return await _switch(organization)
    if command == "invite":
        return await _invite(person)
    return _error(
        "invalid_arguments",
        f"command {command!r} is not an organizations command.",
        "Pass command='list', 'switch' or 'invite'.",
    )


# --- project_access ---------------------------------------------------------------


async def _access(project_id: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Everyone with access or invited, and what this connection could not read."""
    unread: list[str] = []

    async def optional(label: str, request: Callable[[Any], Any]) -> list[dict[str, Any]]:
        try:
            return _rows(await _call(request))
        except ApiCallError:
            # Only a project's managers see its invitations; say so, not nothing.
            if label not in unread:
                unread.append(label)
            return []

    members = _rows(await _call(lambda sdk: sdk.projects.members(project_id)))
    grants = await optional(
        "people it is shared with", lambda sdk: sdk.invitations.grants(project_id)
    )
    pending = await optional(
        "pending invitations", lambda sdk: sdk.projects.pending_invitations(project_id)
    )
    shares = await optional(
        "pending invitations", lambda sdk: sdk.invitations.for_project(project_id)
    )
    return setup_text.access_rows(members, grants, pending, shares), unread


async def project_access(
    project: str,
    command: Annotated[
        Literal["list", "remove"],
        Field(description="list: who has access or is invited; remove: take it back."),
    ] = "list",
    person: Annotated[
        str | None, Field(description="With remove: their email address (or exact name).")
    ] = None,
) -> str | dict[str, Any]:
    """Who can open a project (described in the shared surface)."""
    if command not in ("list", "remove"):
        return _error(
            "invalid_arguments",
            f"command {command!r} is not a project_access command.",
            "Pass command='list' or 'remove'.",
        )
    wanted = str(person or "").strip()
    if command == "remove" and not wanted:
        return _error("invalid_arguments", "Name the person to remove.", "Pass person.")
    from beakr_cli.mcp_tools_projects import _project_id

    project_id = await _project_id(project)
    rows, unread = await _access(project_id)
    if command == "list":
        return setup_text.access_text(rows, unread)
    found = setup_text.find_access(rows, wanted)
    if not found:
        return _error(
            "person_not_found",
            f"{wanted!r} has no access to this project and no invitation waiting.",
            "Pass their email as project_access command='list' prints it.",
        )
    if setup_text.ambiguous_access(found):
        listed = "; ".join(setup_text.access_label(row) for row in found[:5])
        return _error(
            "person_ambiguous",
            f"More than one person matches {wanted!r}: {listed}.",
            "Pass their email address.",
        )
    for row in found:
        await _call(_removal(project_id, row))
    return f"Removed {setup_text.access_label(found[0])} from the project."


def _removal(project_id: str, row: dict[str, Any]) -> Callable[[Any], Any]:
    """The request that takes back one way of having access."""
    if row["kind"] == "member":
        return lambda sdk: sdk.projects.remove_member(
            project_id, row["id"], principal_type=row["principal_type"]
        )
    if row["kind"] == "grant":
        return lambda sdk: sdk.invitations.revoke_grant(row["id"])
    return lambda sdk: sdk.projects.revoke_invitation(project_id, row["id"])


ACCESS_TOOLS = (organizations, project_access)


def register(server: Any) -> None:
    """Register this module's tools on ``server``, each from the shared tool surface."""
    from beakr_cli import tool_surface

    for tool in ACCESS_TOOLS:
        server.tool(**tool_surface.tool_kwargs(tool.__name__))(tool)
