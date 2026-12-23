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
"""The ID feature check uses the bundle's Bazel package, not the mount point."""

import pytest

from src.tests.end_to_end.helpers import run_package, run_scenario, scenario_package

SCENARIO = "bundle_source_path"
THERMAL = f"{scenario_package(SCENARIO)}/features/thermal"
MISNAMED = f"{scenario_package(SCENARIO)}/features/misnamed"


@pytest.mark.bazel_cached
def test_standalone_bundle_passes():
    """Built by itself, the docname lacks 'thermal'; the bundle's package has it."""
    run_package("build", THERMAL, ":docs.__internal__.needs_local")


@pytest.mark.bazel_cached
def test_mounted_bundle_passes():
    """Mounted at 'parts', the docname lacks 'thermal'; the bundle's package has it."""
    run_scenario("build", SCENARIO, ":needs_json")


@pytest.mark.bazel_slow
def test_feature_missing_from_the_package_is_reported():
    result = run_package(
        "build", MISNAMED, ":docs.__internal__.needs_local", expect_error=True
    )

    assert (
        "Feature part 'cooling' not found in path "
        "'bundle_source_path/features/misnamed'"
    ) in result.stderr
