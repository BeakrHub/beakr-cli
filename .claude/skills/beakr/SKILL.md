---
name: beakr
description: "Access your organization's knowledge base, research questions with citations, and manage knowledge base pages using Beakr's MCP tools. Use when the user asks about their organization, team, projects, people, decisions, or processes -- or wants to create/update knowledge base content."
---

# Beakr Knowledge Base

Beakr is the organization's shared memory: what the team knows, decided and is working on, with the source behind every claim. It holds Knowledge (a map of cards for people, organizations, projects, decisions and events, each with dated Facts, Connections and Findings), the original files, and live access to connected services.

Use it in both directions. Read it before you answer or act on anything about the organization. Write back what you learn before you finish, so the next person or agent starts from it: Beakr knows only what is written to it, and what you worked out in a session is gone when the session ends unless you save it.

## When to use

- User asks about their organization, team, people, decisions, or processes
- User wants to look something up ("What do we know about X?", "Who owns Y?")
- User wants to research a topic across documents and connected services
- User wants to create, update, or audit knowledge base pages
- **The conversation itself surfaces durable information worth capturing** (see "Proactive capture" below)

## Proactive capture

You are not just a read interface. Writing back is half of the job. When the work produces something durable, **write it — don't wait to be asked**. A write stages a proposal that a person or the project's auto-approve decides, so writing is safe.

**Capture when all of:**
- **Durable**: would still matter in 6 months
- **Shareable**: others would benefit, not just this user right now
- **Not already in Beakr**: check with `knowledge_base` command `rows` or `grep` on the thing's name first
- **In scope**: the user can write to it (their personal project, or a team project they belong to — confirm with `list_projects`)

**Good candidates:**
- Decisions with rationale ("we chose X over Y because…")
- Named processes ("here's how we onboard a customer")
- Role / ownership assignments ("Alex owns billing")
- Dated events: launches, hires, fundraising rounds, incidents
- External relationships: investors, partners, key vendors
- An answer you just assembled from several reads
- A fact a source states that no card holds yet
- A correction to something Knowledge has wrong
- A cause you found and how it was fixed

**Skip:**
- Debugging traces, transient state
- Information already in source code, git history, Linear/Jira tickets
- Hot takes, speculation, "thinking out loud"
- Anything the user clearly considers ephemeral

**How:**
1. Find the card: `knowledge_base` command `grep` or `rows` on the thing's name.
2. If it exists, add one row: `add_fact {page, attribute, value, when, evidence}` for what a source states; `add_finding {page, date, kind, text, evidence}` for what you concluded, decided or learned; `add_connection {page, relation, to, evidence}` for how two things relate. When the source or a person says why it is so, add `why` to the same call (`why_evidence` if something else gives the reason); for a row already there, `add_why {row, why, evidence}` with the address a read prints. Never a reason you guessed.
3. If it does not exist, create it with action `new` and the most specific card type from `knowledge_base` command `ontology`, then add its rows.
4. Evidence is the reference a read printed, or this conversation as a `conversation` source with `meta.excerpt`.
5. Tell the user in one line what you saved.

**Etiquette:**
- Write, then say what you wrote. Do not ask first: the proposal is the review step. Never call `accept_proposal` unless the user asks to accept that specific proposal, and do not ask for approval when the write result says auto-approve is on.
- Batch what one task produced; don't pepper the user with a note per row.

## Tools

