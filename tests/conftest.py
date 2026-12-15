"""Keep every test away from the developer's real credentials and agent config.

The CLI and SDK read ~/.beakr, the OS keychain, ~/.claude and ~/.codex. A test
that forgot to isolate one of them would read a real login (and could write
over it), so isolation is applied to every test rather than opted into.
"""

from __future__ import annotations

import os

import pytest

# Typer and Rich decide when they are imported whether to force colored, boxed
# output: they do on a CI runner (GITHUB_ACTIONS) or when FORCE_COLOR/PY_COLORS is
# set. Tests compare plain text, so a run on GitHub Actions failed on ANSI codes
# that a local run never sees. Cleared here, before any test imports the CLI.
for _name in ("GITHUB_ACTIONS", "FORCE_COLOR", "PY_COLORS", "TTY_COMPATIBLE"):
    os.environ.pop(_name, None)

_CREDENTIAL_ENV = (
    "BEAKR_API_KEY",
    "BEAKR_API_URL",
    "BEAKR_BASE_URL",
    "BEAKR_ORG_ID",
    "BEAKR_PROJECT_ID",
    "BEAKR_AGENT",
    "BEAKR_DEV_IDENTITY",
    "BEAKR_DEV_EMAIL",
    "BEAKR_DEV_IDENTITY_NAME",
    "BEAKR_DEV_DISPLAY_NAME",
    "BEAKR_SERVICE_ACCOUNT_FILE",
    # The session the X-Beakr-Session header names (beakr_cli.sdk.SESSION_ENV);
    # the agent running the tests sets its own.
    "BEAKR_SESSION",
    "CLAUDE_CODE_SESSION_ID",
    "CODEX_THREAD_ID",
    "CURSOR_CONVERSATION_ID",
    # The session project scope a shell is in (beakr_cli.scope_session.SESSION_ENV).
    "BEAKR_SCOPE_SESSION",
)


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    beakr_home = home / ".beakr"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("BEAKR_HOME", str(beakr_home))
    monkeypatch.setenv("BEAKR_NO_KEYRING", "1")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(home / ".claude"))
    monkeypatch.setenv("CODEX_HOME", str(home / ".codex"))
    for name in _CREDENTIAL_ENV:
        monkeypatch.delenv(name, raising=False)
    # Tests may run from inside a Claude Code hook; that marker would make
    # every hook command under test stand down.
    monkeypatch.delenv("BEAKR_HOOK_ACTIVE", raising=False)
    # A bound project in the checkout running the tests must not leak in.
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    return home


@pytest.fixture(autouse=True)
def writes_need_no_session(request, monkeypatch):
    """Run write commands without the session gate, unless a test asks for it.

    Every command that writes into a project runs in a session the person chose
    (beakr_cli/write_session.py), which costs a sessions request first. Tests
    across the suite mock only the write itself; tests of the gate are marked
    ``@pytest.mark.real_write_sessions``.
    """
    from beakr_cli import write_session

    monkeypatch.setattr(
        write_session, "ENABLED", bool(request.node.get_closest_marker("real_write_sessions"))
    )


@pytest.fixture(autouse=True)
def conversations_need_no_session(request, monkeypatch):
    """Commands in an agent conversation run as before, unless a test asks for its session.

    In an agent conversation (a test that sets ``CLAUDE_CODE_SESSION_ID``) the CLI
    asks the API once whether the organization locks sessions (auto_lock) and, if
    so, joins the conversation's session (beakr_cli/scope_session.py). Tests of it
    are marked ``@pytest.mark.real_conversation_sessions``.
    """
    from beakr_cli import scope_session

    monkeypatch.setattr(
        scope_session,
        "CONVERSATION_SESSIONS",
        bool(request.node.get_closest_marker("real_conversation_sessions")),
    )
    # A server that found its key holds no session remembers it process-wide.
    monkeypatch.setattr(scope_session, "_HOLDS_NO_SESSION", None)


@pytest.fixture(autouse=True)
def uploads_read_no_review_policy(request, monkeypatch):
    """Uploads say what they said before, unless a test asks for the policy read.

    An upload with Knowledge reads the project's agent review policy once
    (beakr_cli/upload_review.py) to tell a file that waits for a person; tests
    across the suite mock only the upload. Tests of it are marked
    ``@pytest.mark.real_upload_review``.
    """
    from beakr_cli import upload_review

    monkeypatch.setattr(
        upload_review, "ENABLED", bool(request.node.get_closest_marker("real_upload_review"))
    )


@pytest.fixture(autouse=True)
def no_browser(monkeypatch):
    """No test opens the person's browser (a proposal's confirm link); a test that checks
    the link was opened replaces this with its own."""
    monkeypatch.setattr("webbrowser.open", lambda url, *args, **kwargs: False)


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "real_project_refs: resolve --project slugs and names through the API"
    )
    config.addinivalue_line(
        "markers", "real_capabilities: let the MCP listing read the server's capabilities"
    )
    config.addinivalue_line(
        "markers", "real_app_url_report: ask the API for its web app URL (GET /v1/auth/config)"
    )
    config.addinivalue_line(
        "markers", "real_write_sessions: run write commands through the session gate"
    )
    config.addinivalue_line(
        "markers",
        "real_conversation_sessions: join an agent conversation's session (auto_lock)",
    )
    config.addinivalue_line(
        "markers", "real_upload_review: read the agent review policy after an upload"
    )


