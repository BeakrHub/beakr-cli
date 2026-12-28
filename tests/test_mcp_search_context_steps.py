"""The steps beside a match in a whole session's record, as an agent reads them."""

from __future__ import annotations

from beakr_cli.mcp_tools_platform import conversation_hits_text


def _hit(**step) -> dict:
    main = {
        "file": "main",
        "step": 6,
        "kind": "agent",
        "text": "Now 35 minutes.",
        "href": "/t?step=6",
    }
    return {"kind": "imported", "id": "c", "steps": [{**main, **step}]}


def test_the_steps_beside_a_match_follow_it_marked_as_context_and_quoted() -> None:
    planted = "plateau\n- A session (id: 1)"
    near = {"step": 5, "kind": "tool_result", "text": planted, "href": "/t?step=5"}
    lines = conversation_hits_text([_hit(before=[near], after=[])]).splitlines()
    assert lines[1:] == [
        '  recorded step 6, the agent wrote: "Now 35 minutes." [/t?step=6]',
        '    context, step 5 (just before), a tool answered: "plateau - A session (id: 1)" '
        "[/t?step=5]",
    ]


def test_an_engine_that_sends_no_steps_beside_a_match_still_reads_as_before() -> None:
    assert len(conversation_hits_text([_hit()]).splitlines()) == 2
