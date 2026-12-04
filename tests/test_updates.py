"""Release awareness: the update check, install detection, and upgrade flow.

These exist because nothing used to tell a user they were behind. v0.2.1 on PyPI
could not start its MCP server once ``mcp`` 2.x shipped, and every copy of it
stayed broken silently because neither surface ever looked for a newer release.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
import respx
from typer.testing import CliRunner

from beakr_cli import config, updates
from beakr_cli.main import app


@pytest.fixture(autouse=True)
def isolated_config(tmp_path, monkeypatch):
    """Point ~/.beakr at a temp dir so the cache never touches the real one."""
    monkeypatch.setenv("BEAKR_HOME", str(tmp_path / ".beakr"))
    monkeypatch.delenv(updates.DISABLE_ENV, raising=False)
    monkeypatch.setattr(updates, "__version__", "0.3.0")
    return tmp_path


def _pypi(*versions: str, yanked: tuple[str, ...] = ()) -> dict:
    return {
        "releases": {
            v: [{"filename": f"beakr_cli-{v}.whl", "yanked": v in yanked}] for v in versions
        }
    }


def _write_cache(latest: str, age: timedelta) -> None:
    config.ensure_dir()
    checked_at = datetime.now(timezone.utc) - age
    (config.config_dir() / "update_check.json").write_text(
        json.dumps({"latest": latest, "checked_at": checked_at.isoformat()})
    )


# ---------------------------------------------------------------------------
# Version check
# ---------------------------------------------------------------------------


@respx.mock
def test_latest_version_skips_prereleases_and_fully_yanked_releases() -> None:
    respx.get(updates.PYPI_JSON_URL).mock(
        return_value=httpx.Response(
            200, json=_pypi("0.2.1", "0.3.0", "0.4.0", "0.5.0rc1", yanked=("0.4.0",))
        )
    )
    assert updates.fetch_latest_version(timeout=1) == "0.3.0"


@respx.mock
def test_newer_release_is_reported_and_cached() -> None:
    route = respx.get(updates.PYPI_JSON_URL).mock(
        return_value=httpx.Response(200, json=_pypi("0.3.0", "0.3.1"))
    )
    status = updates.get_update_status()
    assert status.latest == "0.3.1"
    assert status.update_available

    # A second check within the cache window must not hit the network again.
    assert updates.get_update_status().latest == "0.3.1"
    assert route.call_count == 1


@respx.mock
def test_fresh_cache_is_used_without_network() -> None:
    route = respx.get(updates.PYPI_JSON_URL).mock(return_value=httpx.Response(500))
    _write_cache("0.9.0", age=timedelta(hours=1))
    status = updates.get_update_status()
    assert status.latest == "0.9.0"
    assert route.call_count == 0


@respx.mock
def test_network_failure_falls_back_to_stale_cache() -> None:
    respx.get(updates.PYPI_JSON_URL).mock(side_effect=httpx.ConnectError("offline"))
    _write_cache("0.4.0", age=timedelta(days=3))
    status = updates.get_update_status()
    assert status.latest == "0.4.0"
    assert status.update_available


@respx.mock
def test_disabled_check_never_touches_network(monkeypatch) -> None:
    monkeypatch.setenv(updates.DISABLE_ENV, "1")
    route = respx.get(updates.PYPI_JSON_URL).mock(return_value=httpx.Response(200, json={}))
    status = updates.get_update_status(max_age=timedelta(0))
    assert status.latest is None
    assert not status.update_available
    assert route.call_count == 0


@respx.mock
def test_cached_latest_older_than_running_version_is_refetched() -> None:
    """Right after upgrading, a cache written by the old version must not be shown."""
    route = respx.get(updates.PYPI_JSON_URL).mock(
        return_value=httpx.Response(200, json=_pypi("0.2.1", "0.3.0"))
    )
    _write_cache("0.2.1", age=timedelta(minutes=5))
    status = updates.get_update_status()
    assert status.latest == "0.3.0"
    assert route.call_count == 1


@respx.mock
def test_stale_cdn_listing_older_than_running_version_is_not_cached() -> None:
    """PyPI's CDN can list the previous release for ~15 minutes after publishing.

    That answer was cached for a day and shown as "latest release: 0.2.1" on 0.3.0.
    """
    respx.get(updates.PYPI_JSON_URL).mock(
        return_value=httpx.Response(200, json=_pypi("0.2.0", "0.2.1"))
    )
    status = updates.get_update_status()
    assert status.latest is None
    assert not status.update_available
    assert not (config.config_dir() / "update_check.json").exists()


def test_running_ahead_of_pypi_is_not_an_update() -> None:
    assert not updates.UpdateStatus("0.3.0", "0.2.1", None).update_available


# ---------------------------------------------------------------------------
# Install detection
# ---------------------------------------------------------------------------

#: Receipts exactly as uv 0.11 writes them. The entrypoints block matters: its
#: ``install-path = ...`` made every PyPI install look like a local checkout when
#: detection searched the whole file for ``path =``, so `beakr update` refused to
#: upgrade any uv tool install in 0.3.0 and 0.3.1.
_ENTRYPOINTS = """entrypoints = [
    { name = "beakr", install-path = "/Users/u/.local/bin/beakr", from = "beakr-cli" },
]
"""
PYPI_RECEIPT = '[tool]\nrequirements = [{ name = "beakr-cli" }]\n' + _ENTRYPOINTS
PINNED_RECEIPT = (
    '[tool]\nrequirements = [{ name = "beakr-cli", specifier = "==0.3.0" }]\n' + _ENTRYPOINTS
)
RANGE_RECEIPT = (
    '[tool]\nrequirements = [{ name = "beakr-cli", specifier = ">=0.3" }]\n' + _ENTRYPOINTS
)
SOURCE_RECEIPT = (
    '[tool]\nrequirements = [{ name = "beakr-cli", directory = "/src/beakr-cli" }]\n'
    'constraints = [{ name = "mcp", specifier = "<2" }]\n' + _ENTRYPOINTS
)


def _uv_tool_env(tmp_path, monkeypatch, receipt: str) -> Path:
    tools = tmp_path / "uv" / "tools"
    env = tools / "beakr-cli"
    env.mkdir(parents=True)
    (env / "uv-receipt.toml").write_text(receipt)
    monkeypatch.setenv("UV_TOOL_DIR", str(tools))
    return env


@pytest.mark.parametrize("receipt", [PYPI_RECEIPT, RANGE_RECEIPT])
def test_detects_pypi_uv_tool_install(receipt, tmp_path, monkeypatch) -> None:
    info = updates.detect_install(_uv_tool_env(tmp_path, monkeypatch, receipt))
    assert info.method is updates.InstallMethod.uv_tool
    # --reinstall-package implies a refresh of the cached index; without one an
    # upgrade shortly after a release resolved the old version and still exited 0.
    assert info.upgrade_command == [
        "uv",
        "tool",
        "upgrade",
        "--reinstall-package",
        "beakr-cli",
        "beakr-cli",
    ]


def test_version_pinned_uv_tool_is_reported_not_upgraded(tmp_path, monkeypatch) -> None:
    """`uv tool upgrade` keeps a `==X` pin, so running it would upgrade nothing."""
    info = updates.detect_install(_uv_tool_env(tmp_path, monkeypatch, PINNED_RECEIPT))
    assert info.method is updates.InstallMethod.uv_tool_pinned
    assert info.upgrade_command is None
    assert f"uv tool install --force {updates.INSTALL_SOURCE}" in info.instructions


GIT_RECEIPT = (
    '[tool]\nrequirements = [{ name = "beakr-cli", git = '
    '"https://github.com/BeakrHub/beakr-cli" }]\n' + _ENTRYPOINTS
)


def test_github_install_is_pointed_at_the_pypi_release(tmp_path, monkeypatch) -> None:
    """A GitHub install is reported, not upgraded in place, and told how to switch
    to the release on PyPI. Until 0.4.0 was published, PyPI's newest (0.3.3) was
    older than the GitHub CLI and the hint named the GitHub source instead."""
    info = updates.detect_install(_uv_tool_env(tmp_path, monkeypatch, GIT_RECEIPT))
    assert info.method is updates.InstallMethod.uv_tool_source
    assert info.upgrade_command is None
    assert "uv tool install --force beakr-cli`" in info.instructions
    assert "git+" not in info.instructions


def test_local_checkout_uv_tool_is_never_upgraded_from_pypi(tmp_path, monkeypatch) -> None:
    """A developer's local build must not be silently replaced by the release."""
    info = updates.detect_install(_uv_tool_env(tmp_path, monkeypatch, SOURCE_RECEIPT))
    assert info.method is updates.InstallMethod.uv_tool_source
    assert info.upgrade_command is None


