# beakr-cli

CLI and MCP server for [Beakr](https://thebeakr.com): your team's
Knowledge, projects, files and integrations, from a terminal, a script, or an agent.

The CLI and SDKs cover Beakr's documented API, which is deliberately small:
sign-in and keys, organization members and service accounts, projects, files,
Knowledge (read, write, proposals, research), agent runs, interviews,
conversations, integrations, and the embedded-mode pieces (external users,
labels, end-user tokens). Run `beakr --help` for the commands; `beakr api` has
one command per documented operation.

## CLI vs MCP — when to use which

Beakr ships both surfaces, and `beakr setup` installs both. They wrap the same backend.

- **CLI** (`beakr research`, `beakr kb …`) — for you, in a terminal or shell script.
- **MCP server** (`beakr mcp`) — for Claude Code and Codex. Starts automatically once registered; the assistant calls it through `research`, `knowledge_base`, and `knowledge_base_write`. You don't invoke it directly.

If you only want one, install both anyway — they don't conflict and the MCP server is a thin wrapper over the same API the CLI uses.

The MCP server covers Knowledge, research, documents, files, skills and conversations. Interviews, external users, labels and end-user tokens are in the CLI (`beakr interviews`, `beakr external-users`, `beakr labels`, `beakr end-user-tokens`) and the SDKs, not in the MCP server.

## One-line install

```bash
curl -fsSL https://raw.githubusercontent.com/BeakrHub/beakr-cli/main/install.sh | sh
```

(Once `install.thebeakr.com` is wired up, `curl -fsSL https://install.thebeakr.com | sh` will work too — same script, prettier URL.)

That's it. The script:

1. Installs [`uv`](https://github.com/astral-sh/uv) if missing (no system Python required — `uv` ships its own).
2. Installs the `beakr` CLI from PyPI (`uv tool install beakr-cli`), putting a real `beakr` binary on PATH at `~/.local/bin/beakr`.
3. Signs you in through the browser, or verifies `$BEAKR_API_KEY` and saves it to the keychain so Claude Code and Codex can use it.
4. Registers the Beakr MCP server in **Claude Code** (`claude mcp add` or `~/.claude.json`) and **Codex** (`~/.codex/config.toml`) — whichever it detects — pointing at the `beakr` that ran setup, with your API URL and `BEAKR_HOME` when they are not the defaults.
5. Copies the Beakr skill and `kb-*` slash commands into `~/.claude` and/or `~/.codex`.

Restart Claude Code or Codex once and the `beakr` MCP server appears under `/mcp`. You can also use the CLI directly: `beakr kb search "..."`, `beakr research "..."`, etc.

Pass flags through the pipe if you want non-interactive behavior:

```bash
# Skip the API key prompt (auth later with `beakr auth login`)
curl -fsSL https://raw.githubusercontent.com/BeakrHub/beakr-cli/main/install.sh | sh -s -- --no-auth

# Only wire Claude Code, force-overwrite anything that exists
curl -fsSL https://raw.githubusercontent.com/BeakrHub/beakr-cli/main/install.sh | sh -s -- --client claude --force
```

## Manual install

If you'd rather do it step-by-step:

```bash
# 1. Install the CLI globally with uv (or: pipx install beakr-cli)
uv tool install beakr-cli

# 2. Authenticate
beakr auth login

# 3. Wire it into your assistant(s) — auth + skills + MCP in one step
beakr setup

# Or pick parts:
beakr setup --no-mcp       # skills only (the old `beakr install`)
beakr setup --no-skills    # MCP registration only
beakr setup --client codex # only Codex
beakr setup --uninstall    # remove everything
```

The MCP registration uses the absolute path of the `beakr` binary that ran setup (not whichever `beakr` is first on PATH), so it works even when Claude Code or Codex is launched from a GUI without your shell PATH. A non-default API (`BEAKR_BASE_URL`, or the URL you signed in to) and `BEAKR_HOME` are written into the registration's `env`; the API key is not — it stays in the keychain, or `credentials` under `BEAKR_HOME`.

## Manual MCP registration (no CLI)

If you don't want the CLI at all and just want the MCP server entry:

**Claude Code** — add to `.mcp.json` in your project, or `~/.claude.json` for user scope:

```json
{
  "mcpServers": {
    "beakr": {
      "command": "uvx",
      "args": ["--from", "beakr-cli", "beakr", "mcp"],
      "env": { "BEAKR_API_KEY": "<your-key>" }
    }
  }
}
```

**Codex** — add to `~/.codex/config.toml`:

```toml
[mcp_servers.beakr]
command = "uvx"
args = ["--from", "beakr-cli", "beakr", "mcp"]
env = { BEAKR_API_KEY = "<your-key>" }
```

`uvx` fetches `beakr-cli` from PyPI on demand, so no global install is needed — but you also won't have the `beakr` CLI on your PATH. Add `"BEAKR_BASE_URL": "https://api-sandbox.thebeakr.com"` (or your self-hosted URL) to `env` to use an API other than production.

## Updating

```bash
beakr update           # upgrade to the latest release and refresh installed skills
beakr update --check   # only report whether a newer release exists
beakr version          # installed version, plus the latest release on PyPI
```

`beakr update` upgrades with the tool that installed it (`uv tool` or `pipx`) and then
re-copies the skill and slash commands wherever they are already installed, so they
match the new MCP tools. Restart Claude Code / Codex afterwards to load the new server.

You don't have to remember to check:

- Interactive CLI commands print a one-line notice when a newer release exists
  (checked against PyPI at most once a day, cached in `~/.beakr/update_check.json`).
- The MCP server tells the assistant when it is out of date, and exposes
  `beakr_version` and `update_beakr` tools so you can ask it to update Beakr.

Installs that cannot be upgraded safely in place are reported, not changed: a
`uv tool` install from a local checkout, `pip` inside another environment, or `uvx`
(which reuses a cached copy; use `uvx --refresh --from beakr-cli beakr mcp`
to always run the newest version). Set `BEAKR_NO_UPDATE_CHECK=1` to turn the check off.

## Shell completion

Tab completion covers every command, subcommand and option (including the
generated `beakr api` commands) in bash, zsh, fish and PowerShell.

```bash
beakr --install-completion   # detect your shell, install completion, then restart the shell
beakr --show-completion      # print the script for your current shell instead
```

`--install-completion` writes to:

| Shell | Script | Loaded by |
|-------|--------|-----------|
| bash | `~/.bash_completions/beakr.sh` | a `source` line appended to `~/.bashrc` |
| zsh | `~/.zfunc/_beakr` | `fpath+=~/.zfunc; autoload -Uz compinit; compinit` appended to `~/.zshrc` |
| fish | `~/.config/fish/completions/beakr.fish` | fish, automatically |
| PowerShell | your PowerShell profile | the profile |

To generate the script for a specific shell (dotfiles, a Dockerfile, a shell other
than the one you are in), set `_BEAKR_COMPLETE` to `source_<shell>`:

```bash
_BEAKR_COMPLETE=source_zsh  beakr > ~/.zfunc/_beakr
_BEAKR_COMPLETE=source_bash beakr > ~/.bash_completions/beakr.sh   # bash 4.4+
_BEAKR_COMPLETE=source_fish beakr > ~/.config/fish/completions/beakr.fish
```

The scripts call `beakr` to compute matches, so `beakr` must be on your `PATH`
(a `uvx`-only setup has no completion). Deprecated command aliases are not offered.

## Quick start

Install, sign in, bind a project, upload, ask, read a card:

```bash
uv tool install beakr-cli          # or the one-line installer above
beakr auth login                   # browser sign-in; works with SSO and MFA
beakr init --create "Research"     # bind this directory to a new project
beakr upload docs/ notes.pdf       # folders keep their structure
beakr research "what did we decide about the launch date?"   # quick; --deep for the full researcher
beakr kb sections "launch date"    # find the card
beakr kb cat "Launch Plan"
```

`beakr init` writes `.beakr/project.json`; inside that directory every command
that takes `--project` uses it by default. `--project` (also `-P`, and `--scope`,
the word the MCP tools use) takes a project id, slug or exact name. Project
resolution order: the flag, `BEAKR_PROJECT_ID`, the nearest
`.beakr/project.json`, then the default set by `beakr auth set-scope`.
When the MCP server starts inside a bound directory or with `BEAKR_PROJECT_ID`
set, the tools that read that project by default (`documents`, `research`,
`wiki_stats`, `wiki_graph`) are listed without their `project` parameter, so
an agent works in the pinned project instead of guessing a name.

At a terminal, results are tables and text. When stdout is not a terminal (an
agent or a script), each object is one tab-separated line -- its id, its name,
then a few `key=value` fields -- followed by a `next:` line naming the command
to run next when there is one (`beakr jobs wait ...` after an upload). Every
command takes `--json` for the full objects; `BEAKR_OUTPUT=json|compact|human`
forces one format. No command prompts when stdin is not a terminal. Exit codes
are stable:

| Code | Meaning |
|------|---------|
| 0 | ok |
| 1 | error |
| 2 | usage (bad flags, a confirmation needed without `--yes`, or picked session lists that break a project boundary: `session_selection_invalid`) |
| 3 | not signed in, the credential lacks a scope, or the session may not write the project (`session_write_scope`, `session_locked_to_project`, `session_read_only`, `cross_project_write_refused`, `project_content_locked`), or a request held before entering a locked project (`session_lock_confirm`) |
| 4 | not found |
| 5 | conflict |
| 6 | a person must do it: the project requires a person to accept proposals, commit Knowledge or approve an agent's upload (`person_review_required`), or the person has not yet chosen the projects of the session a write waited for (`session_needs_selection`) |

An API URL that answers with an HTML page instead of the Beakr API (the web
app, a typo, a proxy) is reported by the address that answered and the page's
title, never by printing the page, with where the API URL comes from
(`--api-url`, `BEAKR_BASE_URL`, the URL `beakr auth login` saved); `beakr
doctor` fails its `api` check on such a page.

## Signing in and API keys

```bash
beakr auth login                    # opens your browser to sign in
beakr auth login --no-browser       # print the sign-in link instead of opening it
beakr auth login --device           # a one-time code to approve from another device
echo "$KEY" | beakr auth login --with-api-key   # scripts and CI (or a hidden prompt at a terminal)
beakr auth status                   # which credential is active and when it expires
beakr auth token                    # print the current access token (refreshed if needed)
beakr whoami
beakr auth logout                   # revokes the sign-in at its issuer, then forgets it
```

Signing in stores a short-lived access token and a refresh token
in the OS keychain (falling back to `~/.beakr/credentials`, mode 0600). The CLI,
the MCP server and the SDK refresh it automatically, one process at a time under
a lock, because refreshing rotates the pair. `beakr auth token --json` prints the
access token (never the refresh token) for the current API, or the one named by
`--api-url`, refreshing it first when it is about to expire; the TypeScript SDK
uses it to reach a keychain sign-in and to refresh one without taking that lock
itself. The TypeScript SDK runs the first `beakr` on your `PATH` for that; when
another `beakr` comes first (a self-hosted evaluation's client, an older
install), set `BEAKR_CLI_PATH` to the one you signed in with, for example
`BEAKR_CLI_PATH=~/.local/bin/beakr`.

The API names the sign-in issuer, the CLI's OAuth client and the Beakr scopes
to ask for (`GET /v1/auth/config`; Clerk for Beakr's hosted API). `beakr auth
login` runs the OAuth authorization-code flow with PKCE in your browser: it
listens once on `127.0.0.1` on a free port, opens the issuer's sign-in page, and
takes the code from the redirect to `http://127.0.0.1:<port>/callback`, refusing
a redirect whose `state` is not its own. `--no-browser` prints the link for you
to open on the same machine. `--device` uses the issuer's device grant (a
one-time code you confirm from any browser); when the issuer does not offer it,
the command says so and points to `--with-api-key`. The token carries only the Beakr
scopes it was granted; if `beakr doctor` reports a missing scope, sign in again.
`beakr auth logout` revokes the refresh token at the issuer, then removes the
local sign-in. Sign-ins saved by CLI versions before this one used Beakr's own
device flow, which the API no longer serves: sign in again.

API keys can be limited to scopes and projects and expire (90 days by default).
They are created in the web app, from a signed-in browser session: the API
refuses key creation from an API key or a CLI sign-in token, so a leaked token
cannot mint itself a long-lived key. `beakr keys create` opens that page; with
`--scope`, `--project`, `--expires-in` or `--name` the form opens filled in, and
you review it and press Create there.

```bash
beakr keys create                   # opens <app>/settings?tab=api-keys
beakr keys create --name CI --scope kb:read --project Platform --expires-in 30d
beakr keys scopes                   # what each scope allows
beakr keys ls
beakr keys revoke <key-id>
```

Scopes used by the documented API: `kb:read`, `kb:write`, `projects:read`,
`projects:admin`, `members:admin`, `uploads:write`, `integrations:read`,
`integrations:admin`, `conversations:read`, `conversations:write`, `agent:run`,
`interviews:read` and `interviews:write` (`beakr keys scopes` lists every scope a
key can carry). A call outside a key's scopes exits 3 and names the missing scope.

## Org, projects and files

```bash
beakr projects ls | create NAME | show ID | archive ID | rm ID
beakr projects status -P ID | retry -P ID [--file FILE_ID]   # Knowledge: ready? what failed?
beakr projects profile setup -P ID | show -P ID | set -P ID ... | edit -P ID # what Knowledge should understand
beakr projects members ls ID | add ID USER_ID | invite ID EMAIL | rm ID TYPE PRINCIPAL_ID
beakr members ls | role USER_ID admin | rm USER_ID
beakr upload report.pdf data/ --project <id> --folder <folder-id>
beakr files upload a.pdf b.pdf data/ --project <id>       # the same command, beside files ls
beakr files ls --search budget | show ID | download ID --out ./ | rm ID
beakr integrations ls | connect PROVIDER | status ID | rm ID
beakr integrations tools --provider slack           # what your connected integrations can answer
beakr integrations call slack_search --arg query="assay handover"
beakr sources ls -P ID | attach LINK -P ID | edit SRC | rm SRC | sync SRC | status SRC
beakr doctor                                        # auth, scopes, API, MCP, hooks, version
```

### Attach connected items to a project

A project's sources are the connected items it reads: a Google Drive folder or
file, a Slack channel, a Notion page or database, or everything one connection
can see. Connect the account first (`beakr integrations connect notion`), then
attach items by their link; `--knowledge` builds Knowledge from it and `--sync`
starts pulling it at once.

```bash
beakr sources attach https://www.notion.so/acme/Assay-Handbook-0123...cdef -P Basel --knowledge --sync
beakr sources attach https://drive.google.com/drive/folders/1AbC... -P Basel --knowledge
beakr sources attach https://acme.slack.com/archives/C01ABCDEF -P Basel --name "#assays"
beakr sources attach C01ABCDEF --provider slack --type channel --name "#assays" -P Basel
beakr sources attach --provider drive --scope-mode all -P Basel   # everything it reads, named "All Google Drive"
beakr sources ls -P Basel                    # ids, Knowledge on/off, last sync, Notion rows matched
beakr sources edit SRC -P Basel --no-knowledge | --auto-sync | --mode all | --clear-query
beakr sources preview SRC -P Basel --jql 'status = Done'      # count + examples; saves nothing
beakr sources sync SRC -P Basel && beakr sources status SRC -P Basel
beakr sources rm SRC -P Basel --yes          # Knowledge already built from it stays
```

A link gives the provider, the item's id and, where it says, its type: Notion's
32-character id ending the path (a `v=` view means a database; a `p=` page open
in peek view is the item; whether any other Notion link is a page or a database,
and its title, are looked up on your connection, and without an answer the link
reads as a page, so pass `--type database`), Drive's `/folders/<id>` and `/file/d/<id>` (an
`?id=` link needs `--type file|folder`), Slack's `/archives/<channel>`. Without a
link, pass the id with `--provider`, `--type` and `--name`. When you have one
connection for the provider it is used; with several, `attach` lists them and
asks for `--connector ID`.

A source's integration rules narrow what a sync takes, on `attach` and `edit`:
`--query` is provider-native JSON with exactly one key, the provider's own:
`notion_filter` or `notion_view` (a Notion database), `notion_page` (a Notion
page: a `default` filter for its databases and, under `databases`, a
`notion_filter`, `notion_view` or `{"exclude": true}` for each database id),
`drive_q` (Google Drive),
`gmail_q`, `outlook_filter` or `outlook_search`, `jql` (Jira), `cql`
(Confluence), `linear_filter`, `github_q`, and the structured `slack_filter`,
`teams_filter`, `files_filter`, `calendar_filter` and `granola_filter`.
`beakr sources keys [--provider jira]` lists them, from the engine, with an
example each, and a key the source's provider does not take is refused before
anything is sent. `--drive-q`, `--gmail-q`, `--jql`, `--cql` and `--github-q`
are shorthands (`--jql 'status = Done'` is `--query '{"jql": "status = Done"}'`).
Attaching a Notion link that opened a saved view (`?v=`)
prints the `--query` that pulls only that view's rows. `--mode agent` lets
Beakr's source picker choose within scope (the default) and `--mode all` takes
every item in scope; on a Notion item source it is stored but not used: the
rule decides and everything under the item that passes it comes in (the CLI says
so if given). `--guidance` is plain-language instructions that the source
picker and the Knowledge compiler both read (at most 2,000 characters). `edit`
clears the query and the guidance with `--clear-query` and `--clear-guidance`;
the mode can be changed but not cleared. They are sent only when given; the
engine refuses a rule that does not fit the source (422, with its reason, and
nothing is saved). After a change to the query or mode, `edit` counts what the
saved rules match and warns when nothing would come in: no item matches, every
database under a Notion page is left out, or the provider rejects the query
(`--no-check` skips the count). Piped, the count is a `matching=N` field on the source's line. Attaching an item the project already has exits 5 and names the existing source to `edit`.

`beakr sources preview SRC` counts what a source would pull under its saved
query, or under a candidate (`--query`, a shorthand, or `--no-query`), by the
connector's own fetch, and saves nothing: the count ("at least N" when the
preview stopped early), up to 10 matching items (with when each last changed), a count for each database
under a Notion page (or why a rule left it out), and the provider's reason when it rejects the query (exit
1: a rejected query cannot sync). `beakr sources attach ... --preview` (or
`--dry-run`) does the same for an item before attaching it, and attaches
nothing.

