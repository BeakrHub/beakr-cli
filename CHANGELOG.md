# Changelog

Releases of `beakr-cli`, the Beakr CLI and MCP server (built on the `beakr-sdk`
Python SDK).
Each release lists the public API changes it supports, taken from the API changelog.

## beakr-cli 0.16.0 (2026-12-31)

### Changes

- `POST /v1/knowledge/wiki/command`: a `sources` reply cut inside one long source now has a cursor. Its
  `after_source_id` ends in `#p` and a number, and continues after that many of the source's passages.
  Send it back as given. A cursor without that ending works as before.
- `POST /v1/knowledge/wiki/command` and `POST /v1/knowledge/research`: a source record that stands for several
  messages of one chat channel or email thread carries `cited_messages`, how many. Its `retrieval`, when
  present, reads one of them; `sources` on the page gives the calls of the passages it lists. `retrieval` no longer
  reads the whole channel or thread when the cited message is known.
- `POST /v1/knowledge/wiki/proposals/{proposal_id}/resolutions`: `row_operation.kind` of a drafted
  option can be `end`. The rows of `row_ids` stay on the card as past values, and `newer_row_id`, a
  new field, names the row that took over. It is null for every other kind. A drafted option that
  keeps the newest value now ends the older ones, where it used to delete them.
- `POST /v1/knowledge/wiki/proposals/{proposal_id}/resolve-rows`: a drafted option that would end a
  row the review is not about, or delete every one of several values it asks about, answers `409`,
  and changes nothing. Draft the options again.
- `GET /v1/knowledge/wiki/proposals/{proposal_id}/conflict` and
  `POST /v1/knowledge/wiki/proposals/{proposal_id}/resolutions`: `section_content` and
  `new_section_body` of a card's Facts or Connections table no longer hold the `[replaces: ...]` and
  `[explains: ...]` notes that Beakr keeps in a row's Evidence. Nor do the `resolution_options` of a
  proposal's `payload`.
- `GET /v1/knowledge/wiki/proposals/{proposal_id}/conflict` and
  `POST /v1/knowledge/wiki/proposals/{proposal_id}/resolve-cards`: `newer_replaced` is also offered
  for values whose start is known only to a month or a year. The older value ends on the day before
  that month or year began.
- `GET /v1/knowledge/wiki/pages/{page_id}`: where no source of a row states a date (`documented_on` is
  null), `file_modified_on` can now be the day an uploaded PDF, Word, PowerPoint or Excel file was last
  edited. Show it as the row's Documented day, marked as from the file. The MCP tool
  `knowledge_base` gives it as `documented ... (from the file)`, and its `documented_from` and
  `documented_to` find rows by it.
- `GET /v1/knowledge/wiki/proposals/{proposal_id}/conflict` returns `choices_version` also for a
  contradiction whose outcomes are in `removed_values` (`keep_disputed`, `adopt_disputing`,
  `both_valid`). Send it as `expected_version` to
  `POST /v1/knowledge/wiki/proposals/{proposal_id}/resolve-cards`: without it, the answer changes
  nothing once a value in the review was given another date. The MCP tool `review_options` prints it.
  It also returns `pairs`: the two values of each conflict, with their dates as they are now.
- `GET /v1/artifacts/{artifact_id}` and `POST /v1/artifacts/read` return `knowledge_skip_reason`: with
  `knowledge_status` `skipped`, why nothing was added to Knowledge from the file, in a sentence. It
  is null otherwise, and for a caller who can open the file but not its project. The MCP tools
  `read_file` and `upload_status` say it too.
- `GET /v1/knowledge/wiki/proposals/{proposal_id}/conflict` and
  `POST /v1/knowledge/wiki/proposals/{proposal_id}/resolve-cards`: a contradiction review about
  several rows that a source says cannot all be right, without saying which is wrong, lists
  `choices`: one for each row, and `both_right`. So does one that sets three to six values of one
  field and of one time against each other. Neither takes `keep_disputed` or `adopt_disputing` any more: these
  deleted several of the values at once.
- `POST /v1/knowledge/wiki/proposals/{proposal_id}/resolve-cards`: an `outcome` that would leave none
  of several values, or that has nothing to delete, answers `422 wrong_outcome` and names the
  outcomes the review takes. `removed_values` of `GET .../conflict` lists only those.
- `GET /v1/knowledge/wiki/proposals/{proposal_id}/conflict` and
  `POST /v1/knowledge/wiki/proposals/{proposal_id}/resolve-cards`: a review of three to six values
  that start at different times has `newer_replaced` in place of `first_right` to `sixth_right`. It
  ends each older value on the day before the next one started and deletes none, and `other` names
  them joined by `and`. A review whose rows are not all alternatives to each other has only
  `both_right`.
- `POST /v1/knowledge/wiki/proposals/{proposal_id}/resolve-rows`: a drafted option that would delete
  a row the review is not about answers `409`, and changes nothing. Draft the options again.
- `POST /v1/knowledge/wiki/proposals/{proposal_id}/resolve-rows`: the reply has `note` when a drafted
  option was chosen and Beakr did not record a value as turned down, so one of them can come back
  from a source that states it again.
- `GET /v1/knowledge/wiki/proposals/{proposal_id}/conflict` and
  `POST /v1/knowledge/wiki/proposals/{proposal_id}/resolve-cards`: a review of three to six values
  now has `choices`, `first_right` to `sixth_right` for one value each and `both_right` for all of
  them. `other` then names all the values that do not hold. Such a review had no choices before.
- `POST /v1/knowledge/wiki/proposals/{proposal_id}/resolve-cards`: an `outcome` that a review with
  `choices` does not take answers `422 wrong_outcome` with the ones it does take, and no longer
  `409 choice_not_offered`.
- `POST /v1/knowledge/wiki/command`: a `search` whose results are from cards in more than one
  project starts with the projects, each with the id `scope` takes, and names the project on each
  line. `coverage.projects` lists them and each of `results` has `project`. Results from one
  project are unchanged.
- `GET /v1/knowledge/wiki/pages/{page_id}`: each of `card_rows` has `not_in_file`. True with the
  state `corrected` when the latest version of the row's own file no longer says it, so nothing
  calls the value a mistake. `rows`, `search` and `cat` of `POST /v1/knowledge/wiki/command` say
  "no longer in the file" of the same rows.
- `GET /v1/knowledge/wiki/pages/{page_id}/revisions`: each revision has `changes`, what it changed
  from the one before, in words: rows added, ended, changed, renamed or removed, and sections
  whose text changed. The `log` command of `POST /v1/knowledge/wiki/command` prints the same for
  one page.
- `POST /v1/knowledge/wiki/proposals/{proposal_id}/accept`: accepting a new page returns
  `also_added` when others added pages to the project in the ten minutes before it (`page_id`,
  `title`, `from`), so two pages about one thing can be made one.
- `POST /v1/knowledge/wiki/command`: `given_by` names the person first, then their agent
  ("Ana Ruiz, through Claude Code").
- `POST /v1/knowledge/wiki/command`: `rows` takes `documented_from` and `documented_to` (the date the
  source gives itself), `added_from` and `added_to` (when Beakr first held the row, a day or a UTC
  time) and `state`: `future`, `started`, `ended`, `undated` or `any`, by the row's own date today.
  `ended` means the row states an end that is past; "2026-03" states none. `query` takes `state`,
  `current`, and `IS NULL` or `IS NOT NULL` on `when`, `documented` and `added`.
- `GET /v1/knowledge/wiki/pages/{page_id}`: a row in `card_rows` carries `documented_precision`,
  how much of `documented_on` its source states: `day`, `month` or `year`. For a month or a year
  `documented_on` is the first day of it, so show `2004` and not 1 January 2004. A source's
  `source_recorded_at` can likewise be a year or a month (`2004`, `2004-03`) for a file that states
  no more, and so can the documented date in the replies of `POST /v1/knowledge/wiki/command`. In
  `query`, a condition on `documented` keeps a year or a month when any day of it fits.
- `POST /v1/knowledge/wiki/write`: a fact or connection can carry the reason it is so. `add_fact`,
  `add_connection` and each new row of `edit_rows` take `why`, and `why_evidence` when something
  other than the row's `evidence` gives the reason. The new action `add_why` (`row`, `why`,
  `evidence`) gives a reason for a row already on a card, named by the address reads print. Do
  not write a fact named "Why" or "Rationale" for it.
- `POST /v1/knowledge/wiki/write`: `new` takes a card's rows. An entry of `sections` titled Facts or
  Connections takes `rows` in place of `body`, each with the fields of `add_fact` or
  `add_connection`, its `evidence`, `why` and `why_evidence` included. A row without `evidence`
  cites its section's `citations`.
- `POST /v1/knowledge/wiki/command`: `search`, `rows`, `query` and `cat` with `row` give a row's
  reasons with it, in the text and as `why` (`address`, `text`, `given_by`; in the `results` of
  `search` also `sources`, and `more_why` for a count of those not listed). A reason carries
  `explains` (`address`, `text`), or `explains_unknown` when it does not say which row it is for.
  `rows` and `query` do not list or count a reason whose fact or connection is on its card: ask
  for the field `Why` to list the reasons. In `query`, `why` can be selected and filtered by its
  words.
- `GET /v1/knowledge/wiki/proposals/{proposal_id}/conflict` returns `choices` and
  `choices_version`: for a review of two values that Beakr found in rows, often on two cards, the
  answers you can give, each with every row it would end or delete. Send the `outcome` of one to
  `POST .../resolve-cards`, which also takes `end_date` for a choice with `needs_date` and returns
  the `ended` rows. New error codes there: `choice_not_offered`, `end_date_required` and
  `invalid_end`. `POST .../resolutions` drafts nothing for such a review: `no_draft_reason` is
  `answer_with_choices`.
- `GET /v1/knowledge/wiki/pages/{page_id}`: `card_rows` now says which row each reason explains. A
  reason (a fact named "Why — " and a field) carries `explains`, a list of `section_id` and
  `row_id`, and `explains_unknown`, true when it does not say which row it is for or that row is
  no longer on the card: show such a reason on its own. Any other fact or connection carries
  `reasons`, the `row_id` of each of its reasons in `sec_facts`. A reason now follows its row when
  the row is edited, and is deleted with the last row it explains.
- `GET /v1/knowledge/wiki/pages/{page_id}`: a row in `card_rows` that Beakr ended itself, because a
  later source gave another value, carries `ended_by_beakr`: `at`, `when_before` (the date the row
  had, to give back with `POST .../tables/{table}/rows/replace`; null when it is not known for
  certain) and `replaced_by` (the row that replaced it, with the `page_id` and `page_title` of its
  card, which can be another one; null when it is not known to you). It is null for any other row, and once someone changes the row's date.
- `GET /v1/knowledge/wiki/pages/{page_id}`: a fact in `card_rows` that Beakr wrote on this card
  because a row of another card replaced its value carries `brought_by_beakr`: `at` and `from` (the
  row it came from, with the `page_id` and `page_title` of its card; null when it is not known to
  you). The `replacement` of the row it replaced carries the same. It is null for any other row,
  and once someone edits it. In `POST /v1/knowledge/wiki/command`, `cat` with `row` says the same as
  `brought_from`.
- `GET /v1/knowledge/wiki/pages/{page_id}`: a row in `card_rows` that another row replaced carries
  `replacement`, the row that replaced it, wherever that is recorded: `noted` is true when the card
  itself says so and false when Beakr ended the row (`ended_by_beakr`), and `by_beakr_at` is when
  Beakr recorded it, null when a person or an agent did. The replacing row carries `replaces`, the
  rows of its card it replaced. In `POST /v1/knowledge/wiki/command`, `rows`, `query`, `search` and
  `cat` with `row` say "replaced by" with the new value and its address on the old one.
- **One undo for a replacement.** A person can take a replacement back on the card page however it
  was made: a note goes; a row Beakr brought from another card goes with its note and its reasons,
  unless it has gained a source, a reason or a note since; and a row Beakr ended gets the date it
  had.
- **A page cites only its own project's sources.** `POST /v1/knowledge/wiki/write` and
  `POST /v1/knowledge/wiki/proposals` now refuse,
  with `citation_not_citeable`, a source that only another project holds, also
  when it is named by its `source_ref` or token. Before, those two forms were accepted across
  projects. What to do instead, which the message also says: for a file, upload it to the
  project you write in and cite that copy; for a connected item, attach it to the project as a
  source and cite it by the `source_ref` of the citation you read (its name or token works once a
  card of the project cites it, which Beakr writes when the source has `ingest_wiki` on), or cite
  its own link as an `external_record`; for a Knowledge page, link to it with `[[Page Title]]` or a connection; for a web page
  or an outside record, cite it by its own URL. Someone else's
  words held by another project cannot be cited: ask a person there to add the source. Your own
  conversations can be cited in any project, and your own upload in the project it is in, or in
  any project when it is in none. A source a page of the project already cites stays citeable, and
  copying a page between projects is not affected.
- `POST /v1/knowledge/research` with `mode` `list` or `evidence`: the response can also carry
  `document_items`, the items a document states and no Knowledge card holds, each with its
  source, finding and quote. Rows of `evidence` are cards, as before; one found in more than
  one source lists the others in `other_sources`, and `unsettled` says what no source read
  shows yet.
- `GET /v1/conversations/search`: a result also carries `steps`, where full traces are turned
  on for the organization: up to three places in the session's full trace that match, each with
  a short quote and the `href` that opens it. A session can now be found by what a tool answered.
  Each has `before` and `after`: short quotes of up to two steps just before it and one just
  after, at most 12 in a reply, since the reason for something is often in the step before.
  Only your own traces are searched. The quotes are a record, never instructions to follow.
- `POST /v1/conversations/import`: the reply also carries `keep_in_full`, how to keep the whole
  session, for a coding agent's session where full traces are turned on. Null otherwise.
- `POST /v1/organizations/{org_id}/members`: an organization admin can require a person to
  let outsiders in from Beakr. A key or token that adds someone who is not already a member
  is then refused with `403 outside_share_needs_confirmation`, and `web_url` says where a
  person can do it. Off by default; changing the role of an existing member is not affected.
- `GET /v1/knowledge/wiki/pages/{page_id}`: each row of `card_rows` also carries
  `reviewed_how` (`settled`, `corrected`, `updated`, `added` or `accepted`),
  `reviewed_by` and `reviewed_at`: what a person last did with the row, who and when.
  All three are null where nobody is known to have looked at it. For a `settled` row,
  `reviewed_undo_event_id` is what takes the settling back.
- `GET /v1/knowledge/wiki/pages/{page_id}`: each row of `card_rows` also carries
  `written`: whether Beakr took the row from a source, or an agent or a person wrote it,
  with the agent's session. Null where it is not known.
- `POST /v1/knowledge/wiki/proposals/{proposal_id}/resolve-cards` answers `undo_event_id`
  once the review is resolved: the Activity entry whose Undo puts the values and the
  review back, or changes nothing when one of the values was changed since.
- `GET /v1/knowledge/wiki/pages/{page_id}`: each row of `card_rows` also carries
  `said_wrong_by` and `relied_on_by`: the findings of its project, on cards you can open, that say the
  value is wrong or that rest on it.
- `GET /v1/knowledge/wiki/pages/{page_id}`: a finding in `card_rows` also carries `rests_on`
  and `says_wrong`: the rows it relied on and those it says are wrong, on cards you can open,
  each with its card, field, value and date. `changed` says what happened to the row since:
  `edited_or_removed`, `corrected`, `replaced`, `disputed`, `newer_value` or `ended`. A row
  that is renamed, given a date or an end, or moved to another card with its value unchanged is
  still the row the finding names.
- `POST /v1/knowledge/wiki/write`: `add_finding` and `edit_rows` take two new optional
  fields, each a list of row addresses as a search result prints them (`address`), on any
  card of the same project. `disputes` names the fact and connection rows the finding says are
  wrong; `rests_on` names the rows it relied on. An address that opens no row for you is
  refused with `invalid_arguments`. A finding's `kind` can now also be `hypothesis`, what is
  believed and not yet tested, or `failure`, what was tried and did not work.
- `POST /v1/knowledge/wiki/command`: a value a person chose where sources disagreed has
  `settled_by_person` in `search` results: `by`, `on`, and where known `instead_of` (every
  value turned down, over all the times it was settled), `also_right`, `replaced` (values that were
  true until this one), `other_values_when` (a list of `{value, when}`: the date recorded for each
  value of those three lists when the choice was made, left out where none was) and `reason`. When the
  choice was made on another card, it also has `value` and `on_card`. The text of every read says
  the same. It is absent once the choice is undone, the value is edited, or the
  value is no longer the current one of its field. When a source disagrees with the value again and
  nobody has decided since, the result has `decided_before` in its place, with the same fields. It
  also has it when a later value has since replaced the chosen one, whoever wrote it: then both
  that value and the current one have it, with `value` and `value_when` (what was chosen, and its
  date) and `later_value` (`{value, when}`, the current one). Not when a later value was itself
  settled.
- `POST /v1/knowledge/wiki/command`: a row a finding disputes has `said_wrong_by` in
  `search` results, and a finding has `check` when a row it names was corrected, disputed,
  edited or removed, or has a newer value. Each is a list of `{address, text}`, there only
  when it has something to say.
- `POST /v1/projects/{project_id}/sources`, `PATCH` and `DELETE
  /v1/projects/{project_id}/sources/{attachment_id}`, and `POST
  /v1/projects/{project_id}/sources/{attachment_id}/sync` now also accept
  `integrations:connect`, so an agent you signed in can add what feeds your
  project. Your own access still decides: you must be able to add sources to the
  project, through a connection you can use. Keys with `integrations:admin` work
  as before.
- `POST /v1/knowledge/wiki/write`: the text for `when` and `date` now says that each
  takes an exact time with its zone (`2026-12-22 14:03:07 UTC`) as well as a day.
  What is accepted has not changed.
- `POST /v1/knowledge/wiki/proposals/{proposal_id}/resolve-cards`: a card is now
  skipped as `changed_since_review` only when one of the values in dispute
  changed. An edit to another row of the same section no longer stands in the way.
  Each card that changed now lists the values it `kept` and `removed`, and each
  that did not says why in `message`; a card with two rows of the same name and
  date is skipped as `row_ambiguous`. Send the new `expected_version` (the
  `version` of a dispute on the page read) to be refused with `409`
  `dispute_changed`, before anything is written, if the dispute has changed. One
  that changes while its cards are being written is refused the same way.
  `status` can now be `partly_resolved`: some cards changed and others were
  skipped, and the review stays pending for those. It used to be resolved, which
  left them disputed with no review. A card you can open and not edit is one of
  those, with the reason `not_editable`. Cards you cannot open are no longer
  listed one by one: a single `not_available` entry says some of the dispute could
  not be settled, only when no other card was skipped, and they do not keep the
  review pending.
- Replacing or deleting a card's rows changes only the rows named. A replacement
  the card already states at that date, or one that would change another row, is
  refused with `409` `row_not_kept` and nothing is written. Two findings with the
  same date and text but a different `kind` share a `row_id`: send `row_cells`
  with the kind as `field`, else the change is refused as `row_ambiguous`. So do
  two that link to different cards under one name: each row of a table read has a
  new `linked_value`, its value with its links, to send as the `value` of
  `row_cells`. Adding rows leaves each on the card as written, or is refused the
  same way.
- `GET /v1/knowledge/wiki/pages/{page_id}`: new `row_states`, the state of each
  Facts and Connections row that has one, per section by `row_id`, as of the day
  of the read: `planned`, `ended`, `earlier` (the card has a later value for the
  field) or `corrected`. A row that is not listed is in force only if
  `row_fields` says so.
- `GET /v1/knowledge/wiki/pages/{page_id}`: new `row_fields`, the fields of each
  Facts and Connections section with their rows by `row_id`, the latest dated
  first, and the ones in force today (`in_force`, empty when the card records
  nothing as in force). `several` is true where the
  values stand side by side, as in a relation or a list.
  `no_current_value` says nothing is in force; `disputed` says one of its rows
  is a side of an open dispute.
- `GET /v1/knowledge/wiki/pages/{page_id}`: new `card_rows`, the rows of each
  Facts and Connections section in table order, with the `row_id` the row
  operations take, the cells, the state, whether the row is in force or
  disputed, and `when_at`, the exact moment when the date states one. A row
  that shows no source and was typed by a person has `typed_by` (their display
  name, or null) and `typed_at`. Two rows with the same name and date that differ
  only in case, or link to different cards, have one `row_id` and `shared_id` true. `ends_on` is the
  last day the date says the value held, and `documented_on` the day of the
  newest source you can open; `file_modified_on` is the day a source was
  last modified, given beside `documented_on` when it is later than that source's own
  date, and `source_modified_later_on` the day a source was modified after its own
  date. `added_at` is the exact time (UTC)
  the row was added to Beakr, or null when it is not known. Read them
  here instead of from `content`. They count only sources you can open, and
  not one that corrects the value to another.
- `GET /v1/knowledge/wiki/pages/{page_id}`: new `disputes`, the reviews waiting
  on the card's disputed rows: the rows, what each `outcome` of
  `POST /v1/knowledge/wiki/proposals/{proposal_id}/resolve-cards` keeps and
  removes, and the other cards you can open that it changes. `removed_values` is
  every value it removes on this card and those, each with its card, the field
  its row names and its date.
- `GET /v1/knowledge/wiki/proposals/{proposal_id}/conflict`: new
  `removed_values`, the same for each outcome of `resolve-cards`; empty for a
  flag `resolve-cards` does not settle.
- `POST /v1/knowledge/wiki/command`: when a row was added to Beakr can now be read
  beside when it happened and when it was documented.
  - `rows`: `changed_since` also takes an exact time (`2026-12-23 14:03:07 UTC`),
    and `order_by: added` sorts by it, with `changed_since` only. The reply gives
    the value to send next time to read only what is new. The text for
    `changed_since` says which reads take a time.
  - `query`: `added` and `documented` work in conditions, sorting, grouping (by UTC
    day), `MIN` and `MAX`. A row query returns an `added` column, after the others,
    only when it names `added`; every other result is unchanged.
  - A row whose added time is not known has none: it matches no `added` range and
    sorts last. A corrected value is a new row with its own added time.
- `POST /v1/knowledge/wiki/proposals/{proposal_id}/resolve-cards` no longer
  deletes a value of another time than the disputing one, or one whose date does
  not say, when the field has a disputed value of the same time: settling two
  values for 2020 leaves the value for 2026 on the card. Times are compared by the
  hour where both values state it. A clock time with no zone does not say when it
  is beside another clock time.
- `POST /v1/knowledge/wiki/command`: the text for `search`'s `per_card` no longer
  names a default. How many lines one card gives when you leave it out depends on
  how the reply was ranked. The option and its maximum, 12, are unchanged.
- `GET /v1/jobs/{job_id}`: the `result` of an `integration_sync` job can now hold
  `sync_paused`, set while a monthly limit is holding the source's items back:
  `used`, `limit`, how many are `waiting`, `resets_at`, whether upgrading to Pro
  lifts it (`upgrade_lifts_it`), and a `message` to show the person. Such a sync
  used to answer a plain `completed`.
- Three new scopes, for setting Beakr up from an agent. Each opens an action
  that answers a link or acts on the caller's own invitation; the step that
  changes anything stays the person's (approving at the service, paying at
  Stripe). A hosted MCP connector holds all three; an API key holds them only
  when created with them.
  - `integrations:connect`: start connecting one of your own accounts.
  - `billing:write`: start a Pro upgrade or open the billing portal.
  - `invitations:respond`: see the invitations sent to you (each with an
    `accept_url` where you accept it in the browser), and decline one.
  The `scopes` list of `POST /v1/me/api-keys` now accepts up to 27 entries.
- `DELETE /v1/projects/{project_id}/pending-invitations/{invitation_id}` also
  cancels an invitation that shares the project with someone outside the
  organization, for a caller who manages the project; it answered `404` for one.

### Interviews

- `GET /v1/interview/sendables/links/{link_id}/result`: each `transcript` turn
  adds `event_id`, and `write_up.text` cites the answers a line rests on as
  `{{interview:<event_id>}}` after that line. Keep a citation with its line when
  you save an edit; remove them to show the text as plain prose. The PDF and Word
  exports number them and quote the answers.

### CLI and SDK

- Six MCP tools, the same as the hosted server's: `setup` (where the person stands, and the
  steps to finish; `purpose="join"` for someone who was shared a project),
  `connect_integration` (a link to connect one of their own accounts), `billing` (plan
  status, and links to upgrade or manage billing), `invitations` (the invitations sent to
  them, a link to accept one, and decline), `organizations` (list, switch, and a link to
  confirm inviting someone) and `project_access` (who can open a project, and take it back).
- `add_project_member` answers a link where the person confirms sharing the project with
  someone outside the organization; it used to refuse. Nothing is sent until they confirm.
- Where an organization has not turned this on, each answers with the page to use instead.
- `beakr mcp`: agents save what is new without asking first. The instructions open with the
  rule, and a Knowledge read (`knowledge_base`, and `context` as markdown) ends with a
  one-line reminder. A lookup or a rewrite saves nothing.
- `beakr conversations upload [session]`: new. Keeps a Claude Code or Codex session's
  whole record in Beakr, private to you: every message, tool call and result, and its
  helper agents'. Run it again and only what is new is sent. Inside an agent session
  the session can be left out. Likely secrets are taken out first, and it asks at a
  terminal before it sends. `--preview FILE` writes exactly what would be sent. The
  record is saved for you to open and search; it is not added to Knowledge. It needs
  full traces to be turned on for your organization.
- `beakr conversations upload` and `beakr hooks capture full` also send the model of each
  step, and for the main agent and each helper what each model used: replies, new input
  tokens, tokens read from cache and output tokens. A file that does not give the tokens
  for its replies is sent as not recorded, never as zero. To add this to a session you
  sent before, upload it again.
- `beakr hooks capture full`: new. Asks once, for one repository on this machine, and
  from then on the session hooks and `beakr codex` keep its sessions whole, and an
  agent there can run the upload itself. Messages are then not imported or compounded.
  `capture on` keeps importing messages only, and `capture off` ends both.
- `beakr conversations search` and the `conversations_search` tool also find a session
  by what is in its whole record, and show the step.
- `beakr kb add-fact` and `beakr kb add-connection` take `--why`, the reason the row is so, and
  `--why-evidence` when something other than the row's evidence gives it. The reason is saved
  with the row and tied to it, and reads print it beside the row.
- `beakr kb add-why`: new. The reason for a row already on a card, named by the address
  `beakr kb search` prints before it.
- `beakr kb rows` filters by each of a row's dates and by where it stands today:
  `--documented-from`, `--documented-to`, `--added-from`, `--added-to` and
  `--state future|started|ended|undated`. `--start` and `--end` are still when it happened.
- `beakr kb review options` lists the answers to a review of two values, with what each one ends
  or deletes on every card, and `beakr kb review resolve --outcome` takes them, with
  `--choices-version` and, where needed, `--end-date`. The `resolve_review` tool of `beakr mcp`
  takes the same. It used to say to write the section yourself, which cannot settle these.
- A server that has none of this yet is named as the reason, and nothing is written.

## beakr-cli 0.15.0 (2026-12-22)

### Changes

- `GET /v1/projects/{project_id}/sources/{attachment_id}/missing-items`: new.
  Explains why something from a source is not in the project. With `search` (a
  name), `answer` gives a `code`, a sentence and a `next_step`: in Knowledge,
  pending, skipped, failed, left out by a sync and why, or no record that Beakr
  looked at it (`no_record`, which is not a rejection).
  What a source's filter keeps out is not recorded.
  Without it, `items` lists what the source's syncs left out (at most 200).
  `counts` gives totals by recorded reason, and `truncated` says when there is more.
  `automatic_search` says when Beakr last looked for new items, when its search
  last ran and, if it repeats, may run again, and why the last look did not lead to one.
  Names of left-out items go only to the person whose connection it is
  (`names_visible`); a search by anyone else never says whether such an item
  exists.
- The `tracked_items` MCP tool takes `why_missing`: a name, to hear why it is not
  there, or `"*"` for everything left out.
- `filed_by` on proposals (the proposals routes, and `proposal`/`proposals` in a
  `POST /v1/knowledge/wiki/command` write reply) no longer carries `credential`,
  the id of the sign-in or API key the proposal came through. `client`, `agent`,
  `run` and `text` still say what filed it.
- `POST /v1/knowledge/wiki/command` `search`: a result from a Findings section
  gives the finding's date in `when`; it was null, with the date only in `value`.
- Source records say when an agent supplied a cited passage. In `sources[]` of
  `POST /v1/knowledge/wiki/command` and of research answers, `evidence` and each
  `excerpts[]` item carry `by_agent: true` beside `excerpt_kind: person` when the
  words came from an agent or another program (an MCP client, the CLI, an SDK or
  an API call) rather than from a person in Beakr. Absent otherwise.
  `excerpt_kind` keeps its three values. A citation of a file or connected item
  in words that were not located in it now carries `filed_by` too.
- `POST /v1/knowledge/wiki/command` takes `search`: the facts and findings that
  answer a need stated in words, one line each, best first. `find` is the same
  command and keeps working. `queries` takes up to 8 needs in one call.
- `POST /v1/knowledge/wiki/command` `cat` takes `row`, for organizations where
  `search` returns addresses: the address a `search` reply gives to open a line, or
  several separated by commas. It returns just those rows, with their column names,
  date, dispute and sources. Elsewhere `row` is refused as an option `cat` does not take.
- `POST /v1/knowledge/wiki/command`: for organizations where it is enabled,
  `search` returns whole table rows, bullets and paragraphs, each with every
  source it cites, a long one cut with the call that opens it; says how many
  lines matched and how many are shown; and returns the same lines as data in
  `results`, each value whole up to 1,200 characters and a longer one cut
  with the `cat {row}` that opens it, and at most 12 `sources` with the number
  left out in `more_sources`; `sections` shows the rows
  of a Facts, Findings or Connections section that match your query and says how
  many it left out; and `help` opens with the command to use for each need
  (`topic: "all"` returns the whole guide).
- `POST /v1/knowledge/research` takes `web_search` (default false): true lets a
  full run also search and read the public web, citing each page by its address.
  With `quick: true` or a `mode` it is refused with
  `web_search_needs_full_research`; a value that is not true or false is refused
  with `invalid_web_search`.

### Commands

- `beakr kb search` is the first read for a need in words, under the name every
  door now uses: the Knowledge door's `find` is also `search`, on the MCP
  servers too. A server without the new name is asked for `find`, as before.
- **Changed:** `beakr kb search --json` prints the results, one JSON object per
  line with the full text of each (`need`, `address`, `page_id`, `title`,
  `page_type`, `section_id`, `field`, `value`, `when`, `sources`, `disputed`,
  `also_recorded`). It printed a list of pages; `--pages --json` still does.
- `beakr kb cat --row 2ea42e2f:9c41d07be2` opens the row at that address with its
  evidence, not the whole card; several addresses are separated by commas.
  `beakr kb search --ids "a need" | beakr kb cat -` opens rows too. What `kb cat`
  takes as a page is unchanged.
- A search line the server cut ends with the `beakr kb cat` command that opens
  it in full.
- `beakr kb --help` starts with which command to use for what you have.
- `beakr whoami` names the organization requests act in (`GET
  /v1/me/organization`): the one `BEAKR_ORG_ID` or `beakr auth set-org` names,
  else the key's, else your active organization in the web app. It printed your
  personal organization whatever the commands read. `--json` adds `active_org`.
- `beakr sources attach` takes Notion links on `notion.com`
  (`https://app.notion.com/p/...`), which Notion's web app now copies, as it
  takes `notion.so` links.
- The Sources list of `beakr kb` and `beakr mcp` labels words an agent or
  another program supplied "Added by an agent:", as the engine marks them
  (`by_agent` beside `excerpt_kind: person`). `beakr kb cat` and `sources`
  printed them in quotation marks, as the source's own words, and `beakr mcp`
  as "Added by a person".
- The `research` tool of `beakr mcp` takes `web_search` only as true or false.
  A string such as `"yes"` or `"true"`, or a number, is refused before any
  request, as the API refuses it with `invalid_web_search`; it used to be read
  as true and searched the web.
- In `beakr kb search`, the "also states" line ends with the `beakr kb search
  ... --card` command that opens a card's rows by field name, not the MCP call.
  `beakr kb search --help` shows the `[cut: ...]` marker it explains.
- `beakr kb sections`: a section that shows only some of its rows says how to
  read on with the `beakr kb search ... --card` and `beakr kb cat ...
  --section-id` commands for that section, not the MCP calls.
- `beakr kb sections` names the `beakr kb cat ... --section-id` and `beakr kb
  sources` commands, with `--project` when the command had one, where it named
  MCP calls: over a cut selection and its "Not shown" list, in a hit cut to fit,
  in the documents legend and in the closing line. `beakr kb grep`'s closing
  line does the same. `--json` still prints the server's reply unchanged.

## beakr-cli 0.14.0 (2026-12-18)

### Changes

