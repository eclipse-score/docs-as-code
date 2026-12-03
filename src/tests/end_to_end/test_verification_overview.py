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

from src.tests.end_to_end.helpers import run_scenario


def _rows(page: str) -> list[str]:
    """The visible text of every table row of the overview, whitespace collapsed."""
    table = page.split('class="score-verification-overview', maxsplit=1)[1]
    table = table.split("</table>", maxsplit=1)[0]
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", table, flags=re.S)
    return [
        re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", row))).strip()
        for row in rows
    ]


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=["tool_req__docs_verification_overview"],
    test_type="interface-test",
    derivation_technique="requirements-analysis",
)
def test_overview_lists_every_feature_with_its_modules_and_report():
    """Imported and mounted Features get a row; the module links to its report."""
    build_dir = run_scenario("run", "reference_integration", ":docs").build_dir
    page = (build_dir / "verification_overview.html").read_text(encoding="utf-8")

    rows = _rows(page)
    assert rows[0].startswith("Feature Involved modules (maturity) Components")
    assert [row.split(" ")[0] for row in rows[1:]] == ["Modern", "Platform", "All"]
    assert rows[1].startswith("Modern component feature Modern module (preview) 1 ")
    assert rows[2].startswith("Platform feature — 0 ")
    assert re.search(
        r'<a class="reference internal" href="modules/modern_module/index.html">'
        r"Modern module</a>",
        page,
    )
