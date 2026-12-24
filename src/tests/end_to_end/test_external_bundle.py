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
"""external_bundle: a docs() site mounts bundles from other repositories.

One bundle is in another Bazel module. The other is in a repository from
``use_repo_rule``, which has no module name.
"""

from pathlib import Path
from typing import cast

import pytest

from src.tests.end_to_end.helpers import (
    SCENARIOS_ROOT,
    assert_no_compatibility_findings,
    load_needs,
    run_bazel,
    run_scenario,
    toctree_links,
)

SCENARIO = "external_bundle"
MOUNT = "external"
REPO_RULE_MOUNT = "spec"


@pytest.fixture(scope="module")
def build_dir() -> Path:
    return run_scenario("run", SCENARIO, ":docs").build_dir


@pytest.mark.bazel_slow
def test_external_bundle_is_rendered_at_its_mount_point(build_dir: Path):
    """@score_tool_report_mounted//:docs_bundle lands below its mount_at."""
    assert (build_dir / MOUNT / "index.html").is_file()
    assert (build_dir / REPO_RULE_MOUNT / "index.html").is_file()


@pytest.mark.bazel_slow
def test_host_page_links_the_external_bundles(build_dir: Path):
    """Without attach_to, the bundles are linked from the host's root toctree."""
    assert toctree_links(build_dir / "index.html") == [
        f"{MOUNT}/index.html",
        f"{REPO_RULE_MOUNT}/index.html",
    ]


@pytest.mark.bazel_slow
def test_docs_build_reports_no_compatibility_findings(build_dir: Path):
    assert_no_compatibility_findings(build_dir)


@pytest.fixture(scope="module")
def needs_dir() -> Path:
    result = run_scenario("build", SCENARIO, ":needs_json")
    assert result.artifacts is not None
    return result.artifacts["needs.json"].parent


@pytest.mark.bazel_cached
def test_needs_build_exports_the_external_bundle_needs(needs_dir: Path):
    """The sandboxed :needs_json walks the external bundles instead of silently
    omitting them. The host has no Needs of its own, so every exported Need
    comes from a mounted bundle, below its mount point."""
    needs = cast("dict[str, dict[str, object]]", load_needs(needs_dir / "needs.json"))

    assert needs, "no Needs from @score_tool_report_mounted were exported"
    assert {
        need_id
        for need_id, need in needs.items()
        if not cast("str", need["docname"]).startswith(
            (f"{MOUNT}/", f"{REPO_RULE_MOUNT}/")
        )
    } == set()


@pytest.mark.bazel_cached
def test_bundle_without_module_name_uses_its_canonical_repository_name(
    needs_dir: Path,
):
    """Bazel gives no module name in a use_repo_rule repository, so the
    bundle's Needs carry the canonical repository name instead."""
    needs = cast("dict[str, dict[str, object]]", load_needs(needs_dir / "needs.json"))

    need = needs["wp__repo_rule_spec"]
    assert need["docname"] == f"{REPO_RULE_MOUNT}/index"
    assert need["bazel_module"] == "+_repo_rules+repo_rule_spec"


@pytest.mark.bazel_cached
def test_needs_build_reports_no_compatibility_findings(needs_dir: Path):
    assert_no_compatibility_findings(needs_dir)


@pytest.mark.bazel_cached
def test_docs_without_module_name_names_the_repository():
    """docs() needs a module name. In a use_repo_rule repository the user
    cannot add one, so the error proposes docs_bundle() instead."""
    result = run_bazel(
        ["build", "@repo_rule_docs//:needs_json"],
        expect_error=True,
        cwd=SCENARIOS_ROOT,
    )

    assert (
        "docs() cannot get a Bazel module name in repository "
        '"+_repo_rules+repo_rule_docs". Use docs_bundle() there, and mount it '
        "from docs() in a named module."
    ) in result.stderr
