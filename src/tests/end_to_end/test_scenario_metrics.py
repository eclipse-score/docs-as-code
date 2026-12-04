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

import pytest
from score_pytest.attribute_plugin import add_test_properties

from src.tests.end_to_end.helpers import run_scenario

SCENARIO = "score_metrics"


@pytest.fixture(scope="module")
def metrics_json() -> dict[str, object]:
    build_dir = run_scenario("run", SCENARIO, ":docs").build_dir
    raw: object = json.loads((build_dir / "metrics.json").read_text(encoding="utf-8"))
    assert isinstance(raw, dict)
    return raw


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=["tool_req__docs_verification_report_need"],
    test_type="requirements-based",
    derivation_technique="requirements-based",
)
def test_metrics_json_matches_curated_needs(metrics_json) -> None:
    """metrics.json reports status, coverage and test levels exactly."""
    # Requirement status and coverage per type.
    expected_by_type = {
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
    assert isinstance(metrics_by_type, dict)
    for req_type, expected_metrics in expected_by_type.items():
        for key, value in expected_metrics.items():
            assert metrics_by_type[req_type][key] == value, (
                f"metrics_by_type.{req_type}.{key} mismatch"
            )

    # Status and coverage summed over all requirement types.
    overall_metrics = metrics_json["overall_metrics"]
    assert isinstance(overall_metrics, dict)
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
    assert isinstance(tests, dict)
    assert tests["total"] == 5
    assert tests["linked_to_requirements"] == 4
    assert tests["broken_references"] == []
    by_level = tests["by_level"]
    assert isinstance(by_level, dict)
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
    per_type_total = sum(entry["total"] for entry in metrics_by_type.values() if entry)
    assert per_type_total == overall_metrics["total"]
    assert metrics_json["schema_version"] == "2"
    assert metrics_json["generated_by"] == "sphinx_build"
