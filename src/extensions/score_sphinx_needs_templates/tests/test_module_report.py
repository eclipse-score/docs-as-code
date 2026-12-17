# *******************************************************************************
# Copyright (c) 2026 Contributors to the Eclipse Foundation
#
# See the NOTICE file(s) distributed with this work for additional
# information regarding copyright ownership.
#
# This program and the accompanying materials are made available under the
# terms of the Apache License Version 2.0 which is available at
# https://www.apache.org/licenses/LICENSE-2.0
#
# SPDX-License-Identifier: Apache-2.0
# *******************************************************************************
"""Tests for the content of module verification reports and its JSON export."""

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import score_sphinx_needs_templates as templates
from score_pytest.attribute_plugin import add_test_properties
from score_sphinx_needs_templates import report_charts
from score_sphinx_needs_templates.module_report import ModuleReport


class FakeLink(str):
    """Link-shaped test double: the link text is the string itself."""

    def to_link_string(self) -> str:
        return str(self)


class FakeNeed(dict[str, Any]):
    """Need-shaped test double; links are read from the Need's own fields."""

    def __init__(self, need_id: str, need_type: str, **fields: Any):
        super().__init__(id=need_id, type=need_type, title=need_id, **fields)

    def get_links(self, link_name: str, *, as_str: bool) -> list[FakeLink]:
        del as_str
        links: list[str] = self.get(link_name) or []
        return [FakeLink(link) for link in links]

    def get_backlinks(self, link_name: str, *, as_str: bool) -> list[FakeLink]:
        del link_name, as_str
        return []


@pytest.fixture
def needs(monkeypatch: pytest.MonkeyPatch) -> dict[str, FakeNeed]:
    """A module with two components; only one has a requirement in v1.0."""
    items = [
        FakeNeed(
            "mod_vrep__m",
            "mod_ver_report",
            belongs_to=["comp__a", "mod__m[version==1]"],
        ),
        FakeNeed("mod__m", "mod", includes=["comp__a", "comp__b", "comp__a"]),
        FakeNeed("comp__a", "comp"),
        FakeNeed("comp__b", "comp"),
        FakeNeed("feat_req__old", "feat_req", valid_from="v1.0"),
        FakeNeed("feat_req__new", "feat_req", valid_from="v2.0"),
        FakeNeed(
            "comp_req__a_old",
            "comp_req",
            satisfied_by=["comp__a[version==1]"],
            derived_from=["feat_req__old"],
        ),
        FakeNeed(
            "comp_req__a_new",
            "comp_req",
            satisfied_by=["comp__a"],
            derived_from=["feat_req__new"],
        ),
        FakeNeed(
            "comp_req__b_new",
            "comp_req",
            satisfied_by=["comp__b"],
            derived_from=["feat_req__new"],
        ),
        FakeNeed("comp_arc_sta__a", "comp_arc_sta", belongs_to=["comp__a"]),
        # Belongs to the component, but is not an architecture element.
        FakeNeed("doc__inspection", "document", belongs_to=["comp__a"]),
    ]
    by_id = {str(need["id"]): need for need in items}
    monkeypatch.setattr(templates, "_get_available_needs", lambda: by_id)
    return by_id


def _module_report(report_id: str, version: str | None) -> ModuleReport:
    """Select a report's content like the template does."""
    return templates._module_report(report_id, version)  # pyright: ignore[reportPrivateUsage]


def _selected(report: ModuleReport) -> dict[str, list[str]]:
    """The IDs of the selected Needs by component ID."""
    return {
        c.need["id"]: [n["id"] for n in c.requirements + c.architecture]
        for c in report.components
    }


@pytest.mark.usefixtures("needs")
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="equivalence-classes",
)
def test_module_report_without_version_lists_every_component_once() -> None:
    """An empty version means the report is not limited to a version."""
    # Given a module that includes ``comp__a`` twice (see ``needs``)
    # When its report has no version
    report = _module_report("mod_vrep__m", "")

    # Then all Needs are listed, and no component is repeated
    assert (report.module_id, report.version) == ("mod__m", None)
    assert _selected(report) == {
        "comp__a": ["comp_req__a_old", "comp_req__a_new", "comp_arc_sta__a"],
        "comp__b": ["comp_req__b_new"],
    }


@pytest.mark.usefixtures("needs")
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="equivalence-classes",
)
def test_module_report_with_version_lists_only_requirements_in_scope() -> None:
    """Architecture elements have no version and therefore always stay listed."""
    # Given requirements from v1.0 and v2.0, those of ``comp__b`` only from v2.0
    # When the report applies to v1.0
    report = _module_report("mod_vrep__m", "v1.0")

    # Then newer requirements and the component without any other are left out
    assert _selected(report) == {"comp__a": ["comp_req__a_old", "comp_arc_sta__a"]}


@pytest.mark.usefixtures("needs")
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_module_report_without_link_derives_the_module_from_its_id() -> None:
    """A generic ``document`` may name its module only in its own ID."""
    # Given a report ID without any ``belongs_to`` link
    # When its content is selected
    report = _module_report("doc__m_verification_report", None)

    # Then the module named in the ID is used
    assert report.module_id == "mod__m"
    assert list(_selected(report)) == ["comp__a", "comp__b"]


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="equivalence-classes",
)
@pytest.mark.parametrize(
    ("tools", "expected"),
    [([{"name": "ClangTidy"}], ["comp__measured"]), ([], [])],
    ids=["with_sarif_report", "without_sarif_report"],
)
def test_static_analysis_leaves_out_needs_that_were_not_analysed(
    tmp_path: Path, tools: list[dict[str, str]], expected: list[str]
) -> None:
    """Zero findings of a Need that was not analysed must not look clean."""
    # Given a summary of one Need with source files and one without
    summary: dict[str, Any] = {
        "tools": tools,
        "static_analysis_summaries": [
            {"primary_need_id": "comp__measured", "files": {"total": 2}},
            {"primary_need_id": "comp__no_files", "files": {"total": 0}},
        ],
    }
    (tmp_path / "static_analysis_summary.json").write_text(json.dumps(summary))

    # When the summaries are read
    summaries = report_charts.read_static_analysis_summaries(
        SimpleNamespace(outdir=tmp_path)  # pyright: ignore[reportArgumentType]
    )

    # Then only Needs that a tool has analysed are listed
    assert list(summaries) == expected
