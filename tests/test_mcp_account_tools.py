"""The stdio ``setup``, ``connect_integration``, ``billing`` and ``invitations`` tools.

The hosted server has the same four tools (beakr-engine
``beakr/api/mcp_remote/setup_tools.py`` and ``account_tools.py``), and its
``tests/unit/test_mcp_every_tool_result_contract.py`` holds both servers to the
same answer. These pin what this server sends for each call and what it refuses
before sending anything. Accepting an invitation is never sent: the tool answers
the link where the person accepts it themselves.
"""

from __future__ import annotations

import json

import pytest
import respx

from beakr_cli import mcp_server, mcp_tools_account, mcp_tools_platform, setup_text

API = "https://api.test"
APP = "https://app.test"
ORG = "1a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d"
INVITATION = "4dd25154-0d80-44ab-b4c2-167319bfacb4"


@pytest.fixture(autouse=True)
def api(monkeypatch):
    monkeypatch.setenv("BEAKR_API_URL", API)
    monkeypatch.setenv("BEAKR_API_KEY", "bk_live_person_key_for_tests")
    monkeypatch.setenv("BEAKR_APP_URL", APP)
    mcp_tools_platform._resolved_projects.clear()
    yield
    mcp_tools_platform._resolved_projects.clear()


async def test_every_account_tool_is_listed_from_the_shared_surface() -> None:
    listed = {tool.name for tool in await mcp_server.mcp.list_tools()}
    assert {"setup", "connect_integration", "billing", "invitations"} <= listed


@respx.mock
async def test_setup_answers_the_status_then_the_served_guide() -> None:
    respx.get(f"{API}/v1/me").respond(
        json={"user": {"display_name": "Dana", "primary_email": "dana@lab.example"}}
    )
    respx.get(f"{API}/v1/organizations/me/active").respond(
        json={"id": ORG, "name": "Lab", "slug": "lab", "is_personal": False}
    )
    respx.get(f"{API}/v1/me/organization").respond(
        json={"id": ORG, "name": "Lab", "slug": "lab", "is_personal": False}
    )
    respx.get(f"{API}/v1/me/invitations").respond(
        json={"data": [], "has_more": False, "next_cursor": None}
    )
    respx.get(f"{API}/v1/projects").respond(
        json={"data": [{"id": ORG, "name": "Assays"}], "has_more": False, "next_cursor": None}
    )
    respx.get(f"{API}/v1/integrations").respond(json={"data": []})
    respx.get(f"{API}/v1/billing/status").respond(
        json={"org_type": "personal", "has_subscription": False, "allowed_seat_types": []}
    )
    respx.get(f"{API}/v1/billing/credits").respond(json={"balance": 97, "limit": 100, "used": 3})
    guide = respx.get(f"{API}/v1/agent/setup-guide").respond(
        json={"version": "1.0", "text": "Beakr setup guide v1.0\n\nSteps", "client": "codex"}
    )
    text = await mcp_tools_account.setup(client="codex")
    assert dict(guide.calls.last.request.url.params) == {"client": "codex"}
    assert "- Account: Dana <dana@lab.example>" in text
    assert "- Projects: 1: Assays" in text
    assert "credits 3 of 100 used" in text
    assert text.endswith("Beakr setup guide v1.0\n\nSteps")


@respx.mock
async def test_setup_gives_a_person_still_waiting_for_access_one_step_and_its_link() -> None:
    # Root cause (sandbox, 2026-12-23): a new account without an access code got
    # five refusals and a guide it could not follow, and no link for the code.
    respx.get(f"{API}/v1/me").respond(
        json={"user": {"primary_email": "dana@lab.example", "admission_status": "pending"}}
    )
    respx.get(f"{API}/v1/agent/setup-guide").respond(
        json={"text": "Beakr setup guide", "activate_url": "https://app.example/activate"}
    )
    text = await mcp_tools_account.setup(client="codex")
    assert "https://app.example/activate" in text
    assert "dana@lab.example" in text
    assert "Beakr setup guide" not in text and "could not read" not in text


@respx.mock
async def test_connect_integration_asks_for_the_persons_own_connection() -> None:
    route = respx.post(f"{API}/v1/me/integrations/slack/connect").respond(
        json={"connect_url": "https://connect.example/abc", "scope": "user"}
    )
    text = await mcp_tools_account.connect_integration("slack")
    assert route.called
    assert text == setup_text.connect_text("slack", {"connect_url": "https://connect.example/abc"})


async def test_connect_integration_refuses_a_path_before_any_request() -> None:
    with respx.mock(assert_all_called=False) as mock:
        answer = await mcp_tools_account.connect_integration("../billing")
        assert answer["error_code"] == "invalid_arguments"
        assert not mock.calls


@respx.mock
async def test_upgrade_sends_stripe_back_to_the_go_back_to_your_chat_page() -> None:
    respx.get(f"{API}/v1/organizations/me/active").respond(json={"id": ORG})
    respx.get(f"{API}/v1/me/organization").respond(json={"id": ORG})
    route = respx.post(f"{API}/v1/billing/seats/self-upgrade").respond(
        json={"checkout_url": "https://checkout.stripe.example/c", "old_seat_type": "free"}
    )
    text = await mcp_tools_account.billing(command="upgrade", annual=True)
    body = json.loads(route.calls.last.request.content)
    assert body == {
        "annual": True,
        "success_url": f"{APP}/done?what=upgraded&checkout_org_id={ORG}"
        "&session_id={CHECKOUT_SESSION_ID}",
        "cancel_url": f"{APP}/done?what=upgrade_cancelled",
    }
    assert "https://checkout.stripe.example/c" in text and "yearly" in text


@respx.mock
async def test_accept_answers_the_persons_own_link_and_sends_nothing() -> None:
    listed = respx.get(f"{API}/v1/me/invitations").respond(
        json={
            "data": [
                {
                    "id": INVITATION,
                    "org_name": "Lab",
                    "accept_url": f"{APP}/invitations/{INVITATION}",
                }
            ],
            "has_more": False,
            "next_cursor": None,
        }
    )
    text = await mcp_tools_account.invitations(command="accept", invitation_id=INVITATION)
    assert listed.called
    assert f"{APP}/invitations/{INVITATION}" in text
    assert [call.request.method for call in respx.calls] == ["GET"]


@respx.mock
async def test_decline_sends_only_a_uuid_named_invitation() -> None:
    refused = await mcp_tools_account.invitations(command="decline", invitation_id="../../x")
    assert refused["error_code"] == "invalid_arguments"
    route = respx.post(f"{API}/v1/invitations/{INVITATION}/decline").respond(status_code=204)
    text = await mcp_tools_account.invitations(command="decline", invitation_id=INVITATION)
    assert route.called
    assert text == setup_text.DECLINED_TEXT
