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
"""Integration coverage for the published Needs of one mounted bundle.

A project publishes the Needs of each bundle that it mounts as
``needs/<mount_at>``.
"""

import pytest

from src.tests.end_to_end.helpers import (
    built_output,
    load_needs,
    load_needs_json,
    run_scenario,
)

SCENARIO = "published_needs"
LINKING = "external_needs_inputs/consumers/mounts_linking_bundle"


@pytest.mark.bazel_cached
def test_mounted_bundle_is_published_with_the_configuration_of_the_project():
    """The Need type is only in the project's metamodel, not in the default one.

    The published Needs include those of the bundles mounted below the bundle.
    """
    run_scenario("build", SCENARIO, ":needs/features/component")

    needs_json = built_output(
        f"scenarios/{SCENARIO}", "needs/features/component/needs.json"
    )
    metadata = load_needs_json(needs_json)
    assert sorted(load_needs(needs_json)) == [
        "test_req__scenarios__nested",
        "test_req__scenarios__temperature",
    ]
    assert metadata["project"] == "Publishing project"
    assert metadata["project_url"] == "https://example.invalid/publisher"
    assert metadata["published_mount"] == "features/component"


@pytest.mark.bazel_cached
def test_two_projects_publish_the_same_bundle_at_different_places():
    """The bundle does not know its publishers; each one adds its own location."""
    run_scenario("build", f"{SCENARIO}/second_publisher", ":needs/imported")

    metadata = load_needs_json(
        built_output(
            f"scenarios/{SCENARIO}/second_publisher", "needs/imported/needs.json"
        )
    )
    assert metadata["project_url"] == "https://example.invalid/second-publisher"
    assert metadata["published_mount"] == "imported"


@pytest.mark.bazel_slow
def test_links_go_to_the_pages_of_the_publishing_project():
    """This includes a Need of a bundle that is mounted below the bundle."""
    result = run_scenario("run", f"{SCENARIO}/consumer", ":docs")
    html = (result.build_dir / "index.html").read_text(encoding="utf-8")

    component = "https://example.invalid/publisher/main/features/component"
    assert f"{component}/index.html#test_req__scenarios__temperature" in html
    assert f"{component}/nested/index.html#test_req__scenarios__nested" in html


@pytest.mark.bazel_slow
def test_nested_bundle_can_be_imported_without_the_bundle_around_it():
    """The project lists the nested bundle in published_needs."""
    result = run_scenario("run", f"{SCENARIO}/nested_consumer", ":docs")
    html = (result.build_dir / "index.html").read_text(encoding="utf-8")

    nested = "https://example.invalid/publisher/main/features/component/nested"
    assert f"{nested}/index.html#test_req__scenarios__nested" in html
    needs = load_needs(
        built_output(
            f"scenarios/{SCENARIO}", "needs/features/component/nested/needs.json"
        )
    )
    assert sorted(needs) == ["test_req__scenarios__nested"]


@pytest.mark.bazel_cached
def test_nested_bundle_is_found_when_files_are_mounted_at_the_same_path():
    """A project can mount a bundle and, for example, its pictures together."""
    package = f"{SCENARIO}/files_next_to_bundle"
    run_scenario("build", package, ":needs/api/nested")

    metadata = load_needs_json(
        built_output(f"scenarios/{package}", "needs/api/nested/needs.json")
    )
    assert metadata["published_mount"] == "api/nested"


@pytest.mark.bazel_slow
def test_wrong_path_in_published_needs_is_reported():
    """The path is written in two places, so the build compares them."""
    result = run_scenario(
        "build", SCENARIO, ":needs/features/component/moved", expect_error=True
    )

    assert 'is not mounted at "features/component/moved"' in result.stderr
    assert 'mount it at: "features/component/nested"' in result.stderr


@pytest.mark.bazel_cached
def test_project_can_mount_a_page_generated_from_published_needs():
    """The page and the Needs it is made from are in the same project.

    That is not a dependency cycle: the published Needs depend on their bundle
    only, not on the project's other bundles.
    """
    run_scenario("build", SCENARIO, ":docs_bundle")

    page = built_output(f"scenarios/{SCENARIO}", "generated_overview/index.rst")
    assert "Number of Needs: 2" in page.read_text(encoding="utf-8")


@pytest.mark.bazel_cached
def test_published_needs_resolve_the_external_needs_of_the_bundle():
    """The bundle links to a Need of another project and to one of its child.

    It names both in ``external_needs``. The published Needs contain the child
    itself, so its Needs must not come from outside a second time.
    """
    run_scenario("build", LINKING, ":needs/features/linking")

    needs = load_needs(
        built_output(f"scenarios/{LINKING}", "needs/features/linking/needs.json")
    )
    assert {"gd_req__linking_external", "wf__test_linking_child"} <= set(needs)
    assert "wf__test_producer_root" not in needs


@pytest.mark.bazel_cached
def test_bundle_can_mount_the_project_that_it_links_to():
    """The Needs of the mounted project are not loaded from outside as well."""
    scenario = "external_needs_inputs/consumers/mounts_linked_project"
    run_scenario("build", scenario, ":needs/feature")

    needs = load_needs(
        built_output(f"scenarios/{scenario}", "needs/feature/needs.json")
    )
    assert {"gd_req__linking_project", "wf__test_producer_root"} <= set(needs)


@pytest.mark.bazel_cached
def test_published_needs_exclude_the_bundles_of_a_third_module():
    """The project does not publish the bundles that another module mounts from
    a third module. So links to their Needs would go nowhere."""
    target = "needs/other_module"
    package = f"{SCENARIO}/second_publisher"
    run_scenario("build", package, f":{target}.__internal__.manifest")

    manifest = built_output(
        f"scenarios/{package}", f"{target}.__internal__.manifest.json"
    ).read_text(encoding="utf-8")
    assert "mounts_third_module" in manifest
    assert "score_metamodel" not in manifest


@pytest.mark.bazel_cached
def test_mount_path_can_have_characters_that_a_target_name_can_not_have():
    """Such a bundle has no published Needs, but the project still builds."""
    run_scenario("build", f"{SCENARIO}/second_publisher", ":docs_bundle")


@pytest.mark.bazel_slow
def test_published_needs_do_not_use_the_conf_py_of_the_project():
    """A conf.py is not part of the configuration that a bundle build gets."""
    result = run_scenario("build", SCENARIO, ":needs/conf-sensitive", expect_error=True)

    assert "Feature part" in result.stderr
    assert "legacy_parent" in result.stderr