| Tool | When to use |
|------|-------------|
| `knowledge_base` | Every read over the wiki, chosen by `command`: `search`, `grep`, `rows`, `cat`, `sections`, `ls`, `hover`, `links`, `references`, `timeline`, `provenance`, `blame`, `sources`, `log`, `diff`, `show`, `ontology`, `suggest_parent`, `diagnostics`, `completions`, `proposals`. `log`, `proposals` and `ls` filter by who wrote a change and through which agent, e.g. `log {by: "Ali Chen", via: "codex", since: "2026-11-09"}`. |
| `knowledge_base_write` | Every change, chosen by `action`: `edit_section`, `add_fact`, `add_connection`, `add_why`, `add_finding`, `edit_rows`, `sort_table`, `new`, `edit`, `find_replace`, `mv`, `archive`, `merge`, `copy`, `page_type`. Stages a proposal, with two exceptions that apply at once: `sort_table` only reorders a table, and a project or org `page_type` the verifier accepts is active at once; a global one is refused. On a project-map card use the three `add_*` actions to add one row or one dated finding, and `edit_rows` to change, merge or delete rows (Facts, Connections or Findings). A card's table rows change only through these actions: an `edit_section` or `edit` that would change one is refused, and `find_replace` changes the text around the rows and reports the row matches it left for `edit_rows`. A write to one section or row prints its proposal's id and `content_hash`. |
| `documents` | Where available: `grep` and `read` over the original documents themselves, for exact wording a page does not carry. |
| `read_file` | The original document a citation points at. Pass the citation's readable reference (`memo.pdf › p. 7`), the `path › place` from a Sources line (`deals/acme/memo.pdf › p. 7`), the line's `source_ref`, or the file id. It reads files and canvases only: a connected item (a meeting note, an email, a Slack thread) is re-read with the `integrations` call its Sources line prints (`read with integrations command='call' tool='granola_get_note' arguments={...}`); make that call as printed. Its url is for a person to open, and its id is not the one the read tool takes. Long files come back in pieces (`offset`). |
| `research` | When your client exposes it: Beakr composes one cited answer for you. For a lookup (a fact, a count, a name, a status) read Knowledge yourself with `knowledge_base`: it is faster and shows the rows themselves. Quick by default (one search of the knowledge base and documents, within 15 seconds); `quick=false` runs the full researcher (up to 150 seconds), which also reads connected services (Slack, Gmail, Calendar, Jira...): use it for a question about those services, not to make an answer complete. |
| `integrations` | Live reads of the user's connected services (Slack, Drive, Gmail, Jira, Notion, Benchling...), as the user, with the read-only tools Beakr's own agent uses: `command: list` names the tools you can call and their options, `describe` with `tool` gives one tool's schema, and `call` with `tool` runs it with its options in `arguments` (`connector_id` when a service is connected twice). A call ends with a Sources list whose `source_ref` a Knowledge write accepts as a citation. For what the organization already knows, the knowledge base comes first. |
| `show_proposal` / `accept_proposal` / `dismiss_proposal` | Review a staged proposal, which names who filed it ("filed by Dana Reyes via claude-code/2.1"); accept only when the user explicitly asks, passing the `content_hash` the write or `show_proposal` printed as `reviewed_hash`. A proposal that changed since it was shown is refused; one that changes a card's table rows is not accepted without the hash. Where the organization or project requires a person to accept what agents write, `accept_proposal` is refused (`person_review_required`) and nothing is applied; the hosted server's `show_proposal` says "Needs a person to accept". Tell the user it waits for them to accept in Beakr, and do not retry. |
| `list_projects` | Discover projects (including the personal one) and what each holds (its description), to pass as `scope` or `project`. |
| `get_profile`, `wiki_stats`, `wiki_graph` | Org/project profile, counts, and the most-connected pages. |
| `context` | The user's Beakr context for a project (its name or ID): profile, recent activity, relevant memories and skills. |
| `conversations_search` / `import_conversation` | Find past agent sessions and chats that answered something; import a session transcript. |
| `beakr_version` / `update_beakr` | Check for a newer Beakr release; update only when the user asks. |

Every tool is listed from the start; call it directly. Only a server started with `BEAKR_MCP_TOOLS=eager` lists a smaller set plus `discover_tools`, which adds the tools it finds. A tool missing on a self-hosted installation is one that installation does not provide.

Both `knowledge_base` tools take a `command`/`action`, a flat `arguments` object, and an optional `scope`:

```
knowledge_base(command="search", arguments={"queries": ["who owns billing", "when billing moved to the new ledger"]})
knowledge_base(command="cat", arguments={"row": "2ea42e2f:9c41d07be2, 7c01aa9e:b51e88a0f3"})
knowledge_base_write(action="edit_section", scope="Team Wiki", arguments={...})
```

Start with `search`: several needs in plain words, one call. `cat` with `row` opens the rows at the addresses it gives. A server that says it has no `search` command has it as `find`.

## Reading evidence

- **Which read.**

  | You have | Command |
  | --- | --- |
  | Anything you can put in words | `search {queries: ["one need", "another need"]}`: the facts and findings that answer, best first, each with its card, date, source and any dispute |
  | A line of it that is cut, or that you will rely on | `cat {row: "2ea42e2f:9c41d07be2"}`: just that row, whole, with its evidence (several addresses, separated by commas) |
  | An exact name, id or phrase | `grep {query}` |
  | One field across every card, a count, the latest or largest, a comparison | `rows {table, page_type, attribute}` |
  | A page, or one section of it | `cat {page, section_id}` |
  | A topic to read around | `sections {query}`: whole passages, from their start |

  Put every need you have in one `search` call, and say each the way you would to a colleague. Scripts use `beakr kb search --json`: one object per result, with the full text.