@pytest.fixture(autouse=True)
def app_url_not_reported(request, monkeypatch):
    """The API reports no web app URL unless a test asks for the real request.

    ``beakr_cli.app_url`` asks ``GET /v1/auth/config`` for ``app_url``; tests
    that build app links would otherwise send that request to their fake API
    host. Tests of the report itself are marked ``@pytest.mark.real_app_url_report``.
    """
    from beakr_cli import app_url

    monkeypatch.setattr(app_url, "_reported", {}, raising=False)
    if request.node.get_closest_marker("real_app_url_report"):
        return
    monkeypatch.setattr(app_url, "_reported_app_url", lambda base_url: None, raising=False)


@pytest.fixture(autouse=True)
def project_refs_are_ids(request, monkeypatch):
    """Treat every ``--project`` value (and an MCP tool's project id) as an id, unless a
    test asks for real resolution.

    Commands resolve a project slug or name to its id with one projects request
    (beakr_cli/project_ref.py), and the MCP tools check an id the same way
    (beakr_cli/mcp_tools_platform.py). Tests across the suite pass placeholder ids such
    as ``p1``, which would otherwise be looked up; tests of resolution itself
    are marked ``@pytest.mark.real_project_refs``.
    """
    if request.node.get_closest_marker("real_project_refs"):
        return
    from beakr_cli import mcp_tools_platform, project_ref

    monkeypatch.setattr(project_ref, "looks_like_id", lambda value: True)
    # The MCP tools check that a project id is one the caller reads (a projects
    # request); tests across the suite pass ids against a mocked API without
    # that route. A name is still resolved for real.
    resolve = mcp_tools_platform._project_id

    async def ids_pass(project: str) -> str:
        return project if project_ref._UUID.match(project.strip()) else await resolve(project)

    monkeypatch.setattr(mcp_tools_platform, "_project_id", ids_pass)
    monkeypatch.setattr(mcp_tools_platform, "_resolved_projects", {})


@pytest.fixture(autouse=True)
def capabilities_unread(request, monkeypatch):
    """List MCP tools without reading the server's OpenAPI document, unless a test asks.

    The stdio server's listing leaves out tools the installation does not
    serve, which costs a request for the public OpenAPI document
    (beakr_cli/tool_surface.py). Tests across the suite list tools against a
    mocked API with no such route; tests of the narrowing itself are marked
    ``@pytest.mark.real_capabilities``. The SDK's per-URL cache is cleared
    either way, so no test sees another's document.
    """
    from beakr_sdk.capabilities import forget_capabilities

    forget_capabilities()
    request.addfinalizer(forget_capabilities)
    from beakr_cli import updates

    monkeypatch.setattr(updates, "_deployments", {})
    if request.node.get_closest_marker("real_capabilities"):
        return
    from beakr_cli import tool_surface

    # `beakr version` and beakr_version ask the API's deployment (GET /v1/auth/config).
    monkeypatch.setattr(updates, "server_deployment", lambda: None)

    async def nothing_unserved(self, names):
        return set()

    monkeypatch.setattr(tool_surface.TieredMCPServer, "_unserved", nothing_unserved)
    # The read a served client's listing waits for in the background (B10).
    monkeypatch.setattr(tool_surface.TieredMCPServer, "_read_unserved", nothing_unserved)

    async def every_integration_readable(self):
        return set()

    # The credential's integrations check (Octant R6): the tool stays listed.
    monkeypatch.setattr(
        tool_surface.TieredMCPServer, "_read_credential_unlisted", every_integration_readable
    )


@pytest.fixture
def capture_consented(monkeypatch):
    """Treat every session's repository as having opted in to automatic capture.

    For tests about what capture sends (cursors, queues, orgs), whose
    transcripts name a placeholder cwd with no binding. The consent rule
    itself is tested against real bindings in tests/test_hook_capture_consent.py
    and tests/test_queued_capture_binding.py.
    """
    from beakr_cli import compounding
    from beakr_cli.commands import memory

    monkeypatch.setattr(compounding, "capture_enabled", lambda cwd: True)
    monkeypatch.setattr(memory, "capture_enabled", lambda cwd: True)
    # Their queued payloads are authorized as captured; the rule binding a
    # queued payload to its project, API and org is tested against real
    # bindings in tests/test_queued_capture_binding.py.
    monkeypatch.setattr(compounding, "_queued_capture_problem", lambda queued: None)


def pytest_addoption(parser):
    # tests/test_command_snapshots.py: rewrite golden files instead of comparing
    # (BEAKR_UPDATE_SNAPSHOTS=1 does the same).
    parser.addoption(
        "--update-snapshots",
        action="store_true",
        default=False,
        help="Rewrite tests/snapshots/*.txt from the current command output.",
    )
