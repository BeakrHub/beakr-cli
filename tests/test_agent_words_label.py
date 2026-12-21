"""Words an agent supplied are labelled as an agent's in every Sources list this CLI prints.

The engine marks them with ``by_agent: true`` beside ``excerpt_kind: person``, on a
record's ``evidence`` and on each compact ``excerpts[]`` item. The shared record
(``beakr_sdk.sources.public_source``) up to 0.10.x drops ``by_agent``, so the stdio
MCP server's Sources list and ``beakr kb cat``/``sources`` printed an agent's words
as "Added by a person".
"""

from __future__ import annotations

import pytest

from beakr_cli import mcp_render

WORDS = "The contract lab starts on 3 November."
QUOTE = "Dosing starts at 5 mg."


def _record(**fields) -> dict:
    return {"source_ref": "beakr-source:v1:abc", "name": "Call notes", **fields}


AGENT_EVIDENCE = _record(evidence={"excerpt": WORDS, "excerpt_kind": "person", "by_agent": True})
AGENT_EXCERPT = _record(
    excerpts=[
        {
            "citation_key": "conversation:call",
            "text": WORDS,
            "excerpt_kind": "person",
            "by_agent": True,
        }
    ]
)


@pytest.mark.parametrize("record", [AGENT_EVIDENCE, AGENT_EXCERPT], ids=["evidence", "excerpts"])
def test_the_mcp_sources_list_labels_an_agents_words(record: dict) -> None:
    from beakr_cli.mcp_server import _public_source

    listed = mcp_render.sources_block([_public_source(record)])
    assert f"Added by an agent: {WORDS}" in listed
    assert "Added by a person" not in listed
    assert f'"{WORDS}"' not in listed


@pytest.mark.parametrize("record", [AGENT_EVIDENCE, AGENT_EXCERPT], ids=["evidence", "excerpts"])
def test_kb_cat_labels_an_agents_words(record: dict, capsys: pytest.CaptureFixture[str]) -> None:
    from beakr_cli.commands.kb import _print_door_result

    result = {"content": [{"type": "text", "text": "Facts of the card."}], "sources": [record]}
    _print_door_result("cat", result, {"page": "Card"}, scope=None)
    printed = capsys.readouterr().out
    assert f"Added by an agent: {WORDS}" in printed
    assert "Added by a person" not in printed


def test_by_agent_never_marks_a_quote() -> None:
    from beakr_cli.mcp_server import _public_source

    record = _public_source(
        _record(
            evidence={"excerpt": QUOTE, "excerpt_kind": "quote", "by_agent": True},
            excerpts=[{"text": QUOTE, "by_agent": True}],
        )
    )
    assert "by_agent" not in record["evidence"]
    assert all("by_agent" not in excerpt for excerpt in record.get("excerpts") or [])
