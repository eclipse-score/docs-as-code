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

from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import MagicMock

import pytest
from score_pytest.attribute_plugin import add_test_properties
from sphinx.environment import BuildEnvironment
from sphinx_needs.data import SphinxNeedsData
from sphinx_needs.need_item import NeedItem, NeedItemSourceExternal
from sphinx_needs.views import NeedsView

import score_metrics.traceability_metrics as metrics
from score_metamodel import ScoreNeedType, register_score_need_types
from score_metamodel.tests import need as make_need
from score_metamodel.yaml_parser import load_metamodel_data


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
def test_get_need_types_by_tags_returns_matching_directives_only() -> None:
    """Return directives for need types sharing at least one selected tag."""
    needs: list[ScoreNeedType] = [
        {
            "title": "Test Type 1",
            "prefix": "TR",
            "tags": ["requirement"],
            "parts": 1,
            "directive": "tool_req",
            "mandatory_options": {
                "id": "^tool_req__.*$",
                "some_required_option": "^some_value__.*$",
            },
            "optional_options": {},
            "mandatory_links": {},
            "mandatory_links_str": {},
            "optional_links": {},
            "optional_links_str": {},
        },
        {
            "title": "Test Type Verification",
            "prefix": "TRV",
            "tags": ["verification"],
            "parts": 1,
            "directive": "tool_req_ver",
            "mandatory_options": {
                "id": "^tool_req__.*$",
                "some_required_option": "^some_value__.*$",
            },
            "optional_options": {},
            "mandatory_links": {},
            "mandatory_links_str": {},
            "optional_links": {},
            "optional_links_str": {},
        },
        {
            "title": "Test Type Extra",
            "prefix": "TRE",
            "tags": ["extra"],
            "parts": 1,
            "directive": "tool_req_ext",
            "mandatory_options": {
                "id": "^tool_req__.*$",
                "some_required_option": "^some_value__.*$",
            },
            "optional_options": {},
            "mandatory_links": {},
            "mandatory_links_str": {},
            "optional_links": {},
            "optional_links_str": {},
        },
    ]
    result = metrics.get_need_types_by_tags(needs, {"verification", "requirement"})
    assert result == ["tool_req", "tool_req_ver"]


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
def test_get_need_types_by_tags_returns_empty_on_non_match() -> None:
    """Test if function correctly returns empty list if none of the things match"""
    needs: list[ScoreNeedType] = [
        {
            "title": "Test Type 1",
            "prefix": "TR",
            "tags": ["requirement"],
            "parts": 1,
            "directive": "tool_req",
            "mandatory_options": {
                "id": "^tool_req__.*$",
                "some_required_option": "^some_value__.*$",
            },
            "optional_options": {},
            "mandatory_links": {},
            "mandatory_links_str": {},
            "optional_links": {},
            "optional_links_str": {},
        },
    ]
    result = metrics.get_need_types_by_tags(needs, {"requirements_without_proccess"})
    assert result == []


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="interface-test",
    derivation_technique="boundary-values",
)
@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("  ", False),
        ("text", True),
        ([], False),
        ([1], True),
        (0, False),
        (1, True),
        (None, False),
    ],
)
def test_is_non_empty_string_and_non_string_behavior(
    value: Any, expected: bool
) -> None:
    """Treat blank strings as empty and all other values by truthiness."""
    # Unsure if we should test this as this is python behaviour, but might as well
    assert metrics.is_non_empty(value) is expected


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="boundary-values",
)
@pytest.mark.parametrize(
    ("value1", "value2", "expected"),
    [(3, 0, 100.0), (1, 4, 25.0)],
)
def test_safe_percent_zero(value1: int, value2: int, expected: float) -> None:
    """Check if 100 is returned for empty denominator & normal behaviour"""
    assert metrics.safe_percent(value1, value2) == expected


