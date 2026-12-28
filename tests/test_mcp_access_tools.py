"""The stdio ``organizations`` and ``project_access`` tools.

The hosted server has the same two (beakr-engine ``org_tools.py`` and
``project_tools.py``), held to the same answers by its
``tests/unit/test_mcp_every_tool_result_contract.py``. These pin what this server
sends, and that inviting someone new sends nothing.
"""

from __future__ import annotations

import json

import pytest
import respx

from beakr_cli import mcp_tools_access, mcp_tools_platform

API = "https://api.test"
APP = "https://app.test"
HOME = "1a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d"
LAB = "2a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d"
PROJECT = "4dd25154-0d80-44ab-b4c2-167319bfacb4"
PERSON = "5dd25154-0d80-44ab-b4c2-167319bfacb4"
GRANT = "6dd25154-0d80-44ab-b4c2-167319bfacb4"
INVITATION = "7dd25154-0d80-44ab-b4c2-167319bfacb4"


def _page(*rows: dict) -> dict:
    return {"data": list(rows), "has_more": False, "next_cursor": None}


@pytest.fixture(autouse=True)
def api(monkeypatch, tmp_path):
    monkeypatch.setenv("BEAKR_API_URL", API)
    monkeypatch.setenv("BEAKR_API_KEY", "bk_live_person_key_for_tests")
    monkeypatch.setenv("BEAKR_APP_URL", APP)
    monkeypatch.delenv("BEAKR_ORG_ID", raising=False)
    mcp_tools_platform._resolved_projects.clear()
    yield
    mcp_tools_platform._resolved_projects.clear()


def _organizations(*, personal: bool = False) -> None:
    respx.get(f"{API}/v1/organizations").respond(
        json=_page(
            {"id": HOME, "name": "Dana", "slug": "dana", "is_personal": True},
            {"id": LAB, "name": "Lab", "slug": "lab", "is_personal": False},
        )
    )
    active = {"id": HOME, "name": "Dana", "slug": "dana", "is_personal": True}
    if not personal:
        active = {"id": LAB, "name": "Lab", "slug": "lab", "is_personal": False}
    respx.get(f"{API}/v1/organizations/me/active").respond(json=active)
    respx.get(f"{API}/v1/me/organization").respond(json=active)


@respx.mock
async def test_switch_moves_the_active_organization() -> None:
    _organizations(personal=True)
    route = respx.post(f"{API}/v1/organizations/me/active").respond(json={"id": LAB})
    listed = await mcp_tools_access.organizations()
    assert "Dana" in listed and "Lab" in listed
    text = await mcp_tools_access.organizations(command="switch", organization="lab")
    assert json.loads(route.calls.last.request.content) == {"org_id": LAB}
    assert "now acts in Lab" in text


@respx.mock
async def test_a_pinned_connection_says_how_to_unpin_and_sends_nothing(monkeypatch) -> None:
    # The pin wins on every request, so a switch would move only the web app.
    monkeypatch.setenv("BEAKR_ORG_ID", HOME)
    _organizations()
    route = respx.post(f"{API}/v1/organizations/me/active")
    answer = await mcp_tools_access.organizations(command="switch", organization="lab")
    assert answer["error_code"] == "connection_pinned"
    assert "clear-org" in answer["fix"]
    assert not route.called


@respx.mock
async def test_inviting_to_the_organization_answers_a_link_only() -> None:
    _organizations()
    sent = respx.post(f"{API}/v1/invitations")
    text = await mcp_tools_access.organizations(command="invite", person="sam@else.example")
    assert f"{APP}/confirm-invite?org={LAB}&email=sam%40else.example&role=member" in text
    assert "project=" not in text
    assert not sent.called


@respx.mock
async def test_a_personal_workspace_takes_no_members() -> None:
    _organizations(personal=True)
    answer = await mcp_tools_access.organizations(command="invite", person="sam@else.example")
    assert answer["error_code"] == "personal_workspace_has_one_member"


def _access() -> None:
    respx.get(f"{API}/v1/projects/{PROJECT}").respond(json={"id": PROJECT, "name": "Assays"})
    respx.get(f"{API}/v1/projects/{PROJECT}/members").respond(json=_page())
    respx.get(f"{API}/v1/access-grants").respond(
        json=_page(
            {
                "id": GRANT,
                "resource_id": PROJECT,
                "principal_type": "user",
                "principal_id": PERSON,
                "grantee_name": "Sam",
                "grantee_email": "sam@else.example",
                "access_level": "viewer",
            }
        )
    )
    respx.get(f"{API}/v1/projects/{PROJECT}/pending-invitations").respond(json=_page())
    respx.get(f"{API}/v1/invitations").respond(
        json=_page({"id": INVITATION, "invitee_email": "kim@else.example", "role": "viewer"})
    )


@respx.mock
async def test_access_is_listed_and_each_kind_is_taken_back_by_its_own_route() -> None:
    _access()
    listed = await mcp_tools_access.project_access(PROJECT)
    assert "sam@else.example" in listed and "kim@else.example" in listed

    grant = respx.delete(f"{API}/v1/access-grants/{GRANT}").respond(204)
    await mcp_tools_access.project_access(PROJECT, command="remove", person="sam@else.example")
    assert grant.called

    # A connector may not call DELETE /v1/invitations/{id}; the project's own route may.
    invitation = respx.delete(
        f"{API}/v1/projects/{PROJECT}/pending-invitations/{INVITATION}"
    ).respond(204)
    await mcp_tools_access.project_access(PROJECT, command="remove", person="kim@else.example")
    assert invitation.called


@respx.mock
async def test_removing_someone_without_access_sends_nothing() -> None:
    _access()
    answer = await mcp_tools_access.project_access(
        PROJECT, command="remove", person="no@one.example"
    )
    assert answer["error_code"] == "person_not_found"
