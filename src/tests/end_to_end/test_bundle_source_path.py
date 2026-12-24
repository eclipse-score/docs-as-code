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

from src.tests.end_to_end.helpers import run_scenario

SCENARIO = "bundle_source_path"


@pytest.mark.bazel_cached
def test_published_bundle_passes():
    """Built by itself, the docname lacks 'thermal'; the bundle's package has it."""
    run_scenario("build", SCENARIO, ":needs/parts")


@pytest.mark.bazel_cached
def test_mounted_bundle_passes():
    """Mounted at 'parts', the docname lacks 'thermal'; the bundle's package has it."""
    run_scenario("build", SCENARIO, ":needs_json")


@pytest.mark.bazel_cached
@pytest.mark.parametrize("target", [":needs_json", ":needs/cooling"])
def test_full_and_published_build_accept_the_feature_in_the_mount_path(target: str):
    """The published Needs of one bundle accept the same IDs as the full build."""
    run_scenario("build", f"{SCENARIO}/named_by_mount", target)


@pytest.mark.bazel_slow
def test_feature_missing_from_the_package_is_reported():
    result = run_scenario(
        "build", f"{SCENARIO}/misnamed_host", ":needs/parts", expect_error=True
    )

    assert (
        "Feature part 'cooling' not found in path "
        "'bundle_source_path/features/misnamed'"
    ) in result.stderr
