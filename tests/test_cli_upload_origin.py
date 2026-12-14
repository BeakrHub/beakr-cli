"""``beakr upload --origin-url --origin-title``: the record an uploaded file was made from.

Octant R3: their jobs push records into Beakr and want each citation of an
uploaded copy to link the original record in their system. The engine
(beakr-engine#3660) takes ``origin_url`` and ``origin_title`` on
``POST /v1/uploads/{id}/complete``; these tests pin what the CLI sends with the
locked beakr-sdk (which sends neither) and how the answers read.
"""

from __future__ import annotations

import pytest
import respx
from typer.testing import CliRunner

from beakr_cli.main import app
from tests.test_cli_files import _completions
from tests.upload_routes import mock_resumable_uploads

API = "https://api.test"
LIMS = "https://lims.example.com/batches/42"
runner = CliRunner()


@pytest.fixture(autouse=True)
def authenticated(monkeypatch):
    monkeypatch.setenv("BEAKR_API_URL", API)
    monkeypatch.setenv("BEAKR_API_KEY", "bk_live_test")


@respx.mock
def test_the_link_reaches_the_completion_of_one_file(tmp_path):
    routes = mock_resumable_uploads(API)
    bodies = _completions(routes)
    row = tmp_path / "batch-42.json"
    row.write_text("{}")
    result = runner.invoke(
        app,
        ["upload", str(row), "-P", "p1", "--origin-url", LIMS, "--origin-title", " Batch  42 "],
    )
    plain = runner.invoke(app, ["upload", str(row), "-P", "p1"])
    assert result.exit_code == 0, result.output
    assert plain.exit_code == 0, plain.output
    assert {key: bodies[0][key] for key in ("origin_url", "origin_title")} == {
        "origin_url": LIMS,
        "origin_title": "Batch 42",
    }
    assert "origin_url" not in bodies[1] and "origin_title" not in bodies[1]


@pytest.mark.parametrize(
    ("argv", "said"),
    [
        (["--origin-url", "javascript:alert(1)"], "--origin-url must be an http or https link"),
        (["--origin-url", "ftp://lims.example.com/b/1"], "--origin-url must be an http or https"),
        (["--origin-url", "https://u:p@lims.example.com/x"], "--origin-url must be an http"),
        (["--origin-title", "Batch 42"], "--origin-title needs --origin-url"),
        (["--origin-url", LIMS, "--origin-title", "x" * 301], "at most 300 characters"),
        (["--origin-url", LIMS, "--origin-title", "Batch\u200b42"], "invisible characters"),
        (["--origin-url", "https://lims.example.com/\u202ex"], "--origin-url must be an http"),
        (["--origin-url", "https://evil.example\\.lims.example.com/x"], "--origin-url must be"),
        (["--origin-url", "  "], "--origin-url is empty"),
    ],
    ids=[
        "javascript",
        "ftp",
        "userinfo",
        "title-alone",
        "long-title",
        "invisible-title",
        "bidi-url",
        "backslash-url",
        "blank-url",
    ],
)
@respx.mock(assert_all_called=False)
def test_a_bad_origin_is_refused_before_anything_is_sent(tmp_path, argv, said):
    routes = mock_resumable_uploads(API)
    row = tmp_path / "batch-42.json"
    row.write_text("{}")
    result = runner.invoke(app, ["upload", str(row), "-P", "p1", *argv])
    assert result.exit_code == 2, result.output
    assert said in " ".join(result.output.replace("│", " ").split())
    assert not routes["create"].called and not routes["complete"].called


@respx.mock(assert_all_called=False)
def test_one_link_goes_with_one_file_only(tmp_path):
    routes = mock_resumable_uploads(API)
    first, second = tmp_path / "a.json", tmp_path / "b.json"
    first.write_text("{}")
    second.write_text("{}")
    folder = tmp_path / "rows"
    folder.mkdir()
    (folder / "c.json").write_text("{}")
    for paths in ([str(first), str(second)], [str(folder)]):
        result = runner.invoke(app, ["upload", *paths, "-P", "p1", "--origin-url", LIMS])
        assert result.exit_code == 2, result.output
        assert "--origin-url names one record" in " ".join(result.output.split())
    assert not routes["create"].called


ARTIFACT = {
    "id": "a1",
    "title": "batch-42.json",
    "authors": [],
    "authored_by": None,
    "authored_at": None,
    "origin_url": LIMS,
    "origin_title": "Batch 42",
}


@respx.mock
def test_files_show_names_the_original_record(monkeypatch):
    route = respx.get(f"{API}/v1/artifacts/a1").respond(200, json=ARTIFACT)
    piped = runner.invoke(app, ["files", "show", "a1"])
    assert piped.exit_code == 0, piped.output
    assert piped.stdout.splitlines() == [
        f"a1\tbatch-42.json\torigin_url={LIMS}\torigin_title=Batch 42"
    ]
    monkeypatch.setattr("beakr_cli.output.is_piped", lambda: False)
    shown = runner.invoke(app, ["files", "show", "a1"])
    assert shown.exit_code == 0, shown.output
    assert f"Origin:    {LIMS}" in shown.output
    assert "Record:    Batch 42" in shown.output
    route.respond(200, json={**ARTIFACT, "origin_url": None, "origin_title": None})
    monkeypatch.setattr("beakr_cli.output.is_piped", lambda: True)
    bare = runner.invoke(app, ["files", "show", "a1"])
    assert bare.stdout.splitlines() == ["a1\tbatch-42.json"]


def test_the_stdio_server_keeps_the_original_record_as_a_link_only():
    """As the hosted ``formatting.public_source`` keeps it (engine #3660)."""
    from beakr_cli import mcp_server

    item = mcp_server._public_source(
        {
            "source_ref": "file:a1",
            "title": "batch-42.json",
            "origin": "upload",
            "origin_record": {"url": LIMS, "title": "Batch 42"},
        }
    )
    assert item["origin_record"] == {"url": LIMS, "title": "Batch 42"}
    for bad in ({"url": "javascript:alert(1)"}, {"url": "/x"}, {"title": "t"}, "upload"):
        bare = mcp_server._public_source({"source_ref": "file:a1", "origin_record": bad})
        assert "origin_record" not in bare
