"""Setting Beakr up from an agent: the guide and the plan, over unlisted routes.

The stdio ``setup`` and ``billing`` MCP tools read these; the hosted server's
tools read the same routes (beakr-engine ``setup_tools.py``, ``account_tools.py``).
"""

from __future__ import annotations

from typing import Any

from beakr_sdk._resource import M
from beakr_sdk._typing import returns
from beakr_sdk.resources._base import Resource

from beakr_cli._private_api._generated import operations as ops


class Setup(Resource[M]):
    @returns(ops.build_agent_get_setup_guide)
    def guide(self, *, client: str | None = None, purpose: str | None = None) -> Any:
        """``{version, published, client, text, standing_instructions}``.

        ``client`` (the app the agent runs in) tailors the standing-instructions step.
        """
        return self._run(
            ops.build_agent_get_setup_guide(client=client or None, purpose=purpose or None)
        )

    @returns(ops.build_organizations_set_active_org)
    def switch_org(self, org_id: str) -> Any:
        """Make ``org_id`` the person's active organization, as the web app's switcher does."""
        return self._run(ops.build_organizations_set_active_org(body={"org_id": org_id}))


class Billing(Resource[M]):
    @returns(ops.build_billing_get_billing_status)
    def status(self) -> Any:
        """The organization's plan and subscription, and its seats by type."""
        return self._run(ops.build_billing_get_billing_status())

    @returns(ops.build_billing_get_credits)
    def credits(self) -> Any:
        """The caller's credits: ``used``, ``limit`` and when they reset."""
        return self._run(ops.build_billing_get_credits())

    @returns(ops.build_billing_self_upgrade)
    def upgrade(self, *, annual: bool, success_url: str, cancel_url: str) -> Any:
        """A Stripe Checkout link for the caller's own Pro seat (``checkout_url``)."""
        body = {"annual": annual, "success_url": success_url, "cancel_url": cancel_url}
        return self._run(ops.build_billing_self_upgrade(body=body))

    @returns(ops.build_billing_create_portal)
    def portal(self) -> Any:
        """The caller's Stripe billing portal link (``portal_url``)."""
        return self._run(ops.build_billing_create_portal())
