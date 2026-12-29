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
"""Tests for the content of module verification reports."""

from typing import Any, cast

import pytest
from score_pytest.attribute_plugin import add_test_properties

import score_sphinx_needs_templates as templates
from score_sphinx_needs_templates.module_report import ModuleReport
from score_sphinx_needs_templates.requirements_statistics import RequirementStatistics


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


def _module_report(report_id: str) -> ModuleReport:
    """Select a report's content like the template does."""
    return templates._module_report(report_id)  # pyright: ignore[reportPrivateUsage]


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
    report = _module_report("mod_vrep__m")

    # Then all Needs are listed, and no component is repeated
    assert (report.module_id, report.version) == ("mod__m", None)
    assert _selected(report) == {
        "comp__a": ["comp_req__a_old", "comp_req__a_new", "comp_arc_sta__a"],
        "comp__b": ["comp_req__b_new"],
    }


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="equivalence-classes",
)
def test_module_report_with_version_lists_only_requirements_in_scope(
    needs: dict[str, FakeNeed],
) -> None:
    """Architecture elements have no version and therefore always stay listed."""
    # Given requirements from v1.0 and v2.0, those of ``comp__b`` only from v2.0,
    # and a report that applies to v1.0
    needs["mod_vrep__m"]["applies_to_module_version"] = "v1.0"

    # When its content is selected
    report = _module_report("mod_vrep__m")

    # Then newer requirements and the component without any other are left out
    assert _selected(report) == {"comp__a": ["comp_req__a_old", "comp_arc_sta__a"]}


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_module_report_takes_the_version_only_from_the_report_need(
    needs: dict[str, FakeNeed],
) -> None:
    """Templates call ``module_report`` with or without a version and get the same report.

    Only the collected report Need knows a version that ``needextend`` sets,
    so a version passed by an older template is ignored. The calls go through
    the callable registered in ``needs_render_context``, which is what the
    templates see.
    """
    # Given a collected report Need that applies to v1.0
    needs["mod_vrep__m"]["applies_to_module_version"] = "v1.0"
    module_report = templates._module_report_callable  # pyright: ignore[reportPrivateUsage]

    # When templates pass no version, or a different one by position or by name
    reports = [
        module_report("mod_vrep__m"),
        module_report("mod_vrep__m", "v2.0"),
        module_report("mod_vrep__m", version="v2.0"),
    ]

    # Then the version of the Need limits each report
    for report in reports:
        assert report.version == "v1.0"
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
    report = _module_report("doc__m_verification_report")

    # Then the module named in the ID is used
    assert report.module_id == "mod__m"
    assert list(_selected(report)) == ["comp__a", "comp__b"]


@pytest.fixture
def covered_features(monkeypatch: pytest.MonkeyPatch) -> dict[str, FakeNeed]:
    """Reports of one module that cover features, a component or nothing."""
    items = [
        FakeNeed(
            "mod_vrep__features",
            "mod_ver_report",
            belongs_to=["mod__m"],
            covers=["feat__one", "feat__two[version==1]"],
        ),
        FakeNeed(
            "mod_vrep__component",
            "mod_ver_report",
            belongs_to=["mod__m"],
            covers=["comp__a"],
        ),
        FakeNeed("mod_vrep__plain", "mod_ver_report", belongs_to=["mod__m"]),
        FakeNeed("mod__m", "mod", includes=["comp__a"]),
        FakeNeed("comp__a", "comp"),
        FakeNeed("feat__one", "feat"),
        FakeNeed("feat__two", "feat"),
        FakeNeed("feat__other", "feat"),
        FakeNeed(
            "feat_req__one_old",
            "feat_req",
            satisfied_by=["feat__one"],
            valid_from="v1.0",
        ),
        FakeNeed(
            "feat_req__one_new",
            "feat_req",
            satisfied_by=["feat__one"],
            valid_from="v2.0",
        ),
        FakeNeed(
            "feat_req__shared",
            "feat_req",
            satisfied_by=["feat__one", "feat__two[version==1]"],
            valid_from="v1.0",
        ),
        FakeNeed(
            "feat_req__two",
            "feat_req",
            satisfied_by=["feat__two"],
            valid_from="v1.0",
        ),
        FakeNeed(
            "feat_req__other",
            "feat_req",
            satisfied_by=["feat__other"],
            valid_from="v1.0",
        ),
        FakeNeed(
            "feat_req__of_comp",
            "feat_req",
            satisfied_by=["comp__a"],
            valid_from="v1.0",
        ),
        # A covered feature satisfies it, but it is no feature requirement.
        FakeNeed(
            "comp_req__of_feature",
            "comp_req",
            satisfied_by=["feat__one"],
            derived_from=["feat_req__one_old"],
        ),
    ]
    by_id = {str(need["id"]): need for need in items}
    monkeypatch.setattr(templates, "_get_available_needs", lambda: by_id)
    return by_id


