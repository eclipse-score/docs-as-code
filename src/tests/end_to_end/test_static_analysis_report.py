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
"""Exercise the static analysis section through the existing docs() reference integration."""

import json
from collections.abc import Iterator
from dataclasses import dataclass

import pytest
from score_pytest.attribute_plugin import add_test_properties

from src.tests.end_to_end.helpers import (
    TEST_ROOT,
    run_scenario,
    scenario_package,
    staged_static_analysis_report,
)

_SCENARIO = "reference_integration/modern_module"


@dataclass
class _Build:
    html: str
    summary: dict[str, object]


def _build_report() -> _Build:
    result = run_scenario("run", _SCENARIO, ":docs")
    return _Build(
        (result.build_dir / "index.html").read_text(),
        json.loads((result.build_dir / "static_analysis_summary.json").read_text()),
    )


@pytest.fixture(scope="module")
def report_builds() -> Iterator[dict[str, _Build]]:
    """Build the report with and without the SARIF artifact once."""
    fixture = TEST_ROOT / scenario_package(_SCENARIO) / "static_analysis.sarif"
    with staged_static_analysis_report(fixture):
        present = _build_report()
    missing = _build_report()
    yield {"present": present, "missing": missing}


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_module_report_renders_classified_findings_and_rules(
    report_builds: dict[str, _Build],
):
    """The real post-template shows the component's open findings, chart and rules."""
    build = report_builds["present"]
    assert build.summary["unassigned"] == 1
    assert (
        "2 open findings in 2/6 selected source files; 1 suppressed. "
        "Tools: ClangTidy, CodeQL 2.21.4." in build.html
    )
    assert "score_static_analysis_bars_" in build.html
    assert (
        "Modern linked component Static Analysis — Findings: critical 0, high 1, "
        "medium 1, low 0" in build.html
    )
    assert "score-static-analysis-rules" in build.html
    assert "bugprone-branch-clone" in build.html
    assert "cpp/misra/function-declarations-shall-be-prototypes" in build.html
    assert "readability-braces-around-statements" not in build.html


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_module_report_states_missing_static_analysis(
    report_builds: dict[str, _Build],
):
    """Without a SARIF artifact the report says so, rather than showing zero findings."""
    build = report_builds["missing"]
    assert build.summary["tools"] == []
    assert "No static analysis data available for this module." in build.html
    assert "score_static_analysis_bars_" not in build.html
    assert "score-static-analysis-rules" not in build.html
    assert "Show most critical rules table" not in build.html