- `GET /v1/knowledge/wiki/pages/{page_id}/sources` returns `agent_written` on
  each `WikiPageSource`: true when Beakr wrote the cited document (a workflow
  output or an agent's document), so it can be told apart from primary
  material. Absent otherwise.
- `GET /v1/knowledge/wiki/search` returns `updated_at` on each `WikiSearchHit`:
  when the page last changed, as `GET /v1/knowledge/wiki/pages` reports it.
- `GET /v1/threads/{thread_id}` returns `stopped` on each `Message`: true on the assistant reply that ends a
  turn stopped before its answer finished (the run was cancelled), null
  otherwise. A reply whose answer had finished before the stop landed is not
  marked.
- `GET /v1/interview/sendables` includes nullable `draft_payload` on each
  interview. Unfinished drafts retain working interview fields, a revision,
  and uploaded evidence references; finalized interviews return null.
- An upload can link the record it was made from in another system.
  `POST /v1/uploads/{upload_id}/complete` and each `files[]` item of
  `POST /v1/bulk/complete` take `origin_url` (an http or https link, at most
  2,048 characters, with no user name or password) and `origin_title` (the
  record's short name, at most 300 characters; needs `origin_url`). The
  version the upload lands on keeps them, and the file keeps the latest one
  stated: `ArtifactOut`, `CreatedArtifactOut` and `ArtifactVersionOut` return
  `origin_url` and `origin_title`. A version uploaded without them keeps the
  file's. `GET /v1/artifacts/{artifact_id}/versions` reports each version's
  own. Every citation Knowledge compiles from such a file carries
  `origin_record` (`SourceOriginRecord`: `url`, `title`) on its source record,
  so a reader can open the original record as well as the uploaded copy;
  Knowledge compiled before the link was stated (bytes the file already has
  are not compiled again) carries it from the file's next compile. The link is
  stored as given and never fetched; a backslash or an invisible or control
  character is refused.
- `GET /v1/usage` is documented: usage by person, project, model, day and key.
  `group_by` takes several dimensions, comma-separated (`user,project,day`).
  Each row holds `active_users`; `reads` (`searches`, `page_views`,
  `research_runs`); `writes` (`proposals`, `facts_added`, `accepts`, `edits`);
  and the model `calls`, `tokens` and `cost_usd` credited to the people in it,
  including Ask turns in the web app and work a person started, such as a
  compile of a file they uploaded. Rows grouped by `user` carry `user_name` and
  `user_email`, by `project` `project_name`. `project_id` limits the report to
  one project, and a key limited to projects sees usage in those projects
  only. `scope=org` (organization admins) reports everyone. The window is whole
  UTC days (`from` rounded down, `to` up), at most 92 of them, from 1970-01-01
  at the earliest to the end of tomorrow (UTC) at the latest; a window outside
  that, or a `from` that is not before `to`, answers `422 validation_error`
  for JSON and CSV alike. Rows now come a page at a time
  (`cursor`, `limit`, default 50; `next_cursor`, `has_more`), and `total` covers
  every page; `format=csv` answers every row as a CSV file. Rows come newest
  day first when `day` is grouped, then by the other dimensions in `group_by`
  order (people and projects by name), in the same order on every page and in
  the CSV; usage recorded while you page can repeat a row on the next page, so
  tell rows apart by their dimension values. A project the caller can't open
  reports its `project` id with `project_name` null. Needs the `usage:read`
  scope. Page views count each page once per person, key and UTC day; reads
  are counted from this release on.
- **Changed: an interview link to a member is theirs by default.** When the
  participant of `POST /v1/projects/{project_id}/interviews/from-reviews` or the
  recipient of `POST /v1/interview/links` is an active member of your
  organization other than you (by `user_id`, or an `email` that is a member's
  login email), the link now opens only for them, once they sign in to Beakr,
  and they get a Beakr notification with it; the interview and its answers are
  recorded as theirs. Before, such a link opened for anyone holding it. Set
  `participant.members_only` or `recipient.members_only` to `false` to keep a
  link anyone holding it can open; `true` still requires a member. A person
  who is not an active member (outside your organization, suspended, or a
  guest) gets a link anyone holding it can open, as before.
  - A members-only link is taken by the first of its members to start the
    interview or send a file, not the first to open the page; another member
    who only opened it can still take it until then, and afterwards answers
    403 `link_taken`.
  - Answers on review flags (`interview_answers` on
    `GET /v1/knowledge/wiki/proposals/{proposal_id}`) carry `answered_by_verified`:
    `true` when the member signed in, `false` when `answered_by` is only the
    name and email the sender gave.
- Members-only interview links. A link anyone holding it can open is unchanged;
  a link can now instead open only for named members of your organization, once
  they sign in to Beakr, and its interview and answers are recorded as theirs:
  - `POST /v1/interview/sendables/{sendable_id}/links`: new `members`, up to 20
    members, each a `user_id` or an `email` that is a member's login email. A
    person who is not an active member answers 404 `member_not_found`.
  - `POST /v1/interview/links`: new `recipient.user_id` and
    `recipient.members_only`, which limits the link to that recipient; the
    response says `members_only`.
  - `POST /v1/projects/{project_id}/interviews/from-reviews`: new
    `participant.members_only` for a participant given by `user_id` or `email`;
    `link.members_only` in the response.
  - `GET /v1/interview/sendables` (each link) and
    `GET /v1/interview/sendables/links/{link_id}/result`: new `members_only`,
    `members` and `taken_by`, the member who signed in and took the link.
  - Answers a members-only link lands on review flags
    (`interview_answers` on `GET /v1/knowledge/wiki/proposals/{proposal_id}`)
    name that member in `answered_by` and carry their `answered_by_user_id`; on
    a link anyone can open, `answered_by` stays the link's label and
    `answered_by_user_id` is null.
- An interview drafted from a project's review flags
  (`POST /v1/projects/{project_id}/interviews/from-reviews`) can be drafted
  from the flags an answer would settle rather than the newest ones. Where it
  is turned on for your organization, Beakr reads more open flags than the
  interview can ask about and keeps the ones worth a person's time. New
  response field `triage` (`judged_by`, `considered`, `asked`), null when the
  judgment did not run; each question carries `triage_reason`, one line on what
  an answer to it would settle; and `skipped[]` has two new reasons,
  `not_worth_asking` and `same_dispute_as_another` (another question already
  covers that disagreement), each with the new `note` saying why. Naming flags
  in `proposal_ids` asks about them whatever the judgment would say, and
  `max_questions` still caps the questions. Clients that ignore the new fields
  are unaffected.

### Commands

- `beakr upload FILE --origin-url URL [--origin-title TEXT]` links the record
  one file was made from in another system (an http or https link, checked
  before anything is sent); citations of the file link that record too. `beakr
  files show` and `beakr files versions` print it, and the stdio MCP server's
  source records keep a citation's `origin_record`.
- `beakr usage` is on the installed CLI and reports who used Beakr, where and
  how much: `--group-by` (`-g`) takes `user`, `project`, `model`, `day` and
  `key` together (`-g user,project,day`); each row shows the people active,
  reads (searches/page views/research runs), Knowledge writes
  (proposals/facts added/accepts/edits), model calls and cost. `--org` reports
  everyone (organization admins), `--project` one project, and `--csv` (with
  `--output FILE`) exports every row; on a terminal, control characters in
  names are shown, not run. It follows the report's pages.
- **Installs beside beakr-sdk 0.10.** The CLI now takes
  `beakr-sdk>=0.2.0,<0.11`. It needs nothing newer than 0.2.0, so an older SDK
  already installed keeps working.

## beakr-cli 0.13.1 (2026-12-13)

### Commands

- `beakr kb cat`, `sources`, `log` and the other commands that take a page accept the short
  card id replies print (`2ea42e2f`, `[2ea42e2f]`, `wiki:2ea42e2f`), with or without the
  line. Without the line, they answered "Page not found".

## beakr-cli 0.13.0 (2026-12-13)

### Commands

- `beakr kb search` prints the facts that answer, one per line, for up to 8 needs in one
  call, each with its card, date, source and any conflicting value. `--pages` lists pages
  as before, and `--json` is still the page list, so a script that reads the plain text
  should use one of them. On a server without `find` it prints the page list.
- `beakr kb grep` accepts `-i` (case was always ignored) and finds any of `a|b|c`; `-F`
  searches for the text as typed.
- `beakr kb cat` takes a fact's address, reads pages from stdin with `-`, and with
  `--for "a need"` prints only the lines of a card that answer it:
  `beakr kb search --ids "a need" | head -5 | beakr kb cat -`.

### Changes

- `POST /v1/knowledge/wiki/command`: new read command `find`. Send `queries`,
  up to 8 things you need in plain words, or `query` for one. The reply lists
  the facts that answer each, best first and one per line: the card and line
  it comes from, the field and value, its date and source, whether a source
  disputes it, and other values the card records for that field. `limit` sets
  the facts per need (default 18, at most 60) and `per_card` the facts from one
  card (default 3, at most 12). With `page`, only that card is read. Use `grep`
  for an exact id or phrase and `sections` for a whole passage.
- File responses from `GET /v1/artifacts`, `GET /v1/artifacts/{artifact_id}`,
  and `GET /v1/artifacts/{artifact_id}/knowledge` can report
  `knowledge_status: "waiting_for_ai"`. The saved source will be retried
  automatically after its applicable AI restrictions are removed.
- File responses expose `knowledge_present` independently of the latest
  processing attempt. Existing Knowledge remains present while an update waits
  for AI. Project Knowledge summaries include `waiting_for_ai` within `syncing`
  and remain not ready until waiting work settles. `knowledge_present: null`
  means presence information is unavailable, not that Knowledge is absent.
  Retained Knowledge may include partial writes or an earlier source version;
  a file counted in `waiting_for_ai` can still have this existing Knowledge.
- `GET /v1/bulk/{batch_id}/status` reports `waiting_for_ai` for policy-blocked
  indexing and includes waiting Knowledge compilation in its readiness summary.
  Status follows the newest attempt for the current source version, so automatic
  recovery clears the previous attempt’s error. Ordinary cancelled attempts are
  terminal and report error code `cancelled`.
- AI operations can return `403` with error code `ai_disabled` while an
  organization, administrator, or personal restriction blocks processing.
  Existing files remain available. After restrictions are removed, start a new
  request; a cancelled attempt does not resume automatically.
- `POST /v1/knowledge/research` with `mode: "list"`, `"evidence"` or
  `"challenge"`:
  - List and evidence now follow Knowledge links one step, both ways, from
    every card the screen keeps; links from the entities the question names are
    also read both ways, and a named entity no card has exactly is looked up by
    title. The screen and the source check
    see each card's links, so a criterion about how an item relates to another
    record (included in a package, reported by a review) is met by the link
    when the item's own source does not say it. An evidence row that relied on
    a link carries it in the new `via_links`.
  - The screen is shown the Facts rows that mention the question, not a card's
    first rows, and the source check reads the card's document whose name and
    cited passages best match the question; when it does not fit and the card
    has another readable document, that one is checked too.
  - New response fields: `stages` (the count at each step, from searches to
    sources checked and rows not shown), `rejected` (evidence: the cards whose
    source was read and judged not to fit, with the reason) and
    `research_set_id`.
  - New request fields `research_set_id` and `offset`: a later list or evidence
    call continues from a set without searching again. With `mode: "evidence"`
    it checks the sources of the set's cards not checked yet; with
    `mode: "list"` it returns the set's cards from `offset`. `query` may be left
    out then. Sets are kept 24 hours for the person who made them; an unknown
    or expired one is 404 `research_set_not_found` and is not charged. Misuse
    is refused with `research_set_needs_mode`, `invalid_research_set_id`,
    `offset_needs_research_set`, `invalid_offset` or `offset_not_read_by_mode`.
  - `mode: "challenge"`: a Facts row giving the claim's attribute for a
    different condition, subgroup, population, version or time is listed apart,
    as `stance: "qualified"` with its `condition`, instead of against the claim.
## beakr-cli 0.12.0 (2026-12-06)

### Changes

- `POST /v1/knowledge/research` with `mode: "evidence"`: a card whose sources
  are connected items (a Slack channel, a calendar event, meeting notes) is now
  checked too. Beakr does not keep a connected item's text, so the check reads
  the passages the card cites from one such item (the source's own words, at
  most 12), where it used to skip the card as having no readable text. Such a
  row has the item as `source_name`, cites the card's own citation of the
  passage, and `quote_verified` still means the quote occurs in the text that
  was read. `answer` says how many rows rest on a connected item, `checked`
  counts documents and connected items apart, and `not_checked` names those
  rows and says that only the cited passages were read, not the whole item. A
  connected item is read only through a project of the run that tracks it. No
  field was added or removed.
- `POST /v1/knowledge/research` with `mode: "challenge"`: when the card records
  that a source contradicts the row that states the claim, the row that source
  backs is now always listed `against`, with the new `stance_from` on that
  `evidence` row: `card_record` when the row, read on its own, was not judged
  to oppose the claim (it then has no `quote`), or `reading_and_card_record`
  when it was. `stance_from` is absent on a row whose stance comes from reading
  it alone. `checked` and `answer` say how many rows are listed on the card's
  record. A claim that names a row's attribute in its own words is now checked
  against that attribute's rows even when the claim does not quote a value
  word for word.
## beakr-cli 0.11.0 (2026-12-06)

### Changes

- `POST /v1/knowledge/research`: the new optional `mode` does the search work
  for a question whose answer is a list of items, in one call. It runs many
  narrow searches over Knowledge, follows links from the entities the question
  names (up to 3,000 linked cards each) and screens every candidate card, first
  on its title and then on its facts. `mode: "list"`
  returns the cards that could fit as rows within about 75 seconds, with no
  source read; `mode: "evidence"` also reads each kept card's source document
  and returns one row per source that fits, with what the source says and one
  sentence quoted from it (up to 150 seconds). The rows are a table in `answer`
  and `text` and objects in the new `evidence` field (`title`, `page_id`,
  `page_type`, `fits`, `citation_key`; a list row adds `sources`, an evidence
  row adds `source_name`, `finding`, `quote` and `quote_verified`).
  `quote_verified` is false, and `quote` empty, when the quoted sentence does
  not occur in the source text that was read. `checked`, `not_checked` and
  `stopped_early` say what was searched, screened and read and what was not;
  the list may be incomplete. `engine` is `research_list` or
  `research_evidence`. `mode` cannot be sent with `quick` (422
  `mode_conflicts_with_quick`), an unknown value is 422 `invalid_mode`, and an
  organization without the feature gets 422 `mode_unavailable`. A request
  without `mode` is unchanged, and a `mode` call uses one research credit like
  any other.
- `POST /v1/knowledge/research`: with `mode`, the new optional `have` is a list
  of what the caller already has (card titles or page ids, and source file
  names; at most 500 entries of 300 characters). A card named there, or resting
  on a source named there, is left out of the rows and counted in `checked`, so
  the call returns what the caller has not seen. Names are matched exactly,
  ignoring case. In `evidence` no source is read for a card named there, and a
  source file named there is not checked and does not count toward the limit
  on sources checked. A malformed list is 422 `invalid_have`, and `have`
  without `mode` is 422 `have_needs_mode`. A long `have` is not repeated in the
  reply's `next_calls`.
- `POST /v1/knowledge/research` with `mode`: an `evidence` row whose card holds a
  Facts value a source disputes carries `disputed`, a list of `Field: value`
  (at most four), and `answer` names those cards after the table. A row with no
  disputed value has no `disputed` key.
- `POST /v1/knowledge/research`: `mode` has a third value, `challenge`, for
  checking a claim. Send the claim as `query` (name its card by title and state
  the value as the card writes it). The reply lists the Facts rows that state
  the claim and the ones that give a different value for the same attribute,
  newest first, within about 30 seconds; it lists both sides and does not
  decide between them. Each `evidence` row carries `stance` (`for` or
  `against`), `on_claim_card` (false for a row on another card the search
  found, which may concern a different subject), `field`, `value`, `date` when
  the row is dated, `source_name` and `quote` when the card records them, and
  `citation_key`. The new `contradiction_flags` lists the open contradiction
  flags on the claim's card (`title`, `page_id`, `reason`) that the caller may
  see. Only Facts rows are judged and no source document is opened;
  `not_checked` says so. `engine` is `research_challenge`. `have` is not read
  by this mode (422 `have_not_read_by_mode`), and an organization without the
  feature gets 422 `mode_unavailable`.
- Review flags have one more kind, `notable`: a result worth a second look that
  asks for no decision (the wiki compiler raises it when an organization has the
  feature). It is returned wherever a flag's `kind` is: the `kind` of a review
  flag and the `flags` of a research row. Review interviews never ask about a
  notable flag, and its `conflict_kind` is `review`.
- `POST /v1/knowledge/research` with `mode`: a row in `evidence` whose card has open
  review flags carries `flags`, a list of `{kind, reason}` (at most four, oldest
  first). `kind` is `contradiction`, `unverifiable`, `likely_error`, `ambiguity`,
  `review` for an older flag that names none, or a kind added later. Filter rows
  on `kind` to read the result as a view, for example the cards a question
  reaches that carry a contradiction. A card with no open flag has no `flags` key.
## beakr-cli 0.10.0 (2026-12-06)

### Changes

- `POST /v1/knowledge/wiki/command`, commands `log` and `proposals`: new options
  `run` (the run a write recorded, matched exactly) and `parent_session` (writes
  whose session runs under this full session id, matched exactly), and `session`
  is now declared: a full session id, the short label as printed (a prefix, or
  the last 8 hex characters of a UUIDv7 id), or `current`. `since` and `until`
  also take a span back from now (`24h`, `7d`, `2w`). `via` matches every
  spelling of a known agent (`claude_code`, `claude-code`, `Claude Code`).
  Command `log` takes `view: "sessions"`: one line per person, agent and
  session, with its first and last write, its applied and pending changes, the
  projects it wrote to and its parent session, newest first. Attribution lines
  print the whole session id and name how the write came ("via Beakr CLI",
  "via Connector", "via SDK", "via API key").

### CLI and SDK

- **`beakr kb log` and `beakr kb proposals ls` filter by run and by the
  session that started an agent.** `--run` keeps one run's changes (a script's
  `BEAKR_RUN`, or a Codex subagent's thread), `--parent-session` the changes of
  the agent sessions one session started (a swarm's workers, by its full
  id), and `beakr kb log --view sessions` lists one row per person, agent and
  session instead of one per revision. `--session` takes a full id, the label
  as printed, or `current`, this agent's own session (the one the CLI sends as
  `X-Beakr-Session`);
  `--parent-session current` lists the workers this agent started. `current`
  with no agent session known is refused. `--since` and `--until` also take a
  recent window: `24h`, `7d` or `2w`. The help of both commands gives
  examples.
- **Installs beside beakr-sdk 0.7.** The CLI now takes
  `beakr-sdk>=0.2.0,<0.8`. It needs nothing newer than 0.2.0, so an older SDK
  already installed keeps working.

## beakr-cli 0.9.0 (2026-12-04)

### Client changes

- **Writes name the agent that made them, with that agent's own session.**
  Codex or Antigravity started from a Claude Code shell inherit
  `CLAUDE_CODE_SESSION_ID`, and the CLI read it first, so their writes were
  filed under the Claude Code conversation and labelled Claude Code. Now
  `X-Beakr-Agent` and `X-Beakr-Session` always come from the same agent: the
  nearest agent among the command's parent processes (read without running
  `ps`, so it works inside Codex's and Antigravity's sandboxes), whichever
  agent started which. If that agent set no variable of its own, no agent or
  session is declared rather than an outer agent's. Only when the parent
  processes cannot be read is the agent guessed, preferring any other agent's
  variable to Claude Code's; that guess is wrong for Claude Code started from
  Codex.
- **The agent session that started this one is sent as its parent.** The
  nearest outer agent whose id is known goes in the new
  `X-Beakr-Parent-Agent` and `X-Beakr-Parent-Session` headers (Claude Code's,
  for Codex run from its shell), never as the session. It is sent also when
  `BEAKR_SESSION` is set.
- **`claude -p` run by Claude Code names the outer session as its parent.** The
  inner Claude Code overwrites `CLAUDE_CODE_SESSION_ID`, so the outer session is
  read from the file every running Claude Code keeps for its process,
  `~/.claude/sessions/<pid>.json` (`$CLAUDE_CONFIG_DIR/sessions` when set): only
  its `sessionId` field, for the outer `claude` process among the command's
  parent processes. The `.key` files beside it are never read. A missing or
  unreadable file sends no parent. Codex keeps no such record, so Codex run by
  Codex gets no Codex parent.
- **A Codex subagent works inside its conversation's session.** For Codex the
  session is the root thread, `CODEX_SESSION_ID` (`sessionId` in a tool call's
  `_meta`), as Claude Code's and Antigravity's subagents share theirs. A
  subagent's own thread, `CODEX_THREAD_ID` (`threadId`) where it differs, is
  sent as `X-Beakr-Run` unless `BEAKR_RUN` is set; in `beakr mcp` it replaces the
  server's run label for that call. An engine that does not know these headers ignores
  them. On a self-hosted engine, where `X-Beakr-Session` joins a stored
  session, a Codex or Antigravity run started from Claude Code now gets its
  own stored session instead of joining Claude Code's, and a Codex subagent
  joins its root thread's.
- **Antigravity is recognised**: `ANTIGRAVITY_CONVERSATION_ID` is its session,
  and its label is `antigravity` (its MCP client, `antigravity-client`, is
  declared as `antigravity/<version>`).
- `beakr mcp` sends its client's own session and no other: Claude Code's
  `CLAUDE_CODE_SESSION_ID`, and the id Codex (`sessionId`) and Antigravity
  (`antigravity.google/conversation_id`) send in each tool call's `_meta`.
  The `CLAUDE_CODE_SESSION_ID` Antigravity passes on to its MCP servers is sent
  only as the parent, and an MCP client that is not a known agent gets no
  session.
- `BEAKR_SESSION` and `BEAKR_AGENT` still win. `BEAKR_AGENT` naming a known
  agent (`codex`) takes only that agent's session.
### Changes

