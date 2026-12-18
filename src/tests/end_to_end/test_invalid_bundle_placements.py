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

# *******************************************************************************
# Copyright (c) 2026 Contributors to the Eclipse Foundation
#
# See the NOTICE file(s) distributed with this work for additional
# information regarding copyright ownership.
#
# This program and the accompanying materials are made available under the
# terms of the Apache License Version 2.0 which is available at
# https://www.apache.org/licenses/LICENSE-2.0
# *******************************************************************************
"""Invalid docs_bundle() placement scenario."""

import shutil

import pytest
from score_pytest.attribute_plugin import add_test_properties

from src.tests.end_to_end.helpers import TEST_ROOT, run_scenario, scenario_package


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_invalid_bundle_placements_are_rejected_during_analysis():
    """The build fails for each bundle with an invalid placement."""
    run_scenario("build", "invalid_bundle_placements", ":bad", expect_error=True)
    run_scenario(
        "build", "invalid_bundle_placements", ":bad_attach_to", expect_error=True
    )


@pytest.mark.bazel_slow
@pytest.mark.parametrize(
    ("target", "message"),
    [
        (
            ":bad_asset_attach_to",
            "attach_to / toctree_index are not allowed on a file target",
        ),
        (
            ":bad_asset_toctree_index",
            "attach_to / toctree_index are not allowed on a file target",
        ),
        (":bad_asset_outside_package", "file outside the package"),
        (
            ":bad_asset_same_path",
            "both land at x/assets/note.txt",
        ),
        (":bad_asset_executable", "is an executable and can not be mounted"),
        (
            ":bad_asset_in_source_dir",
            "is below the source_dir of this bundle, so Sphinx makes a page of it",
        ),
        (":bad_asset_mount_at_up", 'mount_at "../x" has an empty'),
        (":bad_asset_mount_at_absolute", 'mount_at "/x" starts with'),
        (":bad_asset_mount_at_slash", 'mount_at "/" starts with'),
        (":bad_asset_mount_at_dot", 'mount_at "x/./y" has an empty'),
        (":bad_asset_mount_at_empty_part", 'mount_at "x//y" has an empty'),
    ],
)
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_invalid_asset_entries_are_rejected_during_analysis(target: str, message: str):
    """Each invalid asset entry fails with its own message, not a random error."""
    result = run_scenario(
        "build", "invalid_bundle_placements", target, expect_error=True
    )
    assert message in result.stderr


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_asset_that_overwrites_a_page_stops_the_html_build():
    """The asset ``assets/index.html`` mounted at ``x`` has the output path of
    the page ``x/assets/index``. It would overwrite the page, so the HTML
    build stops before Sphinx writes the pages."""
    build_dir = TEST_ROOT / scenario_package("invalid_bundle_placements") / "_build"
    # Remove the output of an earlier run, so that only this run can write
    # the page.
    shutil.rmtree(build_dir, ignore_errors=True)

    result = run_scenario(
        "run", "invalid_bundle_placements", ":docs", expect_error=True
    )

    assert "would overwrite Sphinx output x/assets/index.html" in (
        result.stdout + result.stderr
    )
    assert not (build_dir / "x" / "assets" / "index.html").exists()


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_source_dir_and_srcs_are_rejected_during_loading():
    """A bundle with both source_dir and srcs stops the build."""
    scenario_dir = TEST_ROOT / scenario_package("invalid_source_combination")
    build_file = scenario_dir / "BUILD"
    fixture = scenario_dir / "BUILD.negative"
    # Keep this load-time failure fixture hidden from recursive Bazel targets.
    assert not build_file.exists(), (
        "negative test package must not be discovered by //..."
    )

    # Install the invalid BUILD file only while the subprocess test exercises it.
    build_file.write_text(fixture.read_text(encoding="utf-8"), encoding="utf-8")
    try:
        result = run_scenario(
            "build",
            "invalid_source_combination",
            ":bad_source_and_srcs",
            expect_error=True,
        )
    finally:
        build_file.unlink()

    assert "srcs cannot be combined with source_dir" in result.stderr
