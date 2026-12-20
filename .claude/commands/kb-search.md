Search the Beakr knowledge base for information about: $ARGUMENTS

Follow this procedure:

1. **Discover scope.** If the user mentioned a specific project, call `list_projects` and pass that project's name or ID as `scope`. Otherwise search everything the user can see (omit `scope`).

2. **Search broadly.** Run `knowledge_base` with command `search` and `arguments: {"queries": [...]}`: every need, in plain words, in one call. Each line is one fact or finding with its card, date and source. For exact names, IDs, or phrases, also run command `grep` with `{"query": ...}`.

3. **Read the top hits.** Open the lines you will rely on by their addresses: command `cat` with `{"row": "2ea42e2f:9c41d07be2, 7c01aa9e:b51e88a0f3"}` returns those rows whole, with their evidence. Read a section (`{"page": ..., "section_id": ...}`) or the whole page only when you need what is around them.

4. **Follow links.** If the pages contain `[[links]]` to other relevant pages, read those too. Use command `links` with `{"page": ...}` to find pages that reference a key page.

5. **Check provenance if needed.** If the user needs to know where information came from, use command `sources` or `provenance` with `{"page": ...}`.

6. **Synthesize and cite.** Present findings with page titles so the user can navigate to them. Quote specific sections when relevant. Note any contradictions found in provenance (stance: contradicts/qualifies) and any excerpt marked (paraphrase) or (unverified).

Do NOT just return search results -- read the actual pages and answer the question.