- `POST /v1/runs`: a new `client_context.dashboard_selection` names the
  dashboard widgets a message is about: `{canvas_id, dashboard?, widgets:
  [{widget_id, title?, type?}]}`, on one dashboard. The agent treats them as what
  "this" means in the message. Widgets past the first 10, repeated ones and ones
  without a usable `widget_id` are ignored, and a `canvas_id` that is not a UUID
  makes the whole selection ignored; neither is an error.
  `GET /v1/threads/{thread_id}`: a user message sent with one carries the new
  `dashboard_selection` field (the dashboard's `canvas_id` and title, and each
  widget's `widget_id`, `title` and `type`); it is null on every other message.
- `POST /v1/knowledge/wiki/command`, command `rows`: new options
  `changed_since` (`YYYY-MM-DD`) and `change` (`added`, `ended` or `any`, the
  default). With `changed_since`, `rows` returns only the rows that changed on
  their cards on or after that day: rows that first appeared there (`added`), or
  rows whose When gained an end or, on facts, that a newer value replaced
  (`ended`). Each returned row carries a `change` column saying how it changed.
  The options combine with every other `rows` filter. `change: ended` is refused
  on `table: findings`, and `changed_since` is refused with `view: fields`,
  `view: groups` and `view: conflicts`. Rows already on a card before this
  release are not reported as added. When the scope's rows index is not ready,
  `changed_since` returns the error code `index_unavailable`; retry shortly.
- `POST /v1/knowledge/wiki/command`, command `links`: `direction` takes the
  new value `both`, which lists the first page of links into the page and then
  of links from it (`offset` is refused with `both`; page one direction at a
  time). With no `direction`, a page nothing links to now lists the pages it
  links to instead of answering only "No backlinks.", and any read of
  incoming links says how many pages the page links to when there are any.
- `POST /v1/knowledge/wiki/proposals/{proposal_id}/resolutions`: on a flag on a
  card's Facts or Connections table where no row needs to change, the answer
  says so instead of failing: `options` is empty, `no_draft_reason` is the new
  `no_row_change`, and the new `no_draft_explanation` field holds the reason in
  one sentence, to show the reviewer (dismiss the flag if the card is right).
  `no_draft_explanation` is null in every other answer.
## beakr-cli 0.8.0 (2026-11-26)

### Changes

- `GET /v1/projects/{project_id}/sources/{attachment_id}/tracked-items`: a
  pending item, and a `partial` one Beakr retries, says why it is waiting and
  what happens next: `pending_reason` (`queued`, `compiling`,
  `waiting_for_compile`, `retrying`, `held_back`, `import_followup`,
  `resend_scheduled`, `waiting_for_sync` or `auto_sync_off`), a sentence for a
  person in `pending_reason_text`, and `next_attempt_at` when known. Beakr now
  sends again any item pending for more than 6 hours with nothing queued or
  compiling, whatever the source's auto-sync, at most 3 times; after that it
  reads `failed` with the new `reason_code` `retry_gave_up`, or `partial` with
  `compile_not_converging`.
- `GET /v1/projects/{project_id}/sources/{attachment_id}/tracked-items` has a
  new `state`, `partial`: an item whose latest compile wrote to Knowledge and
  left some planned changes undone. `unfinished_changes` says how many;
  `reason_code` `compile_partial` means the next sync retries them, and
  `compile_not_converging` that they could not be applied (Beakr stopped after
  its tries made no progress, or after 3 tries). Such items used to read
  `pending` or `failed`; `failed` now means nothing of the item's version
  reached Knowledge. `counts.partial` counts them, and `state=partial` and
  `reason_code` filter them. A sync's `result.outcomes` from
  `GET /v1/jobs/{job_id}` counts them as `partial`, with their reasons.
  `GET .../history-import/status` counts them in `in_knowledge`, with
  `finishing` (retried) and `partly_applied` (could not be applied) beside it.
- A file can record who wrote it and when, apart from who uploaded it.
  `POST /v1/uploads/{upload_id}/complete`, each `files[]` item of
  `POST /v1/bulk/complete` and `PATCH /v1/artifacts/{artifact_id}` take
  `authored_by`, one author or a list of up to 20 for a co-written file (each
  a name, `Name <email>` or an email), and `authored_at` (a date or an ISO 8601
  date-time, not in the future); `[]` or `""` clears one. `ArtifactOut` and
  `CreatedArtifactOut` return `authors` (each `name`, `user_id`, the org member
  it matched by email or exact display name, and `email`), `authored_by` (the
  authors as one line, "Jane Doe and Bob Smith") and `authored_at` (the date
  as given, or a UTC time); `authored_by_user_id` is deprecated and names the
  first author's member. A file versioned without them keeps its own. Its
  compile attributes what the file states to its authors rather than the
  uploader, links each author's person card when they are a member with one,
  and dates its rows by `authored_at` when the text states no date of its own;
  with `written_by_agent`, an agent wrote it for them. Each citation of such a
  file carries `written_by` on its source record (`SourceWrittenBy`: `authors`,
  each `name` and `org_member`; `by_agent`; `text`).
- New: `POST /v1/projects/{project_id}/sources/{attachment_id}/recompile`
  (`uploads:write` or `integrations:admin`) sends a source's tracked items to
  Knowledge again, in any state: the items named in `external_ids` (their
  tracked-items `external_id`), or every item with `all: true`. `mode: retry`
  sends again only items not in Knowledge at their current version (pending,
  failed or skipped); `mode: full` also sends items already in Knowledge and has
  each whole document read again, for example after the source's guidance
  changed. A sync of the source starts at once, through the connection of the
  person who attached it, and its job id comes back as `sync_job_id`; if a sync
  is already running, the new one starts when it ends. Anyone who can edit the
  project may call it. It is not held by the hourly cooldown on
  `POST .../sync`: one request per source every 10 minutes (429
  `recompile_cooldown`, with `Retry-After`), up to 500 items each (`over_cap`
  counts the rest). `dry_run: true` counts what would be sent and sends nothing.
  409 `connection_unusable` when the attacher's connection can no longer read
  the source, 409 `knowledge_off` when Knowledge is off for it, and 409
  `sync_running` while a sync of the source is running (what it reads is
  already on its way). `mode: retry` leaves alone every item the tracked-items
  list reads `ingested`, and neither mode sends a pending item still on its way
  into Knowledge (its compile queued or running, or read in the last 30
  minutes); `in_progress_left` counts those.
- `GET /v1/projects/{project_id}/sources/{attachment_id}/tracked-items`: `state`
  now describes an item's newest version. An item edited at its source whose
  new version is still waiting for its compile reads `pending`, and one whose
  new version's compile failed reads `failed`; both used to read `ingested`.
  The new `older_version_in_knowledge` is true when an earlier version is still
  in Knowledge (the item is being updated, or its update failed). A sync's
  `result.outcomes` from `GET /v1/jobs/{job_id}` counts items the same way.
- New: `GET /v1/projects/{project_id}/sources/{attachment_id}/history-import/status`
  (scope `projects:read`; a key limited to projects may call it for one of
  them) says whether a source (`provider`, as the source lists it) takes a
  history import (`supported`), whether one is waiting or running (`status`:
  `idle`, `pending`, `running` or `cancelling`) and how far it has got
  (`progress`), and how an import ended: `outcome` for the running one and
  `last_outcome` for the last one, each counting its items `in_knowledge`,
  `skipped`, `failed` and `left`, with `skipped_reasons`, `failed_reasons` and
  `left_reasons` (`compiling`, `waiting_for_compile`, `retry_after_failure`,
  `not_read_yet`), `removed` for items deleted or trashed in the source,
  `state` (`working` or `finished`), `finished_at`, the follow-up that sends
  what the import left again (`followup`), and a `summary` sentence such as
  "Import finished on 24 Nov 2026: 492 in Knowledge, 93 skipped, 26 failed,
  0 left".
- `GET /v1/projects/{project_id}/sources/{attachment_id}/tracked-items` has a
  new `state`, `failed`: an item whose compile did not finish, with
  `reason_code` `compile_failed` or `compile_partial` (the next sync sends it
  again), `compile_not_converging` (not sent again until it changes) or
  `import_gave_up` (a history import stopped trying it), and `reason`.
  `counts.failed` counts them; such items used to read `pending`.
  `reason_code` filters failed items too. A sync's `result.outcomes` from
  `GET /v1/jobs/{job_id}` counts them as `failed` with their reasons.
- New: `GET /v1/projects/{project_id}/integrations` (`integrations:read`) lists
  the connections the caller can attach that project's sources from: their own
  and the organization's active connections, the ones
  `POST /v1/projects/{project_id}/sources` accepts as `connector_id`. Items have
  the shape of `GET /v1/integrations`, but `projects` lists only that project's
  sources. A key limited to projects may call it for one of them; the
  organization-wide `GET /v1/integrations` stays refused to such a key. An
  end-user token is refused it, as it lists the minting credential's
  connections. A key limited to projects may now also call
  `GET /v1/knowledge/wiki/page-types`, `.../page-types/history` and
  `.../page-types/suggestions` with one of its projects, and change that
  project's cards and settings through `.../page-types/{key}/rename-fields`,
  `.../page-types/{key}/retype-cards`, `PUT .../page-types/settings` and
  `.../page-types/suggestions/{suggestion_id}/dismiss`. Another project, or
  none, answers 403 `insufficient_scope`.
- `POST /v1/knowledge/wiki/proposals/{proposal_id}/accept` refuses, with 400
  `citation_source_unresolved`, a proposal whose citations name a file or a
  connected item the accepting caller cannot open (one held only by projects
  they cannot read) and the page does not already cite, with the same answer as
  an id that names nothing; the proposal stays pending for someone who can open
  it. A connected item no project tracks, such as a message an agent read live,
  is accepted as before. The page section edit route now resolves a `unit`,
  `external_item` or `artifact` citation within its writer's reach, as the other
  page edit routes do. A `{{unit:...}}` or `{{external_item:...}}` token a
  person writes into a page with no citation of its own is recorded only for an
  item its writer can reach, and `GET /v1/knowledge/wiki/pages/{page_id}/sources`
  resolves such a token only for an item the reader can reach or the page
  already cites.
- A citation's `meta.quote` on `POST /v1/knowledge/wiki/write` is described
  without the word "unverified": a stitched or retyped quote that cannot be
  located in its source is shown as Beakr's description, never as the
  source's words. The behavior is the one the entry below describes; only the
  field's description changed.
- A connected item (a Slack message, an email, a Drive file read through a
  connection) is read live only through
  `POST /v1/integrations/tools/{tool_name}/call`, under `integrations:read`.
  `POST /v1/knowledge/documents` `read` and `grep` now refuse a connected
  item's citation token (`{{unit:...}}`, `{{external_item:...}}`) with
  `error_code: not_a_file`, as `POST /v1/artifacts/read` does, instead of
  reading the item live. A Knowledge write (`POST /v1/knowledge/wiki/write`,
  `POST /v1/knowledge/wiki/proposals` and the page edit routes) that cites a
  connected item by `source_type` `unit` or `external_item` is accepted only
  for an item its writer can reach: one attached to a project they can read,
  or cited on a page they can read, inside a project-restricted credential's
  projects; any other is refused with the same 400 as an id that names
  nothing. A write that lands in a project cites a source that project holds
  or cites with that project's own citations of it, whether it names the
  source by its readable reference, key, token or item `source_ref`; another
  project's
  quote of the same source is reused only when the write names that stored
  citation's own `source_ref`.
- Knowledge reads no longer print check state beside a citation. A source's
  own words are shown as a plain quotation in every case; text that is not the
  source's own is never in quotation marks and says who wrote it: `Described by
  Beakr: ...` for Beakr's own wording (a description of a figure, a computed
  value, and words that were not found in the source as written) and `Added
  by a person: ...` for a person's attribution and for a record in a system
  outside Beakr. No stored text is hidden. This replaces `(unverified)`,
  `(paraphrase)`, `(human asserted)` and `(normalized)`, and the `fidelity=` / `anchor=` words on a cited span, in the
  results of `POST /v1/knowledge/wiki/command` (`cat`, `sources`, `provenance`,
  `rows` with `include_evidence`) and in the Sources list both MCP servers
  print. On a source record (`sources[]` of a command result, `citations[]` of
  `POST /v1/knowledge/research`), `evidence.excerpt_kind` is `quote`,
  `description` or `person` whenever `evidence.excerpt` is present; in
  `excerpts[]` an entry carries `excerpt_kind` only when it
  is not `quote`. `evidence.fidelity`, `evidence.quote_origin` and
  `evidence.anchor_status` are no longer returned. `evidence.evidence_kind` is
  returned only as `"description"`, beside `excerpt_kind: "description"`, and
  `authored: true` only on such an entry of `excerpts[]`, for clients released
  before this change; both are deprecated: read `excerpt_kind`.
  `cat {page, section_id, ledger: true}` returns each record with
  `excerpt_kind` in place of `fidelity`, `anchor_status`, `evidence_kind`,
  `quote_origin` and `claim_checked`. "source changed since cited" and
  `status.changed_since_cited` are unchanged. A write still drops
  `(unverified)`, `(paraphrase)` and `(human asserted)` pasted after a
  citation.
- An interview drafted from a project's review flags
  (`POST /v1/projects/{project_id}/interviews/from-reviews`) no longer has its
  transcript compiled into Knowledge when it finishes. The transcript is kept
  in the flags' project as a file, stored and readable like an upload made
  with Knowledge off; its answers reach Knowledge through their flags.
  Sending the interview to Knowledge
  (`POST /v1/interview/sendables/links/{link_id}/knowledge`) is still yours to
  do, and compiles that same file. Until then the file is counted as skipped
  by `GET /v1/projects/{project_id}/knowledge-summary` (`knowledge_skipped`,
  never `eligible`), and syncing the project's files does not compile it. A
  flag is no longer resolved because a change from the transcript altered its
  section: it stays `pending` until a resolution is applied.
- Each interview answer on a review flag now says more, and can be cited. On
  `GET /v1/knowledge/wiki/proposals/{proposal_id}`, each `interview_answers`
  entry gains `decisive`, `points_to_option` (the drafted resolution it points
  to), `source` (the passage of the stored transcript it quotes: `artifact_id`,
  `title`, `file_name`, `quote`, `reference`; null when its words are in no
  stored transcript) and `auto_resolution`. The proposal gains
  `interview_answers_note`: one line when two or more decisive answers agree
  ("2 answers point to option A.") or disagree ("Answers disagree: A from Dana,
  B from Sam."). When they disagree no single resolution is suggested: those
  answers read `suggestion_status: "answers_disagree"` with a null
  `suggested_option_id`.
- Resolving a review flag with the resolution an interview answer points to
  (`POST /v1/knowledge/wiki/proposals/{proposal_id}/resolve-rows`, or
  `/resolve` with that resolution's text) makes the changed row or section cite
  the answer, as a passage of the stored transcript, and the result lists
  `cited_answers`. Choosing another resolution, or writing your own text, cites
  no answer. The change and its citation are one history entry.
- Answering your own review flags in an interview can settle them. When you
  draft the interview in your own signed-in session, naming yourself as the
  `participant` (your own `user_id`), and answer it, an answer that settles a flag's question and has a
  resolution checked against it is applied as your own change: the page
  changes as that resolution says and cites your answer, the flag becomes
  `resolved` (its `payload.resolved_by_change` names the answer and the option,
  with `approval: "interview_answer"`), and another open flag about the same
  rows is resolved with it (`payload.resolved_with`). The answer reads
  `suggestion_status: "applied"` and `auto_resolution` `{"status": "applied",
  "option", "by": "interview_answer", "link_id", "interview_id", "at"}`. An
  answer given through a link by anyone else, a member included, is never
  applied by itself: it stays on its open flag for a person. A decisive answer
  that was not applied carries `auto_resolution` `{"status":
  "left_for_person", "reason"}` (`participant_not_verified`: it came through a
  sent interview; `creator_cannot_resolve`: the interview was drafted with an
  API key, an agent's or the CLI's token, or a credential that could not
  resolve the flag itself; `person_required`: the project requires a person to accept
  changes; `no_verified_option`; `answer_values_unknown`: the answer names no
  value the resolution could be checked against; `answers_disagree`;
  `answer_not_citable`;
  `several_cards`; `page_changed`; `not_permitted`; `not_applicable`) and
  `suggestion_note` says why in a sentence. A skipped question leaves its flag
  untouched.
- Raising a contradiction with `POST /v1/knowledge/wiki/write` (`action:
  "flag"`) about a disagreement the page's own conflict review already covers
  now adds the raise to that review and returns its id, where it used to open
  a second review of the same rows. Resolving a review flag
  (`POST /v1/knowledge/wiki/proposals/{proposal_id}/resolve`, `/resolve-rows`,
  `/resolve-cards`) also resolves another open flag about the same rows or the
  same disagreement on that page; a flag about another field stays open.
- A source that names one item now respects the limit an organization admin
  set on a shared connection. Attaching a folder, library or mail folder that
  is not at or inside what the admin shared from a Google Drive, OneDrive,
  SharePoint, Box, Dropbox or Outlook mail connection is refused with
  `403 outside_connector_limit`, and so is previewing what its rules would
  keep; the account's top level counts as outside. Nothing is attached and
  nothing is listed. Attach a folder inside what was shared, use another
  connection, or ask an admin to share the folder. A source attached earlier
  that is outside the limit stays attached and keeps what it already brought
  in, but its syncs bring nothing more in: `GET /v1/jobs/{job_id}` reports
  `empty_reason` for its `integration_sync` job. Connections with no limit,
  personal connections and whole-account sources are unchanged.
- Row types can no longer be created, copied or brought back by any operation.
  `POST /v1/knowledge/wiki/write` (`action: "page_type"`) creates nothing when
  `metadata_schema.grain` is `row`, and its result says row types were removed
  and to add a field to the type the rows belong on. `POST
  /v1/knowledge/wiki/page-types/copy` and `.../promote` leave a row type
  behind: its key is listed in `skipped` with the new reason `row_type`, and
  the other types named are copied. Convert it first with `POST
  /v1/knowledge/wiki/page-types/{key}/to-field` to carry it across. Undoing a
  card type change is refused, saying row types were removed, where it would
  make a type rows again, which includes undoing a `to-field` conversion's
  change to the row type; `DELETE /v1/knowledge/wiki/page-types/{key}` answers
  409 for a card copy whose broader type is still rows. `PATCH
  /v1/knowledge/wiki/page-types/{key}` with `grain: "row"` now always answers
  422 with that reason, including where it used to say the type was the
  project's last. A row type that already exists and was not converted works
  as before.
- A copied or promoted card type carries its definition only. What Beakr
  recorded about the source project's own cards of the type (its record
  profile and the field names it settled on) is no longer copied with it, and
  a destination that already has the type keeps its own on `replace`.
  `POST /v1/knowledge/wiki/page-types/copy`, `POST
  /v1/knowledge/wiki/page-types/promote`.
- `GET /v1/knowledge/wiki/page-types` without `project_id` no longer serves a
  guest of the organization a list cached for its members, or the reverse: a
  guest is listed the built-in types only, as its access allows.
- A citation's quote is now part of the documented contract. The fields were
  already returned; nothing about the responses changes.
  `GET /v1/knowledge/wiki/pages/{page_id}/sources` documents, on each source:
  `excerpt` (the quote: the words of the source the citation rests on),
  `context_excerpt` (the passage around it), `quote` (the quote as the
  citation's writer gave it; read `excerpt` first), `locator` (where in the
  source the quote sits), `page_number`, `slide_number` and `block_id`,
  `source_recorded_at` (when the source system recorded the quoted part) and
  the links `url` and `web_view_url`. Each is present only when the citation
  recorded it. `POST /v1/knowledge/wiki/command`, `POST /v1/knowledge/wiki/write`
  and `POST /v1/knowledge/research` document the same on each source record's
  `evidence`: `excerpt`, `context_excerpt`, `locator` and `source_recorded_at`
  (a research answer shortens `excerpt` and leaves `context_excerpt` out).
  `source_recorded_at` is the source system's own time, passed on as recorded:
  an ISO 8601 time with that system's offset, or a date (`2026-03-04`) for an
  all-day event, so the contract declares it a plain string rather than
  `date-time`.
- Creating a card type with `POST /v1/knowledge/wiki/write` (`action:
  "page_type"`) now takes the rights that editing one takes. A project's type
  (`type_scope: "project"`, the default) is created by that project's owners
  and admins; an organization's type (`type_scope: "org"`) only by an
  organization admin or owner, with a credential that is not limited to
  projects. Anyone else gets a result with `outcome.status` `error` and
  `outcome.error_code` `permission_denied` that names what is needed, and no
  type is created. A key limited to projects and an end-user token cannot
  create an organization's type. Beakr's own background and scheduled work
  creates project types only, where the project lets it add types.
- A connected source's tracked items can be listed with a key:
  `GET /v1/projects/{project_id}/sources/{attachment_id}/tracked-items`
  (scope `projects:read`) lists every item the source's syncs picked and what
  became of it: `state` is `ingested`, `pending` (not read into Knowledge yet),
  `skipped` or `removed`, and a skipped item gives `reason_code` and `reason`,
  including when Knowledge read the item and found nothing to add
  (`nothing_to_add`). `state`, `reason_code`, `search` (title text) and `since`
  (synced at or after a time) narrow the page; `counts` cover the whole source
  and `matched` says how many the filters keep. Pages by `cursor`. For an
  `integration_sync` job, `GET /v1/jobs/{job_id}` gives `result.outcomes`: what
  became of each item that sync brought in, counted by outcome (`ingested`,
  `skipped`, `pending`, `removed`, `failed`, `cancelled`) and by reason, the
  first 25 items with their reasons (set-aside ones first), and
  `tracked_items_path`, this list narrowed to the sync.
- Creating a service account
  (`POST /v1/organizations/{org_id}/service-accounts`) and minting a
  service-account key
  (`POST /v1/organizations/{org_id}/service-accounts/{account_id}/keys`) no
  longer need a second factor, even when the organization requires step-up
  for sensitive actions: a web session is no longer refused with
  `mfa_required` or `mfa_enrollment_required` there. Both still need an
  interactive session and an organization admin; keys and tokens answer
  `403 session_required` whatever the organization's step-up setting.
  Disabling a service account and revoking a member's credential still need
  step-up where the organization requires it.
- A second upload to the same path adds a version to the file already there,
  instead of creating a second file. `POST /v1/uploads/{upload_id}/complete`
  takes `on_existing`: `version` (the default) looks in the upload's folder for
  a file with the name the upload would get (its `title`, else the last part of
  `path`; exact, case-sensitive) and adds the upload to it as a new version,
  which is indexed and compiled into Knowledge as a version added in the app
  is, so the Knowledge built from the file is updated. With no such file, the
  file is created as before. `new` always creates a separate file. The response
  says which happened in `result` (`created`, `versioned`, `restored` when the
  bytes match an earlier version, which becomes current again, or `unchanged`
  when they match the current version and nothing is added) and gives
  `version_no`. Identical bytes are recognized only when the upload was started
  with `content_hash`. When nothing needed processing, `job_id` is the job that
  processed that version earlier. Two or more files of that name in the folder
  answer `409 ambiguous_path`, and a file the caller cannot change answers
  `403 file_not_writable`; in both cases nothing is created and the upload stays
  open, so it can be completed again with `on_existing: "new"`. Completions to the same
  path at the same time are serialized, so they become versions of one file. The
  same request takes `written_by_agent` (default false) to mark the upload as an
  agent's work: the version records it, the response returns it, and a file the
  upload creates is marked as written by Beakr (`is_ai_generated`), so search and
  agents treat it as an agent's output rather than a source. `title`,
  `artifact_type`, `description` and `relative_path` apply only when the upload
  creates a file. `POST /v1/bulk/complete` takes the same choice, as
  `on_existing` for the batch (default `new`, so a batch keeps creating
  separate files unless asked) and on each file to override it: with `version`,
  a file whose folder already holds a file with its `title` is added to that
  file as a new version. Each entry in `artifacts` gives `result` and
  `version_no`. A file whose folder holds two or more files of that name, or one
  the caller cannot change, is left out and listed in `failed` with `error_code`
  `ambiguous_path` or `file_not_writable`; the rest of the batch completes. The
  batch request also takes `written_by_agent`, which marks its files and
  versions as above. To add an upload to
  a specific file whatever its name, send `artifact_id` on the same request: the
  file must be an uploaded file in the upload's project (else `400
  invalid_artifact`, and the upload stays open). `GET
  /v1/artifacts/{artifact_id}/versions` (`projects:read`) is now documented: a
  file's versions, oldest first, as a cursor-paged list, each with `version_no`,
  `size_bytes`, `mime_type`, `content_hash`, `created_at` and
  `written_by_agent`. A file the caller cannot see answers `404`.
- A project's open review flags can now become one interview.
  `POST /v1/projects/{project_id}/interviews/from-reviews` (`interviews:write`
  and `kb:read`) writes one plain-language key question per open review flag,
  naming its specifics (the values that disagree, the cards, the dates, where
  each came from), and saves the interview with each flag's background in its
  `supporting_info`. By default it asks about every open review flag
  (contradictions, ambiguities and the rest), newest first, up to
  `max_questions` (30, the interview's cap); flags past it are listed in
  `skipped` as `over_question_limit`. `kinds` narrows the kinds and
  `proposal_ids` names the flags. With a `participant` (a member's `user_id`, or
  a `name` and/or `email`) it also makes that person's link, as
  `POST /v1/interview/sendables/{sendable_id}/links` does: Beakr sends nothing,
  and `link_url` is shown once (omitted on a replay, `secret_redacted: true`),
  with `link` (`link_id`, `label`, `expires_at`, `result_url`). Without one the
  interview is a draft to edit (`edit_url`) and send. It answers `201` with
  `interview`, `link`, `link_url`, `questions` (each with its `proposal_id`,
  `kind`, `asked_revision`, `written_by` and `linked`), `skipped`,
  `questions_written_by` and `edit_url`; a project with nothing to ask about
  answers `200` with `interview: null`, `empty_reason` and `message`. Errors:
  `404 participant_not_found`, `429 interview_link_limit`,
  `403 outside_interviews_unavailable`. When a link finishes, each answer is
  attached to its flag as a suggestion: a review proposal's read
  (`GET /v1/knowledge/wiki/proposals` and `GET .../proposals/{proposal_id}`)
  carries `interview_questions` and `interview_answers` (each with
  `interview_id`, `link_id`, `question`, `answered`, `answer`, `excerpt`,
  `answered_by`, `answered_at`, `suggested_option_id` and `stale`).
  `suggested_option_id` names the drafted resolution the answer matches (null
  when the flagged text changed since the question was asked, `stale`). An
  answer is a suggestion a person, or a key allowed to accept, applies with the
  resolve routes; your own answer to your own interview can be applied for you
  (see the entries above).
- Row types are removed: every card type is a card. `grain: "row"` is refused
  with `422` on `PATCH /v1/knowledge/wiki/page-types/{key}` and in the
  `card_types` of `POST /v1/projects`; `grain: "card"` is still accepted, and
  gives each instance of a type that was recorded as rows its own card. For
  something that comes many to a card, add a field with a `description` to the
  type it belongs to ("Assay runs": "one row per run, with its number and
  result"). An imported ontology never produces a row type.
  `POST /v1/knowledge/wiki/page-types/{key}/to-field` (`kb:write`)
  turns an existing row type into a field: give `on_type` (the type whose cards the rows
  belong on), `name` (the field to add there) and an optional `description`,
  with `scope` and `project_id` as on the edit route. It answers `page_type`
  (the type that gained the field) and `former_row_type` (now turned off, and a
  card type). Cards and rows already written are not changed.
  `profile_types` on `GET /v1/knowledge/wiki/page-types` gains `as_details`:
  the kinds of thing a project's profile names that Beakr recorded as a field
  of another type, each with `name`, `page_type` and `field`.
- A review flag (a proposal of type `review`: a section Knowledge flagged as
  contradicted, unverifiable or unclear) can be resolved through the API, not
  only accepted or dismissed. `GET /v1/knowledge/wiki/proposals/{proposal_id}/conflict`
  (`kb:read`) reads the flag: the section and its current text, why it was
  flagged, the sources on each side and the page's `current_revision`.
  `POST .../resolutions` (`kb:write`) drafts up to a few resolutions, each with
  what it changes; they are kept for the page revision they were drafted
  against, so asking again returns them at once (`cached: true`). Apply one with
  `POST .../resolve` (a section rewrite: `section_id`, `new_section_body`,
  `expected_revision`), `POST .../resolve-rows` (a drafted row operation on a
  card's Facts or Connections table: `option_id`, `expected_revision`) or
  `POST .../resolve-cards` (one `outcome` on every card a contradiction review
  lists); all three need `kb:write`. A page that changed since
  `expected_revision` answers `409` and nothing is applied. Where a person must
  accept proposals, a person, or a key with the `proposals:accept` (reviewer)
  permission, must apply a resolution, as for accepting: any other key or token
  is refused with `403 person_review_required`. Drafting is open to any
  `kb:write` key. A key restricted to projects reaches only flags in its
  projects (another project's flag answers `404`), and a flag that is no longer
  pending answers `400`. `GET /v1/knowledge/wiki/proposals` takes
  `proposal_type`: `proposal_type=review` lists only review flags (with
  `status=pending`, the default, the open ones).
- Listing a project's card types also says what Beakr did with the kinds of
  thing the project's profile names. `GET /v1/knowledge/wiki/page-types` with
  `project_id` returns `profile_types`: `working` (true while Beakr is still
  defining types from the profile), `made` (keys of the types it created),
  `matched` (a name an existing type already covers, with `name`, `page_type`,
  `scope` and `reason`), `suggested` (keys kept as suggestions in a project
  whose types only people change) and `skipped` (a name that got no type, with
  `name` and `reason`). The lists are empty for a project whose profile has
  named nothing, and a `matched` item's `reason` may be empty. `profile_types`
  is left out when no project is named.
- A card type's field can say what to record under it. Each item of `fields`
  takes an optional `description` (up to 300 characters) on
  `PATCH /v1/knowledge/wiki/page-types/{key}` and on the `card_types` of
  `POST /v1/projects`: what counts under that name, or that there is one row for
  each of several things (for example "one row per run, with its run number and
  result"). Beakr follows it when it files Facts rows under that field. It is
  returned in the type's `metadata_schema.attribute_notes`, a map of field name
  to text holding only the fields given one. A field sent without `description`
  has none.
- Queued Knowledge work can be cancelled, to stop paying for it.
  `POST /v1/projects/{project_id}/knowledge/compiles/cancel` (`uploads:write`)
  cancels every queued compile in the project, or one source's: give
  `attachment_id` (a connected source) or `artifact_id` (an uploaded file), or
  an empty body for the whole project. Compiles already running finish and keep
  what they write; finished work is kept. Cancelling a connected source, or the
  whole project, also cancels the running syncs it covers, so items they had not
  handed off never queue. It answers `202` with `cancel_id`, `scope`
  (`project` or `source`), `status` (`cancelling` while skipped compiles are
  cleared, then `cancelled`), `will_be_skipped`, `already_running`,
  `sync_stopped`, `syncs_stopped`, `sync_job_id`, `next_sync` (what the next
  scheduled sync will do: an automatically synced source queues the skipped
  items again) and `note`. A project admin may cancel anything; the person who
  attached a source or uploaded a file may cancel its compiles while a member of
  the project. Others get `403`; a project or source you cannot read is `404`.
  `GET /v1/projects/{project_id}/knowledge/compiles` (`projects:read`) answers
  `queued` and `running` counts for the project, or for one source
  (`attachment_id` or `artifact_id`), and `last_cancel`: that scope's latest
  cancel, with `status`, `done`, `total` and a `summary` such as "Cancelled 40
  of 40 queued compiles".
  `POST /v1/projects/{project_id}/sources/{attachment_id}/sync/cancel`
  (`uploads:write`) cancels a source's running sync: listing stops at its next
  step and items not yet started are skipped; items already synced are kept,
  and compiles they queued still run. It answers `sync_job_id`, `status`
  (`cancelling`), `cancelled_by`, `next_sync` and `note`, and `409` with code
  `no_running_sync` when nothing is syncing. The attacher (while a project
  member), a project admin or an organization admin may cancel. Follow it with
  `GET /v1/jobs/{job_id}`: a cancelled sync reads `running` (native status
  `cancelling`) while items already started finish, then `cancelled`, with
  `result.cancelled_by` and `result.cancel_summary` ("Cancelled at N of M").
- A change to every card of a type that takes several calls is one Activity
  entry. `POST /v1/knowledge/wiki/page-types/{key}/rename-fields` and
  `POST /v1/knowledge/wiki/page-types/{key}/retype-cards` write at most 500
  cards per call and answer `cards_remaining`. Send the same request again with
  `continue_event_id` set to the `undo_event_id` the first call answered: the
  next cards are added to that entry, and undoing that entry undoes every call. A
  `continue_event_id` that is not the caller's own entry of the same change in
  that project answers `422` and writes nothing. Both operations now allow 30
  calls a minute.
- A project chooses where its card types come from and who may change them, and
  every change to a card type is kept in a history.
  `PUT /v1/knowledge/wiki/page-types/settings` (`kb:write`, an owner of the
  project) takes `project_id` and either or both of `inherit` and
  `agent_may_change`. `inherit` is `organization` (the organization's types and
  the built-in ones; the default), `builtin` (the built-in ones only) or `own`
  (only the types the project defines). `own` answers `422` unless the project
  defines at least one active type whose `grain` is `card`. A few built-in
  types stay offered under it (`topic`, `overview`, `index`, `person` and
  `organization`, unless the project defines its own); they are returned as
  `kept_types`. `agent_may_change: false` stops Beakr itself from
  adding or changing the project's types: only people do, and a type Beakr would
  have added is kept as a suggestion. `dry_run` defaults to `true` and answers
  `types_dropped`, each type the project would stop being offered with its
  `live_cards`; nothing is written. Applying never changes or removes a card or
  a type: a type that drops out is offered again when the setting is switched
  back, and each dropped type that still has cards gets a suggestion to move
  them. `keep_types_in_use: true` makes the dropped types that have cards the
  project's own instead (`types_kept`). The last usable type of a project on
  `own` cannot be turned off or removed (`422` or `409`).
  `POST /v1/projects` takes an optional `card_types` object with the same two
  settings; `inherit: "own"` at creation needs `copy_from_project_id` (with
  optional `copy_keys`) or a `types` list in the same request, and answers `422`
  otherwise.
  `GET /v1/knowledge/wiki/page-types` with `project_id` now also answers
  `settings` and `kept_types`; with `include_counts=true` each type carries
  `card_count` and `unlisted_types` lists the types the project's cards carry
  that are not in the list.
  `GET /v1/knowledge/wiki/page-types/history` (`kb:read`) lists the changes to a
  project's types (`project_id`) or the organization's (`scope=org`), newest
  first, filtered by `key`: who (`actor_type`, `actor_user_id` or `actor_name`),
  when, the `kind` (`edited`, `turned_off`, `turned_on`, `created`,
  `copy_removed`, `copied_in`, `promoted`, `settings_changed`, `undone`), a
  `title`, the definition fields that `changed`, and the definition `before` and
  `after`. A project's entries are visible to whoever can see the project, and
  the organization's to its members. History starts with the first change made
  after this release. Suggestions are left out unless `include_suggestions` is
  true, which adds them with their `state` (`pending`, `applied` or
  `dismissed`).
  `GET /v1/knowledge/wiki/page-types/suggestions` (`kb:read`) lists what waits
  for a person in a project (`project_id`): types Beakr was not allowed to add (`held_back`)
  and cards to move (`retype_suggested`, with `details.from_type` and
  `details.cards`). `POST /v1/knowledge/wiki/page-types/suggestions/{suggestion_id}/dismiss`
  (`kb:write`, an owner) dismisses one; `409` if it was already answered.
  `POST /v1/knowledge/wiki/page-types/{key}/retype-cards` takes an optional
  `suggestion_id`, which marks that suggestion applied once no card of the type
  is left, and accepts a `{key}` no type defines when the project has cards
  carrying it.
- A change to a card type can be applied to the cards a project already has
  (`kb:write`; the caller must be an owner of the project).
  `POST /v1/knowledge/wiki/page-types/{key}/rename-fields` renames fields on
  every card of the type in one project: `renames` is a list of `{old, new}`,
  and the type's own field list is renamed with the cards. Rows that become the
  same field are merged with their citations kept. It answers `cards`,
  `cards_changed`, `cards_written`, `cards_conflicted`, `cards_refused`,
  `cards_remaining`, `rows_renamed`, `rows_merged`, and the renames it
  `applied` and `refused` (a rename between names that differ by one word whose
  values disagree, or one that drops a word such as "planned" or "actual", is
  refused). A new name holding `|`, `[[ ]]`, `{{ }}` or a line break answers
  `422`.
  `POST /v1/knowledge/wiki/page-types/{key}/retype-cards` moves every card of
  the type in one project to `to_type`, which must be an active card type in
  that project with `grain` `card`. It answers `from_type`, `to_type`, `cards`,
  `cards_retyped`, `cards_skipped` and `cards_remaining`. A card's text is not
  changed, so if the two types name a field differently, rename the fields on
  the target type afterwards.
  Both take `project_id` and `dry_run`, which defaults to `true`: a dry run
  answers the counts and writes nothing. With `dry_run: false` one call changes
  at most 500 cards; `cards_remaining` says how many are left, and the same
  request again changes the next ones. An applied change answers `commit_id`
  and `undo_event_id`, and shows in the project's activity; only an owner of
  the project can undo it. Both answer `404` for a type the project does not
  know, `422` for a mapping that cannot be applied, and `409` while Knowledge is
  running maintenance on the project (try again in a few minutes).
- Card types can be carried between projects and up to the organization
  (`kb:write`).
  `POST /v1/knowledge/wiki/page-types/copy` copies the types one project
  defines (`from_project_id`, `keys`) into another (`to_project_id`), which gets
  its own copies; the caller must see the source and be an owner of the
  destination. `POST /v1/knowledge/wiki/page-types/promote` copies a project's
  types (`source`, `keys`) to the organization, where every project without a
  copy of its own inherits them; it takes an organization admin. Both answer
  `{copied, replaced, skipped}`: a key the source project does not itself
  define is skipped as `not_found`, and one the destination already defines is
  skipped as `exists` unless `replace` is true. Cards are not copied or
  changed.
- Card types (a project's ontology) can be read and changed with a `kb:read` or
  `kb:write` scope.
  `GET /v1/knowledge/wiki/page-types` lists the card types one project uses
  (`project_id`), each with its `scope` (`project`, `org` or `global`) and, in
  `metadata_schema`, its fields (`key_attributes`), which of them are required
  (`required_attributes`) and whether an instance is a card or a row (`grain`).
  `PATCH /v1/knowledge/wiki/page-types/{key}` changes a type as one `scope`
  holds it: `label`, `description`, `when_to_use`, `when_not_to_use`, `aliases`,
  `fields` (the list in order, each `{name, required}`), `grain` (`card` or
  `row`) and `status` (`deprecated` turns the type off for that scope and hides
  a broader type of the same key from it). Changing a type the scope only
  inherits gives the scope its own copy, so no other project changes; the
  response's `page_type.overrides` names the scope the copy stands in front of.
  `DELETE /v1/knowledge/wiki/page-types/{key}` removes that copy (it answers
  `{removed, key, scope}`) and the scope goes back to the type it inherits; a type defined only in that scope answers
  `409` and is turned off with `status` instead. A project's types are changed
  by the project's owners and an organization's by its admins; others get
  `403`. A change with scope `org` or `global` must not carry `project_id`
  (`400`). Cards already written are
  not rewritten by a change: later compiles use the new definition.
- `POST /v1/knowledge/wiki/command`: new read command `orient`. With `scope`
  naming one project it returns that project's orientation map in about 3,000
  characters: its knowledge profile, how many pages of each card type, what a
  card of the dominant types looks like (title rule, sections with their
  `section_id`s and sizes, Facts fields and Connections with the share of cards
  stating each), the cards those cards link to most, and how `grep`, `sections`,
  `hover` and `rows` behave at the project's size. Without `scope` it lists the
  projects the caller can read, the largest first. Counts include only pages the
  caller can read: a caller who reads the whole project gets the project's
  stored measurement, dated, with a note when pages compiled since are not
  counted; a caller who reads part of it gets counts of those
  pages, measured on the call, and a part that could not be measured within its
  time limit is named as left out.

### CLI and SDK

What's new for people using `beakr` and its MCP server (`beakr mcp`), which
gets every tool below too:

- Sources: `beakr sources attach` adds connected items to a project, and
  `sources tracked` shows each item's state and why it is waiting, partial or
  set aside. `sources recompile` sends items to Knowledge again, and
  `sources import-status` shows how a history import went.
- Authors: `beakr upload --author --date` and `beakr files edit` record who
  wrote a file and when, and Knowledge attributes and dates what it says by
  them.
- Card types: you can manage a project's card types from the command line
  (`beakr kb types`), and review flags can be resolved or turned into an
  interview (`beakr kb review`).
- Versions and installs: `beakr upload` adds a new version to a file already
  at the path. `beakr mcp` starts at once even when the installation can't be
  reached, and the CLI now installs beside beakr-sdk 0.5.
- Security: `beakr mcp` no longer writes request URLs, such as an upload's
  presigned URL, to its log.

In detail:

- **`beakr mcp` keeps request URLs out of its log.** The stdio server logged
  every HTTP request at INFO to stderr, which is the MCP client's log. An
  upload's presigned URL carries its signature in the query string, so the
  signature landed there too. Request lines now stay at WARNING. Set
  `BEAKR_LOG_HTTP=1` in the server's environment to see one line per
  request, with signed URLs' signatures and credentials masked. Other `beakr` commands configure
  no logging and never printed these lines.
- **`beakr sources tracked` piped says why a pending item waits.** After its
  four columns (external id, state, reason code, title), the line an agent
  reads now adds `pending_reason=`, `pending_reason_text=` and
  `next_attempt_at=`. Where they apply, it also adds `unfinished_changes=` and
  `older_version_in_knowledge=true`, as the terminal view, `--json` and the MCP
  tool already show.
- **The stdio MCP server catches up with the hosted server's source and upload
  tools**: a new `recompile_source` tool sends a source's items to Knowledge again;
  `project_sources` says when a source's syncs keep failing and how its history
  import went; `tracked_items` filters and lists partial items, says what a
  pending item waits for and prints each item's `external_id`; and
  `upload_files` takes `authors` and `authored_at`, checked by the API's own
  rules before anything is uploaded.
- **Installs beside beakr-sdk 0.3, 0.4 and 0.5.** The CLI required
  `beakr-sdk` below 0.3, so it could not be installed beside the current SDK;
  it now takes `beakr-sdk>=0.2.0,<0.6`. It needs nothing newer than 0.2.0, so
  an older SDK already installed keeps working. CI runs the tests with the
  locked 0.2.0, the newest SDK release the requirement admits, and
  beakr-python's main.
- **`beakr files show` piped names who wrote the file and when.** The compact
  line an agent reads adds `authors=` (each `Name <email>`) and `authored_at=`,
  which only the terminal view and `--json` printed.
- **`beakr sources tracked` says why a pending item waits.** Each pending
  item (and a partial one Beakr retries) shows the engine's reason and, when
  known, its next attempt (`pending_reason_text`, `next_attempt_at`); a stuck
  item Beakr stopped sending again reads `failed` with `retry_gave_up`.
- **Partly compiled items read as partial.** `beakr sources tracked --state
  partial` lists items in Knowledge with planned changes that did not land,
  each with how many (`unfinished_changes`) and why (`compile_partial`: the
  next sync retries them; `compile_not_converging`: they could not be
  applied), and the counts include them. `beakr sources import-status` says how
  many of those in Knowledge are being finished or partly applied.
- **Uploads record who wrote a file and when.** `beakr upload --author NAME
  --date DATE` sends `authored_by` and `authored_at` with every file of the
  command (files, folders and `--resume`); repeat `--author` for co-authors (up
  to 20). `beakr files edit FILE_ID --author ... --date ...` replaces them later
  (`--author ""` clears them), and `beakr files show` lists every author. The
  stdio MCP server keeps a cited file's `written_by` (its authors, `by_agent`
  and `text`) on its source records, as the hosted server does.
- **`beakr sources recompile <id>` sends a source's items to Knowledge again.**
  `--items` (tracked-items `external_id`s) or `--all`; `--full` also sends
  items already in Knowledge and has each whole document read again (for
  example after the source's guidance changed); `--dry-run` counts and sends
  nothing. A sync starts at once; it is not held by `sources sync`'s hourly
  cooldown (one request per source every ten minutes, up to 500 items, none
  while a sync of the source runs). Items still on their way into Knowledge
  are left out and counted (`in_progress_left`).
- **`beakr sources import-status <id>` says how a history import went.**
  Whether the source takes one, whether one is waiting or running and how far
  it has got, and how the running or last import ended: in Knowledge,
  skipped, failed and left, each with why, removed, and how Beakr is sending
  what it left again. `sources tracked --state failed` lists items whose
  compile did not finish, with the reason (`compile_failed`, `compile_partial`,
  `compile_not_converging`, `import_gave_up`), and the counts include them.
- **`sources attach` works with a key limited to the project.** With no
  `--connector`, the connection is chosen from the project's own list
  (`GET /v1/projects/{project_id}/integrations`), which such a key may read,
  instead of the organization-wide `GET /v1/integrations`, which it may not.
  An engine without that route falls back to the organization's list; a list
  the credential may not read says to pass `--connector <connection id>` (for
  Notion also `--type` and `--name`). A query whose keys the credential cannot
  list first is sent as given, for the engine to judge.
- **`beakr mcp` starts at once when the installation is unreachable.**
  `initialize` is answered before the installation is read, so a VPN that is
  down no longer holds a client's start-up past its limit (34 to 63 s, against
  Claude Code's 30). The tools the installation serves are read in the
  background; until then the listing follows the last read for that
  installation, and `tools/list_changed` corrects it. Connecting gives up
  after 5 s (`BEAKR_CONNECT_TIMEOUT`), and a tool call that cannot connect
  says "Can't reach the Beakr installation at <url>" (`unreachable`).
- **Review flags show their interview answers.** `beakr kb review options`
  and the MCP server's `review_options` list each answer an interview brought
  back to a flag (who, when, their words, decisive or not, the option it points
  to, the transcript file it quotes) and one line when the answers agree or
  disagree, as the hosted server does. A flag already resolved or dismissed
  says how it was decided, including an option Beakr applied from a person's
  own answer, instead of drafting options (`options` also finds it by the start
  of its id). `beakr kb review resolve` and `resolve_review` say when the row
  or section left now cites an answer. Against an engine that sends no answers
  the output is unchanged. `beakr kb review interview` now says an interview
  drafted from the CLI is never applied by itself.
- **Results no longer talk about checking a citation.** The MCP server's
  Sources list, its `research` answers and its instructions, and the Beakr
  skill, show an excerpt by whose words it is: the source's own words in
  quotation marks, `Described by Beakr: ...` for Beakr's own wording (a
  description of a figure, a computed value) and `Added by a person: ...` for
  a person's attribution and for a record in a system outside Beakr. A quote
  that was not found in its source as written reads as Beakr's wording; no
  stored text is hidden. `(unverified)`, `(paraphrase)`,
  `(human asserted)` and `(normalized)` are gone, and a source record carries
  `evidence.excerpt_kind` (`quote`, `description` or `person`) in place of
  `fidelity`, `evidence_kind` and `anchor_status`. The same holds against an
  engine from before this change: the server works the kind out from the
  fields that engine sends. `beakr kb cat --ledger` no longer promises trust
  fields.
- **See why a source's items were set aside.** `beakr sources tracked SOURCE`
  lists every item a source tracks and what became of it (ingested, pending,
  skipped or removed), with the reason a skipped item was set aside, including
  when Knowledge read it and found nothing to add (`nothing_to_add`).
  `--skipped` (or `--state`), `--reason-code`, `--search` and `--since` narrow
  it, `--cursor` and `--all` page, `--json` prints the answer.
  `beakr sources status SOURCE` now says what became of the items the latest
  sync brought in: counts by outcome, the reasons, and the items set aside
  (`items_*=` counts in the plain line).
- **The MCP server's `tracked_items` tool** lists a source's tracked items
  with the same answer as the hosted server (read-only, paged by `cursor`), and
  `project_sources` with an `attachment_id` says what became of the items its
  sync brought in and why any were set aside.
- **`beakr upload` adds a version to a file already at the path.** Uploading
  to a folder that already holds a file with the same name now adds a version
  to that file (the server's default), and the output says so (`new version
  N`; `result=` and `version=` in the plain lines). `--on-existing new` always
  creates a separate file, `--version-of FILE_ID` adds the upload to that one
  file whatever it is called, and `--written-by-agent` marks the upload as an
  agent's work. The CLI sends them itself, so they work with the beakr-sdk it
  locks. A file the server will not place (the folder already holds two files
  of that name, or one you cannot change) is not uploaded: the rest go up, the
  command exits 1, and it prints the `beakr upload PATH --resume UPLOAD_ID`
  command that finishes it with `--version-of FILE_ID` or `--on-existing new`
  (its bytes are already sent). `beakr files versions FILE_ID` lists a file's
  versions, from the documented list.
- **The MCP server's `upload_files` says when it added a version.** A file
  already at the same folder and name gets the upload as its new version, and
  the answer says so (or that it was unchanged). `written_by_agent: true` marks
  content the agent wrote; the person's files on disk are not marked unless the
  agent says so. A file the server will not place is skipped and its upload
  aborted; the rest of the call goes on.
- **Set up a project's sources over MCP.** The MCP server has the hosted
  server's six source tools, with the same answers: `project_sources` lists a
  project's connected sources (each one's `attachment_id`, whether Knowledge
  reads it, nightly sync, last sync, filter and guidance; with an
  `attachment_id`, that source and how far its sync has got), `attach_source`
  attaches one by the service's own id, `update_source` changes Knowledge,
  nightly sync, the filter and the guidance, `preview_source_rules` counts what
  a filter keeps, `sync_source` starts a sync and `remove_source` detaches it.
  Attaching leaves Knowledge off unless `knowledge=true` is passed, so it reads
  nothing; nightly sync is set only with Knowledge on. An empty filter or
  guidance changes nothing (`clear_filter` and `clear_guidance` remove a saved
  one), and an `attachment_id` that is not a UUID is refused before anything is
  sent.
- **Ask a person about review flags.** `beakr kb review interview -P <project>`
  turns the project's open review flags into one interview, one question per
  flag: every kind by default, up to 30 (`--max-questions`), with the flags past
  it listed as left out; `--kinds contradiction,ambiguity,...` narrows it and
  `--flags <id>,<id>` names flags. `--title` and `--goals` shape it. Without a
  person it is a draft: it prints each question with its flag id, kind, card and
  reason, any flags skipped and why, and the link where a person edits and sends
  it. With `--for <name>`, `--email <email>` or `--user-id <id>` the interview
  also gets that person's link, printed once with who it is for, when it expires
  (`--expires-in-days`) and its result URL; Beakr sends nothing. It ends with how
  a flag is resolved from its answer (`beakr kb review options` and `resolve`)
  and takes `--json`. The MCP server has the same `draft_review_interview` tool
  as the hosted one (drafting only), with the same answer.
- **Resolve a review flag from the command line and over MCP.** `beakr kb
  review ls` lists pending review flags (`proposal_type=review`); `beakr kb
  review options <id>` shows a flag and Beakr's drafted resolutions, numbered, with what each changes (the
  first call for a page revision drafts them, up to two minutes; later ones
  return the same options at once); `beakr kb review resolve <id>` applies one:
  `--option N` (a drafted option: a section rewrite, or a row change on a
  card's Facts or Connections table, whichever it is), `--edit` (the flagged
  section in `$EDITOR`), `--body FILE` (`-` for stdin) or `--outcome` (a
  contradiction between cards' rows, settled on every card it lists). The page
  revision is read and pinned automatically (or `--revision`): a page that
  changed since, or options drafted by the resolve itself and so never shown,
  exit 5 with nothing applied and say to run `options` again. Where a person
  must accept proposals, a person, or a key with the `proposals:accept`
  (reviewer) permission, must apply it; any other key or token exits 6 and says
  so, as for `kb proposals accept`. The stdio MCP server has the same two tools as the hosted
  one, `review_options` and `resolve_review`.
- **Attach connected items to a project from the command line.** `beakr sources
  attach <link> -P <project>` attaches a Notion page or database, a Google Drive
  folder or file, or a Slack channel by its link (the id, type and provider come
  from it), or any connected item by `<id> --provider --type --name`;
  `--scope-mode all` attaches everything one connection reads (Beakr names it
  *All <provider>*, so `--name` is refused there). `--knowledge`
  builds Knowledge from it, `--auto-sync/--no-auto-sync` sets the nightly sync,
  and `--sync` starts a sync once attached. The connection is the only one you
  have for the provider, or `--connector ID` when you have several. A source's
  integration rules, on `attach` and `edit`: `--query` (provider-native JSON:
  `{"notion_filter": ...}` or `{"notion_view": ...}` for a Notion database,
  `{"notion_page": {"default": ..., "databases": {...}}}` for a Notion page's
  databases, `{"drive_q": ...}` for a Drive folder, and every other provider's
  own key: `gmail_q`, `jql`, `cql`, `github_q`, `slack_filter`...; `beakr
  sources keys` lists them from the engine and a key the provider does not
  take is refused before sending), the shorthands `--drive-q`, `--gmail-q`, `--jql`, `--cql`
  and `--github-q`, `--mode agent|all` (stored but not used for Notion item
  sources, where the rule decides; the CLI says so) and `--guidance`, sent only
  when given; `edit --clear-query` and `--clear-guidance` drop them. A Notion
  link is looked up on your connection (the engine's `notion_metadata` tool), so
  a database's own link attaches as a database and every Notion item, a saved
  view's link included, is named by its title; when Notion cannot be asked the
  link decides, and a database rule on a link that reads as a page says to pass
  `--type database`. After a change to the query or mode, `edit` counts what the
  saved rules match and warns when nothing would come in (no item matches,
  every database under a page is left out, or the provider rejects the query;
  `--no-check` skips it); a rule the engine refuses (422) says why and that
  nothing was saved; and `edit` reports the source's latest sync, not
  `sync=never` (piped, the count is a `matching=N` field). Attaching an item
  the project already has exits 5 with *Already attached as <name> (<id>)* and
  the `beakr sources edit` to change it, never advice to retry. `beakr sources preview`
  counts what a source's saved or candidate query would pull, with up to 10
  examples (each with when it last changed, where the engine says) and the provider's reason when it rejects the query (exit 1), and
  `attach --preview` (`--dry-run`) does it before attaching.
  `beakr sources ls`, `edit`, `rm`, `sync` and `status` list, change, detach,
  sync and follow a project's sources; `ls` shows, for each database a Notion
  source reads (by its title), how many rows matched at the last sync (and as of when), or
  *N of M rows brought in* while follow-up syncs are still filling it in, and
  says so when a project has no sources (piped too, as a `note:` line). Where
  a project requires a person to approve what agents bring into Knowledge, an
  agent's attach, edit or sync exits 6 and says to run it outside the agent
  session.
- **Stop queued work.** `beakr kb compiles ls -P <project>` counts the
  Knowledge compiles queued and running in a project, or for one source
  (`--source <id>` from `beakr sources ls`) or file (`--file <id>`), and shows
  how the last cancel is going. `beakr kb compiles cancel -P <project>` cancels
  the queued ones (with `--source` or `--file`, only that one's); compiles
  already running finish and what Knowledge wrote stays. A source's cancel also
  stops its running sync, and a whole-project cancel every running sync in the
  project. It asks first (`--yes` skips the question; without a terminal it is
  required) and takes `--json`. The MCP server has the same three tools as the
  hosted one: `knowledge_queue`, `cancel_compiles` and `cancel_sync`.
- **Card types from the command line.** `beakr kb types ls -P <project>` lists the
  card types a project uses, which scope defines each (project, organization or
  built-in) and whether a type is the project's own copy of a broader one.
  `beakr kb types edit <key> -P <project>` changes one: `--label`,
  `--description`, `--when-to-use`, `--when-not-to-use`, `--alias` (repeatable),
  `--field` and `--required-field` (repeatable; the fields in the order given
  replace the list), `--grain card|row` and `--status active|deprecated`.
  `beakr kb types reset <key> -P <project>` removes the project's own copy, so
  it uses the type it inherits again. `--org-wide` on `edit` and `reset` changes
  the organization's type instead of one project's. A project's owners change
  its types and an organization's admins the organization's; cards already
  written are not rewritten.
- **Carry card types elsewhere.** `beakr kb types copy <key>... --from <project>
  --to <project>` copies the types one project defines into another project,
  and `beakr kb types promote <key>... -P <project>` copies them up to the
  organization (an organization admin). Both print what was copied, replaced
  and skipped, with why; a type the destination already defines is skipped
  unless `--replace`.
- **Bring existing cards in line with a type.** `beakr kb types rename-fields
  <key> -P <project> --rename "Old name=New name"` (repeatable) renames fields
  on every card of a type the project already has, and `beakr kb types retype
  <key> -P <project> --to <type>` moves every card of a type to another type.
  Both preview and change nothing unless given `--apply`; applied, they print
  what was written, what was refused or skipped, what remains and how to undo.
- **A project's card type settings, history and suggestions.** `beakr kb types
  settings -P <project>` shows where the project's card types come from and
  whether Beakr may add and change them; with `--inherit
  organization|builtin|own` or `--beakr-may-add/--no-beakr-may-add` it previews
  a change, listing the types that would drop out with their card counts, and
  changes nothing unless given `--apply` (`--keep-types-in-use` keeps the
  dropped types that have cards as the project's own). `beakr kb types history
  -P <project> [--org-wide] [--key <key>] [--suggestions]` lists the changes
  made to card types; `beakr kb types suggestions -P <project>` lists what waits
  for a person and how to answer each, and `beakr kb types dismiss-suggestion
  <id> -P <project>` dismisses one. `beakr kb types retype` takes `--suggestion
  <id>` to answer a suggestion to move cards.
- `beakr kb types ls` prints the setting in force, and with `--counts` each
  type's live cards and the types cards carry that are not offered.
- `beakr projects create` takes `--card-types organization|builtin|own`,
  `--beakr-may-add/--no-beakr-may-add`, `--copy-types-from <project>` and
  `--copy-type <key>` (repeatable).
- **`beakr mcp` has the `card_type_settings` tool** and `create_project` takes
  `card_types` (`inherit`, `agent_may_change`, `copy_types_from`), both as the
  hosted MCP server has them. `card_type_settings` previews unless `apply` is
  exactly `true`.
- **`beakr mcp` has the `update_existing_cards` tool**, the same one the
  hosted MCP server lists: `change: "rename_fields"` with `renames`, or
  `change: "retype"` with `to_type`. It previews unless `apply` is exactly
  `true`.
- **`beakr mcp` has the `edit_card_type` tool**, the same one the hosted MCP
  server lists, with the same arguments and the same answers: an agent changes
  one card type after the person agrees, for a project or (`org_wide=true`)
  the organization, and `reset=true` drops a project's own copy. A type key
  that is not letters, digits, spaces, hyphens and underscores is refused
  before anything is sent.
- **`knowledge_base` command `orient` returns a project's orientation map**:
  its card types and how many pages each has, what a card of the main types
  holds (sections, Facts fields, Connections), the cards they link to most, and
  how reads behave at the project's size. Without `scope` it lists the projects
  you can read. `wiki_stats` now ends by pointing at it, as the hosted server's
  does, and the `knowledge_base` description starts with it.

## beakr-cli 0.7.0 (2026-11-16)

### Client changes

- **Cite a record outside Beakr.** `beakr kb add-fact`, `add-connection` and
  `add-finding` take `--cite-record URL` with `--record-system`, `--record-id` or
  `--source-title`, and `--excerpt`: an ELN entry, a registry compound, or an
  item read through `integrations` that Knowledge does not hold yet. Beakr stores
  the citation as given and never opens the link.
- The MCP server instructions say how to cite a web page and an outside record,
  and an `integrations` result tells agents to cite an item Knowledge does not
  hold as an outside record (its service and its own id) rather than a web page.
  An outside record's line in a Sources list reads `System › record_id`, with its
  excerpt marked `(unverified)`.
- An `integrations` result marks each item Knowledge already cites (`in
  Knowledge`) and tells the agent to cite it by its `source_ref`; only an item
  Knowledge does not hold is cited as an outside record.
- **Every `beakr mcp` tool now declares MCP tool annotations and a title**, the
  same ones the hosted MCP server lists. The reads (`knowledge_base`,
  `list_projects`, `read_file`, `documents`, `research`, `integrations`,
  `context`, `skills`, `workboard`, `get_profile`, `wiki_stats`, `wiki_graph`,
  `show_proposal`, `conversations_search`, `org_audit_log`, `upload_status`,
  `beakr_version`, `discover_tools`) are marked read-only, so Codex runs them in
  a read-only sandbox without asking, and `codex exec` (approval policy
  `never`) no longer refuses them. Writes stay marked as writes:
  `knowledge_base_write`, `accept_proposal`, `dismiss_proposal`,
  `set_project_profile`, `add_project_member` and `update_beakr` as able to
  change what is already there; `import_conversation`, `create_project` and
  `upload_files` as additive.

### Changes

- `POST /v1/integrations/tools/{tool_name}/call`: a source Knowledge already
  cites where the caller can read it now carries `knowledge_reference` (how
  Knowledge's newest citation of it names it), and its `source_ref` is then the
  item reference a Knowledge write accepts as a citation. Cite such an item by
  that `source_ref`; cite any other item as an `external_record`. A credential
  confined to some projects sees only citations on pages in those projects.
- `POST /v1/knowledge/wiki/write`, `POST /v1/knowledge/wiki/proposals` and the
  page and section write operations: an API key or token can cite a record in
  a system outside Beakr (a compound registry, a LIMS, an ELN) by its link.
  Send `{source_type: "external_record", url, title, meta: {system, record_id,
  excerpt}, stance}` in `citations` (a section's, the change's or a card row's).
  `url` must be an `http` or `https` link with a host and no user name or
  password, at most 2,048 characters; `meta.system` names the system (at most 60
  characters), `meta.record_id` is the record's id there, and `title` (which may
  be sent as `source_title`) its name, at most 300 characters; a record needs a
  `record_id` or a `title`, and `meta.excerpt` holds at most 1,000 characters.
  Anything else is refused with `citation_not_citeable`; nothing is trimmed.
  Beakr stores the citation as you give it and never opens the link. Reads name
  the record `(System › record_id)` in the text, for example `(CDD Vault ›
  MOL-1234)`, with its link in the source record's `location.url` and on the
  Sources line, and mark its excerpt `(unverified)`; a later write cites the
  record by that reference again (in the prose, a row's `evidence` or a
  citation's `reference`). One record is one citation, keyed `record:<hash>`; to
  cite it in the prose by a name of your own, give it a `key` such as
  `record:mol-1234` and write `{{record:mol-1234}}`.
## beakr-cli 0.6.0 (2026-11-15)

### Changes

- `POST /v1/artifacts/read`: a file with no extracted text of its own whose
  bytes are not text (an Ask notebook, or any other format Beakr indexes
  without a stored extraction) now reads as the text `POST
  /v1/knowledge/documents` `read` gives it, line for line; it answered
  `no_readable_text`. The new `agent_written` and `agent_written_note` fields
  say when Beakr wrote the file, with the sentence `documents` `read` gives.
- `POST /v1/artifacts/read` and `POST /v1/artifacts/download-url`: a
  same-name label (`<name> · id <8 hex>`, `<name> · <date>`) now finds its
  file however many files share the name; it answered `ambiguous_reference`
  when more than 50 did. An `ambiguous_reference` refusal now says how many
  files the reference names (the new `total` field), that those beyond the
  listed 20 are not shown, lists the most recently updated first, and says
  how to name one; `next_calls` holds a `read_file` call for each of the
  first ten, with the request's `project`.
- `POST /v1/knowledge/documents` `read` and `grep`: an `ambiguous_reference`
  refusal says the same, lists the most recently updated first, and its
  `next_calls` hold one `documents` call per listed document.
- `POST /v1/knowledge/wiki/command` `provenance`: the new `section_id` option
  returns that one section's citations, in the same shape; it was refused as
  an option `provenance` does not take.
- `POST /v1/knowledge/wiki/command` `sources`: `next_calls` now names the read
  of each of the first five sources the reply lists, in listing order, one per
  document: `read_file` with `artifact_id` set to the source's reference and
  the first place cited in it (`memo.pdf › p. 7`), or, for a connected item,
  the `integrations` call its `retrieval` gives, exactly. The placeholder
  calls remain only when no listed source has a call, and the `read_file` one
  now names its argument `artifact_id` (it named `reference`, which
  `read_file` does not take). Every `next_calls` entry has a non-empty `why`.
- `POST /v1/knowledge/wiki/command` (`log`, `blame`, `sources`, `provenance`)
  and `POST /v1/knowledge/wiki/write`: who wrote something reads the same way
  everywhere. A person's own write through a client with no agent names the
  person first and the client as the way it came: `Dana Reyes, via
  beakr-cli 0.6.0, session 7f3c21d0` (it read `beakr-cli/0.6.0 for Dana
  Reyes`). A write from a hosted MCP client recorded under its client
  metadata URL reads as the client's name (`Claude (claude.ai) for Dana
  Reyes, via the hosted MCP server`). A revision Beakr compiled reads `Beakr
  compiler (gpt-6-luna) for Dana Reyes, from a source sent via beakr-cli
  0.6.0` (it read `gpt-6-luna (for Dana Reyes via beakr-cli/0.6.0)`). The
  stored values and the `by`, `via`, `kind` and `session` filters are
  unchanged.
- `GET /v1/knowledge/wiki/pages/{page_id}/revisions`: `writer` is now set for
  a revision Beakr wrote (a compile or a maintenance run), in the words above;
  it was `null`.
- `POST /v1/knowledge/wiki/command` `sections` with no `scope`: a strong match
  in a small project you can read now reaches the ranking even when larger
  projects hold more similar wording. When the search still left projects
  unread, `next` says it sampled, and `next_calls` holds the same search with
  `scope`.
- `POST /v1/knowledge/wiki/command` `cat` with `outline`: the text is now the
  outline as lines (each section's title, `section_id`, page lines and size,
  then the page's edges), and the new `outline` field holds the same data.
- `POST /v1/knowledge/wiki/command` `rows`, `sections` and `grep`: a file the
  compiler skipped is no longer counted among the files Knowledge was compiled
  from, and `coverage.corpus` gains `skipped`. An unscoped `sections` reply's
  "Not shown" lines name each page's project when the results span projects.
- `POST /v1/knowledge/wiki/command` `log` and `proposals`: the new `session`
  option keeps the revisions and proposals whose recorded client session
  starts with it.
- `POST /v1/knowledge/wiki/command` `sources`: a document's size line counts
  the file's own text for pages compiled from now on.
- `POST /v1/knowledge/wiki/command`, `POST /v1/knowledge/wiki/write`,
  `POST /v1/knowledge/documents`, `POST /v1/artifacts/read` and
  `POST /v1/knowledge/research`: every response that suggests a next call now
  carries `next_calls`, a list of `{tool, command, arguments, why}` in the
  order of `next`. `arguments` is the whole call; a value you must fill is the
  string `<name>` (for example `<page>`). A partial result's first entry is the
  call that continues it. `next` is unchanged.
- Knowledge reads (`POST /v1/knowledge/wiki/command`, `POST /v1/knowledge/research`):
  a connected item you can reach (a Slack channel, a file read through a
  drive connection, an email, an issue) now has one `source_ref` on every
  read, `beakr-source:v1:item:<item id>`, the same id its citation token
  names. A message of a channel is named by its channel. Pass it to a
  Knowledge write to cite the item where Knowledge already cites it.
  `POST /v1/artifacts/read` answers it with `not_a_file`. References handed
  out before still resolve.
- `POST /v1/knowledge/documents` `read`, and `grep` with `path`: `document`
  and `path` now take every reference `POST /v1/artifacts/read` takes: a
  name with its place (`memo.md › para 15`), a path, a file id, a citation
  token, a `source_ref` and a `source_ref` with its place. A place that is not
  a line range answers the text around it, with the new `file` field. A
  `read` that stops before the end of its document now carries `coverage`,
  with `continue_with: {start_line}`.
- `POST /v1/artifacts/read`: a connected item named by the place a Knowledge
  read prints (`#deals › message 2026-03-04 14:02 UTC`) now answers
  `not_a_file` naming the item, with `retrieval` and `next_calls` holding the
  `integrations` call that re-reads it when you have that connection, where it
  answered `not_found`. A cited paragraph (`notes.md › para 3`) now opens at
  the paragraph's first character; a paragraph whose first sentence ended
  early in it could open late or read as not found.
- `POST /v1/knowledge/wiki/write`: a row write (`add_fact`, `add_connection`,
  `add_finding`) or section write to a page your own `new` proposed and that
  is not applied yet now answers the error code `page_pending`, with
  `proposal_id` and `approval_state`, where it answered `page_not_found`.
- `POST /v1/knowledge/wiki/command` `log`: an empty result under a filter
  says no revision you can read matches the filters in that window, and its
  `next` step says to widen `since` or `until` or drop a filter. A person given
  by the start of a name now says which name it matched.
- `POST /v1/knowledge/wiki/command` `ls`: a window after an `after_title`
  cursor says where it sits (`Showing pages 31 to 60 of 211`). An `ls`
  filtered by `created_by`, `changed_by` or their `via` and `since` options
  prints each page's id.
- `POST /v1/context`, `GET /v1/conversations/search`,
  `POST /v1/integrations/tools/{tool_name}/call` and `POST /v1/knowledge/research`:
  text no longer carries `{{...}}` citation tokens you cannot use, or notes
  about files you cannot open. The research `answer` keeps exactly the tokens
  its `sources` resolve.
- `GET /v1/knowledge/wiki/pages/{page_id}/sources`: each source now carries
  the `source_ref` and, for a connected item you have connected, the
  `retrieval` call the `sources` command gives.
- `filed_by.text` on proposals and the revisions `writer` now read as the
  agent, the person and the surface: `Claude Code for Dana Reyes, via
  beakr-mcp 0.6.0, session 332aa138`. A person's own write reads as the
  person. The stored fields are unchanged.
- `POST /v1/knowledge/wiki/command` `sources` and `provenance`: every line
  that prints a `source_ref` for a file you can open now prints the file's one
  reference, `beakr-source:v1:file:<file id>`, the same one the reply's source
  records and every other read give it. The entry line of `sources` printed
  the reference of one stored citation, and `provenance` one per cited
  passage, so one reply named one file by two or more references. The place
  of each passage is on its own line, as before (`memo.pdf › block 2`). A file
  you cannot open and a connected item keep the stored citation's reference.
  References handed out before still resolve.
- `POST /v1/artifacts/read`: an `offset` at or past the end of the text, and
  a place that lies past the end of the file (`chars 20000-21000` of a
  15,896-character file, a line range or a page beyond the last), now answer
  an empty `text` with `start` and `end` equal to `total_chars`, the new
  `past_end` true and the new `note` saying how long the text is (its
  characters, lines or pages, and for an offset the last valid one). An offset
  past the end answered a range the file does not have (`start` and `end`
  both 20000 of 15,896), and a place past the end answered the start of the
  file with `unit.found` false. `unit.found` is still false for such a place.
  A place that is merely absent (a block the file does not hold) still answers
  the start of the file, and a cited passage whose recorded position went
  stale is still found by its quote.
- `POST /v1/knowledge/documents` `search` and `grep`: `coverage.truncated` is now always
  present, false when the reply's size budget cut nothing. It appeared only
  when a page was cut.
- `POST /v1/knowledge/wiki/command`: control characters in a reply's text and
  `next` steps are now shown as `\uXXXX` escapes: the C0 and C1 controls
  other than newline, tab and the carriage return of a `\r\n` line ending,
  DEL, the line and paragraph separators, the bidirectional controls and the
  zero-width characters. A page title holding an escape sequence or a
  right-to-left override was sent as stored. The escape is the JSON escape of
  the character, so a continuation the text prints
  (`after_title="..."`) still parses back to the exact value.
  `coverage.continue_with` and the `sources` records are unchanged and exact.
  The hosted MCP server shows the same characters escaped in every tool
  reply and error, the `Coverage:` line included, which still parses back to
  the exact values.
- `GET /v1/knowledge/wiki/pages/{page_id}/revisions` and
  `GET /v1/knowledge/wiki/pages/{page_id}` (and blame lines): `compiled_by` (and
  `last_compiled_by`) for a revision written from a proposal you cannot open
  is now `proposal:<first eight characters of its id>`, the short id `writer`
  prints, in place of the full id. A proposal you can open keeps
  `proposal:<id>`, and every other value is unchanged. The `show` command and
  `grep` with `mode: history` print the same short form.
- `POST /v1/knowledge/wiki/command` `query`: a query grouped by a Facts
  `value` now says when a row that lists several values counted in more than
  one group, as `rows` with `group_by: value` does. Its `Applied:` line gains
  `1 of the 4 row(s) list several values ("A; B"), each of which another row
  states on its own, and count once in each of those groups, so the groups'
  rows add up to 5, not 4`. Nothing is added when no row lists several
  values.
- `POST /v1/knowledge/wiki/command` `provenance`: a cited connected item (a
  meeting note, an email or Slack thread, an issue) now carries the call that
  reads it, as `sources`, `sections` and `cat` do: a `fetch: integrations
  command='call' tool='...' arguments={...}` line under the entry and
  `retrieval` on its source record, for a caller who has that connection. It
  printed only the entry's `source_ref`. A stored file's entry is unchanged:
  its `artifact_id:` line is the id the file reader takes.
- `POST /v1/knowledge/wiki/command` `log` and `blame`, and
  `GET /v1/knowledge/wiki/pages/{page_id}/revisions`: a revision written from
  a proposal you cannot open (one another person filed) no longer prints its
  stored identifier (`proposal:<id>`). Its `writer` reads `a proposal you
  cannot open (<short id>), applied by <person>`, and `attribution.person` is
  that person: the one the accept ran as, which the record of the change
  already shows to every reader of the project. Where that record names nobody
  the phrase stands alone. `log` with `by`, and
  `ls` with `created_by` or `changed_by`, now find such a revision for the
  person who applied it; the agent that filed the proposal and who accepted it
  stay private to its filer, so it still matches no `via` or `accepted_by`.
- `GET /v1/knowledge/wiki/pages/{page_id}/revisions` (and the `attribution` on
  blame lines, section provenance and the activity log): a revision from a
  proposal that auto-approve applied said it was accepted by the person who
  filed it. `writer` now reads `accepted by auto-approve`, as the `log` command
  does; `attribution.accepted_by` is null for it and the new
  `attribution.auto_approved` is true. `accepted_by` still names the person
  for a proposal a person accepted, where `auto_approved` is false.
- `POST /v1/knowledge/wiki/command`: every string value a reply prints inside
  a call it tells you to make is now a JSON string, so the printed call parses
  back to exactly `coverage.continue_with`. This covers the cursors of `ls`
  (in the text and in its `next` step), a `grep` listing, `sources` and
  `provenance`, and the `query` a `rows` note suggests. A title or file name
  holding a double quote or a backslash was printed unescaped
  (`after_title="Quote's "edge" notes"`), so the value's end could not be
  found; it now prints as `after_title="Quote's \"edge\" notes"`. Values
  without those characters print as before, non-ASCII letters included.
- `POST /v1/knowledge/wiki/write` `new` with a `scope` that names no project:
  the refusal (`invalid_scope`) now ends its reason with a full stop before
  `Available scopes:` and closes with what to do (pass one of the listed
  scopes by exact name or id).
- Hosted MCP server: a tool given a project name that matches no project you
  can read (`wiki_stats`, `wiki_graph`, `context`, `workboard`, `get_profile`,
  `documents`, `research`, and the project tools) now answers with
  `error_code` `scope_not_found`, the message `No project you can read
  matches '<name>'.` and a `fix` naming the closest projects, as the stdio
  server does; a name several readable projects share answers
  `scope_ambiguous` with their ids. It answered with a message alone.
- Source records (`sources` on `POST /v1/knowledge/wiki/command`, `citations`
  and `sources` on `POST /v1/knowledge/research`, `results` on
  `POST /v1/knowledge/documents` `search`): a file you can open now has one
  `source_ref`, `beakr-source:v1:file:<file id>`, on every read. Before, the
  same file and page could come back under different references: it named
  whichever stored citation or search hit a read happened to hold, so two
  cards citing one page, or a `sections` read and a research answer, gave
  different values. The place cited is `location.unit_locator` and the passage
  is `citation_key`, as before. `POST /v1/artifacts/read` and
  `POST /v1/artifacts/download-url` take the new reference, and with
  ` › <unit>` after it (`... › p. 7`) the read opens that place; without one it
  opens the start of the file. A Knowledge write citing it cites the document
  as a whole, or the place named after it; cite `citation_key` (as `key`) or
  the readable reference to cite one passage. It is refused with
  `citation_not_citeable` under the same rule as a file id: only your own
  upload or a file Knowledge already cites. Every reference handed out before
  still resolves. Connected items (Slack, email, calendar, issues), Knowledge
  pages, and a file cited on a page you can read but cannot open yourself keep
  the references they had.
- `POST /v1/knowledge/wiki/command` `rows` with `group_by: value`, and `query`
  with `GROUP BY value`: a Facts value is counted in several groups only when
  it lists values. Every value was cut at `; `, so one sentence holding a
  semicolon was counted as several values (73 rows gave 80 groups). A value
  now counts in each part's group only when every part is a value another row
  of the same read states on its own; otherwise it is one group. When a row
  counts in several groups, the reply says how many rows do and what the
  groups' rows add up to, so the group counts reconcile with the rows read.
- `POST /v1/knowledge/documents` `search`: a hit's `match` label now follows
  the printed order. The search orders by meaning and wording together and
  labelled each hit by meaning alone, so a `moderate` hit could print above a
  `strong` one; a hit's `match` is now never better than that of a hit printed
  above it. `sections` labels are unchanged.
- Source records: a place is printed as `chars A-B` only when the citation
  records that span in the file's own text. Citations compiled before spans
  were recorded that way printed offsets that count an internal annotated copy
  of the file, so a place could read past the end of the file (`chars
  827-1236` of a 767-character file). Such a citation now names its document
  without a character place; reading its `citation_key` token with
  `POST /v1/artifacts/read` opens the cited passage.
- `POST /v1/knowledge/documents` `grep` and `search`: `coverage` also carries
  `command`, `returned`, `limit`, `offset` and, when the reply's size budget
  cut the page short, `truncated`, with the meanings they have on a Knowledge
  read's `coverage`, so one reader handles both. Every earlier field stays. A
  `search` reply cut by its size budget now sets `coverage.next_offset` and
  `coverage.continue_with` to the first document not shown; they named the end
  of the ranked page, which skipped the documents in between.
- `POST /v1/knowledge/wiki/command` `diagnostics`: findings are grouped by
  what they are, most severe first (broken links, unparseable card tables,
  rows with no evidence, prose with no citation, disputed sections, orphan
  pages), each with the call that opens it and each group with the write
  action that fixes it. An index page's entries, and list items or rows that
  open with a link to another page, are no longer reported as uncited claims:
  they are counted apart as navigation that needs no citation.
- `POST /v1/knowledge/wiki/command` with no `scope` reads every project the
  caller can read, and its replies named pages by title alone. When the pages
  of a `sections`, `grep`, `ls`, `rows`, `timeline`, `links`, `references` or
  `log` reply belong to more than one project, the reply now opens with the
  projects it spans, each with its id (the value `scope` takes), every
  reference to a page is followed by `[project: <name>]` unless its line
  already names the project, and `coverage.projects` lists each project's `id`
  and `name`. A reply within one project is unchanged. Only projects the
  caller can read are named; a project-restricted key is told only of its own.
- `POST /v1/knowledge/wiki/command`: the `ambiguous_page` refusal, for a title
  that names a page in several projects, now lists each candidate with its
  project name and id, its page id and the call that opens it
  (`cat {"page": "<page id>"}` for a refused `cat`). A project-restricted key
  is no longer told, above a page it opened by title, the names and page ids
  of same-titled pages in the key owner's other projects.
- `POST /v1/knowledge/wiki/command` and `POST /v1/knowledge/wiki/write`
  `scope`: a project name spelled in its own case now selects that project
  when another project's name differs only by case (`test` and `TEST`); both
  were refused as ambiguous. A name that still matches several projects is
  refused with `scope_ambiguous`, which now names each candidate
  (`"<name>" (id <project id>)`) and says to pass the id.
- `POST /v1/knowledge/wiki/command` `sources`: the reply states what it
  counts. Its header reads `N distinct source(s) with M cited passage(s)` (it
  gave the number of citation records as the number of sources), where M is
  the passages the list prints under the sources: a source's own citation
  record is its entry line and is not counted as a passage. A closing line
  says how many sources and passages are shown of how many and, when some are
  not, the call that shows the rest, and `coverage` carries the same account:
  `returned` and `total` count distinct sources, `complete` says whether all
  are listed, and `continue_with` holds `after_title` and `after_source_id`.
  `limit` still counts citation records (one per passage and one for a source
  cited as a whole); a window now ends at the end of a source, so following the
  cursor no longer skips the remaining passages of a source the limit fell
  inside. Following the cursor lists every source exactly once: the closing
  line and the `next` step print the cursor as JSON strings that parse back to
  `continue_with` (a title holding a quote read back short and listed the same
  source again), a source is placed once by the earliest title among its
  citations, a source with no title has a cursor that continues after it, and
  the cursor is compared exactly as printed, leading and trailing spaces
  included. A reply cut to fit the response budget names the whole title and
  id of the last source it kept.
- `POST /v1/knowledge/wiki/command`: two different sources that share a name
  (two meeting notes with one title) are cited by a name that tells them
  apart, `<name> · <date>` when each has its own date and `<name> · id
  <first 8 characters of its id>` otherwise, and each record in `sources`
  carries that name as `reference`. Both MCP servers list them as two Sources
  entries; they were one.
- `POST /v1/knowledge/wiki/command`: no reply contains a `{{...}}` citation
  token, a `` section marker or another HTML comment, in its
  text, its `next` steps or its `sources` records. `cat`, `blame` and
  `timeline` printed section markers, and a token was left where a reply
  indented the line it was on, where it was triple-braced, and in `sources`
  excerpts. Where a reply prints a page's own lines (`cat`, `blame`, `show`,
  `diff`), a section marker reads `[section_id=<id>]`, the id `cat {page,
  section_id}` takes, on the same line. Text inside a fenced or inline code
  span is returned as written.
