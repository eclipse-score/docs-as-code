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
"""Exercise coverage bars through the existing docs() reference integration."""

import pytest

from src.tests.end_to_end.modern_module_renders import Renders

_BRANCH = "Branch Coverage: covered 100%, not covered 0%"
_COV_67 = (
    "Modern linked component Coverage — "
    f"Line Coverage: covered 67%, not covered 33%; {_BRANCH}"
)
_COV_33 = (
    "Modern linked component Coverage — "
    f"Line Coverage: covered 33%, not covered 67%; {_BRANCH}"
)


@pytest.mark.bazel_slow
def test_module_report_renders_line_and_branch_coverage_bars(
    modern_module_renders: Renders,
):
    """The real post-template uses the component's summary and reports partial measurements."""
    report = modern_module_renders["baseline"]
    assert "selected source files" not in report.index_html
    assert set(report.coverage_charts) == {_COV_67}
    svg = report.coverage_chart_svgs[_COV_67]
    assert b"<!-- 67% -->" in svg
    assert b"<!-- 33% -->" in svg


@pytest.mark.bazel_slow
def test_module_report_reuses_bars_for_equivalent_coverage(
    modern_module_renders: Renders,
):
    """Different execution counters must preserve the chart URL and SVG bytes."""
    before = modern_module_renders["baseline"]
    after = modern_module_renders["equivalent"]
    assert set(after.coverage_charts) == {_COV_67}
    assert after.coverage_charts == before.coverage_charts
    assert after.coverage_chart_svgs == before.coverage_chart_svgs


@pytest.mark.bazel_slow
def test_module_report_refreshes_bars_when_coverage_changes(
    modern_module_renders: Renders,
):
    """A changed line result gets a fresh chart URL."""
    before = modern_module_renders["baseline"]
    after = modern_module_renders["changed"]
    assert set(after.coverage_charts) == {_COV_33}
    assert after.coverage_charts[_COV_33] != before.coverage_charts[_COV_67]
    assert b"<!-- 33% -->" in after.coverage_chart_svgs[_COV_33]


@pytest.mark.bazel_slow
def test_module_report_shows_missing_measurements_without_bars(
    modern_module_renders: Renders,
):
    """An absent coverage artifact means unknown coverage, rather than 0% covered."""
    report = modern_module_renders["no_reports"]
    assert "Line coverage: no data." in report.index_html
    assert "Branch coverage: no data." in report.index_html
    assert not report.coverage_charts


@pytest.mark.bazel_slow
def test_module_report_removes_bars_when_coverage_disappears(
    modern_module_renders: Renders,
):
    """Rebuilding after artifact removal must remove previously rendered coverage bars."""
    before = modern_module_renders["changed"]
    after = modern_module_renders["no_reports"]
    assert set(before.coverage_charts) == {_COV_33}
    assert "Line coverage: no data." in after.index_html
    assert "Branch coverage: no data." in after.index_html
    assert not after.coverage_charts
