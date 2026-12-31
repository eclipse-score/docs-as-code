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

from src.tests.end_to_end.helpers import (
    built_output,
    load_needs,
    load_needs_json,
    run_scenario,
)


@pytest.mark.bazel_cached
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
    # The page names in this export do not include the mount path, because the
    # bundle is built alone. A project that imports the export needs both values
    # to build the link: <project_url>/main/<published_mount>/<page>.
    assert metadata["project_url"] == "https://example.invalid/root-docs-config"
    assert metadata["published_mount"] == "component"


@pytest.mark.bazel_slow
def test_external_bundle_needs_link_to_the_published_mount():
    """Links to the Needs of a single bundle open the page on the project's website.

    This is what users see. A wrong path does not fail their build; they only
    notice it when they click the link and the page does not exist.
    """
    result = run_scenario("run", "root_docs_config/consumer", ":docs")
    html = (result.build_dir / "index.html").read_text(encoding="utf-8")

    # "main" is the published version of the documentation, not a mount path.
    project_url = "https://example.invalid/root-docs-config/main"
    assert (
        f"{project_url}/component/index.html#test_req__scenarios__temperature" in html
    )
    # A nested bundle: the mount paths of both levels must be in the link.
    assert (
        f"{project_url}/component/published-child/index.html#test_req__scenarios__nested"
    ) in html


@pytest.mark.bazel_cached
def test_root_docs_can_mount_a_page_generated_from_a_bundle_needs_export():
    """An export learns its published path without a dependency cycle.

    ``component`` is mounted by the root project. That project also mounts a
    page generated from the Needs export of ``component``. If the export read its
    path from the pages of the project, it would depend on itself.
    """
    # With a dependency cycle, Bazel would already fail here.
    run_scenario("build", "root_docs_config", ":docs_bundle")

    # Make sure that the page really comes from the export. Otherwise the scenario
    # has no possible cycle, and the build above proves nothing.
    page = built_output(
        "scenarios/root_docs_config", "generated_overview/index.rst"
    ).read_text(encoding="utf-8")
    assert "Number of Needs: 1" in page


@pytest.mark.bazel_cached
def test_unmounted_bundle_has_no_published_url():
    """A bundle that nobody mounts gets no URL, instead of a wrong one.

    With a URL, other projects would link to a page that does not exist.
    """
    run_scenario(
        "build", "root_docs_config", ":unmounted_component.__internal__.needs_local"
    )
    needs_json = built_output(
        "scenarios/root_docs_config",
        "unmounted_component.__internal__.needs_local/needs.json",
    )
    metadata = load_needs_json(needs_json)

    assert metadata.get("project_url", "") == ""
    assert "published_mount" not in metadata


@pytest.mark.bazel_slow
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
