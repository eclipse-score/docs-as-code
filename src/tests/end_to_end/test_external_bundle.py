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
"""external_bundle: a docs() site mounts a bundle from another Bazel module."""

from pathlib import Path
from typing import cast

import pytest
from score_pytest.attribute_plugin import add_test_properties

from src.tests.end_to_end.helpers import (
    assert_no_compatibility_findings,
    load_needs,
    run_scenario,
    toctree_links,
)

SCENARIO = "external_bundle"
MOUNT = "external"


@pytest.fixture(scope="module")
def build_dir() -> Path:
    return run_scenario("run", SCENARIO, ":docs").build_dir


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_external_bundle_is_rendered_at_its_mount_point(build_dir: Path):
    """@score_tool_report_mounted//:docs_bundle lands below its mount_at."""
    assert (build_dir / MOUNT / "index.html").is_file()


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_host_page_links_the_external_bundle(build_dir: Path):
    """Without attach_to, the bundle is linked from the host's root toctree."""
    assert toctree_links(build_dir / "index.html") == [f"{MOUNT}/index.html"]


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_docs_build_reports_no_compatibility_findings(build_dir: Path):
    """The HTML build finds no compatibility problem in external Needs."""
    assert_no_compatibility_findings(build_dir)


@pytest.fixture(scope="module")
def needs_dir() -> Path:
    result = run_scenario("build", SCENARIO, ":needs_json")
    assert result.artifacts is not None
    return result.artifacts["needs.json"].parent


@pytest.mark.bazel_cached
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_needs_build_exports_the_external_bundle_needs(needs_dir: Path):
    """The sandboxed :needs_json walks the external bundle instead of silently
    omitting it. The host has no Needs of its own, so every exported Need
    comes from the mounted bundle, below its mount point."""
    needs = cast("dict[str, dict[str, object]]", load_needs(needs_dir / "needs.json"))

    assert needs, "no Needs from @score_tool_report_mounted were exported"
    assert {
        need_id
        for need_id, need in needs.items()
        if not cast("str", need["docname"]).startswith(f"{MOUNT}/")
    } == set()


@pytest.mark.bazel_cached
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_needs_build_reports_no_compatibility_findings(needs_dir: Path):
    """The Needs build finds no compatibility problem in external Needs."""
    assert_no_compatibility_findings(needs_dir)
