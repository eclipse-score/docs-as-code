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

"""Reference integration scenario for the public docs() API."""

import json
import re

import pytest

from src.tests.end_to_end.helpers import (
    bazel_package,
    built_output,
    load_needs,
    run_bazel,
    run_scenario,
    scenario_package,
)


@pytest.mark.bazel_slow
def test_nested_component_package_is_mounted_by_its_module():
    """Mounted component pages retain navigation and filter source controls."""
    result = run_scenario("run", "reference_integration/modern_module", ":docs")

    # The parent module owns the surrounding ``components`` tree, while each
    # child bundle supplies its own page below the corresponding mount point.
    assert (result.build_dir / "components" / "component" / "index.html").is_file()
    assert (
        result.build_dir / "components" / "unlinked_component" / "index.html"
    ).is_file()

    # The nested metamodel bundle is generated below bazel-out, so this page
    # exercises the mounted-source branch that cannot provide a repository edit
    # URL. The page table of contents is independent of that source control and
    # must remain available.
    generated_page = (
        result.build_dir
        / "components"
        / "unlinked_component"
        / "generated_metamodel"
        / "index.html"
    )
    assert generated_page.is_file()
    generated_html = generated_page.read_text(encoding="utf-8")
    assert 'aria-label="On this page"' in generated_html
    assert "Edit on GitHub" not in generated_html


@pytest.mark.bazel_slow
def test_module_report_lists_the_same_needs_in_html_and_json():
    """The tables of the HTML report and the JSON export must not drift apart.

    The fixture links its Needs to the component in every supported way, see
    the module's ``index.rst``.
    """
    # Given a module with one component and a verification report
    # When its documentation is built
    result = run_scenario("run", "reference_integration/modern_module", ":docs")

    # Then each section of the HTML report links the Needs the JSON lists
    html = (result.build_dir / "index.html").read_text(encoding="utf-8")

    def linked_needs(prefix: str, first_section: str, end: str) -> set[str]:
        """IDs of the Needs linked from ``first_section`` up to the text ``end``."""
        content = html.split(f'<section id="{first_section}">')[1].split(end)[0]
        return set(re.findall(rf'href="[^"]*#({prefix}\w+)"', content))

    reports = json.loads(
        (result.build_dir / "module_verification_reports.json").read_text("utf-8")
    )["reports"]
    component = reports["mod_vrep__scenarios__modern_module"]["components"][
        "comp__modern_component"
    ]
    documents = {
        document_id
        for work_product in component["work_products"].values()
        for document_id in work_product["documents"]
    }
    assert set(component["requirements"]["items"]) == linked_needs(
        "comp_req__", "component-requirements", '<section id="component-architecture">'
    )
    assert set(component["architecture"]["items"]) == linked_needs(
        "comp_arc_", "component-architecture", '<section id="code-coverage">'
    )
    assert documents == linked_needs(
        "doc__", "verification-safety-analysis-documents", "</article>"
    )

    # And no section is compared while empty
    assert component["requirements"]["items"]
    assert component["architecture"]["items"]
    assert documents


@pytest.mark.bazel_slow
def test_linked_component_requires_parent_context():
    """A linked component cannot build standalone without its external Needs."""
    # The linked component intentionally omits that external Needs input. The
    # standalone build must therefore fail while resolving its derived_from
    # link to the platform feature requirement.
    with pytest.raises(RuntimeError) as exc_info:
        run_scenario(
            "build",
            "reference_integration/modern_module/docs/components/component",
            ":docs_bundle.__internal__.needs_local",
        )
    assert "feat_req__platform__feature" in str(exc_info.value)


@pytest.mark.bazel_slow
def test_reference_integration_builds_with_platform_requirements():
    """Mount modules and render nested component source-code links."""
    result = run_scenario("run", "reference_integration", ":docs")

    # The top-level site imports the platform's public ``docs`` target, so its
    # feature link is rendered before the module mounts are traversed.
    html = (result.build_dir / "index.html").read_text(encoding="utf-8")
    assert (
        "score-platform/main/platform/feature.html#feat_req__platform__feature" in html
    )
    # Source links are rendered on the mounted component pages, not on this
    # top-level page, because the needs themselves are owned by each component.
    modern_component_html = (
        result.build_dir
        / "modules"
        / "modern_module"
        / "components"
        / "component"
        / "index.html"
    ).read_text(encoding="utf-8")
    assert "modern_module/docs/components/component/implementation.py#L17" in (
        modern_component_html
    )
    # The module page and its nested component page must be present after
    # composition; the source link is checked above on the component page.
    assert (result.build_dir / "modules" / "modern_module" / "index.html").is_file()
    assert (
        result.build_dir
        / "modules"
        / "modern_module"
        / "components"
        / "component"
        / "index.html"
    ).is_file()