```bash
beakr sources attach https://www.notion.so/acme/Runs-0123...cdef?v=4567... -P Basel --knowledge \
  --query '{"notion_filter": {"property": "Status", "select": {"equals": "Final"}}}' \
  --guidance "Record each run's instrument and outcome."
beakr sources edit SRC -P Basel --query '{"notion_view": "4567..."}'
beakr sources edit SRC -P Basel --query '{"drive_q": "mimeType = '\''application/pdf'\''"}'
```

Where a project requires a person to approve what agents bring into Knowledge,
attaching, changing and syncing a source with an agent's credential are refused
(exit 6, `person_review_required`): run the command yourself, outside the agent
session, or attach it in the web app. These routes are served to API keys but
not yet in the documented API contract.

### Tell Knowledge what a project is about

A project's Knowledge profile steers how its files are compiled. Its most
important part is the entity types: the kinds of things Knowledge builds pages
for (batches, deviations, CAPAs, suppliers). It also holds what the project is
for and the people, organizations and topics that matter. Knowledge reads it
when it next compiles files. Only the project's owners may change it.

Set it up with Beakr's agent, in a conversation in your terminal. The agent
settles the entity types first (what one instance is, examples, key attributes,
how they relate), then the rest, and saves the profile as it goes:

```bash
beakr projects profile setup -P Basel
```