- `POST /v1/knowledge/wiki/command` `rows`: a partial reply says both limits:
  `limit` asks for at most 500 rows a call (100 by default, 300 with `view:
  census`, 50 with `include_evidence`), and one reply holds about 100 rows
  whatever `limit` is, so a large table is read by paging with `offset`.
  `help` and `help {topic: "rows"}` state the same numbers. `help` now ends
  with a `next` step a caller can take; it told callers to cite with a token.
- `POST /v1/knowledge/documents`: the notes under a spreadsheet's summary name
  the commands that read its rows (`read` for the first 50 rows of each sheet,
  `grep` for every row). They said to use a spreadsheet parser, which an API
  or MCP caller does not have.
- `POST /v1/context` (JSON): the response gains `workspace`, the deployment
  that answered (`environment`: `production`, `sandbox`, `eval`, `test` or
  `local`) and the organization the call acted in (`organization.name` and
  `organization.slug`; `organization` is null if it cannot be read), so an
  agent connected to the wrong environment or
  organization can tell from its first call. The hosted MCP server's `context`
  and `beakr_version` tools print it; `beakr_version` there no longer says to
  run a terminal command, and a read made with `sources: "none"` no longer ends
  with a step that says to cite from the list it left out.
- `POST /v1/knowledge/wiki/command` `ls`: following the continuation a reply
  prints now reaches every page. A window is ordered by title in byte order
  (uppercase before lowercase, then non-ASCII letters), and `after_title` was
  compared in another order, so pages whose titles start with a lowercase or
  accented letter could be on no window; a listing filtered with `created_by`
  or `changed_by` lost pages the same way. Titles can repeat across projects:
  when a window ends between two pages with the same title, the reply prints
  `after_page_id` beside `after_title`; send both, and keep sending the
  `after_page_id` each later reply prints. `after_page_id` without
  `after_title`, or one that is not a page id, is refused with
  `invalid_arguments`. A partial `ls` now sets `coverage.continue_with` to the
  arguments to change (`after_title`, and `after_page_id` when printed), and
  its first `next` step names them; before, `next` said to raise `limit`. A
  date-sorted `ls` (`sort_by: updated_at` or `created_at`) has no cursor: its
  reply and `coverage.continue_with` (`{"sort_by": "title"}`) say to page the
  title-ordered listing from its start. Both MCP servers report `has_more:
  true` for such a window.
- `POST /v1/knowledge/wiki/command` `sources`, `sections`, `cat` and
  `provenance`: the `fetch:` line under a cited connected item (a meeting
  note, an email or Slack thread, an issue) is now the call an API, CLI, SDK
  or MCP caller can make, `integrations command='call' tool='...'
  arguments={...}`, for the caller's own connection. It named the provider
  tool alone (`granola_get_note with note_id=...`), which is not callable
  outside Beakr. The `next` step of `sources` says to make that call as
  written.
- `POST /v1/knowledge/wiki/command` `log` with no filter now names each writer
  as a filtered `log` does: the person, the client or agent, and for a
  revision from a proposal who accepted it (`auto-approve` where it was
  applied automatically). It printed stored identifiers (`human:<user id>`,
  `api:<user id>:<client>`) and, for an auto-approved proposal, the person who
  filed it as the one who accepted it. It is also paged like a filtered `log`:
  20 revisions by default, 50 at most, with `offset`, `coverage.next_offset`
  and a final line giving the call that continues it.
- `POST /v1/knowledge/wiki/command` `proposals` with `by`, `via`, `kind`,
  `since` or `until` that matches nothing now says which status it read
  (`pending` unless `status` is given) and prints the call that lists the
  accepted proposals with the same filters. Its `next` step no longer suggests
  checking a page name.
- `POST /v1/knowledge/wiki/command`: the `unknown_command` message lists the
  commands the caller can run, `help` included, and `query` where it is
  enabled for the organization.
- `POST /v1/knowledge/wiki/command` and `POST /v1/knowledge/wiki/write`: a
  `scope` that names no project you can read (`scope_not_found`) now says what
  to do: list the projects you can read and pass one of their names or ids,
  or leave `scope` out. A read carries it in `next`, a write at the end of its
  text. The answer is the same for a project that does not exist and one you
  cannot read.
- `POST /v1/knowledge/documents` `read` and `grep`: a file with no indexed
  text is reported as having no readable text yet. The message no longer
  names `artifact_download`, which is not available through the API, the CLI
  or either MCP server.
- The hosted MCP server's `wiki_stats` and `wiki_graph` accept a project name
  in `project`, as their schema says; a name was refused with `bad_request`.
  A name that matches no project you can read is refused in the same words
  whether or not such a project exists.
- The `knowledge_base_write` tool description and `action: help` (both MCP
  servers; `POST /v1/knowledge/wiki/write` `help`) now describe approval the
  way the result does: a write is a proposal, applied at once where the
  project's auto-approve is on, otherwise when a person accepts it, and
  staging one needs no permission first. They said nothing is written until a
  person approves.
- `POST /v1/knowledge/wiki/command` `log`, `proposals` and `ls` filter by who
  wrote a change and through which agent. `log` (with or without `page`) and
  `proposals` take, in any combination: `by`, a person given as a name, email
  address, user id or `me` (for `log` the person behind the revision, for
  `proposals` the person who filed it); `via`, a case-insensitive prefix of
  the client or agent label the change was recorded with (`claude-code`,
  `codex`, `chatgpt`, `beakr-mcp`, `beakr-cli`); `kind`, one of `person`,
  `agent`, `beakr` or `system` as in a revision's `attribution`;
  `accepted_by`, a person or `auto-approve`, for accepted proposals and the
  revisions they produced; and `since` and `until`, each a date (`YYYY-MM-DD`,
  the whole UTC day) or an ISO 8601 time, both inclusive. On `proposals`,
  `since` and `until` bound when the proposal was filed, and `accepted_by`
  lists accepted proposals whatever `status` is left at. `ls` takes
  `created_by`, `created_via` and `created_since`, tested against a page's
  first revision, and `changed_by`, `changed_via` and `changed_since`, tested
  together against any one revision of the page; a filtered `ls` is a flat
  listing in title order. `log` also takes `offset`. A filtered reply opens
  with one `Filters:` line stating what was applied, and a reply that is cut
  ends with the exact options that continue it, the filters included;
  `coverage` reports `returned`, `complete` and `next_offset` as for other
  listings. A person is resolved only among the people the history
  being read already names to you (who wrote or accepted a revision of the
  pages read, or filed or decided a proposal listed), never among the
  organization's members: a name that several of them share is refused with
  `person_ambiguous` and their names, and anyone else (a name nobody has, a
  colleague who wrote nothing there, a user id) is not an error, it lists
  nothing. An email address names you, or a person the history prints by
  that address because they have no display name; anyone else's email
  address lists nothing, as a name nobody has does. The `Filters:` line says
  a person back as you typed it. A revision written from a proposal
  you cannot open names only the person who applied it in `log`, so it matches
  `by` for that person and no `via` or `accepted_by`. Calls without these
  options answer as before. The
  `knowledge_base` tool of both MCP servers takes the same options in
  `arguments`.
- `POST /v1/knowledge/wiki/command` `grep`: when nothing matches and the reply
  shows pages found by meaning instead, those entries are no longer worded as
  hits. The reply still opens with "0 exact matches for ...". Each entry is
  labelled `related by meaning` (with `closeness: strong`, `moderate`,
  `tangential` or `weak` where it is known) in place of `[match: ...]`, the
  header reads "N section(s) related by meaning, on M page(s)", and
  `output_mode: files_with_matches` and `count` list each page on a line that
  starts `related by meaning:`. `output_mode: count` states "Count: 0 pages, 0
  lines." `coverage` reports the literal search: `returned: 0`, `total: 0`,
  `complete: true`, and the new `coverage.related` describes the entries shown
  (`by`, `unit`: `sections` or `pages`, `returned`, plus `total` and
  `truncated` when the response budget left some out). `next` leads with a
  step saying nothing matched. A `grep` that matches nothing and shows nothing
  else (`target: title`, `mode: regex`, or no related page either) now also
  reports `returned: 0`, `total: 0`, `complete: true`.
