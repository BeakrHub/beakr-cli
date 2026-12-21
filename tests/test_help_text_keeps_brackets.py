"""Every command's help prints the square brackets its text holds.

ROOT CAUSE (sandbox QA, 20 Dec 2026): Typer renders help through Rich markup,
which reads ``[cut: ...]`` as a style tag and drops it, so ``beakr kb search
--help`` said "A line marked  names the command that opens it": the one marker
the paragraph explains was missing. A bracket meant literally is written ``\\[``.
"""

from __future__ import annotations

import click
import typer
from rich.markup import render
from typer.testing import CliRunner

from beakr_cli.main import app


def _commands(command: click.Command, path: tuple[str, ...]):
    yield path, command
    if isinstance(command, click.Group):
        for name, sub in command.commands.items():
            yield from _commands(sub, (*path, name))


def test_no_help_text_loses_a_bracket_to_rich_markup() -> None:
    lost = []
    for path, command in _commands(typer.main.get_command(app), ("beakr",)):
        texts = [command.help or ""] + [getattr(p, "help", None) or "" for p in command.params]
        for text in texts:
            if render(text).plain.count("[") != text.replace("\\[", "[").count("["):
                lost.append(" ".join(path))
    assert lost == []


def test_kb_search_help_names_the_cut_marker() -> None:
    result = CliRunner().invoke(app, ["kb", "search", "--help"], terminal_width=200)

    assert result.exit_code == 0
    assert "A line marked [cut: ...] names the command" in result.output
