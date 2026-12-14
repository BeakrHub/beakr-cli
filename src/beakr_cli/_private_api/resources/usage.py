"""Trace, over an unlisted route.

(Usage moved to the documented contract: ``beakr usage`` calls ``GET /v1/usage``
through the SDK's ``request``.)

``trace`` answers how a page, output or run was made: inputs, runs, actors and
versions. ``trace.row`` answers it for one Knowledge value -- a single Facts,
Connections or Findings row of a card: its current cells, the sources it cites
with the version read, the commit and proposal that introduced and last changed
it (with who, ``via`` and the run), and its earlier values.

Example::

    page = beakr.trace.get("page", page_id)
    fact = beakr.trace.row(card_id, row="Temperature")
"""

from __future__ import annotations

from typing import Any, Literal

from beakr_sdk._resource import M
from beakr_sdk._typing import returns
from beakr_sdk.resources._base import Resource

from beakr_cli._private_api._generated import operations as ops

TraceKind = Literal["page", "output", "run"]
RowTable = Literal["facts", "connections", "findings"]


class Trace(Resource[M]):
    @returns(ops.build_trace_get_trace)
    def get(self, kind: TraceKind, item_id: str) -> Any:
        """``{kind, id, inputs, runs, actors, versions, ...}`` for a page, output or run."""
        return self._run(ops.build_trace_get_trace(kind, item_id))

    @returns(ops.build_trace_get_trace)
    def row(
        self,
        card_id: str,
        *,
        row: str | int,
        table: RowTable = "facts",
        value: str | None = None,
    ) -> Any:
        """How one card row (a Knowledge value) was made.

        ``row`` is the row's 1-based position in the card's ``table`` or its
        Attribute, Relation or Finding text; ``value`` narrows a text match.
        Returns ``{kind: "row", value, row, inputs, introduced_by,
        last_changed_by, history, runs, actors, ...}``.
        """
        return self._run(
            ops.build_trace_get_trace("row", card_id, table=table, row=str(row), value=value)
        )