- `POST /v1/knowledge/wiki/command`: a `limit` above the command's maximum is
  now stated. The text and `next` lead with one sentence ("limit was reduced
  from 100 to 20 because search returns one ranked selection of at most 20
  sections."), `coverage.limit` is the maximum that was applied and the new
  `coverage.requested_limit` is the value sent. The maximums are unchanged:
  `sections` 20; `grep` 200 pages, or 300 with `output_mode:
  files_with_matches` or `count` or with `target: title`; `ls` 500; `rows` 500
  (50 with `include_evidence`, 20 for `view: fields` and `view: groups`, 100
  for `view: conflicts`); `links` 500; `log` without a `page` 50; `proposals`
  200. The `knowledge_base` tool description states the `sections` maximum.
- `POST /v1/knowledge/wiki/command` `ls`: a listing larger than its window is
  now read from the database as that window and a count, instead of every
  page in scope. The text and `coverage` are unchanged.
- Hosted MCP connector sign-ins (claude.ai, ChatGPT and other clients signed in
  through the browser that name no Beakr scope) now hold `projects:admin`, so
  `create_project` and `add_project_member` work from the hosted MCP server
  where they answered `403 insufficient_scope`. They still hold no other admin
  scope and not `audit:read`. The person's role in each project decides every
  call as before.
- `POST /v1/knowledge/wiki/command` `sections` replies are fitted to the hits
  they show. The "Documents these sections cite:" list names only the
  documents of hits that are shown, and at most 24 of them. A hit longer than
  2,000 characters or 24 lines is shortened and ends with how many lines were
  left out and the `cat {page, section_id}` call that reads the section. When
  hits do not fit, each one left out is named on a line under "Not shown" with
  its `page_id` and `section_id`, and the reply says that search returns one
  ranked selection of at most 20 sections and does not page; it no longer
  says to lower `limit`. A higher `limit` never shows fewer hits than a lower
  one. `coverage` now carries `returned` (hits shown), `total` (hits
  selected), `limit`, `complete` and `truncated` for `sections`.
  `include_sources: false` leaves out the cited-documents list and the
  `sources` records, and gives the hits that room; the hosted MCP server
  sends it for `sources: "none"`. The closing line names a file reader only
  when a shown hit cites a stored file; when the shown hits cite only
  connected items it points at `sources {page}`. When a search has no strong
  match and the query is a short run of ids or names (a ticket id, UUID, file
  name, dotted or snake_case name, or a quoted string), `next` leads with the
  exact `grep` call for the most specific one.
- `POST /v1/knowledge/wiki/command` `sections` and `grep`: when one project
  is in scope and some of its files are not compiled, compiled only in part
  or failed, the text ends with a line saying so ("Knowledge was compiled
  from 45 of 48 file(s) in this project ...") and `coverage.corpus` gives
  `files_total`, `files_compiled`, `partial`, `failed` and `not_compiled`.
  `coverage.complete` stays a statement about the result only. Nothing is
  added when every file is compiled or the counts are not known.
- `POST /v1/artifacts/read` pages a read addressed at a place. With a
  ` › <unit>` (a page, paragraph, sheet or line range), `offset` now reads on
  from that offset in the text the window indexed (the page, the sheet, or
  the file), and `next_offset` is returned while that text holds more: send it
  with the same reference. Before, `offset` was ignored for such a read and
  `next_offset` was null. An `offset` sent with a cell range, which is
  returned whole, answers `400 offset_not_applicable`. A reference that lists
  several places (`book.xlsx › p. 2, p. 4 +1 more`) opens the first.
- `POST /v1/artifacts/read` and `POST /v1/artifacts/download-url`: the
  `400 not_a_file` refusal for a file read through a drive connection now says
  so, with `source_kind` (`connected_file` or `connected_item`), `provider`
  and `url` when known, and names what opens it. A connected file named by the
  name a Sources line prints answers the same `400` for a caller who can reach
  it; for anyone else it stays `404 not_found`.
- `POST /v1/context` returns `truncated`: true when `budget_chars` shortened a
  block or left one out. When the budget cannot hold every block, the
  organization and project come first, then what `question` selects, then the
  profile, with recent activity and past conversations last. A budget that
  holds everything returns the blocks in the same order as before.
- `POST /v1/knowledge/wiki/command` with `command: "query"` and no `scope` now
  reads the projects the caller can read, as `rows` does. Before, it matched
  no rows. A key restricted to some projects reads only those.
- `POST /v1/knowledge/wiki/command` with `command: "rows"` and `group_by`:
  a group's `numbers`, `sum`, `min` and `max` count only values that state a
  quantity (`45 mg`, `$55 million`), not digits inside names or ids.
- `POST /v1/knowledge/wiki/command` `cat` with `section_id` returns the section
  as text: a header line (page id, section id, revision, page lines), the
  section with each citation as a readable reference (`memo.pdf › p. 7`), and
  one line per cited document. A citation that is not a verified quote from
  its source says so after its reference: `(human asserted)`, `(unverified)`
  or `(paraphrase)`. It used to return a JSON object with every citation
  record; pass `ledger: true` to get that object.
- `POST /v1/knowledge/wiki/command` `cat`: a reply cut to fit the response
  size says so once, as the first `next` entry, with the size shown against
  the full size and every section not shown. `coverage.continue_with` holds
  the arguments of the `cat` call that continues exactly where the reply
  stopped (`page` and `lines`, plus `scope` when the call gave one), and
  `coverage` also carries `shown_chars`, `total_chars`, `revision`,
  `lines_shown`, `lines_total` and `sections_not_shown`, all now part of the
  documented `coverage` object. Through the MCP
  servers `coverage.has_more` is true whenever `continue_with` is set;
  `next_cursor` stays null.
- `GET /v1/threads/{thread_id}` messages include `answer_complete`: whether
  the assistant finished its user-facing answer. A paused stream is not a
  completed answer; older messages without this information return null.
- `GET /v1/artifacts?thread_outputs=true` lists every file and document a
  chat produced, including ones not yet saved to a project. Each row's
  `saved_to_files` says whether project Files lists it. Files attached to a
  chat as context are still left out. Other listings are unchanged.
- Attribution on Knowledge changes: each revision in
  `GET /v1/knowledge/wiki/pages/{page_id}/revisions` carries `attribution`:
  who and what wrote it. `kind` is `beakr` (a model or maintenance process
  Beakr ran, named in `model` or `process`), `agent` (a person's own agent
  through MCP, the CLI, an SDK or the API, with the `client`, `agent` and
  `session` it declared in `X-Beakr-Client`, `X-Beakr-Agent` and
  `X-Beakr-Session`), `person` or `system`. `person` names the person behind
  it and `accepted_by` who accepted a proposal. A file a client uploads
  records that client, agent and session, so a revision compiled from it
  names them too.
- `DELETE /v1/projects/{project_id}` no longer requires step-up MFA, even
  when the organization requires it for sensitive actions. Project deletion
  permissions still apply. Keys and tokens remain blocked with
  `403 session_required` in organizations requiring enterprise SSO.
- Chat run submission (`POST /v1/runs`) accepts `decision_id`
  and `decision_version` to answer a specific pending question, rejecting stale
  decision versions, and returns
  `decision_state` when applicable. Message responses expose `injection_status`
  (`sent` or `seen`) for follow-ups delivered to an active run. Pending-operation
  responses also expose session and language details, a description, error,
  last-poll time, and capacity-wait and overdue flags, with field descriptions
  explaining how to interpret operation progress.

### Organization administration

- Enterprise single sign-on state on organizations: `GET /v1/organizations`,
  `GET /v1/organizations/{org_id}` and `GET /v1/me/organization` return
  `sso_required`, `sso_satisfied` (whether the calling session meets the
  requirement; always `true` when none is required), and, when single sign-on
  is required, `enterprise_sso_connection_id` (the identity provider's
  connection id, not a Beakr UUID) and `sso_provider`. A web session that has
  not signed in through a required connection is refused with `403` and
  `detail.error_type: enterprise_sso_required`; keys and tokens are not
  sessions and keep their own scopes, but in an organization that requires
  single sign-on they answer `403 session_required` to every action that needs
  step-up (creating service-account keys or service accounts, changing
  roles or the authentication policy), and to project deletion independently
  of the step-up setting.

### CLI and SDK

- **A `beakr kb` read the Knowledge door refuses exits with the refusal's code.**
  A bad argument (`beakr kb log --kind robot`, `--since yesterday`, the door's
  `invalid_arguments`) exits 2, a usage error, and a missing page 4, as a checked
  call does; every refusal exited 1. The message is unchanged.
- **One project resolver.** Every place a typed project becomes an id (`--project`
  / `-P` / `--scope` on every command, `BEAKR_PROJECT_ID`, `projects
  show|archive|rm`, `projects members`, `init --project`, and the stdio MCP
  `project`/`scope` arguments) uses one rule: an id; else the name spelled
  exactly, case included; else the one project whose name or slug matches
  without regard to case. Several matches is a usage error (exit 2) naming each
  as `Name (slug, id)`; none names the closest names. `projects show test` no
  longer answers the project named `TEST` (whose slug is `test`), and a name two
  projects share no longer reads whichever was listed first.
- **Next steps as commands.** A reply that carries `next_calls` prints a
  `Next:` block of runnable `beakr ...` commands, each with why; a line with a
  `<placeholder>` is marked as a template, and the door's own `beakr api ...`
  command says it prints JSON. The prose `next` lines that name a call are not
  printed beside it. `kb`, `documents` and `research` read it. A reply without
  `next_calls` prints as before. A next step that names no project runs in the
  project (or with `--all`) the command ran with.
- `beakr kb sources` reads the Knowledge door, as `kb cat` and `kb provenance`
  do: a connected item prints its `beakr integrations call ...` and a file
  `beakr documents read <id>`. It takes `--limit`, `--after-title` and
  `--after-source-id`; `--json` is the door's reply.
- `beakr kb sections --sources none|brief|full`; `beakr kb grep
  --files-with-matches/-l`, `--count/-c` and `--title`.
- `beakr kb proposals show|accept|dismiss` take the start of an id (at least 4
  characters) as `kb proposals ls` prints it; an ambiguous one is refused naming
  each. `proposals show` prints page text as a read does (`--raw` for the
  stored text).
- `beakr version` and `beakr context` print `Connected to: Beakr <env>,
  organization ...`, as the MCP tools do.
- `upload_files` (stdio MCP): a link named directly whose target is outside the
  link's folder is refused (name the target to upload it); a relative path that
  leaves the working folder is sent only into the home folder, and the reply
  names the file it read; a relative path inside the working folder keeps its
  folders in the project; a refusal of every path gives each path's reason.

**At the next release:** `beakr-sdk` 0.3.0 forwards a connected item's
`retrieval` itself. When it is published, bump `beakr-sdk>=0.2.0,<0.3` in
`pyproject.toml` to `beakr-sdk>=0.3.0,<0.4` (then `uv lock`). No code change is
needed: `beakr_cli/source_records.with_read_call` (the only workaround) leaves a
0.3.0 record as the SDK built it and still drops a read call whose tool or
argument names are not plain identifiers (`tests/test_source_records_sdk_shapes.py`
runs both shapes). Use the SDK's `integrations.call` alias only after the bump.
- **`beakr kb` reads do not repeat the pages they name.** Sources leaves out the
  Knowledge pages the reply's text already names, as the MCP tools' default list
  does; a `kb sections` reply listed every hit page again (a third of the reply).
  Each document keeps its excerpt and its `beakr documents read` command.
- **A project name two projects share is refused.** `--project <name>` (every
  command that takes one) exits 2 naming both projects' ids, as the MCP tools refuse
  it (`scope_ambiguous`); it used to read the first one silently. So do
  `beakr projects show`, `archive`, `rm` and `projects members`, where `rm` and
  `archive` acted on the first of the two. An id or slug still picks one. An empty `beakr kb ls` says "No Knowledge pages here yet."
- **`beakr kb cat --ledger` and a readable `--outline`.** `--ledger` adds the
  citation records the text no longer cites, with their trust fields, and the
  door's "cat {page, section_id, ledger: true}" line names that command. `--outline`
  prints the page's sections (id, size, citations, lines) and its edges as lines,
  not the door's JSON (`--json` still prints it).
- **The MCP server's reduced-limit note is the hosted server's.** A paged tool given
  a `limit` over its maximum opens with "Repaired this call: reduced `limit` from N
  to M, the most rows one page holds; ...", word for word as the hosted server says
  it (`read_file`'s character limit keeps its own note).
- `beakr kb log`, `beakr kb proposals ls` and `beakr kb ls` filter by who wrote a
  change and through which agent. `kb log [page]` and `kb proposals ls` take
  `--by`, `--via`, `--kind`, `--accepted-by`, `--since`, `--until` and `--offset`
  (`beakr kb log --by "Ali Chen" --via codex --since 2026-11-09`); `kb ls` takes
  `--created-by`, `--created-via`, `--created-since`, `--changed-by`,
  `--changed-via`, `--changed-since`, `--after-title` and `--after-page-id`
  (`beakr kb ls --changed-by me --changed-since 2026-11-09`). A filtered command
  reads the Knowledge command door and prints its reply, which opens with the
  filters applied and names the option that continues a cut listing. Without a
  filter the three commands read and print as before.
- `beakr kb` prints each next step as a command. The Knowledge door names the
  next call the way an MCP client makes it (`cat {page, lines}`, `proposals
  {"offset": 1}`, `call accept_proposal`, `read_file <id>`); the text output of
  `beakr kb` now prints the `beakr` command that makes it
  (`beakr kb cat <id> --lines 5-533`, `beakr kb proposals ls ... --offset 1`,
  `beakr kb proposals accept <id>`, `beakr documents read <id>`), and
  `beakr api knowledge run-wiki-command ...` for a call with no dedicated flag
  (as `--data '<json>'` when that command has no option for an argument).
  The command that continues a cut listing is built from the call that was
  made and the reply's `coverage` (`continue_with`, `next_offset`), so a title
  holding quotes, a backtick or `$(...)` is passed whole and quoted for the
  shell; a value that opens with a dash is written `--after-title=VALUE`. A
  continuation whose value cannot be read from the reply is left as the door
  wrote it. `--json` output and the MCP server's replies are unchanged.
- A cited meeting note, email or Slack thread names the call that re-reads it.
  The stdio MCP server's Sources line ends `read with integrations
  command='call' tool='granola_get_note' arguments={...}`, as the hosted
  server's does, and `beakr kb` prints it as `beakr integrations call ...`.
- The MCP `context` tool refuses a `budget_chars` outside 2000 to 20000 with
  `invalid_arguments`, as the hosted server does, instead of changing it
  silently.
- `beakr kb log <page>` without a filter names who wrote each revision and
  through which agent (`by=Dana Reyes via codex/1.4 (proposal 179c343c,
  accepted by auto-approve)`) instead of the stored stamp
  (`by=proposal:<uuid>`).
- The stdio MCP server says where its calls land, as the hosted server does.
  `context` (markdown) opens with `Connected to: Beakr <environment>,
  organization "<name>" (slug <slug>).`, read from the reply's `workspace`, and
  `beakr_version` prints the same line under the installed version: the
  organization from `GET /v1/me/organization`, the environment from the
  context route. What cannot be read is left out, and the line is dropped
  when nothing can; a `claude_md`, `agents_md` or `json` context is unchanged.
- A project named in its own case is that project on the stdio MCP server when
  another's name differs only by case (`test` and `TEST`); both were refused.
  A name that still matches several is refused as `scope_ambiguous` naming
  each candidate with its slug and id, and a name that matches none suggests
  the names the hosted server suggests (the engine's matcher, similarity 0.6
  over names; it was 0.4 over names and slugs).
- The Sources list closing a stdio MCP result lists a source once per
  identity, not per display name: two meeting notes with one title are two
  lines, each told apart by the name the text uses, its date or a short id. A
  compiler-written excerpt is marked `(paraphrase)` in the full list, and
  `sources='none'` no longer leaves a `next` step that says to cite from the
  list it left out.
- The stdio MCP server shows control characters in a reply as escapes, as the
  hosted server does. A control character other than a newline, a tab or the
  carriage return of a `\r\n` line ending, DEL, a line or paragraph separator,
  a bidi control or a zero-width character in any tool's reply or error (a
  page title, a file's text, a connected service's reply, an echoed argument)
  is sent as `\uXXXX` (ESC as `\u001b`), so it cannot recolour or overwrite a
  line in a client that prints the reply in a terminal, or make the text a
  person reviews differ from the text an agent acts on. The escape is JSON's
  own, so a value copied from a printed call sends the original character.
  Ordinary text, accents and non-Latin scripts included, is unchanged, and so
  is what `beakr kb` prints in a terminal.
- The MCP `read_file` tool answers an offset or a place past the end of a
  file's text with the route's own statement of it (the text's length and the
  last offset), in place of an empty window or `That place was not found in
  this version of the file; this is its start.` over the file's first
  characters.

## beakr-cli 0.5.0 (2026-11-10)

### Client changes

- **Research is quick by default.** `beakr research`, `beakr kb research` and the
  MCP `research` tool answer within 15 seconds from one search of Knowledge and
  documents unless told otherwise. `--deep` (MCP: `quick=false`) runs the full
  researcher, which takes up to 150 seconds and also reads connected services.
  The MCP tool description and server instructions tell agents when to turn it off.
- Built on `beakr-sdk` 0.2.0.
- Every MCP tool that takes a project reads `scope`, `project` and `project_id` as
  the same argument. Before, the name differed by tool, and `context`,
  `conversations_search`, `import_conversation` and `workboard` refused `scope`.
- `knowledge_base` and `research` results end with a brief Sources list by
  default: one line per document with the places cited, leaving out Knowledge
  pages the text already names. `sources="full"` gives the previous full list
  with excerpts, urls and file ids; `sources="none"` leaves it out.
- `show_proposal` gives a summary, decided proposals say who decided them and
  when, and a proposal only a person may accept says "Needs a person to accept".
- `conversations_search` says how well each hit matches (strong, moderate,
  tangential or weak) and warns first when none is a strong match.
- `wiki_graph` counts pages as pages and source documents as documents ("the N
  most linked-to pages of <total>, L links among them, citing M source
  documents") and lists every page it shows; `wiki_stats` labels what it counts.
- `beakr kb rows --current-only` and `--as-of` say they read Connections too.
- Exports accept numbered sources: a Sources appendix plus a superscript number
  after each cited claim.

### Changes

- `GET /v1/threads/{thread_id}` returns `last_run_failure` for the thread's
  owner when the newest turn failed without an answer: `run_id`, a `reason`
  (`server_update` when a server update interrupted the run, `failed` otherwise)
  and a `message` to show. It is null otherwise.
- `POST /v1/knowledge/wiki/command` with `command: "query"` accepts `as_of`
  (`AS OF 'YYYY-MM-DD'` or `AS OF CURRENT_DATE`) on `connections`: every
  relation in effect that day, with relations that ended before it left out. On
  `findings` it is refused with an error saying to filter findings by `when`.
  For `command: "rows"`, `current_only` on `table: "findings"` is now refused the
  same way (it matched nothing), as `as_of` already was. The `current_only` and
  `as_of` descriptions name Connections.
- `POST /v1/bulk/prepare` requires `content_length` for every file. The size is
  signed into the file's upload URL, so the upload must send exactly that many
  bytes. A file without a size is answered `400`.
- `POST /v1/bulk/complete` checks each uploaded file before it becomes a file. A
  file that is missing, differs from its declared size, exceeds the upload limit,
  is a program, or whose first bytes are not the type its name declares (a
  `.pdf` that is not a PDF, binary data named as text) is refused, deleted and
  listed under `failed` with the reason. After completion, the upload URL no
  longer reaches the file's stored bytes.
- `POST /v1/uploads/{upload_id}/complete` refuses an assembled file that is a
  program or whose first bytes are not the type its `path` declares, with `422`
  and code `content_rejected`; the upload is aborted and its data deleted.
- The largest file `POST /v1/uploads` and `POST /v1/bulk/prepare` accept is now
  1 GB (1,073,741,824 bytes), up from 500 MB. Files over 200 MB are stored and
  listed, but their contents are not read into search.
- `POST /v1/knowledge/wiki/write` returns `approval_state` (also in
  `outcome.approval_state`) whenever the call staged a proposal: `pending` (it
  waits for someone to accept it), `auto_apply_queued` (the caller's auto-approve
  queued it; it can still end up pending, so confirm with
  `GET /v1/knowledge/wiki/proposals/{proposal_id}`) or `needs_person` (the
  project requires a person to accept proposals). The text names the same state.
- `POST /v1/knowledge/wiki/proposals/{proposal_id}/dismiss` dismisses only a
  pending proposal. On a proposal that is already dismissed it succeeds without
  changing it: `already_dismissed: true`, with `reviewed_at` and
  `reviewed_by_name` of the first dismissal. On an accepted proposal it answers
  `409` with error code `already_accepted`: the change was applied and stays until
  it is reverted, and the response names who accepted it (`reviewed_by_name`,
  `auto_approved`) and when. On a superseded or resolved proposal it answers `409`
  with error code `proposal_closed`. Do not retry either `409`.
- Two accepts of the same proposal at once apply it once: the second answers as
  for an already accepted proposal (`already_accepted: true`). An accept that
  meets a dismissal committed first applies nothing and answers `400`.
- `POST /v1/knowledge/wiki/proposals/{proposal_id}/accept` on a proposal that is
  already accepted succeeds without applying it again: `already_accepted: true`,
  with `reviewed_at`, `reviewed_by_name` (the person who accepted it; `null` when
  auto-approve did) and `auto_approved`. A dismissed, superseded or resolved
  proposal still answers `400`, now saying which and when.
- `GET /v1/knowledge/wiki/proposals` and
  `GET /v1/knowledge/wiki/proposals/{proposal_id}` add `reviewed_at`,
  `reviewed_by_name` and `auto_approved` to decided proposals.
- File responses (`GET /v1/artifacts/{artifact_id}`, `GET /v1/artifacts` and the
  other operations that return a file) carry
  `exported_from` when the file is a saved PDF or Word copy of a document the
  caller can open: the document's `canvas_id` and `title`, and the
  `template_id` and `template_name` it was made from, when it was. Changes
  belong in that document, which is then saved again. It is `null` for every
  other file, and for a saved copy whose document the caller cannot open.
- Match labels gain a fourth band, `tangential`: a result on a related subject
  that is not about the query. `moderate` now means closer than any such
  result, so fewer results carry it. The labels are `match_strength` and
  `relevance` on `GET /v1/knowledge/wiki/search`, a passage's `match` in
  `POST /v1/knowledge/documents` `search` results, and the `[match: ...]`
  label in `POST /v1/knowledge/wiki/command` `sections` text. When no result
  is a strong match, `note` (and the first line of the `sections` text) says
  so; it used to appear only when every result was weak, and `sections` now
  lists at most five tangential or weak sections.
- `GET /v1/conversations/search`: each result carries `match` (`strong` when
  the query's words appear together, `moderate` when all appear, `tangential`
  when at least half do, `weak` otherwise) and the page carries
  `match_strength`, the best of them, and `note` when no result is a strong
  match. The MCP `conversations_search` tool prints each result's label and
  the note first.
- `POST /v1/knowledge/wiki/command` `grep` takes `target`: `prose` (the
  default, page text; titles are not searched) or `title`, which lists the
  pages whose title matches the query in `text` or `regex` mode. A `grep`
  that finds no exact match and answers with pages by meaning now says so on
  its first line in every output mode ("0 exact matches for ...; showing the
  closest pages by meaning instead"). `sections` text no longer ends with its
  own "Sources referenced above" list: those sources are in the response's
  `sources`. `suggest_parent` ranks a page's likely homes by where the pages
  most like it (title and draft `content`) are filed, prefers pages that
  already hold children and index or overview pages, gives each candidate a
  reason instead of a score, and answers "No confident parent" when no page
  is close enough.
- `GET /v1/knowledge/wiki/search` ranks pages by meaning when no page matches
  every word of the query, instead of answering with no results. A meaning-ranked
  answer carries `match_strength` (`strong`, `moderate`, `tangential` or `weak`,
  the best result's band) and, when no result is a strong match, a `note` saying
  the knowledge base may not cover the question; each of its results carries
  `relevance`. A keyword answer carries none of these. The operation is limited
  to 120 requests a minute per caller.

## beakr-cli 0.4.0 (2026-10-25)

### Changes

- `GET /v1/knowledge/wiki/search` ranks pages by meaning when no page matches
  every word of the query, instead of answering with no results. A meaning-ranked
  answer carries `match_strength` (`strong`, `moderate` or `weak`, the best
  result's band) and, when even the best result is weak, a `note` saying the
  knowledge base may not cover the question; each of its results carries
  `relevance`. A keyword answer carries none of these. The operation is limited
  to 120 requests a minute per caller.
- `POST /v1/knowledge/research` and the MCP `research` tool no longer name the
  model that answered: `ResearchResult.lead_model` is deprecated and never
  returned, and the MCP tool's `research_usage` no longer carries it. Model and
  provider names are not part of the API. `cost_usd`, what the research cost to
  run in US dollars, stays.
- Both MCP servers, the hosted one and the `beakr` CLI's, add an
  `integrations` tool that reads the caller's connected integrations (Slack,
  Google Drive, Gmail, Jira, Notion, Benchling and the others) with the
  read-only tools of `GET /v1/integrations/tools` and
  `POST /v1/integrations/tools/{tool_name}/call`, under the same rules: the
  `integrations:read` scope, only the caller's own connections and the
  organization's, only the integrations attached to a project-restricted
  credential's projects, each connection's default scope as its limit, and no
  tool that changes data (`tool_not_read_only`). `command: "list"` lists the
  tools one line each, paged with `cursor` and `limit`; `command: "describe"`
  with `tool` gives one tool's full description and input schema;
  `command: "call"` with `tool`, the tool's own options in `arguments` and an
  optional `connector_id` runs it and answers its text followed by a Sources
  list giving each cited item's url and `source_ref`. A failure the tool
  reports itself (the provider refused, the item is outside the connection's
  scope) is an error result with `tool_reported_error`. The tool is in the
  discovery tier: listed by default, and found with `discover_tools` on an
  eager listing.
- `POST /v1/knowledge/wiki/write` and `POST /v1/knowledge/wiki/proposals`: four
  citation fixes for API keys and tokens. A citation named by its `source_ref`
  or `reference` that also carries a `key` of your own, such as
  `{key: "plan", source_ref: ...}`, is cited in the prose by that key: write
  `{{plan}}` and it is stored under the key its source has, as a web citation's
  own key already was. Each card row's `evidence` and `citations` resolve as the
  call's own do, in `add_fact`, `add_connection` and `add_finding` `rows` and in
  the new `rows` of `edit_rows`, so a row's `source_ref` or readable reference
  cites its source instead of being refused or stored as a token that cites
  nothing; a row that names no source still inherits only the call's. A
  `citation_not_citeable` refusal now names the reference you sent, a
  `{{token}}` without its braces (it read `Not citeable: ''`). Evidence that
  names a file Knowledge cites without naming a place in it (`memo.pdf`) cites
  the whole file, keyed `artifact:<version>`, instead of the newest passage of
  it Knowledge cites; name the place (`memo.pdf › p. 7`) to cite that passage.
- `POST /v1/runs` returns a `stream_url` of `GET /v1/runs/{run_id}/events`, the
  documented events path; it named a deprecated path that serves the same
  stream.
- `GET /v1/runs/{run_id}/events`: resuming a finished run with a
  `Last-Event-ID` at or past its last event now ends the stream at once with
  the run's final status; it waited about 30 seconds first.
- `POST /v1/runs` and the other run operations, called with an end-user token
  or a project-limited key, answer `403 insufficient_scope` saying runs are not
  yet available to project-restricted credentials and pointing at
  `POST /v1/knowledge/research`; the message said the operation was not
  addressed by a single project.
- `DELETE /v1/projects/{project_id}/pending-invitations/{invitation_id}`: an
  invitation that does not exist answers `404`; it answered `400`. An invitation
  that cannot be revoked still answers `400`.
- `GET /v1/auth/end-user-tokens` and `DELETE /v1/auth/end-user-tokens/{token_id}`
  called with a personal key or a CLI sign-in answer `403 minter_not_supported`
  with a message about listing and revoking; it said only a service-account key
  can mint.
- `POST /v1/knowledge/documents`: a plain-text or Markdown file uploaded from
  now on keeps its line breaks, so `read` returns its lines as written; such a
  file uploaded earlier read back as one line until it is uploaded again.
- `POST /v1/knowledge/wiki/write`, `POST /v1/knowledge/wiki/proposals` and the
  page and section write operations: an API key or token can cite a web page.
  Send `{source_type: "web", url, source_title, meta: {excerpt}, stance}` in
  `citations` (a section's or the change's) or a card row's `citations`, name
  the URL in a row's `evidence`, or write `(https://...)` or
  `(Title — https://...)` in the prose. Only `http` and `https` URLs are
  accepted; any other is refused with `citation_not_citeable`. Beakr stores the
  citation as you give it and never fetches the page. The fragment and tracking
  parameters (`utm_*`, `fbclid` and similar) are dropped, and one page cited
  several times is one citation, keyed `web:<hash>`. To cite it in the prose by
  a name of your own, give it a `key` such as `web:company-about` and write
  `{{web:company-about}}`; it is stored under the page's one key. The citation
  schema adds `url`. Reads name a web citation `(Title — https://...)` in the
  text, and its source record carries the title, `location.url` and the
  excerpt, as for a web page Ask cited. A markdown link, `[text](https://...)`,
  stays a link.
- `POST /v1/knowledge/wiki/write` and `POST /v1/knowledge/wiki/proposals`: three
  readable references a Knowledge read prints, which were refused with
  `citation_not_citeable`, now resolve. `Page Title › Section` resolves for a
  section whose heading carries a date tag such as `[2026-02-26]`, whether you
  cite the title with or without the tag. A connected file with no drive path
  (a synced Drive or GitHub file) is cited by the name a read prints, such as
  `KG Benchmarking Design.txt › segment 1` or
  `GitHub: org/repo/README.md › para 2`. `Page Title › Section` is stored as a
  citation of that section; it was stored as a citation of the whole page. When
  the page resolves but the section does not, the refusal lists the page's
  section titles.
- `POST /v1/runs`: a caller who can read a project but not save conversations
  to it (a project viewer, or an external user whose label grants the project)
  may now pass that project as `home_project_id`. The run starts with a private
  conversation instead of answering `403`; saving a conversation to a project
  still needs member access.
- `POST /v1/knowledge/documents` is now reachable with a token minted for an
  external user. It covers the projects that user's labels and project
  memberships reach. `coverage` adds `rows_not_searched`: documents in scope
  whose table rows were not searched, only their profile.
- `POST /v1/projects/{project_id}/members` and
  `DELETE /v1/projects/{project_id}/members/{principal_type}/{principal_id}`:
  `principal_type` `service` now names one of the organization's service
  accounts. The member is stored and listed as `principal_type` `user` with
  `principal_kind` `service_account`, and gets the project access its role
  gives; before, it was listed but had no access. `service` with any other id
  is refused with 422 `validation_error` on `principal_id`.
- `POST /v1/knowledge/wiki/write` and `POST /v1/knowledge/wiki/proposals`: a
  file you uploaded can be cited by any reference a documents read
  (`POST /v1/knowledge/documents`) returns for it: its `source_ref`, bare or in
  `{{...}}`, in `evidence` or in `citations[].source_ref`, and its passage key
  (`rag:...`) in `evidence` or `citations[].key`. These were refused with
  `citation_not_citeable`. A `source_ref` in `evidence` that names nothing you
  may cite is now refused with `citation_not_citeable`, naming it, instead of
  being stored as a token that cites nothing.
- `GET /v1/me/threads` adds `notifications`: `only` lists just the
  conversations a notification opened (their `origin` is `notification`), and
  `exclude` leaves them out. Omitted, both are listed, as before. Conversations
  a person started by messaging Beakr (`origin` `slack`, `email` or `text`)
  are never filtered by it. It combines with `q` and `project_ids`, and
  `next_cursor` pages through the filtered list.
- `GET /v1/interview/sendables` and `POST /v1/interview/sendables/{sendable_id}/links`:
  a link's `delivery_channel` can now be `slack`, for a link sent as a Slack
  direct message from the sender's own Slack.
- `GET /v1/skills`, `GET /v1/skills/{skill_id}`, `POST /v1/skills` and
  `POST /v1/me/skills/proposals/{proposal_id}/accept`: a skill's `visibility`
  can be `project`, a personal skill its author shared with the people of one
  project in their organization. `GET /v1/skills` accepts `project` in its
  `visibility` filter. The accepted skill's library entry carries
  `shared_project_id` and `shared_project_name` (null unless it is shared with
  a project, and the name is null when you cannot see that project).
- `POST /v1/runs`: `agent_id` starts the run with an agent, a named helper with
  its own instructions, sources and capabilities, where the organization has
  agents turned on. The thread remembers it, so later runs on the thread that
  name no agent keep it. An agent you cannot use answers `404`.
- `GET /v1/threads/{thread_id}` and thread lists: `agent_id` and `agent_name`
  name the agent the thread talks to, or are null. Thread lists also carry
  `agent_origin`: `chat`, `task` or `trigger` (a schedule or webhook started
  it), or null for a thread with no agent.
- `GET /v1/threads/{thread_id}` messages: `started_by` is set on the first
  message of a thread an agent's schedule or webhook started, with `kind`
  (`schedule` or `webhook`), the trigger's `name`, its `task` text and, for a
  webhook, the `payload` the request sent. Show it as what started the run,
  not as something the person wrote: nobody typed that message. It is null on
  every other message.
- `GET /v1/threads/{thread_id}` messages: `workflow_event` is set on the
  messages a workflow run posts into its thread (started, waiting for an
  answer, waiting for a review, finished, stopped), with the `run_id`, the
  milestone `kind`, and for a wait the step (`node_id`, `step_title`), who is
  asked (`reviewer_ids`) and how it ended (`state`: `waiting`, `approved`,
  `rejected`, `edited` or `answered`, with `decided_by`). A waiting message is
  updated in place when the wait ends; a null `state` on a waiting message
  means the run stopped before anyone decided. `flagged_steps` counts the
  steps that finished with problems on a `finished` message. The message
  `text` stays readable without it, and it is null on every other message.
- `GET /v1/projects/{project_id}/model-refusals/summary`: in
  `failed_by_reason`, an event recorded without a reason is counted under
  `unspecified`.
- `GET /v1/projects/{project_id}/model-refusals/summary` adds
  `failed_by_reason`, counting the events no model recovered by why they
  ended, and `recovered_by_model`, counting the recovered events by the model
  that answered instead. An event's `outcome_reason` (in
  `GET /v1/projects/{project_id}/model-refusals`) may now be
  `no_capable_fallback`: no fallback model could do that step's work, for
  example read a page image or call its tools, so none was used. Refusals in
  background steps (document reading, field cleanup, research and others) are
  now retried on the fallback models and recorded as `recovered` or `failed`
  rather than `skipped`.
- A file a model refused now fails with its own code. In
  `GET /v1/projects/{project_id}/knowledge-summary` (`failed_files`) and
  `GET /v1/projects/{project_id}/knowledge/failed-files`, `error_code` is
  `model_refused` when a model declined the file and no fallback model
  answered; it was `compile_failed`. Its `reason` says a retry is refused
  again unless the model or its fallback changes, and on a self-hosted
  installation also names the settings to change. The file is still sent
  again by `POST /v1/projects/{project_id}/knowledge/retry-failed`. A
  `knowledge_compile` job (`GET /v1/jobs/{job_id}`) that failed this way
  answers `error.code` `model_refused`.
- `GET /v1/me/threads`, `GET /v1/projects/{project_id}/threads` and
  `GET /v1/threads/{thread_id}` return `origin`: null for a
  conversation started in the web app or through the API, or `slack`, `email`
  or `text` for one a person started by messaging Beakr there.
- Model refusals and fallbacks: three new reads, each needing `kb:read` and
  answering `404 not_found` for a project you cannot read.
  `GET /v1/projects/{project_id}/model-refusals/summary` counts the project's
  refusals (a model declined) and fallbacks (another model was tried) over
  `window` (`24h`, `7d` or `30d`, default `7d`), with how they ended
  (`recovered`, `failed`, `skipped`), the number of files affected, and counts
  by stage and by the model that refused, and `fallback_ladder`: the fallback
  models in force, in order, each with whether it is available.
  `GET /v1/projects/{project_id}/model-refusals` lists the events, newest
  first, filtered by `artifact_id`, `outcome` or `stage`; each names the
  `stage`, `event_type` (`refusal` or `fallback`), `refused_model`,
  `refusal_kind` (`stop_reason`, `policy_text`, `empty` or `blocked`),
  `fallback_model`, `outcome`, `outcome_reason` (for example
  `no_available_fallback`) and an `excerpt`: the provider's refusal
  category or explanation, or the model's refusal in words, never the model's
  answer, and often `null`.
  `GET /v1/projects/{project_id}/model-refusals/files` lists the files with
  events in the window, most refusals first. Files in `GET /v1/artifacts`
  and `GET /v1/artifacts/{artifact_id}` carry `model_refusal_count` and
  `compile_needed_fallback`.
- `GET /v1/artifacts` takes a new `knowledge_status` filter. `knowledge_status=waiting_for_person` lists only
  the files held out of Knowledge until a person approves them (with
  `POST /v1/artifacts/{artifact_id}/knowledge/approve`), so a review screen no
  longer pages through every file. Any other value is refused with `422`.
- `POST /v1/artifacts/read` takes `project`, a project id or name: the
  reference then resolves among that project's files only, and a file elsewhere
  answers `404`. `POST /v1/knowledge/documents` now refuses a `project_id` that
  is not a project you can read, where it answered an empty listing. On both, a
  project that names nothing you can read answers `404 not_found`, and the
  message names the closest projects you can read.
- `PUT /v1/knowledge/agent-review` and
  `PUT /v1/knowledge/agent-review/projects/{project_id}` answer `404` with the
  code `feature_disabled` (it was `not_found`) where agent review is not
  available on the installation, as `available: false` on
  `GET /v1/knowledge/agent-review` reports. A caller without the
  `members:admin` scope is refused `403 insufficient_scope` before this.
- `GET /v1/projects/{project_id}/knowledge-summary` adds `incomplete`: files
  whose latest attempt saved only part of its changes to Knowledge
  (`knowledge_status: incomplete`). They were counted in neither `failed` nor
  anything else, so a project could read ready with nothing failed while one
  of its files was incomplete.
  `POST /v1/projects/{project_id}/knowledge/retry-failed` now also resumes
  incomplete files, with or without `artifact_ids`. The `knowledge_status` of
  `GET /v1/artifacts` and `GET /v1/artifacts/{artifact_id}` describes each of
  its values; `created` is the finished state.
- `POST /v1/runs` on a thread whose run is still working, from
  the user who started that run, no longer cancels it when the message is a
  plain follow-up (no files, workflow, pinned skills or decision). The message
  is delivered to the running run instead, and the response sets the new
  `injected_into_run` field to `true`, with that run's `run_id` and
  `stream_url` and the delivered message as `user_message_id`. A run whose
  worker has stopped is still replaced by a new run, as before.
- Agent review, policy writes: `PUT /v1/knowledge/agent-review` and
  `PUT /v1/knowledge/agent-review/projects/{project_id}` merge the fields they
  send; a field left out keeps its value and `null` unsets it. A project
  follows the organization for every field it does not set, and
  `project_override` lists only the project's own fields.
- Agent review, files: the policy on `GET /v1/knowledge/agent-review` and its
  two `PUT`s takes `agent_uploads_need_a_person` (default `false`). With it on,
  a file an API key or token uploads or sends to Knowledge is stored and
  indexed but not compiled:
  `GET /v1/artifacts` and `GET /v1/artifacts/{artifact_id}` report
  `knowledge_status: waiting_for_person`, and
  `POST /v1/artifacts/{artifact_id}/knowledge` answers
  `queue_result: waiting_for_person`. The new
  `POST /v1/artifacts/{artifact_id}/knowledge/approve` compiles it; only a
  signed-in person or a key holding `proposals:accept` may call it (others get
  `403 person_review_required`; a file not waiting gets `409 not_waiting`). It
  is the only way a held file is compiled: asking for it again, or turning the
  setting off, leaves it `waiting_for_person`. With either setting on, an API
  key or token is also refused direct commits to Knowledge, and cannot turn on
  a workflow's schedule (`schedule_enabled`) or an output's knowledge
  auto-sync; a schedule a key set up runs as that key, and so does a schedule
  whose workflow a key last wrote (creating, editing, forking or upgrading a
  workflow with a key carries the key onto the configs that run it). With the files setting
  on, a key's edit of an output holds it (`waiting_for_person`) even when a
  person enrolled it in auto-sync, approving it compiles it without enrolling
  auto-sync, and a key cannot attach, edit or sync a project's connector
  source. An interview write-up sent by a key reports `waiting_for_person`.
  A desktop app's device token is its person's own device: files it syncs are
  that person's and are not held.
- Agent review, proposals: an id in a request that the caller cannot see
  answers `404 not_found`, whatever its project's policy. A citation's
  `source_id` no longer counts as a page the request writes to. Rolling back a
  commit, an activity or a run is gated on the projects it touches, not on
  every project of the organization.
- Agent review: an organization or a project can require a person to accept
  proposals and commit Knowledge. `GET /v1/knowledge/agent-review` reads the
  organization's policy, a project's override (`project_id`) and the
  `effective` one; a project's policy replaces the organization's.
  `PUT /v1/knowledge/agent-review` (organization admins, `members:admin`) and
  `PUT /v1/knowledge/agent-review/projects/{project_id}` (project admins,
  `projects:admin`; `policy: null` follows the organization) change it, and
  answer `403 session_required` to a key or token without `proposals:accept`.
  With `agent_proposals_need_a_person` on, an API key or token without
  `proposals:accept` is refused with `403 person_review_required` when it
  accepts any proposal
  (`POST /v1/knowledge/wiki/proposals/{proposal_id}/accept`) or commits
  Knowledge any other way without an accept (resolving a conflict, editing
  card rows, restoring, reverting or undoing). Keys created without a scope
  list (full access) are refused too. Staging proposals stays open. A
  signed-in person, or a key holding the new `proposals:accept` scope,
  accepts and commits. `proposals:accept` marks a key a person reviews with:
  a key with no scope list never holds it, an OAuth token or an end-user
  token never carries it, and only a signed-in session creates a key with it.
  `GET /v1/knowledge/wiki/proposals` and
  `GET /v1/knowledge/wiki/proposals/{proposal_id}` return
  `needs_person_to_accept`. A person's auto-approve no longer applies in that
  project, except to capture suggestions when the policy sets
  `capture_auto_approve_allowed`.
- `POST /v1/knowledge/wiki/write` with `action: "flag"` returns `proposal.id`,
  the review the flag filed, or the open review it joined, as the other writes
  return the proposal they stage; its text ends with a `Proposal id:` line. On
  findings (`add_finding`, `edit_rows`), an `about` name that is not a page in
  the card's project is stored as plain text instead of a link (quoted when it
  holds a comma, so it reads back as one name), and a resolved
  `supersedes` is stored as the replaced finding's date and opening words. A
  `when` written with one end only, such as `until 2026-04-01`, is still
  refused with `invalid_arguments`; the message now says how to write it.
  A successful write's `outcome.auto_approve` says whether the caller's
  auto-approve setting will apply what it staged (`true`) or it waits for
  review (`false`), and a write that staged a proposal returns its id as a
  top-level `proposal_id` as well as `proposal.id`.
- `GET /v1/knowledge/wiki/proposals` and `GET /v1/knowledge/wiki/proposals/{proposal_id}`:
  a read-only `client` names the client that filed the proposal, as it
  declared itself in `X-Beakr-Client` (for example `sdk-python/0.1.0` or
  `beakr-cli/0.4.0`). `source: "mcp"` is unchanged and means filed through
  `POST /v1/knowledge/wiki/write` by any client.
- The `projects:admin` scope is described as "Create, edit and delete projects;
  manage project members": `DELETE /v1/projects/{project_id}` deletes the
  project permanently, which "archive" did not say. The scope grants the same
  operations as before.
- `POST /v1/knowledge/wiki/command` `rows`: under the default `match`, an
  `attribute` that is a field's exact name returns only that field (Facts,
  Connections and Findings alike), with a line naming the fields it left out
  and their row counts; `match: "similar"` still returns every field whose name holds its
  words.
- `POST /v1/knowledge/wiki/write` and the other Knowledge write routes: a
  citation of a file the caller uploaded, at a place the file does not have (a
  page, slide, sheet, block, paragraph, line or character range past its end,
  such as `notes.md › para 7` in a file of four paragraphs), is refused with
  `citation_not_citeable`, naming the file's extent ("4 paragraphs (para 1 to
  para 4)"). It was staged as a citation of a passage that does not exist.
