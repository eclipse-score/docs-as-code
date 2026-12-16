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
"""Validation of docs() configuration fallback."""

import pytest
from score_pytest.attribute_plugin import add_test_properties

from src.tests.end_to_end.helpers import TEST_ROOT, run_scenario, scenario_package


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_missing_conf_and_macro_values_fails_analysis():
    """Without conf.py, project and project_url, the build fails with a clear message."""
    scenario_dir = TEST_ROOT / scenario_package("missing_docs_config")
    build_file = scenario_dir / "BUILD"
    fixture = scenario_dir / "BUILD.negative"
    assert not build_file.exists(), (
        "negative test package must not be discovered by //..."
    )

    build_file.write_text(fixture.read_text(encoding="utf-8"), encoding="utf-8")
    try:
        result = run_scenario(
            "build", "missing_docs_config", ":docs", expect_error=True
        )
    finally:
        build_file.unlink()

    assert "no docs/conf.py found" in result.stderr
    assert "provide both project and project_url" in result.stderr