An empty line or `/done` ends it. Without a terminal (a script or an agent) it
runs one turn and prints how to reply: `--thread THREAD -m "..."`, with
`--answer` when the agent asked a question.

Or write it yourself:

```bash
beakr projects profile set -P Basel \
  -t batch -t deviation -t capa -t supplier \
  --description "Batch records, deviations and CAPAs for the Basel site" \
  --person "Priya Natarajan:Batch owner" --goal "Track deviations to closure"
beakr projects profile set -P Basel --file profile.yaml   # the whole profile (JSON or YAML)
beakr projects profile edit -P Basel                      # as YAML in $EDITOR
beakr projects profile show -P Basel
```

### Change a project's card types

Card types are the kinds of cards Knowledge writes for a project. Each comes
from the project itself, from the organization, or is built in.

```bash
beakr kb types ls -P Basel                          # each type, its fields, and where it comes from
beakr kb types edit deviation -P Basel \
  --description "One departure from a batch record" \
  --field "Root cause" --field "CAPA" --required-field "Root cause"
beakr kb types edit deviation -P Basel --grain row  # a Facts row on the card it belongs to
beakr kb types edit supplier -P Basel --status deprecated   # turn a type off for this project
beakr kb types reset deviation -P Basel             # drop the project's copy; inherit again
beakr kb types edit deviation --org-wide --label "Deviation"  # the organization's type
beakr kb types copy deviation capa --from Basel --to Lyon   # Lyon gets its own copies
beakr kb types promote deviation -P Basel            # every project without a copy inherits it
beakr kb types rename-fields deviation -P Basel --rename "Cause=Root cause"   # preview
beakr kb types rename-fields deviation -P Basel --rename "Cause=Root cause" --apply
beakr kb types retype deviation -P Basel --to incident [--apply]
beakr kb types ls -P Basel --counts                  # live cards a type, and the setting in force
beakr kb types settings -P Basel                     # where its types come from; who may change them
beakr kb types settings -P Basel --inherit own [--keep-types-in-use] [--apply]
beakr kb types settings -P Basel --no-beakr-may-add --apply
beakr kb types history -P Basel [--key deviation] | --org-wide
beakr kb types suggestions -P Basel | dismiss-suggestion ID -P Basel
beakr projects create Lyon --card-types own --copy-types-from Basel
```

Changing a built-in or organization type from a project gives the project its
own copy and changes nothing elsewhere; `ls` marks it (`copy of built-in`,
`copy of organization type`) and `reset` removes it. `--field` and
`--required-field` together replace the type's field list: the `--field`
names in the order given, a `--required-field` marking the field of the same
name required or adding it after them. A project's owners change its types and
an organization's admins (`--org-wide`) the organization's. Cards already
written are not rewritten; later compiles use the new definition. `copy` and
`promote` print what was copied, replaced and skipped: a type the source does
not itself define is skipped, and so is one the destination already defines
unless `--replace`. `promote` needs an organization admin.

`rename-fields` and `retype` are the two commands that change the cards a
project already has. Without `--apply` they preview: they print the counts and
change nothing. With it, one run changes at most 500 cards and says how many
are left (run it again for the rest), names any rename the safety checks did
not accept and any card that was skipped, and says how to undo: the change
shows in the project's Activity, where a project owner can undo it.

`settings` shows a project's two card type settings: which types it is offered
(`--inherit organization`, the organization's and the built-in ones;
`builtin`, the built-in ones only; `own`, only the types it defines) and
whether Beakr itself may add and change them (`--beakr-may-add` /
`--no-beakr-may-add`). A change previews, listing each type the project would
stop being offered with its card count, and changes nothing unless given
`--apply`. Applying never changes or removes a card or a type: a dropped type
that still has cards gets a suggestion to move them, or with
`--keep-types-in-use` becomes one of the project's own types. `suggestions`
lists those, and the types Beakr was not allowed to add, with the command that
answers each. `history` lists every change made to the project's types
(`--org-wide`: the organization's), newest first.

Flags change only the fields they name (a repeated flag replaces that list) and
create the profile when the project has none; `--file` replaces the whole
profile and refuses unknown fields.

An organization can require a profile on every new project. Until it has one, the
project takes no files, connector sources or Knowledge: those commands exit 5
(`project_profile_required`) and print the `setup` and `set` commands for that
project.

### Know when Knowledge is ready

Uploaded files reach a project's Knowledge in the background after indexing.
Before asking questions that depend on new files, wait for it, see what failed,
and retry:

```bash
beakr upload docs/ -P Research --wait-knowledge     # index, then wait for Knowledge
#   Knowledge: 12 queued, 3 running, 0 failed
#   Knowledge: 0 queued, 0 running, 1 failed
#   Failed: docs/scan.pdf  processing_failed  The file could not be read, ...
#   exit 1 when an uploaded file failed to index or to reach Knowledge
beakr projects status -P Research                   # ready / queued / compiling, and failures
#   Knowledge: compiling (3 running, 12 queued)
#   Files: 120 files, 103 processed, 2 not sent or out of date
#   Failed (1):
#     docs/scan.pdf  processing_failed  The file could not be read, ...  (FILE_ID)
beakr projects retry -P Research                    # every failed file, or --file FILE_ID
beakr projects refusals Research --window 7d        # model refusals and fallbacks, by file
```

To stop paying for work still queued, cancel it. Compiles already running
finish, and what Knowledge wrote stays; a source's cancel also stops its running
sync, and a whole-project cancel every running sync in the project:

```bash
beakr kb compiles ls -P Research [--source SOURCE_ID | --file FILE_ID]   # queued, running, last cancel
beakr kb compiles cancel -P Research [--source SOURCE_ID | --file FILE_ID] [--yes]
```

`--wait-knowledge` waits until nothing in the project is queued or running
(`--timeout` seconds), so it also waits out other files compiling at the same
time; it reports failures only for the files it uploaded, and each uploaded
file's `knowledge_status` as `beakr files ls` prints it (`created` once it is
in Knowledge). A file whose compile saved only part of its changes reads
`incomplete` and exits 1, like a failure; `beakr projects retry` resumes it. A
retry is safe to repeat: files already queued or running are left alone. The MCP server's
`list_projects` names projects whose Knowledge is still building or has failed
files, so an agent knows when an answer may be incomplete.

Organization admins manage service accounts (non-human members that own scoped
keys, for CI and backends). Creating one and minting its keys need a browser
session (Organization settings > Developer > Service accounts); listing,
disabling and `show` work from the CLI:

```bash
beakr org show
beakr org service-accounts ls | create "CI bot" --role member | disable ID --yes
beakr org service-accounts key ID --scope kb:read --project <id>   # key shown once
```

### Building Beakr into your product

