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
"""The verification overview of the ``reference_integration`` scenario.

The platform's Feature is imported, the modern module's Feature and component
are mounted, and the module has one verification report.
"""

import html
import re

import pytest
from score_pytest.attribute_plugin import add_test_properties

from src.tests.end_to_end.helpers import (
    TEST_ROOT,
    run_scenario,
    scenario_package,
    staged_coverage_report,
)


def _rows(page: str) -> list[str]:
    """The visible text of every table row of the overview, whitespace collapsed."""
    table = page.split("score-verification-overview", maxsplit=1)[1]
    table = table.split("</table>", maxsplit=1)[0]
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", table, flags=re.S)
    return [
        re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", row))).strip()
        for row in rows
    ]


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="requirements-analysis",
)
def test_overview_lists_every_feature_with_its_modules_and_report():
    """Every column is filled from the Needs and the coverage summary."""
    coverage = (
        TEST_ROOT
        / scenario_package("reference_integration/modern_module")
        / "coverage.info"
    )
    with staged_coverage_report(coverage):
        build_dir = run_scenario("run", "reference_integration", ":docs").build_dir
    page = (build_dir / "verification_overview.html").read_text(encoding="utf-8")

    assert _rows(page) == [
        "Feature Modules (maturity) Feature requirement status "
        "Feature requirement test coverage Component requirement status "
        "Component requirement test coverage Line coverage Branch coverage "
        "Work products",
        "Modern component feature Modern module (preview) — — "
        "ASIL B: 33% valid, 33% inspected, 33% invalid "
        "QM: 75% valid, 25% invalid "
        "ASIL B: 33% fully, 33% partially, 33% not covered "
        "QM: 25% fully, 0% partially, 75% not covered "
        "67% 100% 10% valid, 10% draft, 10% invalid, 70% missing",
        "Platform feature — QM: 100% valid, 0% invalid "
        "QM: 0% fully, 0% partially, 100% not covered — — — — —",
        "Platform safety feature — "
        "ASIL B: 50% valid, 50% inspected, 0% invalid "
        "ASIL B: 0% fully, 0% partially, 100% not covered — — — — —",
        "All features "
        "ASIL B: 50% valid, 50% inspected, 0% invalid "
        "QM: 100% valid, 0% invalid "
        "ASIL B: 0% fully, 0% partially, 100% not covered "
        "QM: 0% fully, 0% partially, 100% not covered "
        "ASIL B: 33% valid, 33% inspected, 33% invalid "
        "QM: 75% valid, 25% invalid "
        "ASIL B: 33% fully, 33% partially, 33% not covered "
        "QM: 25% fully, 0% partially, 75% not covered "
        "67% 100% 10% valid, 10% draft, 10% invalid, 70% missing",
    ]
    assert re.search(
        r'<a class="reference internal" href="modules/modern_module/index.html">'
        r'<span class="doc">Modern module</span></a>',
        page,
    )