- **Four ways to read, combined as the task needs.**

  | Mode | Commands | Use it for | It cannot |
  | --- | --- | --- | --- |
  | File system | `ls`, `cat`, `grep`; `documents` grep and read for originals | browsing, reading a page, exact names and ids, the original document | rank or count by a fact's value |
  | Graph | `links`, `hover`, `references`, `timeline` | a record's parties, instruments and documents, a chain, the order of events | "every" across records it does not reach |
  | Database | `rows` (`beakr kb rows`); `query` (`beakr kb query`, where enabled: one SQL `SELECT`, or a JSON spec) for what rows cannot express | every, how many, latest, largest, compare, as-of, what connects to X; multi-step joins, custom aggregates, X and not Y | see what was never structured into a card's tables: confirm a count with `ls` or `grep` |
  | Meaning | `search`; `sections` for whole passages; `query` with `semantic` (`rank_fields_by`) for field names | something you can describe but cannot name | count or enumerate: it ranks and stops |

  Find by meaning or in the database, walk the graph, confirm in the original. Do not extract the documents and grep them; every document, its date and matter are already indexed.
- **`rows` as a database.** Every row carries its entity (the card's title), entity_type (page type), the table, the field (attribute or relation), the value (or `to`), When and its sources. Filter (`table`, `page_type`, `entity` (one title, or several as a list, `a|b|c` or `^(a|b)$`; the reply names any title that matched no card), `to` for every connection involving a page, `connected_to` for cards linked to a page either way, `attribute`, `query`, `regex: true` for patterns, dates, `current_only`, `as_of` for each card's value on a date), sort (`order_by` any column, or `amount` and `date` for typed values; `descending`) and aggregate (`group_by` entity, entity_type, year or a column: counts, sums, min, max; `group_by: value` groups a category field's consolidated values and any other value by its text). `match` sets how `attribute` finds a field: `exact` (the name or an alias), `similar` (also names holding its words) or `meaning` (the default: also the closest name by meaning, where the rows index is on); the reply says which field it used. `view: fields` lists the field names cards actually use, and `field_id` picks one.
- **0 rows is not absence.** It means no scanned card states the fact under that name. Retry with the names the reply suggests or `view: fields`, then `search` and the cited documents; never conclude a fact does not exist from an empty `rows`.
- **Results stay under about 6k tokens.** When `next` appears, page with it rather than re-querying.
- **Exact wording:** `sources {page}` lists every cited passage; `read_file` with a citation's reference, a `source_ref`, a file id or a path opens the original.

## Find, then verify in the file

1. **Find** with the knowledge base (`search`, `rows`, `cat`). Each citation reads as the document and the place in it, in parentheses, naming the file by its drive path when it is known: `Base rent is $48,000 per year (deals/acme/memo.pdf › p. 7).` A cited message, email, event or comment is dated by its own time, and its url opens that item when the connector gives one. Each Sources line names where a cited document lives, every place cited in it and its `source_ref`: `- deals/acme/memo.pdf › p. 7, p. 9 · source_ref <ref>`. `read_file` takes that `source_ref` (or the `path › place`). `sources: "full"` on the read adds each document's excerpt, url and file id (`read_file <id>`). A connected item's line ends with the `integrations` call that re-reads it.
2. **Follow** that `path › place` with `read_file` (`deals/acme/memo.pdf › p. 7`, `book.xlsx › sheet 2, B4:D9`); it returns the text around that place. When the files are on your local disk, open the path there directly. Where the `documents` tool is available, its `read` of a path in the wrong subfolder opens the one file of that name in the same record folder and says which path it opened, and a spreadsheet read ends with the first 50 rows of each sheet.
3. **Verify** every decisive value (an amount, date, count, name) in the file before you rely on it. When the file and a card disagree, the file wins: say so, and cite the file by its reference.
- **Codex:** print only the result's text, and make one Knowledge call per exec cell.

## Quick decision tree

```
User asks for a fact, a status, an owner or a value
  → knowledge_base rows {table: facts, entity or attribute}; grep {query} for an exact name or id

User asks something you can only describe
  → knowledge_base search {queries}, every need in one call; then cat the addresses of the lines you will rely on

User wants an answer composed from several sources, and research is available
  → research(query=..., project=...)   (project: the one whose list_projects description names the subject; leave it out only for a question across projects. Quick by default; quick=false only for questions about connected services)

User names a program, product, customer or person and you don't know which project holds it
  → list_projects, pick the project whose description names it, then pass it as `scope` (knowledge_base) or `project` (research, documents, read_file)

User asks for the most recent or largest X
  → knowledge_base rows {table: facts, page_type, attribute, order_by: when (or value), descending: true}; cat the top few, then their children for the executed documents

User asks for every X involving a party, client or instrument
  → knowledge_base rows {table: connections, to: <page>} or links {page, page_type, relation}

User asks how many X, or for counts per group
  → knowledge_base ls {page_type} (the whole population, paged), then check each; rows {..., group_by} for counts and totals per group

User asks everything about one record
  → knowledge_base hover {page}, ls {parent: <page>}, links {page, direction: out}, timeline {page}

User needs the exact wording or a value the excerpt lacks
  → read_file {path: "<path> › <place>"} from the Sources line (or the citation's reference or source_ref); for a note, email or Slack thread, the integrations call its Sources line prints

User wants an exact name, ID, or phrase
  → knowledge_base grep {query}

User wants to browse pages
  → knowledge_base ls {parent?, page_type?, sort_by?}

User wants to know what happened when
  → knowledge_base timeline {timeline_query?, start_date?, end_date?}

User wants to verify sources for a claim
  → knowledge_base provenance {page} or blame {page}

User wants to create/update a page
  → One specific thing (person, organization, product, system, model, study, decision, event) is a card: run ontology first and use the most specific card type, then add_fact / add_connection / add_finding with evidence. Topic, overview and index pages tie cards together and need no card shape. See [reference/writing-pages.md](reference/writing-pages.md)

You established something the organization will want again (after a cited answer)
  → propose it: add_fact {page, attribute, value, evidence} for a sourced value (reuse the attribute names rows view: fields lists); add_connection {page, relation, to, evidence} on the more specific card; add_finding {page, date, kind, text, evidence} for your conclusion. Send the reason a source or person gives as `why` with the row. An out-of-date value gets a newer dated row, not a deletion.

User wants to audit knowledge base quality
  → See [reference/auditing.md](reference/auditing.md)
```

## Scoping

- `knowledge_base` and `knowledge_base_write` take `scope`: a project name or ID. Omit it on reads to search everything the user can see. When the question is about one program, product or customer, find its project first (`list_projects`, by description) and pass it: a search across every project can return hundreds of pages.
- A `scope` that names no project the user can read is refused with the closest names (`scope_not_found`, or `scope_ambiguous` when several share the name); it is never widened to everything. Retry with a name or ID `list_projects` printed.
- `research`, `documents`, `read_file`, `wiki_stats` and `wiki_graph` take `project`. Pass the project's ID from `list_projects` to work on every server; the local CLI server (`beakr mcp`) also accepts its name and refuses one that names no readable project as `scope` is refused. On `read_file` it opens only a file in that project.
- The personal project is a project like any other: `list_projects` reports it with type `personal`. Pass its name or ID as the scope.

## Citing sources

Always cite sources when presenting information from the knowledge base:
- Cite with the readable reference a result prints, in parentheses: `(tax-memo.docx › p. 7)`, `(#deals › message 2026-03-04 14:02 UTC)`, `(ENG-12)`, `(Page Title › Section)`; to people, link it when it has a url
- In writes, cite with that readable reference as `reference` (or a read's `source_ref`), and only this conversation (`conversation` with `meta.excerpt`), files the user uploaded, a web page (its http(s) URL, title and the quoted passage), or sources Knowledge already cites; anything else is refused `citation_not_citeable`
- Include the page title so the user can find it
- `research` answers cite the same way, with a Sources list per document -- keep the references when you present them
- An excerpt in quotation marks is the source's own words; `Described by Beakr:` and `Added by a person:` lead text that is not, so open the source before quoting it as the source's
- For claims that need verification, use `provenance` to show supporting/contradicting sources
- When writing pages, see [reference/writing-pages.md](reference/writing-pages.md) for citation records

## Page references

`page` accepts any of:
- Title (e.g., `"API Design"`)
- Slug (e.g., `api-design`)
- UUID
- Wiki citation key from a read (e.g., `wiki:8f3a0c21`)

## Advanced workflows

- **Deep research**: See [reference/research-workflow.md](reference/research-workflow.md)
- **Cards or originals**: read cards first; compute from the original files when the answer needs math, exact values or a disputed source. See [reference/research-workflow.md](reference/research-workflow.md#cards-or-the-original-files)
- **Writing pages**: See [reference/writing-pages.md](reference/writing-pages.md)
- **Auditing quality**: See [reference/auditing.md](reference/auditing.md)
- **Understanding provenance**: See [reference/provenance.md](reference/provenance.md)

## Examples

- [examples/answer-org-question.md](examples/answer-org-question.md) -- Answering "Who owns onboarding?"
- [examples/research-topic.md](examples/research-topic.md) -- Deep research on a topic
- [examples/write-decision-page.md](examples/write-decision-page.md) -- Creating a decision record
