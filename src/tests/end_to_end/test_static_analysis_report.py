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

import pytest
from score_pytest.attribute_plugin import add_test_properties

from src.tests.end_to_end.modern_module_renders import Renders


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_module_report_renders_classified_findings_and_rules(
    modern_module_renders: Renders,
):
    """The real post-template shows the component's open findings, chart and rules."""
    build = modern_module_renders["sarif_only"]
    assert build.static_analysis_summary["unassigned"] == 1
    assert (
        "2 open findings in 2/6 selected source files; 1 suppressed. "
        "Tools: ClangTidy, CodeQL 2.21.4." in build.index_html
    )
    assert "score_static_analysis_bars_" in build.index_html
    assert (
        "Modern linked component Static Analysis — Findings: critical 0, high 1, "
        "medium 1, low 0" in build.index_html
    )
    assert "score-static-analysis-rules" in build.index_html
    assert "bugprone-branch-clone" in build.index_html
    assert "cpp/misra/function-declarations-shall-be-prototypes" in build.index_html
    assert "readability-braces-around-statements" not in build.index_html


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_module_report_states_missing_static_analysis(
    modern_module_renders: Renders,
):
    """Without a SARIF artifact the report says so, rather than showing zero findings."""
    build = modern_module_renders["no_reports"]
    assert build.static_analysis_summary["tools"] == []
    assert "No static analysis data available for this module." in build.index_html
    assert "score_static_analysis_bars_" not in build.index_html
    assert "score-static-analysis-rules" not in build.index_html
    assert "Show most critical rules table" not in build.index_html