def _feature_requirements(report: ModuleReport) -> list[str]:
    """The IDs of the report's feature requirements, sorted."""
    return sorted(str(need["id"]) for need in report.feature_requirements)


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
@pytest.mark.parametrize(
    ("report_id", "version", "expected"),
    [
        (
            "mod_vrep__features",
            None,
            [
                "feat_req__one_new",
                "feat_req__one_old",
                "feat_req__shared",
                "feat_req__two",
            ],
        ),
        (
            "mod_vrep__features",
            "v1.0",
            ["feat_req__one_old", "feat_req__shared", "feat_req__two"],
        ),
        ("mod_vrep__component", None, []),
        ("mod_vrep__plain", None, []),
    ],
    ids=["covered_features", "with_version", "covers_a_component", "covers_nothing"],
)
def test_module_report_lists_the_requirements_of_the_covered_features(
    covered_features: dict[str, FakeNeed],
    report_id: str,
    version: str | None,
    expected: list[str],
) -> None:
    """The report lists each feature requirement of its covered features once, in its version."""
    # Given a report that applies to ``version`` (see ``covered_features``)
    covered_features[report_id]["applies_to_module_version"] = version

    # When its content is selected
    report = _module_report(report_id)

    # Then it lists the requirements of the features it covers
    assert _feature_requirements(report) == expected


def _statistics_of_report(report_id: str) -> RequirementStatistics | None:
    """Call the private ``_statistics_of_report`` of the extension."""
    return cast(
        RequirementStatistics | None,
        templates._statistics_of_report(report_id),  # pyright: ignore[reportPrivateUsage]
    )


def _document_report(monkeypatch: pytest.MonkeyPatch, post_template: str) -> None:
    """Make a ``document`` Need of ``mod__m`` with ``post_template``."""
    items = [
        FakeNeed(
            "doc__m_report",
            "document",
            belongs_to=["mod__m"],
            post_template=post_template,
        ),
        FakeNeed("mod__m", "mod", includes=["comp__a"]),
        FakeNeed("comp__a", "comp"),
        FakeNeed("comp_req__a", "comp_req", satisfied_by=["comp__a"]),
    ]
    by_id = {str(need["id"]): need for need in items}
    monkeypatch.setattr(templates, "_get_available_needs", lambda: by_id)


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
@pytest.mark.parametrize(
    ("post_template", "expected"),
    [
        ("module_verification_report", ["comp_req__a"]),
        ("platform_verification_report", None),
    ],
    ids=["module_report_template", "another_template"],
)
def test_statistics_of_a_document_report_follow_its_template(
    monkeypatch: pytest.MonkeyPatch, post_template: str, expected: list[str] | None
) -> None:
    """A ``document`` has statistics only with the module verification report template."""
    # Given a ``document`` report with ``post_template``
    _document_report(monkeypatch, post_template)

    # When its statistics are requested
    statistics = _statistics_of_report("doc__m_report")

    # Then only the module verification report template gives rows
    rows = None if statistics is None else [row.need["id"] for row in statistics.rows]
    assert rows == expected
