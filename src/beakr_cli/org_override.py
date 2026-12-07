"""The organization override ``beakr auth set-org`` saves, bound to the API it was set for.

Organization ids differ per Beakr installation (production, sandbox, a
self-hosted API), but the override used to be one ``org_id`` in
``config.json`` that every request sent as ``X-Org-Id`` whatever API the
command talked to. An override set against one API broke every command against
another with ``Organization not found (unknown_organization)``, and
``beakr whoami`` printed it without noticing (2026-12-07: a production org id
saved on 2026-12-03, sent to sandbox).

The override is now saved with ``org_api_url``, the API it was set for. A
request sends it only to that API (compared by origin, as sign-ins are filed);
another API gets no ``X-Org-Id`` from it, so the person's active org there
applies, and the command says once on stderr which API the override belongs
to. ``BEAKR_ORG_ID`` always wins, as before.

An override an older CLI saved has no recorded API. It is still sent
everywhere, as before, until either the person sets it again or the API the CLI
uses changes (``beakr auth login --env``, ``auth dev``, setup): then it is bound
to the API it was being used with, the best evidence of where it belongs.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

from beakr_cli import config

ORG_KEY = "org_id"
#: The API the saved override was set for, a base URL without a trailing slash.
ORG_API_KEY = "org_api_url"
ENV_VAR = "BEAKR_ORG_ID"

#: The warnings already printed in this process, so a command (or the MCP
#: server, which runs for a whole agent session) says it once.
_warned: set[tuple[str, str | None, str]] = set()


def _origin(url: str) -> str:
    from beakr_sdk.credentials import normalize_origin

    return normalize_origin(url)


def _base_url(url: str) -> str:
    return str(url).strip().rstrip("/")


@dataclass(frozen=True)
class SavedOverride:
    """The ``beakr auth set-org`` override in ``config.json``."""

    org_id: str
    #: The API it was set for; None for one an older CLI saved without it.
    api_url: str | None

    @property
    def legacy(self) -> bool:
        return self.api_url is None

    def applies_to(self, base_url: str) -> bool:
        """Whether a request to ``base_url`` sends it (a legacy override goes everywhere)."""
        return self.api_url is None or _origin(self.api_url) == _origin(base_url)


def saved() -> SavedOverride | None:
    """The saved override, or None when ``beakr auth set-org`` never set one."""
    data = config.load()
    org_id = data.get(ORG_KEY)
    if not org_id:
        return None
    api_url = data.get(ORG_API_KEY)
    return SavedOverride(org_id=str(org_id), api_url=_base_url(api_url) if api_url else None)


def save(org_id: str, base_url: str) -> SavedOverride:
    """Save ``org_id`` as the override for ``base_url`` only."""
    data = config.load()
    data[ORG_KEY] = org_id
    data[ORG_API_KEY] = _base_url(base_url)
    config.save(data)
    return SavedOverride(org_id=org_id, api_url=data[ORG_API_KEY])


def clear() -> None:
    """Forget the saved override and the API it was set for."""
    data = config.load()
    if ORG_KEY in data or ORG_API_KEY in data:
        data.pop(ORG_KEY, None)
        data.pop(ORG_API_KEY, None)
        config.save(data)


def env_org() -> str | None:
    return os.environ.get(ENV_VAR) or None


def org_for(base_url: str, *, warn: bool = True) -> str | None:
    """The org a request to ``base_url`` sends as ``X-Org-Id``, or None for none.

    ``BEAKR_ORG_ID`` first; then the saved override when it was set for this
    API (or recorded none). An override for another API is not sent, and with
    ``warn`` the command says so once on stderr.
    """
    from_env = env_org()
    if from_env:
        return from_env
    override = saved()
    if override is None:
        return None
    if override.applies_to(base_url):
        return override.org_id
    if warn:
        _warn_once(override, base_url)
    return None


def _warn_once(override: SavedOverride, base_url: str) -> None:
    key = (override.org_id, override.api_url, _origin(base_url))
    if key in _warned:
        return
    _warned.add(key)
    from beakr_cli.output import err_console

    err_console.print(
        f"Warning: not sending the org override {override.org_id}: `beakr auth set-org` "
        f"saved it for {override.api_url}, and this command talks to {_base_url(base_url)}. "
        "Your active organization here applies instead. Run `beakr auth set-org <id>` to "
        "choose one for this API, or `beakr auth clear-org`.",
        markup=False,
        highlight=False,
        soft_wrap=True,
    )


def report(base_url: str) -> dict[str, Any]:
    """What ``auth status`` and ``whoami --json`` say about the override for ``base_url``.

    ``org_override`` is the org sent here (None when none is); ``org_override_source``
    is ``env`` or ``config``; ``saved_org_override`` is the saved one, with the API
    it was set for and whether it applies here, or None.
    """
    override = saved()
    from_env = env_org()
    applies = override is not None and override.applies_to(base_url)
    sent = from_env or (override.org_id if override and applies else None)
    source = "env" if from_env else ("config" if sent else None)
    return {
        "org_override": sent,
        "org_override_source": source,
        "saved_org_override": (
            {"org_id": override.org_id, "api_url": override.api_url, "applies": applies}
            if override is not None
            else None
        ),
    }


def describe(base_url: str) -> str | None:
    """One line about the override for ``base_url``, or None when there is none."""
    from_env = env_org()
    override = saved()
    if from_env:
        line = f"{from_env} (BEAKR_ORG_ID)"
        if override is not None and override.org_id != from_env:
            line += f"; saved override {override.org_id} {_where(override, base_url)}"
        return line
    if override is None:
        return None
    return f"{override.org_id} {_where(override, base_url)}"


def _where(override: SavedOverride, base_url: str) -> str:
    if override.api_url is None:
        return (
            "(saved without its API, so sent to every API; run `beakr auth set-org` "
            "again to bind it to this one)"
        )
    if override.applies_to(base_url):
        return f"(set for {override.api_url})"
    return f"(set for {override.api_url}; ignored here)"


def unknown_org_hint(base_url: str) -> str | None:
    """The fix for ``unknown_organization`` (404) from ``base_url``, naming the CLI's setting.

    None when the CLI sent no override of its own, so the refusal is not about one.
    """
    api = _base_url(base_url)
    from_env = env_org()
    if from_env:
        return (
            f"BEAKR_ORG_ID ({from_env}) names no organization on {api}. Unset it, or set it "
            "to an organization on this API."
        )
    override = saved()
    if override is None or not override.applies_to(base_url):
        return None
    if override.legacy:
        return (
            f"The org override {override.org_id} saved by `beakr auth set-org` (an older CLI "
            f"did not record its API) is probably from another environment than {api}. "
            "Run `beakr auth clear-org`, or `beakr auth set-org <id>` with an organization "
            "on this API."
        )
    return (
        f"The org override {override.org_id} saved by `beakr auth set-org` for {api} names "
        "no organization there. Run `beakr auth clear-org`, or `beakr auth set-org <id>` "
        "with the right organization."
    )


UNKNOWN_ORGANIZATION = "unknown_organization"


def hint_for_response(response: Any) -> str | None:
    """:func:`unknown_org_hint` for an ``unknown_organization`` refusal, from its request's API."""
    base_url = None
    try:
        url = response.request.url
        base_url = f"{url.scheme}://{url.netloc.decode('ascii')}"
    except (AttributeError, RuntimeError, UnicodeDecodeError):
        pass
    if base_url is None:
        from beakr_sdk.credentials import resolve_base_url

        base_url = resolve_base_url()
    return unknown_org_hint(base_url)


def save_api_url(new_url: str) -> SavedOverride | None:
    """Save ``api_url``, first binding a legacy override to the API it was used with.

    A legacy override was sent to the configured API (``api_url``, else
    production). When the configured API changes, it stays with that one
    instead of following the CLI to an API where its id means nothing. Returns
    the override when it was bound here, so the caller can say so.
    """
    from beakr_sdk.credentials import DEFAULT_BASE_URL

    data = config.load()
    previous = _base_url(data.get("api_url") or DEFAULT_BASE_URL)
    bound = None
    if data.get(ORG_KEY) and not data.get(ORG_API_KEY) and _origin(previous) != _origin(new_url):
        data[ORG_API_KEY] = previous
        bound = SavedOverride(org_id=str(data[ORG_KEY]), api_url=previous)
    data["api_url"] = new_url
    config.save(data)
    return bound


def bound_notice(override: SavedOverride) -> str:
    """The line saying a legacy override now stays with the API it was used with."""
    return (
        f"The org override {override.org_id} now applies only to {override.api_url}, the API "
        "it was used with. Run `beakr auth set-org <id>` to choose an organization for "
        "this API."
    )