@pytest.mark.bazel_cached
def test_bundle_metadata_is_added_to_the_explicit_primary_need():
    """A component bundle contributes its direct Bazel targets to its Need.

    The fixture's bundle uses the generic Bazel target name ``docs_bundle`` but
    explicitly selects ``comp__modern_component``. This proves that the
    association is independent of the bundle name.
    """
    result = run_scenario("build", "reference_integration", ":needs_json")
    assert result.artifacts is not None

    needs = load_needs(result.artifacts["needs.json"])
    # The Need is selected by the bundle's explicit ``primary_need_id``.
    component_need = needs["comp__modern_component"]
    assert isinstance(component_need, dict)
    component_package = "@@" + (
        bazel_package(
            scenario_package(
                "reference_integration/modern_module/docs/components/component"
            )
        ).label
    )
    assert json.loads(str(component_need["bazel_target"])) == [
        f"{component_package}:component_sources",
        f"{component_package}:implementation",
    ]
    assert json.loads(str(component_need["bazel_type"])) == ["filegroup", "cc_library"]


@pytest.mark.bazel_cached
@pytest.mark.parametrize(
    ("bundle_name", "expected_files", "expected_link_files"),
    [
        pytest.param(
            "docs_bundle",
            (
                "component/api.h",
                "component/implementation.cc",
                "component/implementation.py",
                "component/detail/support.cc",
                "component/generated/config.def",
                "unlinked_component/api.h",
            ),
            (
                "component/implementation.py",
                "component/detail/support.cc",
                "unlinked_component/api.h",
            ),
            id="local_support_reached_only_through_sibling",
        ),
        pytest.param(
            "selected_sibling_api",
            (
                "component/api.h",
                "component/detail/support.cc",
                "unlinked_component/api.h",
            ),
            ("component/detail/support.cc", "unlinked_component/api.h"),
            id="explicit_sibling_api_excludes_its_sibling_implementation",
        ),
    ],
)
def test_component_files_and_sourcelinks_share_the_component_boundary(
    bundle_name: str,
    expected_files: tuple[str, ...],
    expected_link_files: tuple[str, ...],
):
    """Explicit selections and local leaves survive foreign dependency paths.

    The linked component reaches its local support library only through the
    sibling implementation. The second bundle explicitly selects the sibling's
    header-only API, which depends on that same sibling implementation. In both
    cases the implementation's files and marker are excluded, while the local
    support files and marker are retained. The selected API's own header and
    marker must also survive despite its out-of-package label.
    """
    scenario = "reference_integration/modern_module/docs/components/component"
    location = bazel_package(scenario_package(scenario))
    package = location.label
    components_prefix = package[2:].rsplit("/", 1)[0] + "/"
    # Other scenario builds may leave this target cached in multiple Bazel
    # configurations. Inspect only the current top-level configuration.
    result = run_bazel(
        [
            "cquery",
            f"config({package}:{bundle_name}.__internal__.files, target)",
            "--output=starlark",
            '--starlark:expr="\\n".join([f.short_path for f in target.files.to_list()])',
        ],
        cwd=location.cwd,
    )
    assert sorted(result.stdout.splitlines()) == sorted(
        components_prefix + path for path in expected_files
    )

    run_scenario("build", scenario, f":{bundle_name}.__internal__.sourcelinks_json")
    cache = built_output(
        scenario_package(scenario), f"{bundle_name}.__internal__.sourcelinks_json.json"
    )
    links = json.loads(cache.read_text(encoding="utf-8"))
    # Repository metadata entries have no file; compare the actual code links.
    assert {link["file"] for link in links if "file" in link} == {
        components_prefix + path for path in expected_link_files
    }
