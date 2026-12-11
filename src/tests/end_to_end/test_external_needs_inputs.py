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
"""Coverage for public bundle labels and direct Needs inventory inputs."""

import pytest

from src.tests.end_to_end.helpers import (
    built_output,
    load_needs,
    run_scenario,
)

BUNDLE_CONSUMER = "external_needs_inputs/bundle_consumer"


@pytest.mark.bazel_slow
def test_public_docs_bundle_and_needs_json_file_inputs_resolve_needs():
    """The consumer resolves Needs from docs(), docs_bundle(), and a JSON file."""
    result = run_scenario("run", "external_needs_inputs", ":docs")
    html = (result.build_dir / "index.html").read_text(encoding="utf-8")

    assert "#feat_req__platform__feature" in html
    assert "#gd_req__external_bundle" in html
    assert "#gd_req__producer_root" in html


@pytest.mark.bazel_cached
def test_docs_bundle_resolves_needs_of_a_producer_and_its_bundle():
    """A docs_bundle names a docs() target in external_needs.

    It links to a Need of the producer's own pages and to one of the bundle
    that the producer mounts: the docs() target gives both. Its own export
    keeps only its own Needs.
    """
    run_scenario("build", BUNDLE_CONSUMER, ":docs_bundle.__internal__.needs_local")

    needs = load_needs(
        built_output(
            f"scenarios/{BUNDLE_CONSUMER}",
            "docs_bundle.__internal__.needs_local/needs.json",
        )
    )
    assert sorted(needs) == [
        "gd_req__bundle_consumer_embedded",
        "gd_req__bundle_consumer_root",
    ]


@pytest.mark.bazel_slow
def test_docs_bundle_without_external_needs_has_unresolved_links():
    """Without external_needs, the same links do not resolve."""
    result = run_scenario(
        "build",
        BUNDLE_CONSUMER,
        ":without_external_needs.__internal__.needs_local",
        expect_error=True,
    )

    assert "wf__test_producer_root" in result.stderr
    assert "wf__test_embedded" in result.stderr


@pytest.mark.bazel_slow
def test_bundle_in_external_needs_gives_the_needs_of_bundles_below_it():
    """A docs_bundle names a bundle that only mounts another bundle.

    The link to a Need of the mounted bundle resolves.
    """
    run_scenario(
        "build",
        BUNDLE_CONSUMER,
        ":names_mounting_bundle.__internal__.needs_local",
    )

    needs = load_needs(
        built_output(
            f"scenarios/{BUNDLE_CONSUMER}",
            "names_mounting_bundle.__internal__.needs_local/needs.json",
        )
    )
    assert sorted(needs) == ["gd_req__bundle_consumer_below"]


@pytest.mark.bazel_slow
def test_needs_of_a_mounted_project_come_only_from_its_docs_target():
    """A bundle mounts a docs() project; a consumer names both.

    The mounting bundle does not pass the project's Needs on, so the consumer
    gets each of them once and its strict build has no duplicate IDs.
    """
    run_scenario(
        "build",
        BUNDLE_CONSUMER,
        ":names_project_and_mounting_bundle.__internal__.needs_local",
    )

    needs = load_needs(
        built_output(
            f"scenarios/{BUNDLE_CONSUMER}",
            "names_project_and_mounting_bundle.__internal__.needs_local/needs.json",
        )
    )
    assert sorted(needs) == ["gd_req__bundle_consumer_both"]


@pytest.mark.bazel_cached
def test_bundle_whose_srcs_resolve_to_no_files_still_builds():
    """Only the bundle's own Needs export needs pages, not the bundle.

    Its Needs inventory gives the Needs of the bundle below it, without the
    own export that would fail.
    """
    run_scenario("build", BUNDLE_CONSUMER, ":empty_srcs")
    run_scenario("build", BUNDLE_CONSUMER, ":empty_srcs.__internal__.needs_inventory")


@pytest.mark.bazel_cached
@pytest.mark.parametrize(
    ("scenario", "bundle"),
    [
        (BUNDLE_CONSUMER, ":test_only"),
        (f"{BUNDLE_CONSUMER}/package_testonly", ":docs_bundle"),
    ],
    ids=["testonly-attribute", "package-default"],
)
def test_test_only_bundle_builds_with_its_needs_export(scenario: str, bundle: str):
    """The bundle depends on its own Needs export, so both are test-only."""
    run_scenario("build", scenario, bundle)
    run_scenario("build", scenario, f"{bundle}.__internal__.needs_inventory")