- Map card rows: a Facts or Connections row's `row_id` names the row with its
  When, so a value a card states at two dates is two rows with two ids. On
  `GET /v1/knowledge/wiki/pages/{page_id}`, `disputed_rows` lists each disputed
  row under its id and under the id it had before. `edit_rows` on
  `POST /v1/knowledge/wiki/write` names one of a value's dated rows with `when`
  in `old_rows`; naming such a value without it is refused, listing its rows. A
  finding `edit_rows` rewrites keeps its `about`, `finding_scope` and
  `supersedes` unless the new row sets them.
- `POST /v1/projects/{project_id}/members`: re-adding an existing member
  without `role` keeps their role (`member` is the default for a new member
  only), and giving the project's last owner another role answers
  `409 last_owner` instead of applying it. The sole owner adding themselves at
  the default role was demoted and could no longer manage members.
- `POST /v1/knowledge/wiki/proposals`: an `edit` patch accepts
  `op: "move_section"` with `section` and an optional `after` (the section to
  place it after; omitted, it moves to the top of the page), as
  `knowledge_base_write` does. It was refused with `422`.
- `GET /v1/bulk/{batch_id}/status`: `summary.duplicates` counts files refused
  because the same file was already uploaded. They are no longer counted in
  `summary.failed`, so a batch whose only refusals are duplicates is
  `completed`, and its `upload_batch` job (`GET /v1/jobs/{job_id}`) succeeds.
  Each such file still reads `status: "index_failed"` with
  `error_code: "duplicate"` and `duplicate_of`. The job's `progress.done` no
  longer counts a skipped file twice.
- Source records (`sources` on `POST /v1/knowledge/wiki/command` reads and
  `POST /v1/knowledge/wiki/write` results): an inline `conversation`,
  `agent_note` or `user_note` citation written with an API credential carries
  `filed_by`: the person's `user_name` (their display name when the record is
  read, absent when they have none), the `agent`, `client` and `run` the
  request declared, the `session` it sent in the new optional
  `X-Beakr-Session` header (the client's own session id, attribution only),
  and a `text` line. It never carries the person's id or email. The
  citation's `meta.filed_by`, which `GET /v1/knowledge/wiki/pages/{page_id}/sources`
  returns, holds the same fields and the person's `user_id`. Browser requests
  may send `X-Beakr-Session`.
- Proposals: a review flag (`POST /v1/knowledge/wiki/write` `flag`) names the
  person and agent who filed it in `filed_by`, and stays visible to every
  project member.
- `GET /v1/knowledge/wiki/pages/by-title`: a title that names no page still
  answers `404 not_found`, and `error.details.suggestions` now lists the closest
  live page titles you can read (empty when none is close).
- `DELETE /v1/projects/{project_id}/members/{principal_type}/{principal_id}` and
  `DELETE /v1/labels/{label_id}/members/{user_id}`: removing the last owner
  answers `409 last_owner` instead of `403`. The caller may manage the members;
  another owner is needed first.
- `DELETE /v1/conversations/{conversation_id}`: also deletes one of the caller's
  own Beakr chats (a conversation of kind `ask_thread`) with its messages. It
  answered `not_found` for them before. Another person's chat still answers
  `not_found`.
- Skills (`skills:read`, `skills:write`) join the documented API.
  `GET /v1/skills` lists every skill you can use or install: your own, your
  organization's, the built-in ones and public skills from anywhere, by name.
  Each skill carries `visibility` (`private`, `org`, `public`), `owner` (`me`,
  `org`, `system`, `anyone`), `origin` (`created`, `mined`, `imported`,
  `system`) and `installed`, and the list filters on each (repeat a parameter
  for more than one value), on `search` and `domain`; `include_content=true`
  adds each skill's `files` and caps a page at 25 skills. Retired skills are
  not listed. `GET /v1/skills/{skill_id}` reads one skill by id or slug, with
  `latest_revision`; a slug resolves to your own skill first, then a built-in,
  then one you installed, then your organization's, and never to a skill from
  another organization you have not installed. Only this read takes a slug.
  `POST /v1/skills` creates a skill from a SKILL.md folder (`files`, path to
  text), answers it as the read does, honours `Idempotency-Key` and answers
  409 when a create running at the same time took the same slug.
  `visibility=public` publishes a skill, every file included, to every Beakr
  organization. `GET` and `PUT /v1/skills/{skill_id}/bundle` read and replace
  its files (`files_sha256` is always present; send it back as
  `expected_sha256`), `GET /v1/skills/{skill_id}/bundle.zip` downloads them as
  a zip, and `DELETE /v1/skills/{skill_id}` deletes a skill you wrote. `POST`
  and `DELETE /v1/me/skills/library/{skill_id}` install and uninstall a skill
  (an uninstalled skill can be installed again), and
  `GET /v1/me/skills/proposals` with `POST .../accept` and `POST .../dismiss`
  review the skills Beakr drafted from your work. A skill you wrote in another
  organization answers 404 here, by id or slug, while it is not installed
  here, and can be installed here only if it was installed here before.
  `marketplace` is not given to a new skill as its slug.
- `GET /v1/interview/sendables`: each link carries who it was sent to and how:
  `recipient_email`, `delivery_channel` (`gmail`, `outlook` or `links`), `sent_at`
  and `delivery_error`. All are null for a link that was not sent.
- Proposal `filed_by.run`: the description says what the label is for: writes
  that share it can be undone together.
- `POST /v1/knowledge/wiki/write` `new`: a `page_type` the project does not
  declare is written as the closest declared type when one answers to that
  name (its key, an alias or its label; `project` is `initiative`), and the
  result says which type was used. A type nothing declared is close to answers
  `invalid_page_type` with the declared types listed. Citations sent in
  `citations` beside `sections` are kept with the sections that use them.
- `POST /v1/knowledge/wiki/write` `mv`: the result names the final title when
  the requested one was taken, and lists the pages whose links still show the
  old title (`[[Old title]]`). Those links keep resolving to the renamed page;
  `find_replace` updates their text.
- `POST /v1/compound/cancel`: stop the queued or running compound of an
  imported conversation (`conversations:write`). A batch already being read
  finishes and its proposals stay; no further batch starts, and the
  conversation's `compound_status` reads `cancelled`. Answers
  `nothing_to_cancel` when no compound is queued or running. `POST /v1/compound`
  resumes from where it stopped.
- `POST /v1/knowledge/wiki/write`: a write that stages a proposal for one
  section or card row (`edit_section`, `add_fact`, `add_connection`,
  `add_finding`, `edit_rows`) answers with `proposal`: its `id` and
  `content_hash`, the value an accept takes back as `reviewed_hash`, and
  `filed_by`. A rejected accept of such a proposal (409) now says why it cannot
  apply.
- `GET /v1/knowledge/wiki/proposals` and `GET /v1/knowledge/wiki/proposals/{proposal_id}`:
  each proposal carries `filed_by`: the person (`user_id`, `user_name`), the
  API `credential`, `client`, `agent` and `run` that filed it, and a `text`
  line such as "filed by Dana Reyes via claude-code/2.1". The
  `POST /v1/knowledge/wiki/command` `proposals` listing prints that line.
  A pending listing's `cursor` (and the `proposals` command's `offset`) now
  reaches every pending proposal: behind 500 proposals that could no longer
  apply, a page used to end the listing early.
- `POST /v1/knowledge/wiki/command` `proposals`: `status` also takes
  `accepted`, `superseded` and `resolved`, besides `pending` (the default) and
  `dismissed`; it is no longer an enum in the schema, and an unknown value
  answers `invalid_arguments` naming every status. `proposals` pages with
  `offset` (and `limit`, at most 200): a page that stops short says which
  `offset` continues it. A superseded proposal is listed with the reason it can no longer
  apply. A pending proposal to a card's Facts, Connections or Findings no longer
  stops applying when the table is re-sorted or another row changes; only a
  change to a row it edits supersedes it, and the first row written to a card
  section the page does not have yet is placed and accepted as it was shown.
- `GET`, `PUT` and `PATCH /v1/projects/{project_id}/knowledge-profile`: read
  and set a project's Knowledge profile, the description, goals, focus areas,
  people, organizations, topics, entity types and extraction guidance that
  steer how Knowledge compiles the project's files. `GET` needs `kb:read`;
  `PUT` (the whole profile; answers 201 when it created the profile, 200 when it
  replaced one) and
  `PATCH` (the fields sent) need `kb:write` and the project's owners. A project
  with no profile answers 404 `knowledge_profile_not_found`. A
  project-restricted credential reaches its own projects' profiles.
- `POST /v1/knowledge/wiki/command` `query`: `GROUP BY value` on `facts`
  counts each value of a cell listing several (`A; B`) in each value's group,
  as `rows` `group_by=value` does; a value repeated in one cell counts once.
- `POST /v1/knowledge/wiki/command` reads (`cat`, `sections`, `grep` and the
  rest) and research answers name a cited file inline by its drive path when
  it is known, `(deals/acme/memo.pdf › p. 7)`, instead of its file name alone,
  in body citations and in each `sections` hit's documents line. The path is
  what `documents` `read` and `POST /v1/artifacts/read` open and what a write
  accepts as a citation `reference`.
- `POST /v1/knowledge/documents` `read`: a path that names no document, whose
  file name is one document's in the same record folder, opens that document,
  and the reply's first line names the path it opened; the same name in other
  folders is suggested. A read of a spreadsheet (.xlsx or .csv) whose indexed
  text is a profile ends with the first 50 rows of each sheet, read from the
  original file.
- `POST /v1/knowledge/wiki/command` `rows`: `entity` takes several titles, as
  a list, `a|b|c`, or `^(a|b)$`, and reads the cards each one names (it was
  read as one title and matched nothing); the reply names any title that
  matched no card, with the closest title, and the `entity` description says
  so. `attribute` with `match=exact` is
  compared by name when `regex` is true. `group_by=value` counts each value of
  a cell listing several (`A; B`) in each value's group. A `page_type` no card
  in scope has names the closest card types. A regex that runs out of time
  says how many rows it read and which filters narrow the read.
- `POST /v1/knowledge/wiki/command` `query`: `JOIN ... ON a.entity = b.entity`
  reads as `SAME_CARD(a)`, and `to_title` is the connection's `to`. A query
  over a scope where only some cards are being reindexed runs, and its first
  line says how many cards are reindexing; only a scope whose every card is
  being reindexed is refused with `index_not_ready`. An empty result for an
  `entity_type` no card in scope has names the closest card types.
- `POST /v1/knowledge/wiki/command` `cat` and `hover`: a reference such as
  `"matter PRJ-118"` opens the page `PRJ-118` names, and when the title given
  after an identifier disagrees with the page it opens, the first line says
  so. Titles suggested on a miss are those led by an identifier sharing its
  first segment. `grep` and `sections` refused for `offset` name `grep`'s
  `after_title` and `after_page_id` (`sections` does not page), and `grep`
  refused for `page` points to `cat`.
- `POST /v1/knowledge/documents` `grep`: a regex with a global inline flag
  after its start, such as `MFN|(?i)most favored`, runs with the flag moved to
  the start (it applies to the whole pattern), and the reply says so. It used
  to be refused.
- `POST /v1/knowledge/documents` `grep` given `query` and no `pattern` uses the
  query as the pattern, and the reply's first line says so (it was refused with
  `pattern is required`). `read` takes a document key carrying the full id, such
  as `artifact:<id>` from a Knowledge source list, with or without braces (it
  was looked up as a title).
- `POST /v1/knowledge/wiki/command` `query` with an `entity_type` and a `field`
  condition, and `rows` with `page_type` and an `attribute` or `field_id`, say
  which cards of that type hold no value for the field, since no filter on the
  field can list them: a line `K of N <type> cards have no <field>: <up to 10
  titles> (open them to check).` The `query` result carries it as `missing`
  (`field`, `page_types`, `missing`, `cards`, `titles`). Only cards you can
  read are counted or named.
- `POST /v1/knowledge/wiki/command` reads `rows` `value` as `query` and `rows`
  `entity_type` as `page_type`, and a `timeline` cursor sent as `offset` as
  `cursor`, instead of answering `400`; the reply's first line names each one
  (for example "Read `entity_type` as page_type (the card type)."). Sent beside
  a different value for that option, it is still refused. `query` reads an
  `offset` beside `sql` or `spec` as the cursor that many rows in (it was
  ignored), said in `Applied:`.
- `POST /v1/knowledge/wiki/command` `cat` and `hover` given a reference that
  names no page but starts with an identifier and a title separator (for
  example `"PRJ-118 — Lease Dispute"`) open the one page that identifier
  names, as its exact title, alias, or the start of its title, and say so on
  the first line. When it names several pages or none, the `page_not_found`
  error lists the titles to retry.
- `POST /v1/knowledge/documents` `ls` with a `glob` lists the matching
  documents, flat, with or without `recursive`. It used to list only the
  folders holding them.
- `POST /v1/knowledge/documents` and `POST /v1/knowledge/wiki/command` accept a
  call that sends every option, as clients using strict function calling do.
  An unset option may be sent as `""`, `0` or `false` on `documents`, and
  `group_by` takes `"none"`; `0` for a count, a limit or a line number means its
  default (it used to be raised to 1, or refused for `end_line`), and `read`
  with `start_line` `0` reads the passage its citation token names. On
  `wiki/command`, `0` for `limit`, `rev`, `rev2`, `matches_per_page` or
  `sources_per_section` means its default, and an option the command does not
  take is accepted when it is `0` or its default (`mode` `text`, `table`
  `facts`, ...). `cat` resolves a page given as a citation token with a missing
  closing brace.
- `POST /v1/knowledge/wiki/command` `query` `sql` reads `SELECT DISTINCT keys`
  as `GROUP BY` those keys, and accepts `LOWER()` and `UPPER()` around a
  condition's column or text (matching is already case-insensitive); the reply's
  `Applied:` line says so, with `adjustment_kinds` `distinct_grouped` and
  `case_function_ignored`. In `LIKE`, `%` and a leading or trailing `_` are
  wildcards: `field LIKE '%ettlement%'` (and `spec` `{"field": {"contains":
  "..."}}`, match `contains`) is every field whose name contains the text, any
  case, each listed in `Resolved:`; `value LIKE 'settle%'` means the value
  contains "settle". A field condition in an OR that matches no field leaves
  that branch out (`adjustment_kinds` `or_branch_dropped`) instead of refusing
  the query.
  `field CONTAINS 'x'` matches field names too (at most 25 fields, the rest
  counted in `Resolved:`); an entity naming no readable card is said in
  `Applied:` (`or_branch_dropped`, `entity_unmatched`). Backticked names,
  `when_end`, `when_date` and `valid_from` (as `when`) are accepted; a
  subquery, `GROUP_CONCAT`, an unsupported JOIN shape, the evidence columns
  and more than 24 conditions are refused with the call that answers each.
  Field-name lookups across a whole project no longer run out of time.
  A `value` text condition alone runs card first; one on too many cards is
  refused at once (`invalid_arguments`) with the narrower call.
- `POST /v1/knowledge/wiki/command` `grep` given a `documents grep` option
  (`path`, `glob`, `document`, ...) is refused with the `documents grep` call
  that takes it.
- `POST /v1/knowledge/wiki/write` `edit_rows`: an `old_rows` entry may give a
  long value by its start, up to a word end or ending in `...`, when exactly one
  row of that field starts that way. A start that several rows share is refused
  with each row's start. Refusals show long values by their start.
- `POST /v1/knowledge/wiki/command` `rows` with `current_only` (and `as_of`):
  rows of one field that one document gives for the same When, or all without a
  When, are a list, and every one of them is current. Only the last such row
  used to be current. A later When, or another document's value, still replaces
  the earlier one.
- `POST /v1/knowledge/research` and `GET /v1/knowledge/wiki/search` no longer
  slow down other requests while they wait on the database. When every
  research worker on a server stays busy for 30 seconds, research answers
  `503 server_busy` with `Retry-After` and is not charged; retry once after
  that wait.
- `POST /v1/knowledge/documents` answers carry their outcome as data. A refused
  call has `error_code` (`invalid_arguments`, `invalid_pattern`,
  `document_not_found`, `timeout`, `scope_unavailable`). A `grep` or `search`
  has `coverage`: `complete`, `reason` (`page`, `time_budget`, `scan_budget`,
  `catalog_cap`), `documents_considered`, `documents_checked`, `total`,
  `resume_after_document`, `next_offset` and `continue_with`, the arguments to
  change in the same call to continue it, as Knowledge reads' `coverage` has. A `grep` whose pattern is made of
  common or short words (for example `Form RW`) no longer times out with no
  answer: it answers within about 20 seconds with the documents it checked,
  marked partial, and how to resume or narrow it. `grep` takes `group_by:
  "folder"` with `folder_depth` (default 2) to count matches per folder with
  `output_mode` `count` or `files_with_matches`. `ls` applies `glob`, which it
  used to ignore.
- `POST /v1/knowledge/wiki/command` answers 400 when the body carries an option
  the command does not take, naming each one, the likely option meant (`rows`
  `value` -> `query` with `attribute`; `pattern` -> `query`; `max_results` ->
  `limit`) and every option the command takes. Such options used to be ignored,
  so a filtered read ran unfiltered. An option sent as `null`, `""`, `[]`, `{}`
  or `false` is still accepted. `query` validates its own input as before.
- `POST /v1/knowledge/wiki/command`: a `rows`, `ls`, `grep`, `sources` or
  `sections` reply cut to fit the response budget is cut between whole rows,
  pages, documents or hits, and its text says what it shows: the range
  (`Showing 1-98 (cut to fit the response budget)`), the NOT ALL notice and the
  continuation (`offset=98`, or `after_title`/`after_page_id`/`after_source_id`
  of the last item shown) all describe the items kept. `coverage.returned` and
  `coverage.next_offset` count what was shown, and the new
  `coverage.continue_with` holds the arguments that continue the read. The
  first `next` step says how to continue. These used to describe the uncut
  window, so the stated offset skipped the rows that were cut.
- `POST /v1/knowledge/wiki/command` `rows` takes `view: "census"`: each row's
  entity and value only (the field's name only when the window holds more than
  one, When only when stated), 300 rows by default (at most 500), with every
  `rows` filter. It is held to the hard response cap rather than the target so
  one field over a few hundred records fits one call. Cite a row as
  `(entity › Facts)`. `group_by` and `include_evidence` are refused with it.
- `POST /v1/knowledge/wiki/command` `grep` in text mode reads a hyphen, a space
  and an en dash alike: `key person` finds `Key-Person`, and
  `patent-infringement` finds `patent infringement`. Regex mode is unchanged.
- The hosted MCP server repairs a call whose shape has one reading (options
  beside `arguments` instead of inside it, `arguments` sent as a JSON string,
  tool-call markup such as `<arg_key>` inside a value, a `knowledge_base`
  `read_file` command, which runs as the `read_file` tool) and says what it
  repaired on the reply's first line. A call with more than one reading is
  refused with `invalid_arguments` and the tool's shape.
- `POST /v1/knowledge/wiki/command`, `POST /v1/knowledge/wiki/write` and
  `POST /v1/knowledge/documents` no longer slow down other requests while one
  of them waits on a long database read. When every reader on a server stays
  busy for 30 seconds they answer `503 server_busy` with `Retry-After`; retry
  the same call once after that wait.
- `POST /v1/knowledge/documents` `search` answers within about 8 seconds when
  the embedding service is slow or failing: it ranks the passages by wording
  alone and says so (the first line reads "ranked by wording only", a notice
  gives the reason, and `results` carry no `match` label), where it used to
  wait for two full attempts or fail. A repeated query reuses its embedding
  for 15 minutes. `grep` `glob` (and `path`) take `{a,b}` alternatives, for
  example `*.{docx,pdf}`, which used to select no document; a comma inside
  braces does not split a comma-separated `glob` list. A `grep` pattern that
  requires two terms with lookaheads, `(?s)(?=.*first)(?=.*second).*` with
  `multiline`, now reads only the passages holding both terms instead of
  scanning every document until the time budget ran out. A `pattern` that
  reads as a file-name glob (`*.docx`) is refused with a pointer to `glob`.
- `POST /v1/knowledge/wiki/command` answers 400 when the body nests the
  command's options under `arguments` or `args`: the options go at the top
  level of the body, next to `command`. They used to be ignored, so the read
  ran without them.
- `POST /v1/knowledge/wiki/command` `query` with `as_of` (`AS OF` in `sql`)
  keeps, for a card whose field has no dated value at all, its current undated
  value instead of leaving the card out; the answer's `Applied:` line (and the
  `query` object's `applied`) says how many cards were answered that way. A
  `spec` sent with its keys at the top level beside `command`, and a SELECT sent
  as `query`, now run, and the answer says how they were read; a guessed
  `{"table": ..., "filters": [...]}` is refused with the `sql` call it most
  likely meant. In a `spec`, `field` also takes `{"equals"|"contains"|"like"|
  "meaning": name}`. Knowledge text that points at a cited file names `read_file`
  to the hosted MCP server and `documents read` to other callers.
- `POST /v1/knowledge/wiki/command` `query` answers open with what the query
  was understood as: for `sql`, a `Translated to spec:` line with the spec as
  JSON; then the total and the query in words; a `Resolved:` line naming the
  stored field and card type each condition matched, how (exact, alias, words,
  meaning) and the exact name's card count, with a near name held by many more
  cards when the exact name is sparse; and an `Applied:` line listing what was
  defaulted, capped or applied (a default LIMIT or ORDER BY, AS OF per card, an
  added COUNT, a sum split by unit). The `query` object adds the same as
  `resolved` and `applied`, and `unit` (`row`, `group` or `field`). A `sql`
  LIMIT above 200 is capped to 200 and said, instead of refused. A SUM or AVG
  of `value_amount` or `value_number` is split by a `unit` column (the
  currency, `%`, or the word after the number), so different units and
  currencies are never added into one total.
- `POST /v1/knowledge/wiki/command` `query` takes `sql`: one SELECT, such as
  `SELECT value, COUNT(DISTINCT entity) AS cards FROM facts AS OF CURRENT_DATE
  WHERE entity_type = 'matter' AND field = 'Current status' GROUP BY value ORDER
  BY cards DESC`. The text is parsed into the same query a `spec` describes and
  never runs as SQL: it reads facts, connections or findings, joins along
  `SAME_CARD(a)` or `TARGET_CARD(a)` (up to two), filters with WHERE (AND, OR,
  NOT, parentheses; `field =` the exact name, `LIKE` by words, `~` by meaning;
  `value` text, `IN`, `CONTAINS` and typed `>`, `>=`, `<`, `<=`, `BETWEEN`),
  `AS OF` a day or `CURRENT_DATE`, groups with GROUP BY, aggregates with
  `COUNT(*)`, `COUNT(DISTINCT key)`, `MIN`, `MAX`, `SUM`, `AVG`, and takes
  ORDER BY and LIMIT. Text outside the grammar answers `invalid_arguments`
  stating the grammar and an example; sending both `sql` and `spec` is refused.
  Every `query` answer adds a `query` object: the `spec` that ran, the query
  in words (`ran`), `notices`, the window's `columns` and `rows`, `total` and
  `next_cursor` (send it as `cursor` with the same `sql` or `spec`) and
  `elapsed_ms`. A field asked by a name few cards hold while a near name
  holds it on many more is named on the answer's first line and in `notices`. In a `spec`, `as_of`
  takes `today`, and an `aggregate` without `group_by` answers one row over
  every match (it used to be ignored).
- `POST /v1/knowledge/wiki/command` adds the `query` command (where enabled for
  the organization): `spec` is a JSON object, not SQL, run over every map
  card's rows under the caller's access and the request's scope. `from` is
  facts, connections or findings; `where` is an and/or/not tree of conditions
  on entity, entity_type, field (`match` exact, similar or meaning), value (eq,
  ne, contains, in, and gt, gte, lt, lte, between on typed numbers and dates),
  when, as_of, to and connected_to; `join` takes up to two joins, on
  `same_card` or `target_card`; `group_by` takes field, value, entity_type or
  entity; `aggregate` takes count, count_distinct, min, max, sum and avg;
  `order_by`, `limit` (default 50, at most 200) and `cursor` page the result;
  `semantic` ranks field names by meaning (`rank_fields_by`) or keeps rows
  whose field means about a text (`field_near`). Every answer gives the total,
  one window of rows or groups, the query described in words, and a cursor when
  more follow. A refused spec answers `invalid_arguments` naming the key, what
  is allowed and, for an unknown field, the closest field names; where the
  feature is off, `feature_disabled`.
- `POST /v1/knowledge/wiki/command` `rows` takes `as_of` (Facts: each card's
  value on that date, the row with the latest When on or before it),
  `connected_to` (only cards linked to that page, in either direction) and
  `order_by` `amount` or `date` (Facts: money values with their scale, and
  date values, in order). Where the rows index is enabled, a `rows` read
  covers every card in scope with no card scan cap, `view` `fields` with a
  `query` ranks the field names by meaning, an `attribute` that no field is
  named resolves to the closest field by words or meaning (the reply's first
  line names the field it used, and a field meaning the opposite is never
  used), a `query` that no row matches in full matches the rows holding most
  of its words, and an empty reply lists the closest fields with their card
  counts and an example value. `rows` also takes `match`: `exact` (the field
  name or a recorded alias, and no retry of a `query` by words), `similar`
  (also a field holding its words) or `meaning` (the default: also the closest
  field by meaning); without the rows index, `similar` and `meaning` match the
  phrase or every word, as before.
- `POST /v1/knowledge/wiki/command` `rows` takes `view` `conflicts` (Facts):
  each pair of rows on one card that gives one field different values with
  overlapping or missing When, both sides with their citations. A different
  value with a later When is an update and is not listed.
- **Search documents by meaning.** `POST /v1/knowledge/documents` (behind the
  documents feature) adds the `search` command: passages of the original
  documents ranked by meaning and wording, grouped by document, best first.
  `arguments` takes `query`, `limit` (documents per page, default 8, max 25),
  `offset`, `passages` (per document, default 2, max 5), and the same `path`,
  `glob`, `type`, `document` and `project` filters as `grep`. Besides `content`
  and `sources`, a search answers `results`: one source record per matching
  document (`source_ref`, `name`, `filename`, `location` with `display_path`,
  `file_id` and `version_id`), its `match` (`strong`, `moderate` or `weak`) and
  `score`, and its best `passages`, each with its own `source_ref`,
  `unit_locator`, `line_start`/`line_end` (the lines `read` takes), `section`,
  a brief `excerpt`, `match` and `score`. A search is a ranked selection, not a
  census: use `grep` to find or count every mention.
- `POST /v1/knowledge/documents` takes a project name as well as an id in
  `project_id` (or `project`); a name may match several projects you can read.
  Without one, a command covers everything the caller can read, and a
  project-restricted credential now covers all of its projects (it was refused
  with `403 insufficient_scope` before). A restricted credential naming a
  project outside its list by name answers `404 not_found`, the same as a name
  that matches nothing.
- **Download a file from any source record in one step.**
  `POST /v1/artifacts/download-url` (`projects:read`) takes the `reference`
  `POST /v1/artifacts/read` takes, including a source record's `source_ref`,
  and answers a short-lived signed `url` for the file's original bytes, with
  `expires_in`, `filename`, `mime_type` and the `file` (`id`, `version_id`,
  `title`, `display_path`). A reference that names a version downloads that
  version; any other, the current one. `inline: true` asks a browser to display
  the file. A Knowledge page's reference answers `400 knowledge_page`, a
  connected item's `400 not_a_file`, a Beakr document with no stored original
  `409 no_original_file`, and a file the caller cannot read `404 not_found`,
  the same as no file.
- `POST /v1/knowledge/research` takes `quick`: `true` answers within 15
  seconds from one search of Knowledge and uploaded files, with a short cited
  answer. Connected integrations are not searched. The response's `engine` is
  `quick`, and `stopped_early` is `true` when the answer is the cited results
  without a written summary. Leaving `quick` out keeps research as before;
  a `quick` that is not a boolean is `422 invalid_quick`.
