"""beakr mcp tells an agent which argument names a project, and how to choose one.

Octant (30 Nov 2026): agents asked about a program by its common name called
research with no project and left Beakr. The instructions said to "omit scope
to read everything", research's `project` had no description, and its docstring
said "scope", an argument research does not list.
"""

from __future__ import annotations


def test_researchs_project_argument_is_described():
    from beakr_cli.mcp_server import mcp

    tool = mcp._tool_manager.get_tool("research")
    described = tool.parameters["properties"]["project"].get("description", "")
    assert "list_projects" in described and "description" in described
    assert "Left out, research covers every project you can read" in described


def test_the_instructions_name_each_tools_argument_and_how_to_choose_a_project():
    from beakr_cli.mcp_server import instructions

    text = instructions()
    assert "knowledge_base takes it as 'scope'" in text
    assert "research, documents and read_file take it as 'project'" in text
    assert "call list_projects first" in text
    assert "Pick the project whose description names the subject" in text
    assert "omit it to read everything" not in text


def test_researchs_docstring_names_its_own_argument():
    from beakr_cli.mcp_server import research

    doc = research.__doc__ or ""
    assert "and scope when delegating" not in doc
    assert "pass the project whose" in doc and "``project``" in doc