@add_test_properties(
    partially_verifies=[
        "tool_req__docs_test_linkage_metrics",
        "potential_tool_malfunction__docs_as_code__m3",
    ],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_calculate_requirement_metrics_counts_links_and_missing_ids() -> None:
    """Count code/test links and derive missing identifier lists."""
    current_requirement_needs: list[NeedItem] = [
        make_need(id="REQ_1", source_code_link="src/main.c", testlink="TC_1"),
        make_need(id="REQ_2", source_code_link=" ", testlink="TC_2"),
        make_need(id="REQ_3", source_code_link="src/lib.rs", testlink=""),
        make_need(id="REQ_4", source_code_link="", testlink=""),
    ]

    result = metrics.calculate_requirement_metrics(current_requirement_needs)

    assert result["total"] == 4
    assert result["with_code_link"] == 2
    assert result["with_test_link"] == 2
    assert result["fully_linked"] == 1

    assert result["with_code_link_pct"] == 50.0
    assert result["with_test_link_pct"] == 50.0
    assert result["fully_linked_pct"] == 25.0


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
def test_calculate_requirement_metrics_non_fully_linked() -> None:
    """Count code/test links and derive missing identifier lists."""
    current_requirement_needs: list[NeedItem] = [
        make_need(id="REQ_1", source_code_link="src/main.c", testlink=""),
        make_need(id="REQ_2", source_code_link=" ", testlink="TC_2"),
        make_need(id="REQ_3", source_code_link="src/lib.rs", testlink=""),
        make_need(id="REQ_4", source_code_link="", testlink=""),
    ]

    result = metrics.calculate_requirement_metrics(current_requirement_needs)

    assert result["total"] == 4
    assert result["with_code_link"] == 2
    assert result["with_test_link"] == 1
    assert result["fully_linked"] == 0

    assert result["with_code_link_pct"] == 50.0
    assert result["with_test_link_pct"] == 25.0
    assert result["fully_linked_pct"] == 0.0


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
def test_calculate_requirement_metrics_non_fully_linked_2() -> None:
    """Count code/test links and derive missing identifier lists."""
    current_requirement_needs: list[NeedItem] = [
        make_need(id="REQ_1", source_code_link="", testlink=""),
        make_need(id="REQ_2", source_code_link="", testlink="TC_2"),
        make_need(id="REQ_3", source_code_link="src/main.c", testlink=""),
        make_need(id="REQ_4", source_code_link=" ", testlink="TC_4"),
    ]

    result = metrics.calculate_requirement_metrics(current_requirement_needs)

    assert result["total"] == 4
    assert result["with_code_link"] == 1
    assert result["with_test_link"] == 2
    assert result["fully_linked"] == 0

    assert result["with_code_link_pct"] == 25.0
    assert result["with_test_link_pct"] == 50.0
    assert result["fully_linked_pct"] == 0.0


@add_test_properties(
    partially_verifies=[
        "tool_req__docs_test_linkage_metrics",
        "potential_tool_malfunction__docs_as_code__m3",
    ],
    test_type="interface-test",
    derivation_technique="design-analysis",
)
def test_calculate_test_metrics_counts_linked_tests_and_broken_refs() -> None:
    """Count linked testcases and list references to missing needs."""
    test_needs: list[NeedItem] = [
        make_need(id="TC_1", partially_verifies=["REQ_1"], fully_verifies=[]),
        make_need(
            id="TC_2", partially_verifies=[], fully_verifies=["REQ_2", "REQ_404"]
        ),
        make_need(id="TC_3", partially_verifies=[], fully_verifies=[]),
    ]

    all_needs = cast(
        NeedsView,
        {
            "REQ_1": make_need(id="REQ_1"),
            "REQ_2": make_need(id="REQ_2"),
        },
    )

    result = metrics.calculate_test_metrics(test_needs, all_needs)

    assert result["total"] == 3
    assert result["linked_to_requirements"] == 2
    assert result["linked_to_requirements_pct"] == pytest.approx(66.6666666667)
    assert result["broken_references"] == [
        {"testcase": "TC_2", "missing_need": "REQ_404"}
    ]


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
def test_calculate_verification_metrics_counts_per_component_and_category() -> None:
    """Keep the status and verification counts for each component and category."""
    needs: list[dict[str, Any]] = [
        {"id": "comp__a", "type": "comp"},
        {"id": "comp__b", "type": "comp"},
        {
            "id": "comp_req__fully",
            "type": "comp_req",
            "satisfied_by": ["comp__a", "comp__b"],
            "status": "valid_inspected",
            "fully_verifies_back": ["tc__a"],
            "partially_verifies_back": ["tc__b"],
        },
        {
            "id": "comp_req__partial",
            "type": "comp_req",
            "satisfied_by": ["comp__a"],
            "status": "valid",
            "partially_verifies_back": ["tc__b"],
        },
        {
            "id": "comp_req__uncovered",
            "type": "comp_req",
            "satisfied_by": ["comp__a"],
            "status": "invalid",
        },
        {
            "id": "comp_arc_sta__a",
            "type": "comp_arc_sta",
            "belongs_to": ["comp__a"],
            "status": "valid",
            "fully_verifies_back": ["tc__a"],
        },
        {
            "id": "comp_arc_dyn__a",
            "type": "comp_arc_dyn",
            "belongs_to": ["comp__a"],
            "status": "draft",
        },
        {"id": "feat_req__ignored", "type": "feat_req", "satisfied_by": ["comp__a"]},
        {"id": "comp_req__unassigned", "type": "comp_req", "status": "valid"},
    ]
    all_needs = cast(NeedsView, {need["id"]: need for need in needs})

    assert metrics.calculate_verification_metrics(all_needs) == {
        "comp__a": {
            "requirements": {
                "status": {"valid": 1, "valid_inspected": 1, "invalid": 1},
                "coverage": {
                    "fully_covered": 1,
                    "partially_covered": 1,
                    "not_covered": 1,
                },
            },
            "architecture": {
                "status": {"valid": 1, "valid_inspected": 0, "invalid": 0},
                "coverage": {
                    "fully_covered": 1,
                    "partially_covered": 0,
                    "not_covered": 1,
                },
            },
        },
        "comp__b": {
            "requirements": {
                "status": {"valid": 0, "valid_inspected": 1, "invalid": 0},
                "coverage": {
                    "fully_covered": 1,
                    "partially_covered": 0,
                    "not_covered": 0,
                },
            },
            "architecture": {
                "status": {"valid": 0, "valid_inspected": 0, "invalid": 0},
                "coverage": {
                    "fully_covered": 0,
                    "partially_covered": 0,
                    "not_covered": 0,
                },
            },
        },
    }


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
@pytest.mark.parametrize(
    ("requirement_types", "expected_types"),
    [
        ("", {"comp_req", "custom_req"}),
        ("comp_req", {"comp_req"}),
    ],
)
def test_calculate_full_need_metrics_uses_registered_requirement_types(
    monkeypatch: pytest.MonkeyPatch,
    requirement_types: str,
    expected_types: set[str],
) -> None:
    """Discover registered requirement types unless an explicit filter overrides them."""
    monkeypatch.setattr(metrics, "CALCULATED_METRICS", {})
    app = MagicMock()
    app.env = MagicMock(spec=BuildEnvironment)
    needs_data = SphinxNeedsData(app.env)
    for need in [
        make_need(id="comp_req__local", type="comp_req"),
        make_need(id="custom_req__local", type="custom_req"),
        make_need(id="comp__local", type="comp"),
    ]:
        needs_data.add_need(need)
    needs_data.needs_is_post_processed = True

    app.config = SimpleNamespace(
        score_metamodel_yaml=None,
        score_metrics_requirement_types=requirement_types,
        score_need_types=[],
        needs_types=[],
    )
    metamodel = load_metamodel_data(None)
    register_score_need_types(app, metamodel.needs_types)
    custom_req = next(
        need_type
        for need_type in metamodel.needs_types
        if need_type["directive"] == "comp_req"
    ).copy()
    custom_req.update(directive="custom_req", title="Custom requirement", prefix="CR")
    register_score_need_types(app, [custom_req])

    metrics.calculate_full_need_metrics(app, include_external=False)

    result = metrics.CALCULATED_METRICS
    assert set(result["metrics_by_type"]) == expected_types
    assert result["overall_metrics"]["total"] == len(expected_types)


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
@pytest.mark.parametrize(
    ("include_external", "feature_ids", "feature_total", "component_total"),
    [
        (False, None, 1, 1),
        (True, None, 6, 2),
        (True, [], 6, 2),
        (False, ["feat__lifecycle"], 1, 1),
        (True, ["feat__lifecycle"], 4, 1),
        (True, ["feat__lifecycle", "feat__other"], 5, 1),
        (True, ["feat__missing"], 1, 1),
    ],
)
def test_calculate_full_need_metrics_optional_external_feature_scope(
    monkeypatch: pytest.MonkeyPatch,
    include_external: bool,
    feature_ids: list[str] | None,
    feature_total: int,
    component_total: int,
) -> None:
    """Scope external requirements by feature without hiding untested requirements."""
    external_requirements = [
        make_need(
            id="feat_req__linked",
            type="feat_req",
            satisfied_by=["feat__lifecycle"],
            testlink="TC_1",
        ),
        make_need(
            id="feat_req__untested",
            type="feat_req",
            satisfied_by=["feat__lifecycle"],
        ),
        make_need(
            id="feat_req__unrelated",
            type="feat_req",
            satisfied_by=["feat__other"],
        ),
        make_need(
            id="feat_req__shared",
            type="feat_req",
            satisfied_by=["feat__lifecycle", "feat__other"],
        ),
        make_need(id="feat_req__unassigned", type="feat_req"),
        make_need(id="comp_req__external", type="comp_req"),
    ]
    for need in external_requirements:
        monkeypatch.setattr(
            need,
            "_source",
            NeedItemSourceExternal(url=f"https://example.org/{need.id}"),
        )
    needs = [
        *external_requirements,
        make_need(id="feat_req__local", type="feat_req"),
        make_need(id="comp_req__local", type="comp_req"),
        make_need(id="TC_1", type="testcase", fully_verifies=["feat_req__linked"]),
    ]
    monkeypatch.setattr(metrics, "CALCULATED_METRICS", {})
    app = MagicMock()
    app.env = MagicMock(spec=BuildEnvironment)
    needs_data = SphinxNeedsData(app.env)
    for need in needs:
        needs_data.add_need(need)
    needs_data.needs_is_post_processed = True
    app.config = SimpleNamespace(
        score_metamodel_yaml=None,
        score_metrics_requirement_types="feat_req,comp_req",
    )
    if feature_ids is not None:
        app.config.score_metrics_external_feature_ids = feature_ids

    metrics.calculate_full_need_metrics(app, include_external)

    result = metrics.CALCULATED_METRICS
    assert result["metrics_by_type"]["feat_req"]["total"] == feature_total
    assert result["metrics_by_type"]["comp_req"]["total"] == component_total
    assert result["overall_metrics"]["total"] == feature_total + component_total
    expected_linked = int(include_external and feature_ids != ["feat__missing"])
    assert result["metrics_by_type"]["feat_req"]["with_test_link"] == expected_linked
    assert result["tests"]["linked_to_requirements"] == 1
    assert result["tests"]["broken_references"] == []
