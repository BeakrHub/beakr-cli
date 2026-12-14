"""Which commands the ``beakr`` entry point registers: the documented core.

The published command tree is the commands over the documented public contract
plus everything sign-in, hooks, install, ``doctor``, the Codex wrapper and the
MCP server need. Every other command module stays, unchanged and tested: it is
attached to :data:`beakr_cli.main.internal_app` (the full tree, for tests and
for re-exposing later) but not to :data:`beakr_cli.main.app`, the entry point.
They are not registered at all rather than hidden, so ``--help``, completion
and the parity matrix see only the core.

To expose a command again, add its path here; ``tests/test_cli_core_surface.py``
checks every path names a real command.
"""

from __future__ import annotations

import copy

import typer
from typer.main import get_command_name, solve_typer_info_defaults

#: Space-separated command paths of the published tree. A group is kept when
#: any path under it is.
CORE_COMMANDS: frozenset[str] = frozenset(
    {
        # The CLI itself
        "version",
        "update",
        "doctor",
        "install",
        "setup",
        "mcp",
        "codex",
        # Account and access
        "whoami",
        "auth login",
        "auth logout",
        "auth status",
        "auth whoami",
        "auth token",
        "auth set-org",
        "auth clear-org",
        "auth set-scope",
        "auth dev",
        "keys ls",
        "keys create",
        "keys revoke",
        "keys scopes",
        # Sessions: limit a shell or agent to the projects you choose.
        "session start",
        "session status",
        "session show",
        "session trail",
        "session ls",
        "session edit",
        "session end",
        "session forget",
        # Embedded mode: tokens your backend mints for its users
        "end-user-tokens mint",
        "end-user-tokens ls",
        "end-user-tokens revoke",
        "external-users ls",
        "external-users create",
        "external-users show",
        "external-users edit",
        "external-users rm",
        "labels ls",
        "labels create",
        "labels show",
        "labels edit",
        "labels rm",
        "labels members ls",
        "labels members add",
        "labels members rm",
        "labels projects ls",
        "labels projects add",
        "labels projects rm",
        # Organization and people
        "org show",
        "org service-accounts ls",
        "org service-accounts create",
        "org service-accounts disable",
        "org service-accounts key",
        # Project isolation: a person's own settings, never an MCP tool.
        "org isolation show",
        "org isolation set",
        "org read-trail show",
        "org read-trail set",
        "members ls",
        # Who used Beakr, where and how much (GET /v1/usage)
        "usage",
        "members role",
        "members rm",
        # Projects
        "init",
        "workspace projects",
        "projects ls",
        "projects create",
        "projects show",
        "projects archive",
        "projects rm",
        # A project's Knowledge: ready yet, what failed and why, retry it.
        "projects status",
        "projects retry",
        # When models refused the project's Knowledge work, and on which files.
        "projects refusals",
        # A project's Knowledge profile: what Knowledge should understand about it.
        "projects profile show",
        "projects profile set",
        "projects profile edit",
        "projects profile setup",
        "projects members ls",
        "projects members add",
        "projects members rm",
        "projects members invite",
        # A project's boundary (an owner or admin of the project, or an org admin).
        "projects boundary show",
        "projects boundary set",
        # Deprecated for one release: the guard is the boundary's content in now.
        "projects guard show",
        "projects guard set",
        # Files
        "upload",
        "files upload",
        "files ls",
        "files show",
        "files approve",
        "files download",
        "files rm",
        "files versions",
        "files edit",
        "documents search",
        "documents grep",
        "documents ls",
        "documents read",
        # Skills: browse every group, install, write, review, sync with local agents.
        "skills ls",
        "skills show",
        "skills download",
        "skills add",
        "skills install",
        "skills uninstall",
        "skills rm",
        "skills edit",
        "skills sync",
        "skills proposals",
        "skills approve",
        "skills dismiss",
        # Background jobs (indexing, imports, syncs)
        "jobs show",
        "jobs wait",
        # Knowledge
        "kb ls",
        "kb cat",
        "kb sections",
        "kb grep",
        "kb search",
        "kb sources",
        # The door's graph and lineage reads, which a read's own hints name.
        "kb hover",
        "kb links",
        "kb timeline",
        "kb provenance",
        "kb log",
        "kb entities",
        "kb agent-review show",
        "kb agent-review set",
        # Card types: the kinds of cards Knowledge writes for a project.
        "kb types ls",
        "kb types edit",
        "kb types reset",
        "kb types copy",
        "kb types promote",
        "kb types rename-fields",
        "kb types retype",
        "kb types settings",
        "kb types history",
        "kb types suggestions",
        "kb types dismiss-suggestion",
        "kb compiles ls",
        "kb compiles cancel",
        # Review flags: resolve what Knowledge flagged (draft options, apply one).
        "kb review ls",
        "kb review options",
        "kb review resolve",
        "kb rows",
        "kb query",
        "kb add-fact",
        "kb add-connection",
        "kb add-finding",
        "kb edit-rows",
        "kb research",
        "kb proposals ls",
        "kb proposals list",  # hidden alias of `ls`
        "kb proposals show",
        "kb proposals accept",
        "kb proposals dismiss",
        # Ask a person about review flags: a draft interview, never sent.
        "kb review interview",
        "kb propose create",
        "kb propose edit",
        "kb propose replace",
        "kb propose move",
        "kb propose archive",
        # Ask
        "research",
        "ask",
        "runs ls",
        "runs show",
        "runs cancel",
        # Interviews: send a link, read the result
        "interviews link create",
        "interviews link ls",
        "interviews link show",
        "interviews link send",
        "interviews link revoke",
        # Conversations, and the agent session hooks built on them
        "context",
        "compound",
        "conversations compound cancel",
        "conversations ls",
        "conversations show",
        "conversations search",
        "conversations import",
        "conversations rm",
        "hooks install",
        "hooks uninstall",
        "hooks status",
        "hooks capture",
        "hooks learning",
        # Integrations
        "integrations ls",
        "integrations connect",
        "integrations status",
        "integrations disconnect",
        "integrations rm",
        "integrations tools",
        "integrations call",
        # A project's sources: attach connected items, Knowledge on or off, sync.
        "sources ls",
        "sources attach",
        "sources edit",
        "sources rm",
        "sources sync",
        "sources status",
        "sources cancel-sync",
        "sources tracked",
        "sources import-status",
        "sources recompile",
        "sources preview",
        "sources keys",
    }
)


def _command_name(info: typer.models.CommandInfo) -> str:
    return info.name or get_command_name(info.callback.__name__)  # type: ignore[union-attr]


def _kept(path: str, keep: frozenset[str]) -> bool:
    return path in keep or any(entry.startswith(path + " ") for entry in keep)


def core_tree(
    full: typer.Typer, keep: frozenset[str] = CORE_COMMANDS, prefix: str = ""
) -> typer.Typer:
    """A copy of ``full`` holding only the commands in ``keep``.

    ``full`` and its sub-apps are left as they are (the copies get new command
    lists), so the full tree stays usable beside the published one.
    """
    tree = copy.copy(full)
    tree.registered_commands = [
        info for info in full.registered_commands if f"{prefix}{_command_name(info)}" in keep
    ]
    tree.registered_groups = []
    for group in full.registered_groups:
        name = solve_typer_info_defaults(group).name
        path = f"{prefix}{name}" if name else prefix.rstrip()
        if not _kept(path, keep):
            continue
        kept_group = copy.copy(group)
        kept_group.typer_instance = core_tree(
            group.typer_instance,  # type: ignore[arg-type]
            keep,
            f"{path} " if path else "",
        )
        tree.registered_groups.append(kept_group)
    return tree