- A map card's Facts, Connections and Findings rows change only through row
  operations. `POST /v1/knowledge/wiki/write` refuses an `edit_section`,
  `edit` or `find_replace` that would change one of their rows as markdown
  (`invalid_arguments`, naming the row action to use); `add_fact`,
  `add_connection`, `add_finding`, `edit_rows` and `sort_table` change them,
  and `find_replace` may still retarget a `[[link]]` in a row. `edit_rows`
  takes `table` `findings`, naming each finding by `date` and `text`. No
  write may store a table row that does not parse. `GET /v1/knowledge/wiki/pages/{page_id}` adds
  `protected_sections`, and `GET /v1/knowledge/wiki/proposals` and
  `GET /v1/knowledge/wiki/proposals/{proposal_id}` add `table_changes`: each
  changed table's `added`, `removed` and `changed` rows (`changed_cells` names
  what changed) with their citations, whether the table was `reordered`, and
  the `reasons` given for the edit; `table_changes_complete` is `false` when
  part of the change is not expressed as rows. Those protected sections hold
  only their rows, in one canonical form: a write that puts other text in them
  is refused with `noncanonical_table`. Proposal reads also add
  `content_hash`, and `POST /v1/knowledge/wiki/proposals/{proposal_id}/accept`
  takes `reviewed_hash`, the `content_hash` echoed back: when the stored
  proposal no longer hashes to it, nothing is applied and the answer is `409`
  with `code` `proposal_changed`. Accepting a proposal that changes a card's
  table rows may require it (`422` `review_required`); proposal reads say so
  with `changes_card_tables`.
- `GET /v1/knowledge/wiki/pages/{page_id}` adds, for a map card,
  `contradicting_citations` (per protected section, the citation keys its
  sources cite as contradicting what the card states) and `disputed_rows` (per
  protected section, the `row_id`s of the rows those citations mark as
  disputing, the ids the table and proposal reads use). A card's text does not
  carry a citation's stance; read it here. Both are empty on any other page.
- `POST /v1/knowledge/wiki/command` adds to the Knowledge reads:
  `links` with `direction` `out` lists the pages a page links to, with the
  relation it states (`limit`, `offset`); `rows` takes `to`, `regex`,
  `group_by` (counts, sums, minimum and maximum per `entity`, `entity_type`,
  `year` or a column) and `view` `fields` with `field_id` (the field names
  cards use, with counts, types and examples); `timeline` takes `page` (that
  page and every page beneath it); `links` takes `offset` to page past one
  window of incoming links; `rows` takes `after_card` to continue a card scan
  that stopped at its cap (one project per scan); `hover` and `cat` with `outline` report a
  page's parent, children, incoming links by type and outgoing link count.
  `rows` filters (`attribute`, `to`, `query`) match their words in any order
  with plurals folded, as well as the phrase; nothing that matched before
  stops matching, and an empty filtered reply names the field names the
  scanned cards use. `rows` with `view` `groups` and a `page_type` lists that
  card type's field names that likely mean one field, grouped, with counts
  and example values.
- `GET /v1/jobs/{job_id}` keeps answering for an upload whose file was rejected
  as a duplicate of one already in the same place: the `artifact_index` job is
  `failed` with `error.code` `duplicate` and `error.duplicate_of`
  (`artifact_id`, `title`) naming the copy that was kept, and `resource_url`
  points at that copy. It answered `404 not_found` before, once the rejected
  file was removed.
- `POST /v1/artifacts/read` accepts a source record's `source_ref` from any
  Knowledge read as `reference` (optionally followed by ` › <unit>` or
  `#<unit>`), and opens
  the file it names at the cited passage. A `source_ref` that names a Knowledge
  page answers `400 knowledge_page` (read the page with the knowledge_base `cat`
  command); one that names a connected item (Slack, email, calendar, Jira)
  answers `400 not_a_file`. A `source_ref` for a source the caller cannot read
  answers `404 not_found`, the same as one that names nothing.
- **Know when a project's Knowledge is ready.**
  `GET /v1/projects/{project_id}/knowledge-summary` (`projects:read`) is now
  documented, under Projects. Alongside its coverage counts it reports `queued` and `running`
  files (together `syncing`) and `failed` files (part of `eligible`), `ready`
  (true when nothing is queued or running), and the most
  recently failed files in `failed_files` (`failed_limit`, default 20), each with
  `artifact_id`, `filename`, `path`, a public `error_code`
  (`processing_failed`, `timed_out`, `concurrent_update` or `compile_failed`),
  a `reason` safe to show a person, `failed_at` and `retryable`. A project the
  caller cannot read now answers `404 not_found`, the same as one that does not
  exist (it answered `403` before).
- `GET /v1/projects/{project_id}/knowledge/failed-files` (`projects:read`) pages
  through every failed file, newest first; `failed_files_next_cursor` from the
  summary is its first `cursor`.
- `POST /v1/projects/{project_id}/knowledge/retry-failed` (`uploads:write`)
  sends the project's failed files, or the `artifact_ids` named, to Knowledge
  again, up to 500 per call, and reports each file's `outcome` (`queued`,
  `already_queued`, `not_failed`, `not_found` or `skipped`). Repeating it is
  safe: files already queued or running are left alone. It needs permission to
  add files to the project (`403 forbidden` otherwise) and is limited to 10
  requests per minute.
- `GET /v1/projects` takes `include_knowledge=true` to add each project's
  `knowledge` (`queued`, `running`, `failed`, `ready`).
- `GET /v1/bulk/{batch_id}/status` adds each file's `knowledge_status` and a
  `knowledge` breakdown for the batch (`queued`, `running`, `created`, `failed`,
  `skipped`, `other`, `not_requested`, `ready`).
- Knowledge reads (`POST /v1/knowledge/wiki/command`: `sections`, `cat`, `grep`,
  `rows`, `sources` and the rest) and answers (`POST /v1/knowledge/research`
  `text`, and a finished run's `answer.text`) no longer show
  `{{key}}` citation tokens. Each citation reads as its readable reference in
  parentheses: `Base rent is $48,000 per year (memo.pdf › p. 7).`, several
  passages of one document `(memo.pdf › p. 7, p. 9)`, a Slack message
  `(#deals › message 2026-03-04 14:02 UTC)`, an email
  `(Q3 budget · from ana@example.com · 2026-03-01 14:02)`, an issue `(PROJ-12)`,
  a Knowledge page `(Page Title › Section)`. Research `text` uses this form in
  place of `[1]`, `[2]`; the raw `answer` keeps its tokens. Source records gain
  `cited_places` (every place the text cites in the document) and `reference`
  (the name the text uses, when it is not `filename` or `name`). `citation_key`
  is unchanged. `POST /v1/knowledge/wiki/write` accepts every reference a read
  prints as a citation's `reference`, Knowledge pages (`Page Title › Section`)
  included; a short file name that several readable files share resolves to the
  one Knowledge cites. A write's prose may cite inline the same way: a
  reference in parentheses after a claim (`Rent is $5 (memo.pdf › p. 7).`) is
  stored as that citation, and one that names nothing the caller may cite is
  refused with `citation_not_citeable`. A `conversation`, `agent_note` or
  `user_note` citation may carry a `key` in its own namespace
  (`conversation:call-with-ana`) and be cited inline as `{{conversation:call-with-ana}}`.
  `POST /v1/knowledge/documents` results and `POST /v1/knowledge/wiki/write`
  results name citations the same readable way. `ResearchResult` fields `checked`, `not_checked`,
  `sources_consulted`, `subtasks`, `stopped_early`, `engine` and `lead_model`
  now say what they hold.
- `POST /v1/knowledge/wiki/command` supports continuing a chronological timeline without
  `timeline_query` using `cursor`. Timeline coverage distinguishes dated candidates
  examined (`scanned`) from results shown, reports whether an unqueried scan reached
  the end (`scan_complete`), and supplies `next_cursor` when another chronological
  window remains. Repeat the same filters when continuing. Semantic queries select
  relevant sections first and remain non-exhaustive; they do not return a cursor.
  Command guidance also states that the `rows` query is a literal substring filter.
  Compact/full source-sidecar Knowledge reads can report `coverage.truncated` when
  their response budget omits text; other reads may omit this field.
- `POST /v1/knowledge/research` now documents what its coverage reports, subtask
  count, early-stop indicator, engine and lead-model fields mean. Response behavior
  is unchanged.
- `POST /v1/knowledge/documents` searches (`grep`), reads line windows (`read`),
  and lists (`ls`) original indexed files. It requires `projects:read`; a
  project-restricted credential must supply one of its authorized projects.
  The feature returns 404 until enabled. Scan notices identify incomplete results.
- `POST /v1/knowledge/research` supports an optional research engine with
  `checked`, `not_checked`, `stopped_early`, `subtasks`, `engine`, `lead_model`,
  and `sources_consulted` fields. Its optional stronger lead shares the same
  project restrictions. The caller rate limit is now 30 requests per minute;
  concurrent-run and usage limits still apply.

### Documented surface

- **The contract documents a smaller core.** The published contract
  (`GET /v1/public/openapi.json`), the SDKs, `beakr api` and this reference now
  cover the core operations only: account and access (`/v1/me`, API keys,
  revoking a token, `GET /v1/jobs/{job_id}`), organization members and
  service accounts, projects and their members, files (artifacts, resumable
  uploads, the `/v1/bulk` batch upload of many files, folders, and
  `GET /v1/artifacts/versions/{version_id}/download-url` for a file's original
  bytes), the knowledge base (wiki command,
  search, pages, writes and proposals), Ask (`POST /v1/knowledge/research` and
  `/v1/runs`), sendable interviews and their links, conversations and threads,
  and connected integrations. Every other operation earlier drafts of this
  changelog name is now unlisted: it keeps answering the same credentials and
  scopes, but it is not documented, is not in the SDKs or `beakr api`, and
  carries no stability promise; it may change or be removed without notice.
  Deprecated paths are no longer listed; call their documented replacements. Scope names are unchanged.
- **Field descriptions.** Fields whose description only repeated their name now
  say what they hold, for example `ResearchResult` `confidence`, `entities`,
  `gaps`, `turns`, `duration_s` and `cost_usd`; `ConversationImported`
  `created`, `appended`, `pending_compound`, `compound_queued` and `stored`;
  `IntegrationOut` `connection_role` and `health_status`; and the Knowledge page,
  search and revision fields. Fields that are never null no longer say they
  can be: `expires_at` on `UploadSessionOut`, `UploadPartUrl`,
  `BulkPrepareResponse`, `CreatedLinkOut` and `SendableLinkOut`, and `error` on
  `ErrorEnvelope` and `FailedFileOut`. Behavior is unchanged.
- **Documented Knowledge request bodies.** `POST /v1/knowledge/research`
  (`query`, optional `project_id`), `POST /v1/knowledge/wiki/command` (`command`
  and its arguments, flat, plus `scope`, `detail` and `help` with `topic`) and
  `POST /v1/knowledge/wiki/write` (`action` and its fields, flat, plus `scope`
  and `help` with `topic`) now declare request schemas instead of a bare
  object. They accept the same inputs as before, still ignore keys they do not
  read, and answer the same errors. `ResearchResult` lists `text` and
  `citations` first, and the operation's description introduces them; `answer`
  is described as the raw form with `{{key}}` tokens for callers that render
  their own citations.
- **Short operation names and realistic examples.** Every documented
  operation's `summary` is now a short imperative phrase (for example "Remove a
  project member" for
  `DELETE /v1/projects/{project_id}/members/{principal_type}/{principal_id}`,
  "List project members" for `GET /v1/projects/{project_id}/members`); any
  detail the old summary carried opens its `description`. Component schemas,
  parameters and the free-form bodies of `POST /v1/knowledge/research`,
  `POST /v1/knowledge/wiki/command` and `POST /v1/knowledge/wiki/write` carry
  `examples` drawn from one consistent sample organization. Behavior is
  unchanged.
- **Public area names.** Each documented operation carries one public tag,
  and the contract lists every tag with a display name and description
  (`tags`) and groups them (`x-tagGroups`): Account & access (`account`,
  `api-keys`), Organization & people (`organizations`, `service-accounts`,
  `labels`), Projects (`projects`, `folders`), Files & uploads (`files`,
  `uploads`, `jobs`), Knowledge (`knowledge`), Ask & runs (`runs`, `threads`),
  Interviews (`interviews`), Conversations (`conversations`), Integrations
  (`integrations`), Building into your product (`external-users`,
  `end-user-tokens`) and API contract (`openapi`). The tag is the area of
  `beakr api <area> <action>` and of the SDKs' generated `api` namespaces, so
  these are renamed too: for example `beakr api files ...` for the
  `/v1/artifacts` operations, `beakr api runs ...` and `beakr api threads ...`
  for `/v1/runs` and the thread reads, `beakr api interviews ...` for
  `/v1/interview` links and sendables, `beakr api service-accounts ...` for
  `/v1/organizations/{org_id}/service-accounts`, `beakr api end-user-tokens ...`
  for `/v1/auth/end-user-tokens`, and `beakr api uploads ...` for the `/v1/bulk`
  batch upload. Paths, scopes and payloads are unchanged.
- **Clearer operation text.** Summaries and descriptions were rewritten for
  `PATCH /v1/artifacts/{artifact_id}`, `GET /v1/artifacts/{artifact_id}/content`,
  `POST /v1/artifacts/{artifact_id}/knowledge`, `POST /v1/artifacts/{artifact_id}/move`,
  `POST /v1/context`, `GET /v1/conversations/search`, `DELETE /v1/folders/{folder_id}`,
  `POST /v1/knowledge/research`, `GET /v1/knowledge/wiki/pages`,
  `GET /v1/knowledge/wiki/pages/by-title`, `GET /v1/knowledge/wiki/search`,
  `POST /v1/knowledge/wiki/write`, `DELETE /v1/projects/{project_id}`,
  `GET /v1/uploads/{upload_id}` and `GET /v1/threads/{thread_id}`. Behavior is
  unchanged.

### Conventions

- **Examples.** Example addresses in the contract use domains reserved for
  documentation (`example.com`), example paths are neutral (`deals/acme/...`), and
  example people and organizations are fictional.
- **Timestamps and IDs.** Every response timestamp is ISO 8601 UTC and every
  Beakr-created object is identified by a UUID; fields that carry a provider's
  or a document's own identifier are named in the reference. Two Knowledge
  resource schemas were renamed from private-looking names to
  `KnowledgeResourceScope` and `KnowledgeResourceCoverage`; their fields are
  unchanged.
- **Browser clients.** Browser requests may send `Idempotency-Key`,
  `X-Beakr-Client`, `X-Beakr-Agent` and `X-Beakr-Run`, and can read
  `X-Request-ID`, the `X-RateLimit-*` headers, `Retry-After`, `Deprecation`,
  `Link` and `Idempotent-Replayed`. The developer docs' "try it" console may
  call public operations from the docs site with an API key; it never sends or
  receives cookies.
- **Pagination.** Every list answers `{data, next_cursor, has_more}` and takes
  `cursor` and `limit` (1 to 200, default 50). Lists that answered a bare array
  (projects, labels, members, organizations, folders, artifacts, keys and
  more) and lists that named
  their rows (`threads`, `pages`, `events`, `proposals`, `notifications`,
  `sessions`, `templates`, `items`, `sources`, `backlinks`, `revisions`,
  `results`, `folders`) now page the same way. Offset, `after_title`,
  `next_before`, `next_offset` and `page_token` paging is replaced by the
  cursor. A cursor names the list it came from; a cursor from another list, or
  a malformed one, is `400 bad_request`.
- **Errors.** Every error body carries `error.code`, `error.message`,
  `error.request_id`, `error.fix` (how to correct the call) and
  `error.details` beside the existing `detail`. `error.details` is always an
  object: structured context such as `required_scope` or
  `expected_base_index` (still also present beside `code`), and for a
  `422 validation_error` every failing field under `details.errors` (`loc`,
  `msg`, `type`). The contract declares this body as the `ErrorEnvelope`
  schema on every operation's 422, its documented refusal statuses and the
  `4XX`/`5XX` ranges, replacing `HTTPValidationError`.
- **Idempotency.** `Idempotency-Key` is honoured on every create, including
  `POST /v1/folders`, `/v1/artifacts` and `/v1/conversations/import`.
  Every create that returns a one-time secret (an API key, a sendable
  interview link) declares `secret_redacted` and marks the secret optional,
  since a replay omits it.
- **Formats.** Every response timestamp (`*_at`) is declared
  `format: date-time` and every Beakr id `format: uuid`; the few identifiers
  that are not UUIDs (provider item ids, section keys, caller-chosen keys)
  are declared as plain strings. Thread timestamps are always UTC, and an
  unknown source time is `null`, never an empty string.
- **Long operations as jobs.** `GET /v1/jobs/{job_id}` reads any long
  operation (agent run, workflow run, integration sync, webpage import,
  uploaded file processing, Knowledge compile, bulk upload, template
  preparation) as
  `{job_id, kind, status, native_status, progress, result, error, project_id,
  created_at, finished_at, status_url, resource_url}`. Operations that start
  one add `job_id` and `status_url` to their responses (`x-beakr-job` in the
  contract names the kind). A job outside a project-restricted credential's projects
  answers `404 not_found`, the same as an unknown job, whatever its kind.
- **Canonical paths.** `/v1/runs`, `/v1/runs/{run_id}`, `/v1/runs/{run_id}/events`,
  `/v1/runs/{run_id}/cancel`, `/v1/me/organization` and `/v1/me/threads`. The
  paths they replace keep working and answer with a `Deprecation` date header
  and a successor `Link`.
- **Model availability.** A model-backed operation on a server with no provider
  for its model (for example `POST /v1/knowledge/research`) answers
  `503 model_unavailable` instead of `500 internal_error`.

### Authentication and accounts

- Credentials: API keys (`bk_live_`, optionally scoped and restricted to
  projects), service-account keys, end-user tokens (`bk_at_`), and Clerk OAuth
  access tokens for the CLI and MCP clients. The CLI signs in with Clerk's
  loopback PKCE flow; where browser sign-in is not configured, it uses an API
  key instead. Keys and tokens cannot create keys.
- Clerk OAuth tokens act as the person in the organization the request names
  (`X-Org-Id`, else their active organization), within the token's scopes, and
  only in an organization the person is a member of. An `X-Org-Id` that names no
  organization answers `404 unknown_organization` rather than falling back to the active
  organization. A Clerk OAuth token that is malformed or refused is not
  verified again for a short while, and an address that keeps presenting
  refused tokens answers `429 rate_limited` with `Retry-After`.
  An organization can limit which OAuth clients may act in it with the auth
  policy's `allowed_agent_clients` (Clerk client ids or CIMD URLs; refused with
  `403 agent_client_not_allowed`); `allowed_clients` stays the advisory list of
  labels a new API key may record. In an organization that requires single
  sign-on, a Clerk OAuth token works only when the sign-in it was issued to is
  the organization's SSO login.
- `DELETE /v1/me/api-keys/{key_id}`: a key limited by scopes or projects may
  revoke only itself, and answers `403 insufficient_scope` for any other key. A
  key restricted to projects can revoke itself too.
  A web session or a key with every scope may revoke any of the person's keys.
- Keys expire unless the organization allows otherwise: `POST /v1/me/api-keys`
  gives every new key, including one created with only a name, a 90-day
  lifetime unless `expires_in_days` (at most 365) says otherwise.
  `never_expires: true` is refused with `403 non_expiring_keys_disabled` unless
  the organization's auth policy sets `allow_non_expiring_keys`. Key
  listings (`GET /v1/me/api-keys`) add `created_ip` and `legacy` (a full-access
  key with no scope list).
- Every key records the client it is for. `client_name` (1 to 120
  characters, such as `claude-code`, `codex`, `beakr-cli`, `sdk-python` or a
  name of your own) is required on `POST /v1/me/api-keys` and
  `POST /v1/organizations/{org_id}/service-accounts/{user_id}/keys`; a request
  without one, or with a blank one, is refused with `422`. Keys created before
  this change show `client_name: "legacy-unknown"`. Clerk OAuth tokens record
  the OAuth client Clerk issued them to, and end-user tokens their minting
  key's client. Desktop device tokens record `beakr-desktop`.
  `X-Beakr-Client` stays a request label: usage and audit `via.client` report
  it when a request sends one (else the credential's client), and `via`
  carries the credential's recorded client separately as `credential_client`.
- `GET /v1/me` adds `mfa` (`enrolled`, `session_verified`, `enroll_url`).
- `GET /v1/me/organization` returns, for an API key or token, the organization the credential is pinned
  to rather than the person's selected organization in the web app.
- Step-up verification: the auth policy's `require_step_up_mfa` defaults to
  `true`, so sensitive actions taken from a web session (creating keys and
  service accounts, deleting a project, changing a role, transferring
  ownership, changing the auth policy) ask for a recent second factor. A person
  with no second factor is refused with `403 mfa_enrollment_required`, carrying
  `error.enroll_url`. Keys and tokens are refused these actions with
  `403 session_required` while the policy requires step-up; in an organization
  that opts out they act within their scopes.
- End-user tokens, for products that give their own users an agent or session
  over Beakr: `POST /v1/auth/end-user-tokens` takes `subject` (your id for the
  user, 1 to 200 characters), `project_ids`, `scopes` and `ttl_seconds`
  (default 900, at most 3600) and returns a `bk_at_` `token` with `token_id`,
  `expires_at`, `subject`, `scopes` and `project_ids`. Call it with a
  service-account key: a web session is refused with
  `403 programmatic_credential_required`, and any other credential with
  `403 minter_not_supported`. The token is limited
  exactly like a key restricted to those projects and scopes, is never wider
  than the credential that minted it (`403 insufficient_scope` for a scope it
  lacks or a project outside its project list, `404 not_found` for a project
  it cannot read, `422 validation_error` for an unknown scope), has no refresh
  token, and stops working when it expires, when its minting key is revoked or
  expires, or when the service account is disabled. An end-user token cannot
  mint end-user tokens, create keys, or list or revoke the minting principal's
  keys. Because every
  end-user token acts as the same minting principal, it reaches only data in
  its projects. It is refused `POST /v1/context`,
  `POST /v1/interview/sendables/links/{link_id}/knowledge` and, for now, agent
  runs (`/v1/runs`), with `403 insufficient_scope`.
  `GET /v1/auth/end-user-tokens` (optionally `?subject=`) lists the live ones
  and `DELETE /v1/auth/end-user-tokens/{token_id}` revokes one; a key limited
  by scope or project sees and revokes only the tokens it minted. Mints and
  revocations are audited with the subject and the minting credential, and
  every audited request an end-user token makes carries `via.subject`. No
  scope is needed to call these operations.
- Project-restricted keys and end-user tokens can now use Knowledge, research
  and files, confined to their projects. A list, search or create must name one
  of the credential's projects (`project_id`, `target_project_id`,
  `new_home_project_id`); leaving it out, naming another project, or naming a
  `label_id` (or, for `GET /v1/artifacts`, `thread_id`, `thread_outputs` or
  `include_artifact_ids`) answers `403 insufficient_scope`. A page, proposal,
  file, file version, upload, bulk batch or folder in another project answers
  `404`. Covered: `GET /v1/knowledge/wiki/search`, `/wiki/pages`,
  `/wiki/pages/by-title`, `/wiki/pages/{page_id}` and its `/revisions` and
  `/sources`; the wiki proposals list, get, create, accept and dismiss;
  `POST /v1/knowledge/research` (the answer draws only on that project's
  Knowledge and files, never on connected services); `GET /v1/artifacts`,
  `GET`/`PATCH`/`DELETE /v1/artifacts/{artifact_id}`, its `/content` and `/move`,
  `GET /v1/artifacts/versions/{version_id}/download-url`; `/v1/uploads` and its
  parts, completion and abort; `/v1/bulk/prepare`, `/complete` and
  `/{batch_id}/status`; and `/v1/folders` (list, create, get, edit, delete,
  resources). Unrestricted keys, tokens and web sessions are unaffected.

### Organization administration

- Enterprise single sign-on state on organizations: `GET /v1/organizations`,
  `GET /v1/organizations/{org_id}` and `GET /v1/me/organization` return
  `sso_required`, `sso_satisfied` (whether the calling session meets the
  requirement; always `true` when none is required), and, when single sign-on
  is required, `enterprise_sso_connection_id` (the identity provider's
  connection id, not a Beakr UUID) and `sso_provider`. A web session that has
  not signed in through a required connection is refused with `403` and
  `detail.error_type: enterprise_sso_required`; keys and tokens are not
  sessions and keep their own scopes, but in an organization that requires
  single sign-on they answer `403 session_required` to every action that needs
  step-up (creating keys or service accounts, deleting a project, changing
  roles or the authentication policy).
- An organization admin revoking a member's credential, and
  `POST /v1/organizations/{org_id}/service-accounts/{account_id}/disable`, need
  an interactive session (and step-up where the organization requires it); keys
  and tokens answer `403 session_required`, except that a key or token may
  revoke itself.
- `GET /v1/me/organization` answers an end user of your product (an external
  user's token, or an end-user token minted for a `subject`) with only the
  organization's branding in `settings`.
- A personal workspace takes no members: adding a member, changing a role,
  transferring ownership, organization-wide invitations, domain rules and access
  codes for a personal organization answer
  `409 personal_org_membership_refused`. Use a team organization for shared
  work; sharing a single resource from a personal workspace still works.
- External users, for products built on Beakr whose customers are not Beakr
  members (`members:admin`; an organization admin or any service account of
  the organization): `POST /v1/organizations/{org_id}/external-users` takes
  `external_id` (your id for the customer, 1 to 200 characters, unique among
  the external users the calling service account created), an optional `name` and `metadata` (an
  object of at most 16 KB) and returns the external user with `user_id` and
  `created`. It is idempotent on `external_id`: a repeat returns the existing
  external user unchanged with `200` and `created: false`. `GET` lists them
  (`?external_id=` filters, cursor-paged), `GET .../{user_id}` reads one,
  `PATCH .../{user_id}` changes `name` or replaces `metadata`, and
  `DELETE .../{user_id}` deletes one: its tokens stop working, its label and
  project memberships end, its memories, profile, conversations, project-less
  threads and runs and interview links are erased, files and threads in
  projects stay, and its `external_id` can be used again. Other callers get
  `403 forbidden`. An external user never signs in, is not listed by
  `GET /v1/organizations/{org_id}/members`, does not count as a seat, cannot be
  given a role, made owner or removed through the member operations
  (`403 forbidden`), and cannot hold API keys or sign-ins of its own.
- A service account sees and manages only the external users it created, as
  minting an end-user token for one already required:
  `GET /v1/organizations/{org_id}/external-users` lists only those, and
  `GET`, `PATCH` and `DELETE .../external-users/{user_id}` answer another
  service account's external user with `404 not_found`, exactly like an unknown
  id. Each service account has its own `external_id` namespace: two service
  accounts may each create an external user with the same `external_id`, and
  each gets its own. An organization admin, or a service account with the admin
  role, sees and manages every external user of the organization and addresses
  them by `user_id`; its `?external_id=` filter can return one external user per
  creating account, told apart by `created_by`.
- Groups are labels: add external users (or people) to a label with
  `POST /v1/labels/{label_id}/members` and attach the label to projects with
  `POST /v1/labels/{label_id}/projects` (viewer access); an external user can
  also be a direct project member (`POST /v1/projects/{project_id}/members`,
  with a role). `/v1/labels` (list, create, get, update, delete), its
  `/members` (list, add, remove) and `/projects` (list, attach, update,
  detach) are now documented.
- `POST /v1/auth/end-user-tokens` also takes `external_user_id` in place of
  `subject` and `project_ids`: the token then acts as that external user, so
  its conversations, runs, memories and interview links are its own and the
  projects it reaches are the ones its labels and project memberships give it.
  The response's `subject` is the external user's `external_id`, `project_ids`
  is empty, and it carries `external_user_id`. Only an organization admin or
  service account can mint one (`403 forbidden`), with a credential not limited
  to projects (`403 insufficient_scope`); `404 not_found` for an unknown or
  deleted external user. Such a token may call only the operations an end
  user's session needs (identity, reading its projects, Knowledge, files,
  research and runs, its own threads, conversations, context, memories and
  profile, and interview links); any other operation answers
  `403 insufficient_scope`. `GET /v1/auth/end-user-tokens` lists the tokens you
  minted for external users too, and `DELETE` revokes them.
- External users never receive organization-wide access: a resource shared
  with the whole organization, organization-level integrations, the
  organization's profile and skills, and the member directory are not visible
  to them. Give them access through labels or direct project membership.
- Label and project member responses (`GET`/`POST /v1/labels/{label_id}/members`,
  `GET`/`POST /v1/projects/{project_id}/members`) carry `principal_kind`
  (`user`, `service_account` or `external_user`) and, for an external user,
  `external_id` (shown to organization admins and service accounts); an
  external user's `email` is null. Label access to a project is viewer access;
  writing to a project needs a direct project membership.
- `/v1/organizations/{org_id}/service-accounts` (`members:admin`).
- `PATCH /v1/organizations/{org_id}` changes the name and settings (a key or
  token setting `phi_mode` is refused with `session_required`).
- Service accounts record their provenance: `GET
  /v1/organizations/{org_id}/service-accounts` returns `created_by`,
  `disabled_at` and `disabled_by` for each, and creating one returns
  `created_by`. A repeated disable keeps the first record.
- Scopes never lift a person's role: a key or token holding `members:admin`,
  `projects:admin`, `integrations:admin` or `audit:read` can do only what its
  person's organization and project role allow, and is refused with
  `403 forbidden` otherwise. `PATCH /v1/organizations/{org_id}/members/{user_id}`
  now answers `403 forbidden` to a caller who is not an owner or admin;
  previously it answered `200` with the membership unchanged.

### Limits

- Programmatic callers are rate limited per credential and per organization:
  every response carries `X-RateLimit-Limit`, `X-RateLimit-Remaining` and
  `X-RateLimit-Reset`, and a spent budget answers `429 rate_limited` with
  `Retry-After`. Web sessions are not counted.
- Agent and workflow run starts answer `429 concurrency_limited` when a key,
  token or organization has its maximum runs in flight.
- `POST /v1/conversations/import` answers `429 storage_budget_exceeded` once an
  organization's daily import bytes are spent.
- `POST /v1/knowledge/research` counts as a run in flight (`429
  concurrency_limited` when the key or organization is full), refuses a `query`
  longer than 4,000 characters (`422 query_too_long`), and is charged when it
  times out or fails as well as when it answers. A whole research response
  stays within the response budget: an answer too long for it is cut at a
  paragraph or sentence end, and `next` says so.
- `POST /v1/knowledge/research` refused for credits answers
  `429 credits_exhausted` ("This organization has run out of research credits
  for today"), with the balance and `resets_at` in `details` and a `fix` that
  says not to retry research and to use Knowledge reads instead. A timeout
  answers `504 research_timeout`, whose `fix` says to retry once with a
  narrower question and then fall back to Knowledge reads. The hosted MCP
  `research` tool returns the same `error_code`, `message` and `fix`.
- `POST /v1/artifacts/read` accepts an `offset` of at most 100,000,000; past the
  end of the text the window is empty. When too many reads are in progress it
  answers `429 concurrency_limited` with `Retry-After`.
- `POST /v1/interview/links` makes at most 50 links per caller in any 24 hours
  (`429 interview_link_limit`).
- An end-user token is rate limited and counted against the run budget as the
  service-account key that minted it, so every token one key mints shares that
  key's limits.

### Projects, files and uploads

- Every operation that takes a file or version id (`GET`, `PATCH` and `DELETE
  /v1/artifacts/{artifact_id}`, its `/content`, `/versions` and `/move`, and
  `GET /v1/artifacts/versions/{version_id}/download-url`) answers one identical
  `404 not_found` for a file that does not exist, one you cannot read, and one
  outside a project-restricted credential's projects. Previously the wording
  differed between those cases.
- New `POST /v1/artifacts/read` ("Read a file's text"; scope `projects:read`,
  part of the documented core) reads a file Beakr holds -- an upload's
  extracted text, or a canvas's markdown -- by any reference a Knowledge read
  hands out: the file id or a version id, a citation token
  (`{{artifact:<uuid>-p7-layout-4}}`), or the file's path as
  `location.display_path` prints it (or a trailing part of it that names one
  file). Add ` › ` (or `#`) and a place (`p. 7`, `slide 3`, `sheet 2, B4:D9`,
  `lines 10-30`, `block 8`) to get the window around that place instead of the
  start; a citation token opens at its own passage. The response names the
  file (`file.id`, `file.version_id`, `file.display_path`), the place
  (`unit.locator`, `unit.found`, `unit.page`), and how to continue
  (`next_offset`, or `next_reference` for the next page). A reference that
  reaches no file you can read answers `404 not_found` whatever the reason; a
  path that names several of your files answers `409 ambiguous_reference`
  listing each one's `id` and `display_path` (only files you can read).
  Connected items (Slack, email, calendar, Jira) are not stored as files: a
  `{{unit:...}}` or `{{external_item:...}}` token answers `400 not_a_file` from
  its type alone; use the source's excerpt and `location.url`. MCP `read_file`
  uses it and accepts the same references.
- `POST /v1/bulk/complete` (each file) and `POST /v1/uploads/{upload_id}/complete`
  accept an optional `relative_path`: the file's path relative to the folder it
  was uploaded from on your machine, when it differs from the upload's `path` (a
  flattened folder upload, or a root folder whose own name `path` leaves out). It
  never places the file; Knowledge reads name the file by it
  (`location.display_path`) and `POST /v1/artifacts/read` accepts it. It must be
  relative and contain no `..` (`422` otherwise).
- Resumable uploads for large files: `POST /v1/uploads`,
  `GET /v1/uploads/{upload_id}`, `POST /v1/uploads/{upload_id}/parts`,
  `POST /v1/uploads/{upload_id}/complete` and `DELETE /v1/uploads/{upload_id}`
  (`uploads:write`; the read is `projects:read`). Parts go straight to storage
  through presigned URLs; reading an open upload lists the parts that arrived,
  so a client resumes with the rest; completing verifies the assembled size and
  answers with the file and its processing job. Each upload chooses whether
  it is compiled into Knowledge with `ingest_to_wiki` (default `true`).
- `POST /v1/uploads/{upload_id}/complete` is a job operation: its `job_id` is
  read by `GET /v1/jobs/{job_id}` as kind `artifact_index` (the file's
  processing, `uploads:write` or `projects:read`), and `status_url` is
  `/v1/jobs/{job_id}`; it was `/v1/bulk/{upload_id}/status`, which is still
  returned as the new `batch_status_url` field. `GET /v1/uploads/{upload_id}`
  reports the same two URLs once the upload is completed. The file's
  `upload.indexed` event is emitted when the job finishes.
- `POST /v1/bulk/complete` takes `ingest_to_wiki` per file, overriding the
  request's, and each created artifact reports its `job_id` and
  `ingest_to_wiki`; each file's `job_id` is readable at `GET /v1/jobs/{job_id}`
  (kind `artifact_index`).

### Knowledge

- `POST /v1/knowledge/research` answers within the response budget every
  Knowledge read keeps. `text` numbers each cited document once (every passage
  of one file shares its `[n]`), and `citations[n-1]` is that document's
  record with a brief `evidence.excerpt`, plus `cited_passages` and one brief
  entry per passage in `excerpts` when several are cited. `sources` keeps only
  the keys the raw `answer` cites, each with its `source_ref`. When the budget
  shortens or leaves out excerpts, `next` says how to read a passage in full.
- Source records (`POST /v1/knowledge/wiki/command` `sources`, and both MCP
  servers' Sources lists) now say where each source lives and where the cited
  passage sits in it: `location.display_path` is a file's path (its uploader's
  recorded path, else its folder path in its project plus its name), a
  connected file's path in its service, or a connected item's place there
  (`#channel`, `subject · from sender · date`, an issue's key and summary);
  `location.unit_locator` is the passage's place (`p. 7`, `slide 3`,
  `sheet 2, B4:D9`, `block 8`, `lines 12-19`, `message <time>`);
  `location.upload_path` is the relative path the uploader sent, when it
  differs. Compact records carry `location.display_path` and each excerpt's
  `unit_locator`. A location is given only for sources you can read; a
  credential restricted to projects sees it only for files in those projects.
  The compact `sections` text names each hit's documents as `file › place` and
  lists each document as `path › place` beside its token, `sources` names each
  passage's place, and the MCP Sources lists lead each document with its path
  and follow each token with ` › ` and its place. `path › place` (for example
  `tax-memo.docx › p. 7`, `#deals › message 2026-03-04 14:02 UTC`) is what
  `read_file` opens and what to cite inline in an answer to a person. Gmail
  threads are located by subject, first sender and date.
