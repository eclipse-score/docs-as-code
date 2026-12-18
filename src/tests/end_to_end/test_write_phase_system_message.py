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
"""Regression test for raw doctree system messages failing the build (#1112).

Needs template content is parsed by Sphinx-Needs with its own docutils
reporter. An unknown directive then lands in the doctree as a bare
``system_message`` node that ``sphinx.util.logging`` never sees, so ``-W``
used to let a broken build succeed. These tests pin down the safety-relevant
rule that any such problem fails the build.
"""

import pytest
from score_pytest.attribute_plugin import add_test_properties

from src.tests.end_to_end.helpers import run_scenario

SCENARIO = "write_phase_system_message"


@pytest.fixture(scope="module")
def needs_stderr() -> str:
    """The Needs inventory build fails once the residual message is re-logged."""
    return run_scenario("build", SCENARIO, ":needs_json", expect_error=True).stderr


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=[],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_unknown_directive_in_template_fails_needs_build(needs_stderr: str):
    """A write-phase system message must fail the Needs export build."""
    assert 'Unknown directive type "score-report-pie".' in needs_stderr


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_unknown_directive_in_template_fails_html_build():
    """The same problem must fail the interactive HTML build as well."""
    result = run_scenario("run", SCENARIO, ":docs", expect_error=True)
    assert 'Unknown directive type "score-report-pie".' in result.stderr