@pytest.mark.parametrize(
    ("prefix", "method", "can_upgrade"),
    [
        ("/home/u/.local/pipx/venvs/beakr-cli", updates.InstallMethod.pipx, True),
        ("/home/u/.cache/uv/archive-v0/abc123", updates.InstallMethod.uvx, False),
        ("/usr/local", updates.InstallMethod.other, False),
    ],
)
def test_detects_other_install_methods(prefix, method, can_upgrade, monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("UV_TOOL_DIR", str(tmp_path / "no-tools-here"))
    info = updates.detect_install(Path(prefix))
    assert info.method is method
    assert (info.upgrade_command is not None) is can_upgrade


def test_detects_pipx_with_a_custom_pipx_home(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("UV_TOOL_DIR", str(tmp_path / "no-tools-here"))
    monkeypatch.setenv("PIPX_HOME", str(tmp_path / "custom-home"))
    env = tmp_path / "custom-home" / "venvs" / "beakr-cli"
    env.mkdir(parents=True)
    info = updates.detect_install(env)
    assert info.method is updates.InstallMethod.pipx
    assert info.upgrade_command == ["pipx", "upgrade", "--pip-args=--no-cache-dir", "beakr-cli"]


def test_upgrade_without_a_safe_command_only_returns_instructions() -> None:
    info = updates.InstallInfo(updates.InstallMethod.uvx, None, "use uvx --refresh")
    result = updates.run_upgrade(info)
    assert not result.ok
    assert result.message == "use uvx --refresh"


def test_upgrade_refreshes_skills_through_the_new_binary(monkeypatch) -> None:
    """The refresh must run the upgraded `beakr`, not this process's stale code."""
    calls: list[list[str]] = []

    class Done:
        returncode = 0
        stdout = ""
        stderr = ""

    def fake_run(cmd, **_kwargs):
        calls.append(cmd)
        return Done()

    monkeypatch.setattr(updates.shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(updates.subprocess, "run", fake_run)
    info = updates.InstallInfo(updates.InstallMethod.uv_tool, ["uv", "tool", "upgrade", "x"], "")
    result = updates.run_upgrade(info)
    assert result.ok
    assert calls == [["uv", "tool", "upgrade", "x"], ["/bin/beakr", "install", "--refresh"]]


def test_upgrade_that_did_not_move_the_version_is_a_failure(monkeypatch) -> None:
    """A package manager exiting 0 is not an upgrade; skills must not be refreshed."""
    calls: list[list[str]] = []

    class Done:
        returncode = 0
        stdout = ""
        stderr = ""

    def fake_run(cmd, **_kwargs):
        calls.append(cmd)
        return Done()

    monkeypatch.setattr(updates.shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(updates.subprocess, "run", fake_run)
    monkeypatch.setattr(updates, "installed_version_on_path", lambda: "0.3.0")
    info = updates.InstallInfo(updates.InstallMethod.uv_tool, ["uv", "tool", "upgrade", "x"], "")
    result = updates.run_upgrade(info, expected_version="0.3.1")
    assert not result.ok
    assert "still 0.3.0" in result.message
    assert calls == [["uv", "tool", "upgrade", "x"]]


# ---------------------------------------------------------------------------
# Skill refresh
# ---------------------------------------------------------------------------


def test_refresh_only_touches_locations_that_already_have_the_skill(tmp_path, monkeypatch) -> None:
    from beakr_cli.commands import install

    claude_home = tmp_path / "claude"
    codex_home = tmp_path / "codex"
    stale_skill = claude_home / "skills" / "beakr"
    stale_skill.mkdir(parents=True)
    (stale_skill / "SKILL.md").write_text("stale kb_search instructions")
    codex_home.mkdir()  # Codex installed, but Beakr never wired into it.
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(claude_home))
    monkeypatch.setenv("CODEX_HOME", str(codex_home))
    monkeypatch.chdir(tmp_path)

    assets = tmp_path / "assets"
    (assets / "skills" / "beakr").mkdir(parents=True)
    (assets / "skills" / "beakr" / "SKILL.md").write_text("new knowledge_base instructions")
    (assets / "commands").mkdir()
    (assets / "commands" / "kb-search.md").write_text("new command")
    monkeypatch.setattr(install, "_assets_root", lambda: assets)

    assert install.refresh_installed_assets() == 1
    assert (stale_skill / "SKILL.md").read_text() == "new knowledge_base instructions"
    assert (claude_home / "commands" / "kb-search.md").read_text() == "new command"
    assert not (codex_home / "skills").exists()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def test_update_check_reports_how_to_upgrade(monkeypatch) -> None:
    monkeypatch.setattr(
        updates, "get_update_status", lambda **_: updates.UpdateStatus("0.3.0", "0.3.1", None)
    )
    monkeypatch.setattr(
        updates,
        "detect_install",
        lambda: updates.InstallInfo(updates.InstallMethod.pipx, ["pipx"], "Run pipx upgrade."),
    )
    result = CliRunner().invoke(app, ["update", "--check"])
    assert result.exit_code == 0
    assert "Latest: 0.3.1" in result.output
    assert "Run pipx upgrade." in result.output


def test_update_is_a_no_op_when_current(monkeypatch) -> None:
    monkeypatch.setattr(
        updates, "get_update_status", lambda **_: updates.UpdateStatus("0.3.0", "0.3.0", None)
    )

    def must_not_upgrade(_info):
        raise AssertionError("upgrade ran although no update was available")

    monkeypatch.setattr(updates, "run_upgrade", must_not_upgrade)
    result = CliRunner().invoke(app, ["update"])
    assert result.exit_code == 0
    assert "No update needed" in result.output


def test_update_refuses_installs_it_cannot_upgrade_safely(monkeypatch) -> None:
    monkeypatch.setattr(
        updates, "get_update_status", lambda **_: updates.UpdateStatus("0.3.0", "0.3.1", None)
    )
    monkeypatch.setattr(
        updates,
        "detect_install",
        lambda: updates.InstallInfo(updates.InstallMethod.uvx, None, "Use uvx --refresh."),
    )
    result = CliRunner().invoke(app, ["update"])
    assert result.exit_code == 1
    assert "Use uvx --refresh." in result.output


# ---------------------------------------------------------------------------
# MCP
# ---------------------------------------------------------------------------


def test_mcp_instructions_announce_a_cached_newer_release(monkeypatch) -> None:
    from beakr_cli import mcp_server

    monkeypatch.setattr(
        mcp_server,
        "get_update_status",
        lambda **_: updates.UpdateStatus("0.3.0", "0.4.0", None),
    )
    notice = mcp_server._update_notice()
    assert "0.4.0" in notice
    assert "update_beakr" in notice

    monkeypatch.setattr(
        mcp_server,
        "get_update_status",
        lambda **_: updates.UpdateStatus("0.3.0", "0.3.0", None),
    )
    assert mcp_server._update_notice() == ""


async def test_update_tool_does_nothing_when_current(monkeypatch) -> None:
    from beakr_cli import mcp_server

    monkeypatch.setattr(
        mcp_server,
        "get_update_status",
        lambda **_: updates.UpdateStatus("0.3.0", "0.3.0", None),
    )

    def must_not_upgrade(_info):
        raise AssertionError("upgrade ran although no update was available")

    monkeypatch.setattr(mcp_server, "run_upgrade", must_not_upgrade)
    assert "No update needed" in await mcp_server.update_beakr()


@respx.mock
def test_version_says_a_build_ahead_of_pypi_is_newer() -> None:
    """Root cause: a PyPI listing older than the running build was discarded the
    same way as a failed check, so `beakr version` on an unreleased build said
    "PyPI could not be checked" although PyPI answered."""
    respx.get(updates.PYPI_JSON_URL).mock(
        return_value=httpx.Response(200, json=_pypi("0.0.1", "0.0.2"))
    )
    result = CliRunner().invoke(app, ["version"])
    assert result.exit_code == 0, result.output
    assert "newer than the latest release (0.0.2)" in result.output
    assert "could not be checked" not in result.output
    assert not (config.config_dir() / "update_check.json").exists()


@respx.mock
def test_update_check_on_a_build_ahead_of_pypi_needs_no_update() -> None:
    """Regression: `beakr update --check` on a GitHub 0.4.0 install, with PyPI at
    0.3.3, said "PyPI was unreachable or is still publishing" and exited 1,
    although PyPI answered and there is nothing to update to (2026-10-25)."""
    respx.get(updates.PYPI_JSON_URL).mock(
        return_value=httpx.Response(200, json=_pypi("0.0.1", "0.0.2"))
    )
    result = CliRunner().invoke(app, ["update", "--check"])
    assert result.exit_code == 0, result.output
    said = " ".join(result.output.split())  # Rich wraps at the terminal width
    assert "No update needed" in said
    assert "newer than the latest release on PyPI (0.0.2)" in said
    assert "unreachable" not in said


# ---------------------------------------------------------------------------
# BEAKR_NO_UPDATE_CHECK (set by a self-hosted installation for its CLI)
# ---------------------------------------------------------------------------

# Root cause: on a self-hosted box, which sets BEAKR_NO_UPDATE_CHECK for the CLI
# it bundles, `beakr version` and beakr_version said "Latest release: unknown
# (PyPI could not be checked)" although PyPI was never asked. With the check off
# they say so instead, and claim nothing about the server: the variable alone
# does not make a box (anyone can set it), and no documented route says one is.


def _pypi_must_not_be_asked(monkeypatch) -> None:
    def no_pypi(timeout):
        raise AssertionError("PyPI was asked with the update check off")

    monkeypatch.setattr(updates, "fetch_latest_version", no_pypi)


def test_version_with_the_check_off_says_so_instead_of_pypi(monkeypatch) -> None:
    _pypi_must_not_be_asked(monkeypatch)
    monkeypatch.setenv(updates.DISABLE_ENV, "1")

    result = CliRunner().invoke(app, ["version"])
    as_json = CliRunner().invoke(app, ["version", "--json"])

    assert result.exit_code == 0, result.output
    lines = result.output.splitlines()
    assert lines[0].startswith("beakr-cli ")  # `beakr update` parses this line
    assert lines[1] == "Update checks are off (BEAKR_NO_UPDATE_CHECK is set)."
    assert "PyPI" not in result.output and "Latest release" not in result.output
    report = json.loads(as_json.output)
    assert report["update_check"] == "off" and "latest" not in report


def test_update_with_the_check_off_says_so_instead_of_pypi_unreachable(monkeypatch) -> None:
    _pypi_must_not_be_asked(monkeypatch)
    monkeypatch.setenv(updates.DISABLE_ENV, "1")

    result = CliRunner().invoke(app, ["update", "--check"])

    assert result.exit_code == 1
    assert "Update checks are off (BEAKR_NO_UPDATE_CHECK is set)." in result.output
    assert "unreachable" not in result.output


async def test_beakr_version_tool_with_the_check_off_says_so(monkeypatch) -> None:
    from beakr_cli import mcp_server

    _pypi_must_not_be_asked(monkeypatch)
    monkeypatch.setenv(updates.DISABLE_ENV, "1")

    def no_upgrade(*_args, **_kwargs):
        raise AssertionError("an upgrade ran with the update check off")

    monkeypatch.setattr(mcp_server, "run_upgrade", no_upgrade)

    text = await mcp_server.beakr_version()
    refused = await mcp_server.update_beakr()

    assert text.splitlines()[1] == "Update checks are off (BEAKR_NO_UPDATE_CHECK is set)."
    assert "PyPI" not in text and "Latest release" not in text
    assert refused == (
        "Update did not run: Update checks are off (BEAKR_NO_UPDATE_CHECK is set). "
        "Unset it to look for a newer release."
    )


# ---------------------------------------------------------------------------
# The CLI a self-hosted installation bundles (the server says deployment=self_hosted)
# ---------------------------------------------------------------------------

# The installation's own copy is upgraded with the installation, never from PyPI.
# Only the server's `deployment` on GET /v1/auth/config says it is self-hosted;
# a server that sends none (a 0.1.8 box) is unknown and gets the wording above.

_BOX = "https://box.test"
_BOX_LINE = (
    "bundled with this Beakr installation. It is upgraded with the installation: run "
    "`install-beakr.py --version <new version> upgrade` (see the Beakr guide, Upgrade)."
)


def _other_install() -> updates.InstallInfo:
    return updates.InstallInfo(updates.InstallMethod.other, None, "pip install --upgrade")


def test_version_on_a_self_hosted_installation_says_how_it_is_upgraded(monkeypatch) -> None:
    other = _other_install()
    monkeypatch.setattr(updates, "detect_install", lambda prefix=None: other)
    monkeypatch.setattr(updates, "server_deployment", lambda: "self_hosted")
    monkeypatch.setenv(updates.DISABLE_ENV, "1")
    _pypi_must_not_be_asked(monkeypatch)

    result = CliRunner().invoke(app, ["version"])
    as_json = CliRunner().invoke(app, ["version", "--json"])

    assert result.exit_code == 0, result.output
    lines = result.output.splitlines()
    assert lines[0].startswith("beakr-cli ")
    assert lines[1] == "B" + _BOX_LINE[1:]
    assert "PyPI" not in result.output and "Update checks are off" not in result.output
    report = json.loads(as_json.output)
    assert report["bundled_with_box"] is True and "latest" not in report


async def test_beakr_version_tool_on_a_self_hosted_installation(monkeypatch) -> None:
    from beakr_cli import mcp_server

    other = _other_install()
    monkeypatch.setattr(mcp_server, "detect_install", lambda: other)
    monkeypatch.setattr(updates, "server_deployment", lambda: "self_hosted")
    monkeypatch.setenv(updates.DISABLE_ENV, "1")

    def no_status(**_):
        raise AssertionError("PyPI was asked about a self-hosted installation's CLI")

    monkeypatch.setattr(mcp_server, "get_update_status", no_status)
    monkeypatch.setattr(mcp_server, "run_upgrade", no_status)

    text = await mcp_server.beakr_version()
    refused = await mcp_server.update_beakr()

    assert text == f"Installed: beakr-cli {mcp_server.__version__}, {_BOX_LINE}"
    assert (
        refused == f"Update did not run. Installed: beakr-cli {mcp_server.__version__}, {_BOX_LINE}"
    )


@pytest.mark.parametrize("deployment", ["hosted", None])
def test_a_hosted_or_unknown_deployment_is_not_a_box(monkeypatch, deployment) -> None:
    monkeypatch.setenv(updates.DISABLE_ENV, "1")
    monkeypatch.setattr(updates, "server_deployment", lambda: deployment)
    assert not updates.bundled_with_box(_other_install())


def test_a_uv_tool_copy_pointed_at_a_self_hosted_installation_checks_pypi(monkeypatch) -> None:
    uv = updates.InstallInfo(updates.InstallMethod.uv_tool, ["uv"], "Run `beakr update`.")
    monkeypatch.setenv(updates.DISABLE_ENV, "1")
    monkeypatch.setattr(updates, "server_deployment", lambda: "self_hosted")
    assert not updates.bundled_with_box(uv)


@pytest.mark.real_capabilities
@respx.mock
def test_the_deployment_is_read_from_the_auth_config_or_its_503(monkeypatch) -> None:
    monkeypatch.setenv("BEAKR_API_URL", _BOX)
    monkeypatch.setenv("BEAKR_API_KEY", "bk_test_key")
    config = respx.get(f"{_BOX}/v1/auth/config")

    # A box has no Clerk CLI client: the 503 names the deployment in its details.
    config.respond(
        503,
        json={
            "error": {
                "code": "cli_sign_in_unavailable",
                "message": "Browser sign-in is not configured on this server.",
                "details": {"app_url": "https://box.test:8443", "deployment": "self_hosted"},
            }
        },
    )
    assert updates.server_deployment() == "self_hosted"

    config.respond(json={"issuer": "https://clerk.test", "app_url": "x", "deployment": "hosted"})
    updates._deployments.clear()  # asked once per process: forget the first answer
    assert updates.server_deployment() == "hosted"

    # A server before the field (a 0.1.8 box) says nothing: unknown.
    config.respond(json={"issuer": "https://clerk.test", "app_url": "x"})
    updates._deployments.clear()
    assert updates.server_deployment() is None


# Review of #63: `beakr version` asked GET /v1/auth/config on every run, so a
# hosted pip user paid up to a 5 s request for wording that could not change.
# The server is asked only with BEAKR_NO_UPDATE_CHECK set, and once per process.


@respx.mock
def test_version_without_the_check_off_never_asks_the_server(monkeypatch) -> None:
    monkeypatch.setattr(updates, "detect_install", lambda prefix=None: _other_install())

    def must_not_ask():
        raise AssertionError("GET /v1/auth/config was asked with the update check on")

    monkeypatch.setattr(updates, "server_deployment", must_not_ask)
    respx.get(updates.PYPI_JSON_URL).mock(
        return_value=httpx.Response(200, json=_pypi("0.3.0", "0.3.1"))
    )

    result = CliRunner().invoke(app, ["version"])

    assert result.exit_code == 0, result.output
    assert "Update available: 0.3.1." in result.output


@pytest.mark.real_capabilities
@respx.mock
def test_the_deployment_is_asked_once_per_command(monkeypatch) -> None:
    monkeypatch.setenv("BEAKR_API_URL", _BOX)
    monkeypatch.setenv("BEAKR_API_KEY", "bk_test_key")
    monkeypatch.setenv(updates.DISABLE_ENV, "1")
    uv = updates.InstallInfo(updates.InstallMethod.uv_tool, ["uv"], "Run `beakr update`.")
    monkeypatch.setattr(updates, "detect_install", lambda prefix=None: uv)
    config = respx.get(f"{_BOX}/v1/auth/config").respond(
        json={"issuer": "https://clerk.test", "app_url": "x", "deployment": "self_hosted"}
    )

    result = CliRunner().invoke(app, ["update", "--check"])

    assert "install-beakr.py" in result.output
    assert config.call_count == 1
    assert updates.server_deployment() == "self_hosted"
    assert config.call_count == 1


# Review of the deployment marker: on a self-hosted installation, the check-off
# refusal said "Unset it to look for a newer release", sending the user to PyPI,
# which the installation does not install from. It names the installation's
# upgrade instead.


def test_update_with_the_check_off_on_a_self_hosted_server_names_its_upgrade(monkeypatch) -> None:
    uv = updates.InstallInfo(updates.InstallMethod.uv_tool, ["uv"], "Run `beakr update`.")
    monkeypatch.setattr(updates, "detect_install", lambda prefix=None: uv)
    monkeypatch.setattr(updates, "server_deployment", lambda: "self_hosted")
    monkeypatch.setenv(updates.DISABLE_ENV, "1")
    _pypi_must_not_be_asked(monkeypatch)

    result = CliRunner().invoke(app, ["update", "--check"])

    assert result.exit_code == 1
    text = " ".join(result.output.split())
    assert "Update checks are off (BEAKR_NO_UPDATE_CHECK is set)." in text
    assert "install-beakr.py --version <new version> upgrade" in text
    assert "Unset it" not in text


async def test_update_tool_with_the_check_off_on_a_self_hosted_server_names_its_upgrade(
    monkeypatch,
) -> None:
    from beakr_cli import mcp_server

    uv = updates.InstallInfo(updates.InstallMethod.uv_tool, ["uv"], "Run `beakr update`.")
    monkeypatch.setattr(mcp_server, "detect_install", lambda: uv)
    monkeypatch.setattr(updates, "server_deployment", lambda: "self_hosted")
    monkeypatch.setenv(updates.DISABLE_ENV, "1")
    _pypi_must_not_be_asked(monkeypatch)

    refused = await mcp_server.update_beakr()

    assert refused == (
        "Update did not run: Update checks are off (BEAKR_NO_UPDATE_CHECK is set). "
        f"{updates.BOX_INSTRUCTIONS}"
    )


# ---------------------------------------------------------------------------
# The CLI a full deployment's release ships (its version says +selfhosted.g<commit>)
# ---------------------------------------------------------------------------

# beakr-engine's build_clients.py stamps it. PyPI's beakr-cli is a different client
# (no sessions), so this build never asks PyPI and never upgrades from it, with or
# without BEAKR_NO_UPDATE_CHECK, whatever server it talks to.

_SELF_HOSTED_VERSION = "0.5.0+selfhosted.g0f97ab20ea42"


def test_a_self_hosted_build_never_asks_pypi_or_upgrades_from_it(monkeypatch) -> None:
    _pypi_must_not_be_asked(monkeypatch)
    monkeypatch.setattr(updates, "__version__", _SELF_HOSTED_VERSION)

    def no_upgrade(*_args, **_kwargs):
        raise AssertionError("a self-hosted build ran an upgrade from PyPI")

    monkeypatch.setattr(updates, "run_upgrade", no_upgrade)
    assert updates.self_hosted_build() and updates.check_disabled()
    assert updates.bundled_with_box(updates.detect_install())

    version = CliRunner().invoke(app, ["version"])
    update = CliRunner().invoke(app, ["update", "--force"])
    report = json.loads(CliRunner().invoke(app, ["version", "--json"]).output)

    assert version.exit_code == 0, version.output
    # Upgraded from the package index the installation serves, never from PyPI.
    assert "/pypi/simple" in version.output and "PyPI" in version.output
    assert "/clients/manifest.json" in version.output
    assert "beakr-release.py clients" not in version.output
    assert "install-beakr.py" not in version.output
    assert update.exit_code == 1 and "/pypi/simple" in update.output
    assert report["bundled_with_box"] is True
    assert report["instructions"] == updates.RELEASE_INSTRUCTIONS


async def test_the_mcp_tools_on_a_self_hosted_build_name_the_release(monkeypatch) -> None:
    from beakr_cli import mcp_server

    _pypi_must_not_be_asked(monkeypatch)
    monkeypatch.setattr(updates, "__version__", _SELF_HOSTED_VERSION)

    def no_upgrade(*_args, **_kwargs):
        raise AssertionError("a self-hosted build ran an upgrade from PyPI")

    monkeypatch.setattr(mcp_server, "run_upgrade", no_upgrade)

    text = await mcp_server.beakr_version()
    refused = await mcp_server.update_beakr()

    assert updates.RELEASE_INSTRUCTIONS in text
    assert refused.startswith("Update did not run.") and updates.RELEASE_INSTRUCTIONS in refused


def _stale_notice(monkeypatch, subcommand: str = "ask") -> str:
    """What the CLI's startup callback tells an interactive user before a command."""
    import io
    import sys
    from types import SimpleNamespace

    from rich.console import Console

    from beakr_cli import main, output

    class _Tty(io.StringIO):
        def isatty(self) -> bool:
            return True

    captured = io.StringIO()
    monkeypatch.setattr(sys, "stderr", _Tty())
    monkeypatch.setattr(output, "err_console", Console(file=captured, width=200))
    main._main(SimpleNamespace(invoked_subcommand=subcommand), show_version=False)
    return captured.getvalue()


def test_a_self_hosted_build_ignores_a_pypi_latest_a_public_cli_cached(monkeypatch) -> None:
    # Max hit it: a public CLI on the same machine cached PyPI's 0.5.0 in ~/.beakr,
    # and the self-hosted build printed "beakr-cli 0.5.0 is available ... Run
    # beakr update". PyPI's beakr-cli is a different client it is never upgraded to.
    _pypi_must_not_be_asked(monkeypatch)
    # (A newer one than this build's own, so it reads as an upgrade; this package is
    # 0.9.0 since the line took main's 0.9.0 for 1.0.9, which `beakr version` prints.)
    _write_cache("0.10.0", timedelta(minutes=5))
    monkeypatch.setattr(updates, "__version__", _SELF_HOSTED_VERSION)

    for status in (
        updates.get_update_status(),
        updates.get_update_status(allow_network=False),
        updates.get_update_status(max_age=timedelta(0)),
    ):
        assert status.latest is None and not status.update_available

    from beakr_cli import mcp_server
    from beakr_cli.commands.doctor import check_version

    assert _stale_notice(monkeypatch) == ""
    assert mcp_server._update_notice() == ""
    assert check_version()["status"] == "ok"
    version = CliRunner().invoke(app, ["version"])
    assert "0.10.0" not in version.output and "beakr update" not in version.output

    # The same cache still tells a public build it is behind.
    monkeypatch.setattr(updates, "__version__", "0.5.0")
    assert "0.10.0 is available" in _stale_notice(monkeypatch)


def test_a_public_build_still_checks_pypi(monkeypatch) -> None:
    monkeypatch.setattr(updates, "__version__", "0.4.0")
    assert not updates.self_hosted_build()
    assert not updates.check_disabled()