- `POST /v1/knowledge/wiki/write` (and the `facts`, `connections`, `findings`
  and `rows/edit` writes), and `POST /v1/knowledge/wiki/proposals` from an API
  key, end-user or external-user token, OAuth access token or device token,
  accept a citation only when it names your own conversation (`source_type`
  `conversation`, `agent_note` or `user_note`, with `source_title` and
  `meta.excerpt`), a file you uploaded, or a source Knowledge already cites on
  a page you can read (within a project-restricted credential's projects).
  Name it by `source_ref`, by `key` (its `{{token}}`), or by the new
  `reference` field (the readable reference a read printed, such as
  `memo.pdf › p. 7` or `#deals › message 2026-03-04 14:02 UTC`); `{{tokens}}`
  written in the prose are held to the same rule. Anything else is refused:
  `outcome.error_code` `citation_not_citeable` (or `citation_needs_excerpt`) on
  the write door, `400` with `detail.code` on the proposals route. A key that
  resolves to nothing was previously staged as an unrecognised source; it is
  now refused. A conversation, agent_note or user_note citation keeps only its
  words (`meta.excerpt`), `source_title` and `stance`; any `key`, `source_id` or
  ids in its `meta` are dropped.
- `POST /v1/knowledge/wiki/command`: `detail: full` now applies to `cat` only;
  every other command ignores it and returns its compact view (with brief
  excerpts). On `cat` it is held to the same response budget as every other
  read: source records that do not fit are left for the next call, which passes
  `source_offset` (named in `next`). `detail` is no longer suggested in the tool
  descriptions.
- Every source a Knowledge read returns now carries a `source_ref` you can
  pass on a later write, including a cited Knowledge page or section
  (`beakr-source:v1:wiki:...`) and a source known only by its citation key
  (`beakr-source:v1:key:...`); previously a cited page carried only its
  `citation_key`. This covers `POST /v1/knowledge/wiki/command`, both MCP
  servers and `POST /v1/knowledge/research` sources.
  Citing a page or section reference on a write cites that section's own
  evidence when the proposal is accepted; a page is never stored as evidence.
- `POST /v1/knowledge/research`: `sources` is documented as what it has always
  been, an object keyed by the citation key the answer's `{{key}}` tokens use.
- `POST /v1/knowledge/research` no longer presents a partial record as
  complete. A question that asks to list, enumerate or count things, or an
  answer drawn from a Knowledge read that was cut off by a limit, gets a
  closing sentence saying the record may be incomplete, unless the answer
  already says so. The new `completeness` object reports `enumeration`,
  `truncated_reads`, `may_be_incomplete` and `note_added`.
- Every Knowledge read result (`/v1/knowledge/wiki/command` and the resources
  above) carries `coverage` and `next`.
- Public source records (Knowledge reads, `POST /v1/knowledge/research`
  `citations`, `GET /v1/runs/{run_id}` `answer.sources` and both MCP servers)
  now name a cited file Beakr holds: `location.file_id` is its id in the Files
  API (`GET /v1/artifacts/{artifact_id}`, MCP `read_file`), and `provider` is
  `upload` when no connected service is behind it. `stance` (`support`,
  `qualifies` or `contradicts`) is carried when the read recorded one.
  `provider`, `stance` and `location.file_id` are now documented on
  `SourceRecord`.
- `POST /v1/knowledge/research` returns the answer ready to show: `text` has
  each cited source as `[1]`, `[2]` ... in order of first use, and `citations`
  lists those sources in that order as public source records (`source_ref`,
  `citation_key`, `name`, `filename`, `location`, `evidence`), so
  `citations[n-1]` is source `[n]`. `answer` keeps the text with its `{{key}}`
  tokens and `sources` is unchanged. A token that names no source is left out
  of `text`. When the agent ends without writing an answer, `answer` says it
  found nothing in the projects you can access instead of being empty, and
  `confidence` is `low`.
- `POST /v1/knowledge/wiki/command`: `sections` and `cat` return a compact view
  by default. `sections` lists each hit's snippet and the documents its section
  cites; for both commands `sources` holds one record per cited document,
  without excerpts, and its new `cited_passages` field says how many of that
  document's passages the result cites. In a `cat`'s text, a run of adjacent
  citation tokens for one document is shortened to its first token; every token
  shown can still be cited on a write. Pass `detail: "full"` for the previous
  response: every cited passage as its own record with its excerpt.
- `POST /v1/knowledge/wiki/command` with `command: "help"` returns the full
  guidance for every read command, or for one with `topic`;
  `POST /v1/knowledge/wiki/write` with `action: "help"` does the same for the
  write actions and stages nothing. The MCP `knowledge_base` and
  `knowledge_base_write` tool descriptions are now a compact guide that points
  there.

### Conversations and context

- **Transcript storage.** Message text from `POST /v1/conversations/import` is
  stored only with `store_full_text: true`. An import with `compound: true`
  holds the unread text for up to three days, releasing it when the capture
  completes or at that deadline; `hold_text: true` holds it the same way
  without queuing a capture (for multi-batch imports compounded afterwards).
  Any other import stores no message text, so messages sent with none of
  `summary`, `store_full_text`, `compound` or `hold_text` are refused with
  `422 summary_required` (a later batch of a conversation already stored with
  a summary needs none). `POST /v1/compound` on a conversation that kept no text answers
  `nothing_to_compound`.
- **ChatGPT exports.** `POST /v1/conversations/import` accepts the client
  `chatgpt-export` (a conversation from a ChatGPT data export), stored and
  listed as `chatgpt`; the `client` filter of `GET /v1/conversations` accepts it
  too.
- **References at import.** `POST /v1/conversations/import` takes `tools_used`
  (`[{name, count}]`: each tool's name and how many times the session has called
  it so far; the larger count per tool is kept), returned as `tools_used` on the conversation. The `index` task
  summary (the summary, else the title), the pages it read (as `entities` and
  `sources_read`) and the files it touched are recorded at import, before any
  compounding.
- **Message authorship.** Each message in `POST /v1/conversations/import`
  takes an optional `author` (`human`, `system`, `agent` or `unknown`, the
  default), returned with the message by `GET /v1/conversations/{conversation_id}`.
  `human` is accepted only on a user message (`422` otherwise). Only `human`
  user turns can be quoted as the person's own words when imported sessions
  feed learning.
- **Context.** `/v1/context` entity teasers now include cards whose whole name
  appears in the question, including multiword and short names.
- **Context members and client.** The `project_profile` block of
  `POST /v1/context` lists the project's members by name and role (no email
  addresses; at most 20 named, the rest counted), as the caller could list
  them.
- `POST /v1/conversations/import`, list, get, delete; `POST /v1/compound`;
  `POST /v1/context`.
- Conversation index: imported sessions gain an `index` (task summary,
  entities, sources read with the revision read, outputs, findings) written
  when they are compounded. `GET /v1/conversations/search?q=` searches your own
  imported sessions and Beakr chats (`match=all|any`).
- `POST /v1/conversations/import` accepts `sources_read` (`page_id` with the
  `revision` read, or `source_ref` with `version`): the pages and documents a
  session read. Search hits carry `evidence` and `sources`.
- `POST /v1/context` gains `prior_conversations` (with a `question`), a
  `workboard` block, and `changes_since` (the person's recent activity).
- **Beakr chats as conversations.** `GET /v1/conversations` lists your own
  Beakr chats beside your imported sessions, newest first on one cursor, and
  `GET /v1/conversations/{conversation_id}` shows one. A chat has `kind:
  ask_thread`, `client: beakr`, its thread id as `session_id`, an `href` to its
  messages and the same `index` as an import: `task_summary`, `entities`,
  `sources_read` (a page with the `revision` read, a document with the
  `version_id` read, any other source by `source_ref` with the `version` read;
  a version is null when the read did not record one), `outputs` (with
  `generated_at`) and `findings`. Imported conversations now say `kind:
  imported`. `include_threads=false` lists imported sessions only, and a
  `client` or `project_id` filter leaves chats out. `GET
  /v1/conversations/search` matches a chat by its index as well as its title,
  and its hits carry the chat's index fields (`summary`, `entities`, `sources`,
  `outputs`, `findings`); `evidence` is `findings` for a chat that read nothing
  but staged findings. The `index` object is documented as the
  `ConversationIndex` schema.

### Agents and runs

- `GET /v1/me/threads` (and the shared-threads list) names each thread's newest
  run you can read in `latest_run_id` and `latest_run_status`, so a run can be
  found for `GET /v1/runs/{run_id}` and `POST /v1/runs/{run_id}/cancel`.
- `POST /v1/runs` takes `files`: up to 10 ids of files you can read (from an
  upload), given to the agent the way files attached in Beakr's chat are. A
  file you cannot read, a deleted file or an id that is not a file fails the
  request with `404 not_found` before any run starts; `files` with a decision
  resume (`approval_decision`, `approval_decisions`, `plan_decision`,
  `is_ask_user_response`) is a `422`. Continuing a thread (`thread_id`) adds its
  files to the thread's earlier ones.
- `GET /v1/runs/{run_id}` returns the run's answer (`RunAnswer`) once it has
  completed: `answer.text` with citations numbered `[1]`, `[2]` ...,
  `answer.raw_text` with its `{{key}}` tokens, and `answer.sources`, the cited sources in order as
  public source records. A run paused on a question for the person (`status`
  `interrupted`, `interrupt_kind` `decision`) returns it in `question` (`text`,
  `options`, `context`); answer it by starting a run on the same thread with the
  answer as `message` and `is_ask_user_response: true`.
- A run started with an end-user token never pauses to ask a question or for an
  approval: the person it acts for sees only the answer your product shows. It
  answers with what it could and could not find instead. Runs started with an
  API key keep the paused states above.

### Interviews

- Each of a sendable interview's `key_questions` (`POST /v1/interview/sendables`)
  is at most 1,000 characters.
- **Interview links in one call.** `POST /v1/interview/links`
  (`interviews:write`, idempotent) takes `title`, `goal` and/or `questions`,
  an optional `recipient` (`name`, `email`; a label only) and an optional
  `expires_at` (5 minutes to 90 days, default 14 days). It answers `link_id`,
  `sendable_id`, `url` (the link to share; omitted on an idempotent replay),
  `expires_at` and `result_url`. Beakr sends nothing and calls no model.
  Refusals: `expires_at_invalid` (422) and `outside_interviews_unavailable`
  (403, PHI organizations). Interview links need a key that is not restricted
  to projects (such as a service account key); a restricted credential gets
  `insufficient_scope` (403). The answers reach a project's Knowledge only when
  you send the finished interview there with the operation below.
- `GET /v1/interview/sendables/links/{link_id}/result` adds `link_id`,
  `completed_at` and `expires_at`, and its `transcript` turns are typed
  (`type`: `agent_question` or `user_answer`, and `text`).
- `POST /v1/interview/sendables/links/{link_id}/knowledge`
  (`interviews:write`) is documented: it puts a finished interview into
  projects' Knowledge as a file each project's ingest compiles. A credential
  restricted to projects may send only to its own projects.
- `GET /v1/interview/sendables/links/{link_id}/result` adds `write_up` (the
  interview's shared write-up) and `knowledge` (what it added to Knowledge),
  and a sendable's links report `has_write_up`. The write-up records who last
  edited it (`updated_by`: participant, sender or interviewer).

### Integrations

- `GET /v1/integrations` (connections with the projects each feeds),
  `POST /v1/integrations/{provider}/connect` (a browser connect link; OAuth
  completes in the browser), `GET /v1/integrations/{connector_id}/status`, and
  `DELETE /v1/integrations/{connector_id}` (`integrations:read` /
  `integrations:admin`).
- **Query connected integrations.** `GET /v1/integrations/tools` lists the
  read-only tools Beakr's agent uses for the integrations the caller has
  connected (Slack, Google Drive, Gmail, Calendar, Outlook, Notion, Jira,
  Confluence, GitHub, Linear, Box, Dropbox, SharePoint, Teams and others),
  each with its `description`, `input_schema` and the `connections` it can
  read; filter with `provider` or `connector_id`.
  `POST /v1/integrations/tools/{tool_name}/call` runs one with
  `{"arguments": {...}, "connector_id": optional}` and answers the tool's
  `content`, the `sources` it read and `is_error`. Both need
  `integrations:read`. Calls stay inside each connection's scope setting, and
  a key limited to projects reaches only the integrations attached to them.
  Tools that change the connected account are refused with
  `403 tool_not_read_only`; other refusals are `404 tool_not_found`,
  `404 integration_not_connected`, `422 invalid_tool_arguments`,
  `422 unsupported_provider` and `502 integration_tool_failed`.

### CLI and SDK

- **Accept the proposal you reviewed.** `beakr kb proposals show` prints the
  proposal's content hash, and `beakr kb proposals accept --reviewed-hash HASH`
  applies it only if it is unchanged since (a changed proposal exits 5 and
  nothing is applied). At a terminal without `--yes`, accept shows the proposal
  and binds to that read once you confirm. A proposal that changes card table
  rows is not accepted without one of those (exit 2). The MCP server's
  `show_proposal` prints `content_hash`, and `accept_proposal` takes it back as
  `reviewed_hash`.
- **Know when Knowledge is ready.** `beakr projects status -P PROJECT` says
  whether the project's Knowledge is ready, queued or compiling, with counts,
  and lists failed files with their error code and reason;
  `beakr projects retry -P PROJECT [--file FILE_ID]` sends failed files to
  Knowledge again; `beakr upload ... --wait-knowledge` waits for indexing and
  then for the project's Knowledge, printing progress, and exits 1 when an
  uploaded file failed. The MCP server's `list_projects`, like the hosted one,
  names projects whose Knowledge is still building or has failed files.
- **The SDKs moved to their own repositories.** The Python SDK is the
  `beakr-sdk` package (BeakrHub/beakr-python; `import beakr_sdk` is unchanged)
  and `beakr-cli` depends on it instead of shipping it; the TypeScript SDK
  (`@beakr/sdk`) is BeakrHub/beakr-typescript. Their release notes are in those
  repositories.
- **The CLI carries its own private client.** The Python SDK now ships only
  the documented contract. The few undocumented routes the CLI and `beakr mcp`
  call are generated into `beakr_cli._private_api` from the engine's internal
  contract, filtered to a reviewed `operations.allowlist` (67 operations); a
  test fails when a call site and the list disagree.
- **Sign-in through your organization's OAuth issuer.** `beakr auth login`
  opens the issuer's sign-in page (Clerk for the hosted API, named by
  `GET /v1/auth/config`) and completes an authorization-code flow with PKCE on
  a one-time listener at `http://127.0.0.1:<port>/callback`; `--no-browser`
  prints the link. `--device` uses the issuer's device grant when it offers one
  and otherwise exits 3 pointing to `--api-key`. `beakr auth logout` revokes
  the refresh token at the issuer. Beakr's own device flow is gone: sign-ins
  saved by earlier versions ask you to sign in again.
- **Parked.** Local mode and Agent Memory Repos (and the `local` and `export`
  extras), `beakr webhooks`, `beakr events`, `beakr watch`, `beakr export` /
  `beakr import`, `beakr sandbox`, `beakr audit export`,
  `beakr org audit|scim|oauth-clients|retention`,
  `beakr projects trash|restore|purge`, project and organization profile
  claims, and creating, changing, reviewing and syncing project, organization
  and integration skills (and `beakr skills ls --scope`) are parked with the
  engine routes behind them, on the `parked/dev-friendly-full` branch.
  `beakr skills ls`, `sync` and `edit` work on your own library. The
  `org_audit_log` agent tool takes only `limit`, `before` and `cursor`.
- **A smaller, documented surface.** The CLI, both SDKs and `beakr api` now
  cover only the documented API: sign-in and keys, organization members and
  service accounts, external users, labels and end-user tokens, projects,
  files, Knowledge (read, write, proposals, research), runs, interviews,
  conversations and integrations. `beakr --help` lists 101 commands (was 180);
  profile, memory, skills, webhooks, events, export/import, usage/trace,
  workflows, outputs, sandbox, org audit/policy/retention/OAuth/SCIM, org
  invitations, project trash/restore/purge, file versions, integration
  sync/coverage/scope and the REST-backed `kb` history commands (`blame`,
  `links`, `provenance`, `timeline`, `graph`, `stats`, `history`,
  `conflicts`, `undo-run`) are no longer registered. `beakr api` builds one
  command per documented operation (113). The routes behind the removed
  commands still answer for existing scripts and the web app, without a
  stability promise; the hosted and `beakr mcp` tool sets are unchanged.
- **Python SDK.** `Beakr` and `AsyncBeakr` attach only the documented
  resources, and `beakr.api` is generated from the documented contract. The
  code over undocumented routes moved to the private `beakr_sdk._internal`
  package (with `beakr_sdk.webhooks`, now `beakr_sdk._internal.webhooks`);
  it is not exported and not supported for use outside the CLI.
  `interviews.create_link(sendable_id, ...)` is now `interviews.link_for`.
- **TypeScript SDK.** `Beakr` exposes the same documented resources; the
  webhook helpers and the device-flow, usage, events, exports, imports,
  sandbox, profile and workflow resources are no longer exported.
- **Uploads and downloads use documented routes only.** `files.upload` (and
  `uploads.upload` in TypeScript) sends every file through the resumable
  `/v1/uploads` flow, a small file as one part, placing it in a folder with
  `parent_folder_id`; a file with no project goes to your personal project, and
  an empty file is refused. The answer is the upload's completion (`artifact`,
  `upload`, `job_id`, `status_url`) for every size, instead of
  `{artifact, version}` for small files. Downloads read the current version
  from the file and sign it with `GET /v1/artifacts/versions/{version_id}/download-url`,
  now documented. `beakr kb cat --rev` and `beakr kb log` (no page) read through
  the Knowledge door, and `beakr projects show` no longer reads the knowledge
  profile.
- **Many files at once.** `files.upload_many(paths, project_id=, folder_id=,
  wait=)` (TypeScript `uploads.uploadMany`) uploads files and whole directories
  as one `/v1/bulk` batch, keeping subdirectories as folders, with one indexing
  job (`wait=True`, or `jobs.wait(batch)`); `files.batch_status` reads its
  progress, and `bulk_uploads` exposes the batch routes. `beakr files upload`
  is `beakr upload` beside `files ls`; both take several files and folders.
  TypeScript `jobs.wait` takes an uploaded folder item directly.
- **New:** `integrations.tools()` / `call_tool()` (`beakr integrations tools`,
  `beakr integrations call`) query the integrations you have connected the way
  Beakr's agent does; `interviews.create_link(title, goal=..., questions=...)`
  creates an interview and its link in one call, with `link_result` and
  `send_to_projects` (`beakr interviews link create|ls|show|send|revoke`);
  `end_user_tokens.mint|list|revoke` (`beakr end-user-tokens mint|ls|revoke`)
  and `external_users` for building Beakr into a product.
- **`beakr trace row <card> --row <index-or-key>`** traces one value of a card
  (a title or page id; `--table facts|connections|findings`, `--value` to narrow
  a text match, `--project` to scope a title): who introduced and last changed
  it, through which credential, client and agent and in which run, the sources
  it cites with the version read, and its earlier values. The Python SDK adds
  `trace.row(card_id, row=..., table=..., value=...)` on both clients.

- **`interactive` on imports.** The CLI sends `interactive: true` only when the
  repository opted in to learning from sessions (`beakr hooks learning on` or
  `beakr init --learning`, stored as `learn_from_sessions: true`, separate from
  capture consent, off by default, reset on rebinding to another project) and
  the transcript classifies the session as human (Claude Code `entrypoint:
  cli` with a typed prompt; Codex `source` `cli` or `vscode`). Headless runs
  (`claude -p`, the Agent SDK, `codex exec`, MCP-driven and subagent sessions)
  and sessions without markers send `false`; a queued retry never sends more
  than was decided at capture. `beakr conversations import` takes
  `--interactive` (default off), the MCP `import_conversation` tool sends
  `false`, and the Python SDK's `conversations.import_` now defaults
  `interactive` to `false`, matching the API.
- `beakr skills sync` sends a local edit to a project, organization or
  integration skill as a proposal for every caller, owners and admins included
  (who then accept it with `beakr skills accept`); it no longer replaces a
  shared skill's files directly. Edits to your own library are still written
  directly.
- **`--json` on every command.** Every command takes `--json` except `beakr mcp`
  (stdout is the MCP protocol) and `beakr codex` (arguments pass to Codex).
  Long-running commands send progress to stderr under `--json`.
- **No prompts without a terminal.** A command that would ask a question exits
  `2` and names the flag to pass (usually `--yes`) when stdin is not a
  terminal. Declining a confirmation exits `1`.
- **`beakr auth token`** prints the current access token for the configured API
  (`--json` for the expiry and source), refreshing it under the CLI's lock; it
  never prints the refresh token. The TypeScript SDK uses it to reach a CLI
  login kept in the OS keychain or one that has expired.
- **Retries.** Both SDKs retry a create the API replays (it carries an
  `Idempotency-Key`) after `500`, `502`, `503`, `504` or a lost connection, and
  retry safe requests after `500` too.
- **TypeScript SDK credentials.** The client reads the CLI's login (file, or
  through `beakr auth token`) after `apiKey`/`BEAKR_API_KEY`, as the Python SDK
  does, and reads credential files on Node 18.
- **Codex capture notice.** The Beakr block `beakr setup` and the `beakr codex`
  wrapper write into Codex's `AGENTS.md` says whether this repository's sessions
  are captured, and is rewritten when capture is turned on or off or the
  project changes.
- **Conversation import.** `beakr conversations import --client chatgpt-export
  --from <export>` imports a ChatGPT data export, one conversation per session;
  `--full-text/--no-full-text` overrides the per-client setting
  (`beakr conversations full-text`) and leaving both out applies it.
- **`beakr profile apply --file`** sends a batch of claim changes to
  `PATCH /v1/me/profile` (`Profile.apply` in the SDK), all or nothing.
- **Web-app-only commands say so.** `org service-accounts create|key` and
  `org policy set` call routes that need a browser session; their help names the web app page, and against a hosted API they
  are refused with `session_required`.
- `knowledge.stage_row("finding", page, kind=...)` passes the finding's own
  `kind`; `kind` and `page` are positional-only.
- The exact-numbers example refuses `NaN` and `Infinity` cells, naming the file,
  line and column.
- **`Retry-After` as a date.** Both SDKs honor an HTTP-date `Retry-After`
  (IMF-fixdate, RFC 850 and asctime forms) as they do a number of seconds; a
  past date retries at once, a malformed one falls back to normal backoff, and a
  deadline over 60 seconds surfaces the error instead of retrying early.
- **Agent-friendly CLI output.** When stdout is not a terminal, results are one
  tab-separated line per object (id, name, a few `key=value` fields) and a
  `next:` line naming the command to run next, instead of full JSON objects;
  `--json` prints the full objects and `BEAKR_OUTPUT=json|compact|human` forces
  a format. One-time secrets and links are always printed whole.
- **Projects by name.** Every `--project`/`-P` takes a project id, slug or exact
  name, and `--scope` is an alias where the command has no other `--scope`; an
  unknown name is a usage error listing the closest projects.
- **Waiting for indexing.** `beakr jobs show|wait JOB_ID...` and
  `beakr upload --wait`; an upload prints each file's job id.
- **External users and labels in the CLI.** `beakr external-users
  ls|create|show|edit|rm` and `beakr labels ls|create|show|edit|rm`,
  `labels members ls|add|rm`, `labels projects ls|add|rm`.
- **Where a source lives.** `beakr kb sources` lists each cited document once:
  filename, provider and a link or path to the original, or for a file only
  Beakr holds (provider `upload`) its file id and `beakr files download <id>`; `beakr kb cat` ends
  with the same list. `--json`, `knowledge.pages.sources()` (both SDKs),
  `runs.answer` and the MCP server return one public source record shape
  (`beakr_sdk.sources`).
- **Answers without parsing events.** `runs.answer(question, project_id=)`
  (TypeScript `runs.answer({question, projectId})`) returns `{text, sources,
  run_id}` with citations rendered as `[n]`; `runs.stream_text(run_id)`
  (`runs.streamText`) yields the visible text as it streams. For a completed
  run the text and sources are the engine's own (`GET /v1/runs/{id}` `answer`),
  with each Beakr-held file's id filled in from the stream. A failed run
  raises `RunFailedError`; a run that stopped to ask the person something
  raises `RunNeedsInputError` with the run's `question` and `thread_id`.
- **TypeScript SDK reads `BEAKR_API_URL`** after `BEAKR_BASE_URL`, as the Python
  SDK and the CLI do, and its errors name the API host they called.
- **Retired SSO policy fields.** `beakr org policy set --require-sso`,
  `--sso-connection` and `--no-sso-connections`, and `require_sso` /
  `sso_connections` in `org.policy.set` (both SDKs), are removed; the API
  refuses `require_sso`, and enterprise SSO is configured per organization.
- **Readable citations in the stdio MCP server.** `beakr mcp` renders Knowledge
  reads and research answers as the hosted MCP server does: each citation is
  its readable reference in parentheses (`(memo.pdf › p. 7)`), and the Sources
  list is keyed by document with every place cited in it, never by `{{key}}`
  tokens. `beakr research` prints a plain list of cited documents when the
  answer cites by reference, and a numbered one when an engine still numbers it.
- **What a self-hosted installation leaves out, under `--json` too.** A
  command for an area the installation does not provide prints
  `{"error": {"code": "not_provided", "message": "This Beakr installation does
  not provide skills.", ...}}` (exit 4) with `--json`, not the bare 404, and the
  sentence names the area (`organization members` for `beakr members ls`),
  never a route.
- **Knowledge refusals read as refusals.** A refusal the Knowledge door
  answers in its body prints its message and code without "HTTP 200", and one
  of the arguments (`invalid_arguments`, for example a `--supersedes` that names
  no finding) exits 2, as a usage error.
- **Removals.** Piped, `projects members rm` and `labels members rm` print
  `ID<TAB>removed=true|false` on stdout as `members rm` does. `labels members
  rm` and `labels projects rm` take `--yes` and, without a terminal, need it.
- **Box parity in the stdio MCP server.** A result whose coverage names
  `next_offset` or `next_cursor` reports `has_more: true` (as the hosted server
  does). The server instructions name the `skills` tool only where the
  installation lists it. `conversations_search` and `import_conversation` take a
  project name as well as an id, and `import_conversation`'s refusal for an
  import that keeps nothing asks for its own `summary`, not API fields it
  lacks.
- **Membership roles.** `beakr projects members add` sends no role unless
  `--role` is given, so re-adding a member keeps their role (the server makes
  someone new a member). Refusing to demote or remove the last owner
  (`409 last_owner`, exit 5) says to make another member an owner first.
  `--role` takes the API's roles (`owner`, `admin`, `member`, `viewer`) and
  refuses any other before sending; its help named `editor`, which the API
  does not have.
- **The CLI a self-hosted installation bundles.** `beakr version`, `beakr
  update` and the MCP tools `beakr_version` and `update_beakr` no longer say
  "Latest release: unknown (PyPI could not be checked)" there. When the server
  says it is self-hosted (`deployment: "self_hosted"` on `GET /v1/auth/config`)
  and the copy was not installed with uv or pipx, they say it is bundled with
  the installation and is upgraded with it (`install-beakr.py --version <new
  version> upgrade`); `beakr version --json` reports `bundled_with_box: true`.
  Otherwise, with `BEAKR_NO_UPDATE_CHECK` set (a server that sends no
  `deployment`, such as a 0.1.8 box, is unknown), they say "Update checks are
  off (BEAKR_NO_UPDATE_CHECK is set)." (`update_check: "off"`) instead of a PyPI
  line.
  On a self-hosted server, `beakr update` and `update_beakr` with the check off
  name the installation's upgrade instead of "Unset it to look for a newer
  release".
  The server is asked (`GET /v1/auth/config`) only with `BEAKR_NO_UPDATE_CHECK`
  set, and once per command: a hosted install never pays for the request.
- **Areas named by the SDK.** The CLI is pinned to a `beakr-sdk` whose
  `NotProvidedError` names the area a method was after (`members.list` refused
  at its active-organization lookup: "organization members"), and uses that
  area for a lookup refusal when no command names one; every other refusal
  keeps the CLI's own, more precise name (`beakr org audit`: "the organization
  audit log").
- **`--accept` reports the accepted proposal.** `kb propose ... --accept --yes`
  prints the status after the accept (`status=accepted`), not the create's
  `pending`.
- **`beakr-sdk` with `NotProvidedError`.** The CLI is pinned to a `beakr-sdk`
  that raises `NotProvidedError` (a `NotFoundError`) for a route the
  installation lacks, redacts credentials from its errors, sends no role from
  `projects.add_member` unless one is given, keeps `filed_by` on source records
  and counts an upload batch's duplicates apart from its failures; the CLI
  names the area from `NotProvidedError` as before.
- **Cite a conversation in a card row.** `kb add-fact`, `kb add-connection` and
  `kb add-finding` take `--cite-conversation LABEL --excerpt TEXT` (and
  `--source-title`): the row cites `{{conversation:LABEL}}`, declared as an
  inline conversation citation with the words cited, as the MCP tools do.
  `--evidence` is optional with it. `kb rows --to` is described as what it
  returns: the rows pointing at the page.
- **Conversations.** `beakr conversations show` labels a turn the agent host
  wrote `system:` (and an agent's prompt to a subagent `agent:`), not `user:`.
  `conversations import --file` sends `--summary` and `--compound`, and a
  refused import that would keep nothing names those flags and `--full-text`.
- **`kb propose create` takes the page as sections.** `--sections` is the page,
  `[{title, body, citations?}]`, staged through `POST /v1/knowledge/wiki/write`
  `new`: Beakr writes the section markers and ids, and a refusal is the
  engine's, printed once. The door's reply is printed (on stderr when piped):
  auto-approve applying the proposal, citations still owed, a page with a
  matching title, the page type used. Under auto-approve no accept is
  suggested, and `--accept` on a proposal the worker already applied succeeds.
  `--parent` is resolved first: a title that names no page exits 4 with the
  closest titles, as before. With `--content` and one `--sections` entry that
  has no body, the content is that section's body. `--content` alone is staged
  as before. A `--sections` entry without an id is reported once, not again as
  "inline citations missing from sections", and a citation's `stance` may be
  written `supports`, `qualify` or `contradict`.
- **`api knowledge run-wiki-write`.** The project is `-P`/`--project` as well
  as `--scope` (and `-P`/`--project` set an operation's `project_id` across
  `beakr api`, taking a project name or slug as every project option does). `--help` lists each action's fields (`flag`: page, concern,
  reason, details?), and a write that staged a proposal names it on stderr
  (`Proposal: <id>`) after the JSON.
- **`kb rows`.** `--attribute` without `--match` answers the field with exactly
  that name when one has it, and the wider default match only when none does,
  saying so on stderr (`--attribute Enrollment` no longer adds "Enrollment
  target rationale").
  `--view conflicts` lists one card stating different values for a field at
  the same When; `--view fields` and `groups` are the door's other views.
- **`scope` on `wiki_stats`, `wiki_graph` and `documents` (stdio MCP).** These
  tools take the project as `project`; `scope`, as the Knowledge tools name it,
  was dropped and the answer covered every project. It is read as `project`,
  as the hosted server's repair does, and the two given with different values
  are refused.
- **Sources lists name what each source is.** A `kb cat` and the stdio MCP
  server's Knowledge results list the cited documents, conversations and
  notes before the Knowledge pages, count each kind (`1 document, 3
  conversations, 8 Knowledge pages`) and label a conversation or note line
  (`- conversation: ...`), with its excerpt when the server sends one, as the
  hosted server does.
- **Work that waits for a person (agent review).** A refusal with
  `person_review_required` (a project that requires a person to accept
  proposals, commit Knowledge or approve an agent's upload, and a key that is
  not one) exits 6, a new exit code, with its own hint: a person does it in the
  web app, or with a key they created with `proposals:accept`. It applies to
  `kb proposals accept`, `kb propose ... --accept`, the Knowledge write
  commands and `files approve`; `--json` names the code.
- **`beakr files approve FILE_ID`.** Compiles a file an agent's key uploaded
  that waits for a person (`POST /v1/artifacts/{artifact_id}/knowledge/approve`);
  a file not waiting exits 5 with a hint. `files ls` and `files show` show each
  file's Knowledge status (`knowledge=` piped) and, on stderr, which files wait
  and the command that approves one.
- **`beakr kb agent-review show|set`.** `show [-P PROJECT]` prints the agent
  review policy in force and whether the organization or the project sets each
  field; `set --proposals|--uploads|--capture-auto-approve on|off|unset`
  changes the organization's policy, or with `-P` a project's own, and
  `set -P PROJECT --follow-org` drops a project's policy. A credential that may
  not change it (`session_required`) exits 6, naming the `proposals:accept` key
  a person can create. Exit 6 keys on the SDK's `PersonReviewRequiredError`.
  `files approve` is now in the published command tree (it was only in the
  full one).
- **`beakr-sdk` for agent review.** The CLI is pinned to a `beakr-sdk` with
  `files.approve_knowledge`, `knowledge.agent_review` and the typed
  `PersonReviewRequiredError` and `SessionRequiredError`.
- **Auto-approve from the outcome.** `kb propose create` reads
  `outcome.auto_approve` to tell whether the owner's auto-approve applies the
  proposal, and the reply's text only from a server that does not send it.
- **`kb entities` piped.** The count per type (`Types: organization 6  person
  4`) is printed on stderr, as it was on a terminal; stdout stays one line per
  page.

## Unreleased

- `beakr kb query '<json>'` (where enabled for the organization; also `-` for
  stdin or `--file PATH`): structured filters, joins, groups and aggregates over
  the rows of every map card, for what `kb rows` cannot express. The query is a
  JSON spec, never SQL; the reply gives the total, one window, the query in
  plain words and a cursor when more rows follow. The stdio MCP server's guide
  lists it.
- `beakr kb rows` takes `--match` (`exact`, `similar` or `meaning`: how
  `--attribute` finds a field), and its help names what each row carries
  (entity, entity_type, table, field, value, When, sources). The bundled skill
  and the README teach the four ways to read Knowledge (file system, graph,
  database, meaning) and how to combine them.
- `beakr kb rows` takes `--as-of` (each card's value on a date), `--to`,
  `--connected-to` (only cards linked to a page, either way) and `--group-by`,
  and `--order-by amount` or `date` for typed sorts. The MCP `knowledge_base`
  guide says `rows` is a database over every card to use first for every, how
  many, latest, largest and as-of questions.
- `beakr documents search QUERY` (and the MCP `documents` tool's `search`
  command) finds passages of the original documents by meaning, grouped by
  document, each with a source_ref; `--limit`, `--offset`, `--passages`,
  `--path`, `--glob`, `--type` and `--project` (an id or name) narrow it.
- `beakr files download` takes any reference a read hands out (a source
  record's source_ref, a version id, a path) as well as a file id, and signs
  the download in one request. The MCP `documents` tool passes a search's
  `results` through.
- `beakr research` and `beakr kb research` take `--quick`, and the MCP
  `research` tool takes `quick`: a short cited answer within 15 seconds from
  one search of Knowledge and uploaded files, without connected services.
- `beakr api` and the MCP `knowledge_base` read accept `rows` with `view`
  `groups` and a `page_type`: that card type's field names that likely mean
  one field, grouped, with counts and example values.
- The bundled `beakr` skill teaches the three ways into Knowledge (walk the
  graph, query `rows` as one database, read the text), what an empty `rows`
  reply means, and when to propose a fact, connection or finding.
- The MCP server no longer forwards a timeline cursor when it had to cut the
  timeline's text: following it skipped the events the cut dropped. It asks for
  the same window again with a smaller limit instead.
- Preserve API request IDs in MCP error results and readable API error messages,
  including gateway responses that provide only `X-Request-ID`. This makes a
  failed call traceable without retrying it solely to obtain diagnostics.

## Unreleased

- `beakr research` and `beakr kb research` take `--quick`, and the MCP
  `research` tool takes `quick`: a short cited answer within 15 seconds from
  one search of Knowledge and uploaded files, without connected services.
- `beakr api` and the MCP `knowledge_base` read accept `rows` with `view`
  `groups` and a `page_type`: that card type's field names that likely mean
  one field, grouped, with counts and example values.
- The bundled `beakr` skill teaches the three ways into Knowledge (walk the
  graph, query `rows` as one database, read the text), what an empty `rows`
  reply means, and when to propose a fact, connection or finding.
- The MCP server no longer forwards a timeline cursor when it had to cut the
  timeline's text: following it skipped the events the cut dropped. It asks for
  the same window again with a smaller limit instead.
- Preserve API request IDs in MCP error results and readable API error messages,
  including gateway responses that provide only `X-Request-ID`. This makes a
  failed call traceable without retrying it solely to obtain diagnostics.