A backend signed in as a service account mints short-lived tokens for its own
users, limited to projects (or to an external user's memberships) and scopes:

```bash
beakr end-user-tokens mint --subject customer-42 --project <id> --scope kb:read --ttl 900
beakr end-user-tokens ls --subject customer-42
beakr end-user-tokens revoke TOKEN_ID
```

### Interviews

Send someone a link; Beakr runs the interview and you read the result or file
it into projects:

```bash
beakr interviews link create "Assay handover" --goal "How the binding assay is run" -q "Controls?"
beakr interviews link show LINK_ID
beakr interviews link send LINK_ID --project <id>
beakr interviews link ls | revoke LINK_ID
```

To ask someone about what Knowledge flagged for review, turn the open review
flags into one interview, one question per flag (every kind by default, up to
30). Without a person it is a draft to edit and send in Beakr at the printed
link; with `--for`, `--email` or `--user-id` it also gets that person's link,
printed once (Beakr sends nothing). Each answer comes back on its flag as a
suggestion, applied with `beakr kb review resolve`:

```bash
beakr kb review interview -P Research [--kinds contradiction,ambiguity | --flags ID,ID] [--title T]
beakr kb review interview -P Research --for "Dana Reyes" --email dana@example.com   # prints her link once
```

## Sessions: which projects a terminal writes

A session limits a shell or an agent to the projects you choose: which it may
read and which it may write (or, with project boundaries, it reads everything or
starts automatic; see below). You can change them while it runs (`beakr session
edit`, or the session's page in the web app), and an agent holding the session
can only drop projects, never add them.

```bash
eval "$(beakr session start --env)"   # a checkbox picker, then this shell is in the session
beakr session start --read A,B --write A   # picked without the picker, checked against boundaries
beakr session status                  # where it can still write, and why
beakr session show                    # what it may read and write, and its page
beakr session edit                    # change the projects (the picker, or --read/--write)
beakr session ls                      # your open sessions, agents' included
beakr session end                     # its token stops working at once
```

In the terminal picker, `r 1,3` toggles reading projects 1 and 3 and `w 2`
writing project 2 (which also reads it); `r all` / `w all` tick every project,
`r none` / `w none` clear the column, Enter accepts and `q` cancels. Without a
picker, `--read-all` reads every project and `--write-all` reads and writes
every project (`beakr session start --read-all --write Helios` reads them all and
writes one). `beakr mcp`'s in-chat form starts with "Read all projects" and
"Write all projects (also reads them)", then a Read and a Write box per project.

"All" means the projects you can see when you choose: they are saved as the
session's lists, so a project created later is not added (`beakr session edit
--read-all` again, or tick it on the session's page). A session names at most
200 projects; with more, choose up to 200 on the session's page.

If you end `beakr mcp`'s session (on its page in the web app), the server starts
a new one with no projects and asks again on the agent's next tool call, saying
"The previous Beakr session was ended; choose projects for a new one." Until
you choose, the new session reaches nothing; your remembered folder choice is
not reused for it. A session whose token only expired is renewed instead.

The `beakr session` commands always use your own credential, project names
included, so they work in a shell whose session has ended. Any other command
there says so (exit 1) rather than asking you to sign in:

```text
Error: This shell's session 7c1e2d3f-... has ended. To fix: Run `unset BEAKR_SCOPE_SESSION` to leave it, or `beakr session start` to begin a new one.
```

A project you can see that the session does not read is named as outside it,
with how to add it (`beakr session edit <id>` or the session's page).

On an installation with sessions, every command that writes into a project
runs in one, so one project's knowledge is not filed in another by mistake:
`upload` and `files upload|rm|approve`, `kb add-fact|add-connection|add-finding|edit-rows`,
`kb propose ...`, `kb proposals accept|dismiss`, `projects profile set|edit|setup`,
`projects retry`, `interviews link send`, `conversations import`, `compound`, and
the `beakr api` operations that write Knowledge or files. Reads stay
organization-wide and never ask. Organization and project administration
(`projects create|archive|rm`, members, labels, keys, sign-in), your own skill
library and the session commands themselves are not limited.

Which session a write runs in:

- `BEAKR_SCOPE_SESSION` (set by `beakr session start`) names one: that one.
- Else the session this terminal already chose, while it is open. "This
  terminal" is the agent session the command runs under (Claude Code, Codex
  and Cursor give theirs), else the terminal tab it runs in.
- Else the first write asks. At a terminal the picker opens, ticked with the
  choice you remembered for this folder (or the project the command names);
  press Enter to accept. Not at a terminal (an agent running the CLI), the
  command starts the session, prints its link for you to choose the projects
  in the web app, and waits up to 5 minutes. Either way the terminal keeps the
  session, so its next writes do not ask again until `beakr session end`.

```text
$ beakr kb add-fact "Compound X-17" --attribute ic50 --value "12 nM" --evidence assay-report.pdf -P Helios ...
`beakr kb add-fact` writes to a project, so it runs in a session: choose the projects this terminal may read and write (writing one also reads it).
(the checkbox picker)
Session 7c1e2d3f-...: writes Helios. This terminal reuses it for writes until `beakr session end 7c1e2d3f-...`. In another shell: export BEAKR_SCOPE_SESSION=7c1e2d3f-...
```

Not at a terminal, the link is printed and the command waits:

```text
`beakr kb add-fact` writes to a Beakr project, so it runs in a session, and the person has not chosen its projects yet. Ask them to choose which projects it may read and write at:
  https://beakr.example.com/sessions/7c1e2d3f-...
Waiting up to 5 minute(s) for the choice (session 7c1e2d3f-...)...
```

If nobody chooses in time it writes nothing and exits 6 with the link and the
session id; run it again once the projects are chosen (the terminal reuses the
session) or name it with `BEAKR_SCOPE_SESSION=<id>`. A write to a project the
session may not write is refused, naming the project, what the session may
write and how to add it (`beakr session edit <id>` or the session's page); it
exits 3. When the command names the project, nothing is sent first.

The session hooks (`beakr compound --hook`) never ask or wait. With a session
open (`BEAKR_SCOPE_SESSION`, or the one this terminal or agent session kept)
they capture only into a project it may write, and otherwise skip and say why
in `~/.beakr/hooks.log`. With no session open they capture into the folder's
bound project as before: you chose that project with `beakr init`.

Writes run with the session's token, so the API holds them to its write list.
A few routes take no session token (conversation imports and compounding, an
interview's Knowledge, the profile agent): for those the
CLI checks the project is one the session may write, then sends your own
credential. A file's approval (`beakr files approve`) is yours alone: after the
same check it sends your own key without `X-Beakr-Session`, so it is joined to no
session, and an agent's session never approves its own files. A service account (or any credential that is not a person),
a session token given as the credential, and an installation without sessions
run as before.

### Project boundaries: one session per agent conversation

Where the installation has agent sessions, `beakr mcp`, its subagents and every
`beakr` command the agent runs in the same Claude Code or Codex conversation
share one session: each joins it by the conversation's id
(`CLAUDE_CODE_SESSION_ID`, `CODEX_THREAD_ID`, or `BEAKR_SESSION` where the host
gives its MCP server none), so a Bash call or a subagent cannot step outside it.
`beakr session show`, `beakr session status` and `beakr session trail` (no
argument) find the conversation's session.

Each project has a **boundary** (where the organization has Project boundaries
turned on), and Beakr enforces two rules on every session:

- **Content out.** A project whose boundary is locked ("Touching it locks this
  session's writes to it") locks the session the first time the session reads
  or writes it: from then on it can write only to that project. After two such
  projects it is read-only. Reads keep working.
- **Content in.** A project that takes no content from other projects refuses
  writes from a session that has read another project; one whose owners approve
  holds those writes for them. A write that cites or copies a locked project's
  content into another project is refused, for agents and people alike.

A session works one of three ways:

```bash
beakr session start --read "Partner A,Chemistry" --write "Partner A"   # picked
beakr session start --read-everything   # every project you can read, locked ones included; writes nothing
beakr session start --automatic         # open: Beakr tracks what it touches (the default where allowed)
beakr session status                    # where it can still write, and why
```

A picked choice is checked against the projects' boundaries before the session
starts (`POST /v1/sessions/options`), and one that breaks a boundary is refused
with each reason, for example "Reading Partner A locks this session's writes to
Partner A, so it can't also write to Chemistry." An organization can make every
session pick (`session_mode: must_pick`); there `--automatic` is refused. The
session's one line comes back on start:

```text
Picked session: reads Partner A and Chemistry; writes Partner A.
```

Inside an agent conversation `beakr session start` declares that conversation's
own session instead, as `beakr mcp`'s `start_session` tool does, and only before
the session has read or written anything (`session_already_started` after). The
conversation's commands then run in it.

`beakr session status` (and `beakr mcp`'s `session_status` tool) says where the
session can still write and why:

```text
Automatic session. It read Partner A, which keeps its content in, so it can write only to Partner A. Start a new session to work in another project.
Read: Partner A.
Can write: Partner A.
Can't write Chemistry: This session read Partner A, so it can write only to Partner A.
Recent:
- Locked to Partner A by knowledge_base sections (scope Partner A).
```

`beakr projects ls`, `beakr projects show` and `beakr mcp`'s `list_projects`
show each project's boundary in plain words ("Boundary: Partner A: siloed.
Touching it locks this session's writes to it. ..."). A search that names no project skips
locked projects the session has not touched; name the project to search it.

The request that locks a session says so, in Beakr's words: `beakr mcp` puts
`Session: This session is now locked: it can write only to Partner A.` on the
tool result's first line, and a command prints it on stderr. Refusals keep the
API's message and code (`session_locked_to_project`, `session_read_only`,
`cross_project_write_refused`, `project_content_locked`,
`session_selection_invalid`, `session_already_started`), exit 3 for a refused
write.

Entering a locked project after the session has already worked in another one
cuts that work off, so the first such request is held (`session_lock_confirm`)
and nothing is read or written. At a terminal the command asks first:

```text
Enter Partner A? This session will only be able to write to Partner A. [y/N]
```

and on yes goes in. Without a terminal (a script, an agent's shell) it exits 3
with Beakr's warning and the command to repeat, `beakr --confirm-lock <project
id> <command>` (or `BEAKR_CONFIRM_LOCK=<project id>`). In `beakr mcp` the agent
repeats the held tool call with `confirm_lock="<project id>"`, as on the hosted
server. A session's first touch, a picked or read-everything session, and a
project the session already touched are never held.

Inside an agent conversation the `beakr session` commands read only that
conversation's own session (through its token), and a person's own acts that
could widen the agent's reach are refused: `beakr session edit`, `beakr session
end` of another session, `beakr org isolation set`, `beakr org read-trail set`,
`beakr projects boundary set`, `beakr projects guard set`, `beakr kb agent-review
set` and `beakr files approve`. Do those in the web app or a terminal outside the
conversation (`!` commands typed in Claude Code share the agent's environment, so
they are refused too). This relies on the conversation id in the environment: an
agent that clears those variables is not stopped by the CLI. The lock guards
against mistakes, not a determined agent.

```bash
beakr session show       # mode, the project it is locked to, read-only, the projects it touched
beakr session trail      # its reads, lock events and refusals, newest first (--limit, --cursor)
beakr kb proposals show PROPOSAL_ID --trail   # what the filing session read first, by project
```

A write the session may no longer make is refused by name before anything is
sent, with the fix that works where the command runs (exit 3). An agent
conversation's session is never started again once it ends or goes read-only, so
the fix is a new conversation; a terminal's session is ended with `beakr session
end <id>` and the next command starts a new one.

```text
Error: Session 7c1e2d3f-... is locked to Partner A: it can write only to Partner A, so it cannot write Chemistry; nothing was written. To fix: Start a new agent conversation ...
```

`session_status` with `trail=true` adds the session's own read trail. A write's
trail is read by a person, never by the agent: it can list other projects'
reads, so the API refuses it to a session token, and `session_status` with
`proposal_id` says to open it in the web app (Knowledge → the proposal → What it
read first) or run `beakr kb proposals show <id> --trail` from a terminal outside
any session. The read trail is kept where the organization turns it on
(`session_read_trail`). `session_scope` narrows only a picked session: an
automatic or read-everything one has no project list to drop from.

**Writes need a session** (`agent_writes_require_session`): a Knowledge or file
write made with an API key outside any session is refused (`session_required`,
exit 3). Run it from the agent conversation, or put the shell in a session with
`eval "$(beakr session start --env)"`. A write held for a project's owners is
staged as usual and shown as a result, not an error: "Held for approval by an
owner or admin of Leadership. ..." Only an owner or admin of that project can
accept it; auto-approve never does, and an agent's accept is refused
(`cross_project_owner_required`).

#### Changing the settings

An organization admin changes the organization's settings, and an owner or admin
of a project (or an organization admin) its boundary, acting as a person: signed
in to the web app, or with an API key they created with the `proposals:accept`
scope (`BEAKR_API_KEY`).

```bash
beakr org isolation show                 # each setting, and which parts are turned on (--json)
beakr org isolation set --session-mode must_pick --require-session
beakr org isolation set --default-boundary siloed     # what new projects start with
beakr org isolation set --minimum-out locked          # every project locked (the old auto-lock)
beakr org isolation set --no-minimum --yes            # only the options given are sent
beakr org read-trail show
beakr org read-trail set --days 30       # shorter: older reads are deleted within the hour
beakr projects boundary show "Partner A"
beakr projects boundary set "Partner A" --preset siloed      # internal, siloed or leadership
beakr projects boundary set Leadership --in owner_approves   # or --out locked|allowed, --in allowed|blocked
```

The presets are names only: **Internal** (allowed / allowed, the default),
**Partner project (siloed)** (content out locked, content in owner_approves) and
**Leadership** (allowed / owner_approves). A boundary below the organization's
minimum is refused with the minimum (`boundary_below_minimum`).

The auto-lock options are retired, and kept for one release with a deprecation
message: `--session-mode auto_lock` is sent as `--session-mode automatic
--minimum-out locked`, `--session-mode picker` as `must_pick`, `--guard
allow|hold|refuse` as `--default-in allowed|owner_approves|blocked` (each existing
project keeps its own), and `--count-search-results` is ignored (a search that
names no project never locks a session now). `beakr projects guard show|set`
still reads and sets a project's content in as a guard.

These commands always send your own credential and no `X-Beakr-Session`, never
a session's token, so a change is joined to no agent session. None of them is an
MCP tool: an agent must never loosen its own boundary. A change that loosens a
rule (a lower boundary, default or minimum, `automatic` instead of `must_pick`,
`--no-require-session`, a shorter read trail) asks first; without a terminal it
needs `--yes`. A part the installation has not turned on is refused before
anything is sent, naming the flag (exit 4: "Ask your operator to turn on Project
boundaries (cross_project_guard) on the Features page."), and so is a caller the
settings say may not change them (`can_change: false`, exit 3).

## Knowledge cards

Project-map cards hold Facts, Connections and dated Findings. Knowledge reads
four ways, and they combine: as a file system (`kb ls`, `kb cat`, `kb grep`), a
graph (links, hover, timeline), a database (`kb rows`) or by meaning (`kb
sections`). `kb rows` is every card's rows as one table; each row shows its
entity (card title), entity_type (page type), the field, the value (or to),
When and sources, and the header names the table. `--match exact|similar|meaning`
sets how `--attribute` finds a field. Without `--match`, a field with exactly
that name wins; when none has it, the default match also takes names holding
its words and the closest name by meaning (where the rows index is on).
`--view conflicts` lists one card stating different values for a field at the
same When; `--view fields` lists the field names. Writes stage a proposal
(or apply at once when your auto-approve is on):

```bash
beakr kb rows --table facts --entity "Stripe" --current-only
beakr kb rows --table facts --type matter --attribute "start date" --match similar
beakr kb rows --table facts --view conflicts
# where enabled: one SELECT over every card's rows, parsed (never run as SQL)
beakr kb query "SELECT value, COUNT(DISTINCT entity) AS cards FROM facts AS OF CURRENT_DATE WHERE entity_type = 'matter' AND field = 'Current status' GROUP BY value ORDER BY cards DESC"
beakr kb add-fact "Stripe" --attribute "contract renewal" --value "2027-01-31" \
    --evidence "{{doc:abc123}}" --rationale "From the signed order form"
beakr kb add-connection "Stripe" --relation "billing provider for" --to "Platform" \
    --evidence "{{doc:abc123}}" --rationale "..."
beakr kb add-finding "Stripe" --date 2026-10-01 --kind decision \
    --text "Stay on Stripe through 2027" --evidence "{{doc:abc123}}" --rationale "..."
# cite what was said in this conversation: {{conversation:LABEL}} with the words cited
beakr kb add-fact "Stripe" --attribute "account owner" --value "Ana Ruiz" \
    --cite-conversation call-with-ana --excerpt "Ana runs the Stripe account." \
    --source-title "Call with Ana" --rationale "Said on the call"
beakr kb edit-rows "Stripe" --table facts \
    --old-row '{"attribute": "tier", "value": "Basic"}' --row '{"attribute": "tier", "value": "Pro"}' \
    --rationale "Upgraded"
beakr kb proposals ls
beakr kb proposals show <proposal-id>   # prints its content hash
beakr kb proposals accept <proposal-id> --reviewed-hash <content-hash>
```

## Agents: context, session capture, skills

Hooks are for Beakr's hosted service; a self-hosted build does not install or run
them (see the self-hosted note under the MCP server's tools).

```bash
beakr hooks install                 # Claude Code: ~/.claude/settings.json
beakr hooks install --client codex  # Codex: a Beakr block in ~/.codex/AGENTS.md
beakr hooks status
beakr hooks uninstall
beakr hooks capture on              # this repository: allow automatic capture (off by default)
beakr hooks learning on             # this repository: let your typed sessions teach personal learning (off by default)
beakr codex                         # run Codex with fresh context; capture if allowed
```

Capture needs two opt-ins (spec step 8.1 item 3): installing the hooks is your
choice as a user, and `capture: true` in a repository's `.beakr/project.json`
is the project's. Set it with `beakr hooks capture on` (or `beakr init
--capture`) in a bound repository; `beakr hooks capture off` withdraws it and
drops that repository's queued retries. In a repository without it, the hooks
never upload or queue anything, and the session-start context says capture is
off. A deliberate `beakr compound --from-transcript` works either way.

Personal learning from captured sessions is a third, separate opt-in:
`learn_from_sessions: true` in `.beakr/project.json`, set by `beakr hooks
learning on` (or `beakr init --learning`), off by default and reset when the
directory is bound to another project. Each import tells Beakr whether a
person typed the session (`interactive`), and it says `true` only when the
project has this opt-in **and** the agent's own transcript classifies the
session as human: Claude Code `entrypoint: cli` with a typed prompt, or a
Codex session whose `source` is `cli` or `vscode`. Headless runs (`claude -p`
and the Agent SDK, `entrypoint: sdk-*`; `codex exec`; MCP-driven and subagent
sessions) and sessions without these markers are sent as `false`. The value
is decided when the session is captured and recorded on each queued retry; a
retry never sends it as more interactive, and withdrawing the opt-in sends
pending retries as `false`. `beakr conversations import` sends `false` unless
you pass `--interactive`, which is refused for a transcript recorded as
headless.
`beakr setup --uninstall` removes the hooks and the Codex block along with the
skills and MCP server.

For Claude Code this adds three hooks, merged into your existing settings
without touching other hooks (re-running is safe):

- **SessionStart** runs `beakr context --format claude_md --project auto --hook`
  and injects your org, project and personal context into the session, with a
  line saying whether session capture is on for this project.
- **Stop** runs `beakr compound --hook --client claude-code --background`. Stop
  fires after every turn, so capture is incremental: a per-session cursor in
  `~/.beakr/hooks_state.json` records what was sent, and only messages added
  since are imported (Beakr appends them to the same conversation). Queueing
  the conversation for compounding is throttled to once per 15 minutes per
  session.
- **SessionEnd** does the same with `--force`, so the last turns are always
  sent and compounded.

Imported conversations are private to you. Hooks never block or fail the
session: problems go to `~/.beakr/hooks.log`, and an import that fails (offline,
API down) is kept in `~/.beakr/hook_queue/` (at most 50 entries) and sent first
on the next run; `beakr doctor` reports the queue. Every process a hook starts
carries `BEAKR_HOOK_ACTIVE=1`, and a hook that sees it does nothing, so capture
cannot recurse.
Codex has no hooks, so `beakr codex` is its pre-session wrapper: it rewrites
the Beakr block in `~/.codex/AGENTS.md` with the bound project's current
context, runs `codex` with every argument passed through (and its exit code),
then imports the sessions written during the run if the repository allows
capture. The block ends with a line naming the repository and saying whether
capture is on for it, as Claude's SessionStart line does; it is computed from
local consent, so `beakr hooks capture on|off` and `beakr init` rewrite it at
once, and a refresh that cannot reach Beakr still rewrites it (and drops context
left from another project). A failed refresh or import is reported, never a
failed Codex run.
`beakr compound --from-codex-sessions` still imports finished sessions by hand. `beakr setup --hooks` installs hooks along with the MCP server and
skills (interactive setup asks; non-interactive setup skips them unless
`--hooks` is passed).

```bash
beakr context --question "billing migration" --format markdown
beakr compound --from-transcript ~/.claude/projects/.../session.jsonl --client claude-code
beakr conversations ls --client claude-code
beakr conversations search "pump calibration" --any   # your sessions and chats that answered it
```

The MCP server adds `context`, `skills`, `conversations_search` and
`import_conversation` beside `research`, `knowledge_base` and
`knowledge_base_write`. Card rows and writes are `knowledge_base` command
`rows` and `knowledge_base_write` actions `add_fact`, `add_connection`,
`add_finding` and `edit_rows`.

`integrations` is `beakr integrations tools|call` for an agent: it reads your
connected integrations (Slack, Drive, Gmail, Jira, Notion, Benchling...) with
the read-only tools Beakr's own agent uses, under the same rules as the API
(the `integrations:read` scope, your own connections, a project-restricted
key's attached integrations, each connection's default scope; tools that
change data are refused). `command: "list"` names the tools you can call and
their options, a page at a time; `command: "describe"` with `tool` gives one
tool's description and input schema; `command: "call"` with `tool` runs it,
with its options in `arguments` and `connector_id` when a service is connected
twice. A call answers the tool's text and a Sources list whose `source_ref` a
Knowledge write accepts as a citation. The hosted MCP server has the same tool.

An agent can also set a project up, with the person's agreement. These tools
are this server's own (the hosted MCP server has none of them):

- `create_project` (`name`, `description`, `card_types`) creates a project. In a
  session the project joins the projects the session may read and write. If
  the organization requires a Knowledge profile, the answer says so.
  `card_types` (`inherit`, `agent_may_change`, `copy_types_from`) chooses where
  its card types come from; `inherit: "own"` needs `copy_types_from`.
- `set_project_profile` (`project`, `entity_types`, `goals`, `focus_areas`,
  `description`, `industry`, `extraction_guidance`, `core_people`,
  `core_organizations`, `core_topics`) writes the project's Knowledge
  profile, the non-interactive `beakr projects profile set`. A first profile
  needs `entity_types`. After that, only the fields given change.
- `edit_card_type` (`type`, `project`, `org_wide`, `label`, `description`,
  `when_to_use`, `when_not_to_use`, `aliases`, `fields`, `grain`, `status`,
  `reset`) changes one card type, the non-interactive `beakr kb types edit`.
  `type` is the key `knowledge_base` command `ontology` prints. `fields` is the
  type's fields in order, each `{name, required}`, and replaces the list.
  Changing a built-in or organization type from a project gives the project
  its own copy; `reset: true` drops the copy. `org_wide: true` changes the
  organization's type and takes no `project`.
- `update_existing_cards` (`type`, `project`, `change`, `renames`, `to_type`,
  `apply`) changes the cards a project already has, which `edit_card_type`
  never does: `change: "rename_fields"` with `renames` (`{old, new}` each)
  renames fields on every card of the type, and `change: "retype"` with
  `to_type` moves every card of the type to another type. It previews and
  writes nothing unless `apply` is `true`; the non-interactive
  `beakr kb types rename-fields` and `beakr kb types retype`.
- `card_type_settings` (`project`, `inherit`, `agent_may_change`,
  `keep_types_in_use`, `apply`) changes which card types a project is offered
  (`organization`, `builtin` or `own`) and whether Beakr itself may add and
  change them. It previews, naming the types that would drop out with their
  card counts, and writes nothing unless `apply` is `true`; the
  non-interactive `beakr kb types settings`.
- `upload_files` (`project`, `paths`, `folder_id`, `knowledge`,
  `resume_upload_id`) uploads local files and folders, the way `beakr upload`
  does. A folder keeps its subfolders, and each file goes through the resumable
  upload. It answers within about 40 seconds. A larger upload carries on in the
  server, and `upload_status` (`upload_id`) reports it, because Codex ends a
  tool call after 60 seconds by default. Hidden files, a home folder's hidden
  folders (`~/.config`, `~/.ssh`...), `.git` and key or credential files are
  never uploaded from here. A session uploads only into projects it may write.
  A project that still owes its required profile stops the upload with
  `project_profile_required`.
- `add_project_member` (`project`, `person`, `role`) adds an organization member
  by email, user id or exact name. Anyone else is sent a project invitation by
  email, which works for the organization's own sign-in domains only.
  Organization invitations stay in the web app (Settings, Members) and in
  `beakr members invite`: no MCP tool sends one.

The MCP server lists every tool: Claude Code calls only the tools a server
lists. For a smaller listing, set `BEAKR_MCP_TOOLS=eager` in the server's
environment (for example `"env": {"BEAKR_MCP_TOOLS": "eager"}` in the MCP
entry): it lists the eager set (`context`, `list_projects`, `research`,
`knowledge_base`, `knowledge_base_write`, `read_file`, `skills`, `workboard`)
plus `discover_tools`, which returns every other tool's name, description and
input schema and adds the tools it finds to the listing (the server sends
`notifications/tools/list_changed`, so the client reads the listing again).

The server's stderr (the MCP client's log) carries no request URLs: an
upload's presigned URL holds its signature in the query string. To debug
requests, set `BEAKR_LOG_HTTP=1` in the server's environment; each request is
then logged with its URL, signed URLs' signatures and credentials masked.

Every Knowledge write the MCP server makes records its agent (`X-Beakr-Agent`):
the MCP client's own name and version from its `initialize` handshake
(`claude-code/2.1.283`, `codex-mcp-client/0.40.0`). When several agents run
under one key, give each its own label with `BEAKR_AGENT` in its MCP entry
(`"env": {"BEAKR_AGENT": "reviewer"}`); it overrides the client's name.

On a self-hosted Beakr installation, which leaves out hosted features
(organization administration, external users, end-user tokens, service
accounts, integrations, skills), the server does not list the tools for what
the installation lacks: it reads the installation's own
`/v1/public/openapi.json`, and a tool whose call meets a route the server does
not have answers "This Beakr installation does not provide ..." and leaves the
listing. CLI commands for those areas print the same sentence, and
`beakr doctor` lists them.

Agent hooks are not available on self-hosted: a self-hosted build of the CLI
(`<version>+selfhosted.g<commit>`) refuses `beakr hooks install` and
`beakr setup --hooks` ("Agent hooks are not available on this deployment.",
exit 1), and `beakr setup` never offers them. `beakr context --hook` and
`beakr compound --hook`, which a separately installed Beakr Claude Code plugin's
hooks call, exit 0 at once and send nothing, so no hook opens a session or
captures one. `beakr codex` (the Codex wrapper that refreshes AGENTS.md and
captures the session) is refused too ("`beakr codex` is not available on this
deployment.", exit 1) before it touches AGENTS.md or starts Codex, and so are the
capture opt-ins `beakr hooks capture on` and `beakr init --capture`, which would
do nothing (`capture off` and `status` still work). Importing Codex sessions by
hand (`beakr compound --from-codex-sessions`) works as before.
`beakr hooks uninstall` still removes hooks installed before.
Sessions work without them: `beakr mcp` opens or joins the Claude Code
conversation's session (keyed by `CLAUDE_CODE_SESSION_ID`), so one conversation
has one session.

Beakr's hosted MCP server (`https://<api>/mcp`) exposes the same tools, including
`beakr_version` and `update_beakr`. Those two answer for the server that runs
them: here they report and upgrade this installed CLI; the hosted server reports
its own version and the latest beakr-cli release it is configured with, and its
`update_beakr` runs nothing and returns the command to run locally (`beakr update`).

When a `documents grep` file listing exceeds MCP's text budget, both servers
retain complete rows and report a continuation offset after the last visible
row. Continue with the same project, query and filters at that offset before
advancing an `after_document` scan cursor. Scan limits and unindexed-document
warnings remain visible; a page of results does not imply an exhaustive scan.
Unrecognized response formats keep the generic truncation warning and narrower
request guidance. This formatting does not change the SDK or terminal CLI's
API response, perform additional searches, or summarize source evidence.

### Skills

A skill is a SKILL.md folder your agent loads on demand. `beakr skills ls`
lists every skill you can use or install, with its visibility, owner (`me`,
`org`, `system` for built-ins, `anyone` for public skills from outside your
organization), origin (`created`, `mined`, `imported`, `system`) and whether it
is installed in your library.

```bash
beakr skills ls --mine                 # yours; --org, --public, --builtin combine
beakr skills ls --available --public   # public skills you could install
beakr skills ls --origin mined         # the ones Beakr drafted and you kept
beakr skills show plate-reader         # its SKILL.md (--json: labels, revision, files)
beakr skills download plate-reader ./  # ./plate-reader/ (--zip for a zip)
beakr skills add ./plate-reader        # a SKILL.md folder or a .zip of one
beakr skills install lab-notebook-entry
beakr skills uninstall lab-notebook-entry
beakr skills rm plate-reader --yes     # delete a skill you wrote
beakr skills proposals                 # drafted from your work: approve or dismiss
beakr skills sync                      # your library <-> ~/.claude/skills, ~/.codex/skills
```

A skill is named by its id or its slug; a slug means your own skill first, then
a built-in, then one you installed, then your organization's.

## Python SDK

The CLI is built on Beakr's Python SDK, `beakr-sdk` (`import beakr_sdk`), which
lives in its own repository, [BeakrHub/beakr-python](https://github.com/BeakrHub/beakr-python),
with its documentation, generator and tests. Installing the CLI installs it, so
scripts in the same environment can use it:

```python
from beakr_sdk import Beakr

beakr = Beakr()  # api_key=..., else BEAKR_API_KEY, else your `beakr auth login`
print(beakr.knowledge.sections("launch date", scope="Research"))
```

The TypeScript SDK, `@beakr/sdk`, is
[BeakrHub/beakr-typescript](https://github.com/BeakrHub/beakr-typescript).

The SDK covers only the documented contract. The CLI and its MCP server also
call a few routes the API serves without documenting them (profile,
memories, outputs, workflows, org administration...), through the CLI's own
private client, `beakr_cli._private_api`. Each of those operations is listed in
`src/beakr_cli/_private_api/operations.allowlist`, and only those are generated
(`scripts/generate_private_api.py` renders them with the SDK's generator from
the engine's internal contract, filtered to those operations; this repository
keeps only that filtered part, in `snapshots/beakr-engine/docs/api/cli-private-openapi.json`);
`tests/test_private_api_allowlist.py` fails when a call site and the list
disagree.

### The Python SDK dependency

`pyproject.toml` requires `beakr-sdk>=0.2.0,<0.5` from PyPI, and `uv.lock` pins
the release CI tests against. A self-hosted release installs this CLI with the
self-hosted SDK wheel (0.4.0) instead, which the upper bound admits. To take a newer SDK release:

```bash
uv lock --upgrade-package beakr-sdk
uv sync --extra dev
```

To try an unreleased SDK change with the CLI, install both from local checkouts:

```bash
uv pip install ./beakr-python ./beakr-cli
```

To develop the CLI against a local SDK checkout, add a source while you work
(do not commit it):

```toml
[tool.uv.sources]
beakr-sdk = { path = "../beakr-python", editable = true }
```

Release the SDK first when the CLI needs an SDK change: `publish.yml` refuses a
wheel whose requirements do not all resolve from PyPI.

## Benchmarks

`benchmarks/` holds the public compounding, corrections, false-completeness and
cross-agent handoff suites. They run only through the public API, against a
sandbox (`bk_test_` key); see `benchmarks/README.md`.

```bash
uv run python benchmarks/run.py --dry-run        # offline, exercises the harness only
```

## Knowledge base commands

```bash
# Browse knowledge base
beakr kb ls
beakr kb ls --roots              # top-level pages only
beakr kb ls --parent "My Page"   # children of a page
beakr kb cat "Page Title"
beakr kb search "authentication flow" "who owns sign-in"   # the facts that answer, several needs at once
beakr kb search --ids "authentication flow" | head -5 | beakr kb cat -   # open the cards behind them
beakr kb cat "Sign-in" --for "session length"              # only the lines of one card that answer
beakr kb search --pages "authentication flow"              # a list of pages instead
beakr documents search "who covers losses from defects"   # the original files, by meaning
beakr kb sources "API Design"
beakr kb log
# History, proposals and listings filter by who wrote a change and through which agent
beakr kb log --by "Ali Chen" --via codex --since 2026-11-09
beakr kb proposals ls --via claude-code --accepted-by auto-approve
beakr kb ls --changed-by me --changed-since 2026-11-09
# Who did what, by agent session: --session current is this agent's own session
beakr kb log --by sarah --kind agent --since 7d --view sessions
beakr kb log --session current
beakr kb log --parent-session current --view sessions   # a swarm's workers

# Ask a question
beakr research "what's our deploy process?"

# Propose wiki writes for review
beakr kb propose create --project <project-id> --title "API Design" --sections @sections.json
beakr kb propose create --mine --title "Scratch Note" --content "Personal note"
beakr kb propose edit --project <project-id> "API Design" --patches @patches.json
beakr kb propose edit --project <project-id> "Launch Plan" --file launch.md --sections @sections.json
beakr kb proposals ls
beakr kb proposals ls --mine
beakr kb proposals show <proposal-id>
# Bound to the read you reviewed: a proposal changed since is refused. At a
# terminal without --yes, accept shows the proposal and asks instead.
beakr kb proposals accept <proposal-id> --reviewed-hash <content-hash>

# Output JSON (for piping)
beakr kb ls --json
```

For `kb propose create`, `--sections` is the page: a JSON array of
`{title, body, citations?, event_start?, event_end?, date_precision?}` objects.
Beakr writes the `<!-- sec:ID -->` markers and section ids, so do not author
them. `--content` alone stages one markdown text as given; with `--sections`
entries that have no body, `--content` is the body of the one section.
Event dates should be full ISO dates like `2026-04-01`; use
`date_precision` (`day`, `month`, `quarter`, `year`, or `approx`) to express
the intended precision. Put inline citation tokens like `{{source_type:source_id}}`
or `{{!source_type:source_id}}` directly in a body after every factual
claim, table row/value, date, title, and relationship, then use the same keys in
that section's `citations` with `stance` (`support`, `qualifies`, or
`contradicts`; `supports`, `qualify` and `contradict` are read as those).
Beakr checks the citations and reports a refusal once.

For `kb propose edit` with `--content`, `--sections` annotates the content's
existing sections: each entry's `id` matches a `<!-- sec:ID -->` marker in it,
and the CLI preflight-checks that ids match markers, event dates are valid,
inline tokens are well formed, and citation keys match the inline tokens.
Citations can reference existing Beakr sources from `beakr kb sources`,
external identifiers, or inline agent/user-supplied
context. To cite the current session or another source that is not in the wiki
yet, use a stable key such as `agent_note:launch-risk`, set `source_type` to
`conversation`, `agent_note`, or `user_note`, and provide `source_title` plus
`meta.excerpt`, `meta.content`, or `meta.text`.

Where an organization or a project requires a person to accept what API keys
write, `beakr kb agent-review show [-P <project>]` says what is in force and
where it comes from; a person (or a key they created with `proposals:accept`)
changes it with `beakr kb agent-review set --proposals on` (`-P <project>` for
one project, `--follow-org` to drop a project's own policy). `set` exits 3
for a key without the `members:admin` scope, 4 where agent review is not
available on the installation (`show` says so), and 6 for a key that is not a
person's. Work that waits for a person exits 6; `beakr files approve <file-id>`
sends a held upload on.

Write proposals require exactly one project scope. Use `--project <project-id>`
for shared/team knowledge or `--mine` to resolve and use your personal project.

## What gets installed

- **CLI binary**: `~/.local/bin/beakr` (from `uv tool install`)
- **Config**: `~/.beakr/config.json` (API URL, saved API key, default project)
- **Sign-in tokens**: the OS keychain, or `~/.beakr/credentials` (0600)
- **Claude Code skill**: `~/.claude/skills/beakr/`
- **Claude Code slash commands**: `~/.claude/commands/kb-*.md` (`/kb-search`, `/kb-research`, `/kb-write`, `/kb-audit`)
- **Claude Code MCP entry**: registered via `claude mcp add` or written to `~/.claude.json`
- **Codex skill**: `~/.codex/skills/beakr/`
- **Codex MCP entry**: `[mcp_servers.beakr]` in `~/.codex/config.toml`

The skill teaches the assistant *when* and *how* to call the MCP tools (research workflows, propose-then-accept patterns, citation discipline). The MCP server exposes the engine's canonical `knowledge_base` and proposal-only `knowledge_base_write` tools. Reads return both the canonical text and structured public source descriptors: opaque `source_ref`, citation key, filename, provider, path/URL, retained excerpt and locator, and source status. External clients can reuse `source_ref` in a later write; Beakr resolves its internal Unit/version/evidence identity server-side.

The MCP contract intentionally does not expose Unit IDs, connector IDs, artifact IDs, table names, or `external_items` implementation details. Claude Code and Codex only need to know what the source is, where it lives, what exact evidence was retained, and which opaque reference to pass back.

MCP writes follow the same proposal workflow as the CLI. Pass `scope` with a
project name or ID. They do not write immediately; the assistant should show or
list the proposal and only call `accept_proposal` after the user explicitly asks
to apply that proposal, passing the `content_hash` that `show_proposal` printed as
`reviewed_hash`. A proposal that changed after it was shown is refused, and one
that changes card table rows is not accepted without the hash.

## Project-scoped install

To install skills and MCP into the *current project* (committed, shared with teammates) instead of your user-global config:

```bash
beakr setup --scope project
```

This writes:

- **Claude Code** — skills to `./.claude/skills/beakr/`, slash commands to `./.claude/commands/`, MCP entry to `./.mcp.json` (`claude mcp add --scope project`). The `.mcp.json` is designed to be committed.
- **Codex** — skills to `./.agents/skills/beakr/`. **Codex has no project-scope MCP** (its `config.toml` is global), so the MCP registration falls back to `~/.codex/config.toml` and `beakr setup` prints a warning when this happens.

## Environment variables

| Variable | Description |
|----------|-------------|
| `BEAKR_API_KEY` | API key (overrides stored config) |
| `BEAKR_BASE_URL` | API base URL (default: `https://api.thebeakr.com`). `BEAKR_API_URL` also works, read after it; `--api-url` overrides both. |
| `BEAKR_AGENT` | Sent as `X-Beakr-Agent` to attribute writes to an agent. The MCP server defaults to its client's name and version (`claude-code/2.1.283`); set this to tell apart several agents that share one key. The CLI at a terminal sends none. |
| `BEAKR_RUN` | Sent as `X-Beakr-Run`: groups a script's Knowledge writes into one run that `beakr kb undo-run <run>` takes back together. The MCP server defaults to one run per server process (`stdio:<id>`). |
| `BEAKR_SESSION` | Sent as `X-Beakr-Session`: the agent session behind the writes, shown on their provenance ("session <id>"). Unset, the CLI and MCP server use the host agent's own session id when it gives one: `CLAUDE_CODE_SESSION_ID` (Claude Code, in its MCP servers and commands), `CODEX_THREAD_ID` (Codex) and `CURSOR_CONVERSATION_ID` (Cursor), the last two only in the shell commands their agents run. Nothing is sent when none is set. |
| `BEAKR_APP_URL` | Web app URL for pages the CLI opens (default: saved at `beakr auth login`, else `https://app.thebeakr.com`) |
| `BEAKR_HOME` | Directory for config, credentials and hook state (default: `~/.beakr`) |
| `BEAKR_NO_KEYRING` | Set to `1` to store sign-in tokens in `~/.beakr/credentials` instead of the keychain |
| `BEAKR_ORG_ID` | Active org UUID or slug for `X-Org-Id` |
| `BEAKR_PROJECT_ID` | Project scope (overrides `.beakr/project.json`) |
| `BEAKR_NO_UPDATE_CHECK` | Set to `1` to disable the PyPI check for newer releases. |
| `CLAUDE_CONFIG_DIR` | Claude Code config directory (default: `~/.claude`). If set, `beakr setup` installs skills there and falls back to `claude mcp add` rather than editing `~/.claude.json`. |
| `CODEX_HOME` | Codex config directory (default: `~/.codex`). `beakr setup` writes skills and `config.toml` here. |

## Release

Releases publish to PyPI from GitHub Actions when a GitHub release is published.
Configure a PyPI Trusted Publisher for this project. For the first release, use
PyPI's pending publisher flow if the `beakr-cli` project does not exist yet:

- PyPI project: `beakr-cli`
- Owner: `BeakrHub`
- Repository name: `beakr-cli`
- Workflow filename: `publish.yml`
- Environment name: `pypi`

### Versions and release notes come from the API contract

The `beakr api` command table and the agent tool surface are derived from the
engine, so the engine decides what a release contains:

- **Freshness.** CI never reads the engine. The engine files this repository
  is derived from and tested against are committed under
  `snapshots/beakr-engine` (laid out as in the engine), and
  `snapshots/manifest.json` pins the engine commit they came from (with
  `uncommitted_changes` when they were taken from a working tree) and each
  file's SHA-256. `.github/workflows/ci.yml` checks, on every pull request and
  push, that the snapshot is exactly what the manifest lists and that the
  `beakr api` command table, the vendored agent tool surface and the private
  client match it, then runs the tests against it. The engine's full internal
  contract is never committed: only the allowlisted operations
  (`cli-private-openapi.json`); and where a test needs one fact from an engine
  source file, `derived/` holds that fact rather than the file. One command, with an engine checkout beside
  this one (or its path as the argument), refreshes the snapshot and
  regenerates everything from it after an engine change: `scripts/regen.sh`
  (`scripts/refresh_snapshots.py diff` says whether the snapshot is stale; the
  SDKs regenerate in their own repositories; take a new Python SDK release with
  `uv lock --upgrade-package beakr-sdk`).
- **What the engine's CI covers.** The engine's CI checks this repository out
  on the branch named like its own (else `main`) and runs the same freshness
  checks and tests against the engine itself, so an engine change that the
  snapshot here does not have yet shows up there. Tests that run the engine's
  own code in its `.venv` (`tests/test_hook_engine_reconciliation.py`,
  `tests/test_codex_compound_text_policy_review.py`; `real_engine` in
  `tests/_engine.py`) skip here and run only there.
- **Version.** `scripts/prepare_release.py` (identical in every Beakr client
  repository; `release/config.json` names this package's version files:
  `pyproject.toml`, `beakr_cli.__version__`, `uv.lock`) compares the contract at
  the last release (the engine commit in `release/released.json`) with the
  current one, using the engine's compatibility rules (vendored in
  `scripts/contract_compat.py`). A breaking change needs a major bump (below
  1.0, a minor one), an added or changed operation a minor bump, a wording
  change a patch.
- **Notes.** The API changelog entries added since that release become the
  release's section in `CHANGELOG.md`, grouped as the API changelog groups them;
  the `### CLI and SDK` subsection is hand-written and kept across reapplies.

```bash
uv run python scripts/prepare_release.py plan    # what changed, which bump it needs
uv run python scripts/prepare_release.py apply   # bump versions, write CHANGELOG.md
uv run python scripts/prepare_release.py check   # what CI and publishing run
```

### Releasing

```bash
uv run python scripts/prepare_release.py apply --date 2026-10-10
uv run python scripts/prepare_release.py check

# Verify locally
uv build
uvx twine check dist/*

# Commit, tag v<version>, push, and publish a GitHub release for the tag.
# publish.yml runs ci.yml first (tests, freshness, release check), refuses a
# tag that does not match pyproject.toml or a beakr-sdk requirement PyPI cannot
# satisfy, then uploads dist/* to PyPI.

# Afterwards, record what was released (the engine commit it was built from),
# then refresh the snapshot so it carries that commit's contract and changelog
# (snapshots/beakr-engine/release-base/<sha>), which the offline release check reads:
uv run python scripts/prepare_release.py record --engine-commit <engine sha>
uv run python scripts/refresh_snapshots.py refresh --engine <engine checkout>
```

After the workflow succeeds:

```bash
beakr update                # or a fresh install: uv tool install --force beakr-cli
beakr version
```

### Hosting the install script

`install.thebeakr.com` should serve `install.sh` from this repo's `main` branch with `Content-Type: text/x-shellscript` (or just `text/plain`). Easiest options:

- **Cloudflare Pages**: deploy this repo, set a custom domain `install.thebeakr.com`, and a redirect rule serving `install.sh` at `/`.
- **GitHub Pages + CNAME**: enable Pages on this repo, alias `install.thebeakr.com` to it, and copy `install.sh` to `index.html` (or use a `_redirects` file).
- **Static bucket**: upload `install.sh` to an S3/R2 bucket fronted by `install.thebeakr.com`.

Until the domain is wired, users can run the script directly from GitHub:

```bash
curl -fsSL https://raw.githubusercontent.com/BeakrHub/beakr-cli/main/install.sh | sh
```
