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

"""score_metrics: exact metrics.json from a curated requirement and test set.

The fixture ``scenarios/score_metrics`` contains three requirement types with
known statuses and coverage, plus testcases that link to none, one, or several
of them. This test pins the resulting metrics.json: status and coverage per
requirement type and overall, and the testcase breakdown by test level derived
from the types they satisfy.
"""

import json
from typing import TypedDict, cast

import pytest
from score_pytest.attribute_plugin import add_test_properties

from src.tests.end_to_end.helpers import run_scenario

SCENARIO = "score_metrics"


class StatusCounts(TypedDict):
    valid: int
    valid_inspected: int
    invalid: int


class CoverageCounts(TypedDict):
    fully_covered: int
    partially_covered: int
    not_covered: int


class RequirementMetrics(TypedDict):
    total: int
    with_code_link: int
    with_test_link: int
    fully_linked: int
    with_code_link_pct: float
    with_test_link_pct: float
    fully_linked_pct: float
    status: StatusCounts
    coverage: CoverageCounts


class PerTypeExpected(TypedDict):
    total: int
    status: StatusCounts
    coverage: CoverageCounts


class OverallMetrics(TypedDict):
    total: int
    with_code_link: int
    with_test_link: int
    fully_linked: int
    with_code_link_pct: float
    with_test_link_pct: float
    fully_linked_pct: float
    status: StatusCounts
    coverage: CoverageCounts


class ScenarioTests(TypedDict):
    total: int
    linked_to_requirements: int
    linked_to_requirements_pct: float
    by_level: dict[str, int]
    broken_references: list[dict[str, str]]


class MetricsJson(TypedDict):
    schema_version: str
    generated_by: str
    overall_metrics: OverallMetrics
    metrics_by_type: dict[str, RequirementMetrics]
    tests: ScenarioTests
    verification_metrics: dict[str, object]


@pytest.fixture(scope="module")
def metrics_json() -> MetricsJson:
    build_dir = run_scenario("run", SCENARIO, ":docs").build_dir
    raw: object = json.loads((build_dir / "metrics.json").read_text(encoding="utf-8"))
    assert isinstance(raw, dict)
    return cast(MetricsJson, raw)


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=["tool_req__docs_verification_report_need"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_metrics_json_matches_curated_needs(metrics_json: MetricsJson) -> None:
    """metrics.json reports status, coverage and test levels exactly."""
    # Requirement status and coverage per type.
    expected_by_type: dict[str, PerTypeExpected] = {
        "stkh_req": {
            "total": 2,
            "status": {"valid": 1, "valid_inspected": 0, "invalid": 1},
            "coverage": {"fully_covered": 1, "partially_covered": 0, "not_covered": 1},
        },
        "feat_req": {
            "total": 3,
            "status": {"valid": 2, "valid_inspected": 1, "invalid": 0},
            "coverage": {"fully_covered": 1, "partially_covered": 1, "not_covered": 1},
        },
        "comp_req": {
            "total": 2,
            "status": {"valid": 1, "valid_inspected": 0, "invalid": 1},
            "coverage": {"fully_covered": 1, "partially_covered": 0, "not_covered": 1},
        },
    }
    metrics_by_type = metrics_json["metrics_by_type"]
    for req_type, expected in expected_by_type.items():
        req_metrics = metrics_by_type[req_type]
        assert req_metrics["total"] == expected["total"], (
            f"metrics_by_type.{req_type}.total mismatch"
        )
        assert req_metrics["status"] == expected["status"], (
            f"metrics_by_type.{req_type}.status mismatch"
        )
        assert req_metrics["coverage"] == expected["coverage"], (
            f"metrics_by_type.{req_type}.coverage mismatch"
        )

    # Status and coverage summed over all requirement types.
    overall_metrics = metrics_json["overall_metrics"]
    assert overall_metrics["total"] == 7
    assert overall_metrics["status"] == {
        "valid": 4,
        "valid_inspected": 1,
        "invalid": 2,
    }
    assert overall_metrics["coverage"] == {
        "fully_covered": 3,
        "partially_covered": 1,
        "not_covered": 3,
    }

    # Test levels: a testcase is counted on every level it satisfies.
    tests = metrics_json["tests"]
    assert tests["total"] == 5
    assert tests["linked_to_requirements"] == 4
    assert tests["broken_references"] == []
    by_level = tests["by_level"]
    assert by_level == {
        "unit": 1,
        "component": 2,
        "feature": 2,
        "platform": 1,
    }
    # The mixed-level testcase is counted once per level, so the breakdown
    # sums to more than the total number of testcases.
    assert sum(by_level.values()) == 6

    # Totals agree with the sum of the per-type counts.
    per_type_total = sum(entry["total"] for entry in metrics_by_type.values())
    assert per_type_total == overall_metrics["total"]
    assert metrics_json["schema_version"] == "2"
    assert metrics_json["generated_by"] == "sphinx_build"
