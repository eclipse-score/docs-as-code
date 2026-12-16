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
"""Integration coverage for configuration supplied by a root docs target."""

import pytest
from score_pytest.attribute_plugin import add_test_properties

from src.tests.end_to_end.helpers import (
    built_output,
    load_needs,
    load_needs_json,
    run_scenario,
)


@pytest.mark.bazel_cached
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_child_bundle_uses_root_docs_config_without_a_child_conf_py():
    """The child uses root config, metamodel, and ID namespace."""
    run_scenario("build", "root_docs_config", ":component.__internal__.needs_local")

    needs_json = built_output(
        "scenarios/root_docs_config",
        "component.__internal__.needs_local/needs.json",
    )
    needs = load_needs(needs_json)
    metadata = load_needs_json(needs_json)

    assert "test_req__scenarios__temperature" in needs
    assert metadata["project"] == "Root docs configuration fixture"
    assert metadata["project_url"] == (
        "https://example.invalid/root-docs-config/root_docs_config"
    )


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_child_bundle_does_not_inherit_the_root_legacy_conf_py():
    """A legacy root conf.py is not part of the root config contract."""
    result = run_scenario(
        "build",
        "root_docs_config",
        ":conf_sensitive_child.__internal__.needs_local",
        expect_error=True,
    )

    assert "Feature part" in result.stderr
    assert "legacy_parent" in result.stderr
