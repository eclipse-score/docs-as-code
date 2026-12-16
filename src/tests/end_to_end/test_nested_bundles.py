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
"""nested_bundles: a parent bundle composes a child bundle below its own mount."""

import json
import re
from pathlib import Path
from typing import cast

import pytest
from score_pytest.attribute_plugin import add_test_properties

from src.tests.end_to_end.helpers import (
    GITHUB_EDIT_URL,
    GITHUB_ENV,
    TEST_ROOT,
    assert_no_compatibility_findings,
    bazel_package,
    built_output,
    edit_link,
    load_needs,
    repo_root,
    run_bazel,
    run_scenario,
    scenario_package,
    toctree_links,
    toctrees,
)

SCENARIO = "nested_bundles"
PACKAGE = scenario_package(SCENARIO)
# Edit links are relative to the git root, Bazel paths (source link locations,
# bundle data) to the scenarios module.
SCENARIO_PATH = (TEST_ROOT / PACKAGE).relative_to(repo_root()).as_posix()
MODULE_PATH = bazel_package(PACKAGE).label.removeprefix("//")
PARENT_MOUNT = "concepts/example_bundle"
# The label that Bazel writes for the child bundle (``str(ctx.label)``).
CHILD_LABEL = f"@@//{MODULE_PATH}:child"
CHILD_MOUNT = f"{PARENT_MOUNT}/child"


# Every asset of :child_asset_files, by its path below the child's "api"
# mount, with (generated, is_directory).
CHILD_ASSETS = {
    "child_assets/diagram.svg": (False, False),
    "child_assets/example_api.cpp": (False, False),
    "child_assets/notes.md": (False, False),
    "child_assets/sequence.puml": (False, False),
    "child_assets/snippet.rst": (False, False),
    "doxygen_html": (True, True),
    "logo.png": (True, False),
    "manual.pdf": (True, False),
}
GENERATED_ASSETS = {path for path, (generated, _) in CHILD_ASSETS.items() if generated}


def _manifest(target: str) -> dict[str, object]:
    """Build a composition manifest target and return its JSON."""
    run_scenario("build", SCENARIO, f":{target}")
    return json.loads(
        built_output(PACKAGE, f"{target}.json").read_text(encoding="utf-8")
    )


def _manifest_mounts(target: str) -> list[dict[str, object]]:
    """Return the mount entries of a composition manifest target."""
    return cast("list[dict[str, object]]", _manifest(target)["mounts"])


def _manifest_assets(target: str) -> dict[str, tuple[bool, bool]]:
    """Return each asset of a manifest target as path -> (generated, is_directory)."""
    assets = cast("list[dict[str, object]]", _manifest(target)["assets"])
    return {
        cast("str", a["mount_at"]): (bool(a["generated"]), bool(a["is_directory"]))
        for a in assets
    }


def _manifest_asset_owners(target: str) -> set[str]:
    """Return the labels of the bundles that own the assets of a manifest target."""
    assets = cast("list[dict[str, dict[str, str]]]", _manifest(target)["assets"])
    return {a["bundle"]["label"] for a in assets}


@pytest.fixture(scope="module")
def build_dir() -> Path:
    # GITHUB_ENV makes the "Edit on GitHub" links render, as they do in CI.
    return run_scenario("run", SCENARIO, ":docs", env=GITHUB_ENV).build_dir


@pytest.fixture(scope="module")
def needs() -> dict[str, dict[str, object]]:
    result = run_scenario("build", SCENARIO, ":needs_json")
    assert result.artifacts is not None
    return cast(
        "dict[str, dict[str, object]]", load_needs(result.artifacts["needs.json"])
    )


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_parent_is_linked_from_the_toctree_selected_by_toctree_index(
    build_dir: Path,
):
    """toctree_index = 1 attaches the parent to the second toctree of
    concepts/index.rst ("Mounted bundles") and leaves the first one empty."""
    assert toctrees(build_dir / "concepts" / "index.html") == [
        [],
        ["example_bundle/index.html"],
    ]


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_child_is_mounted_below_the_parent_at_its_entry_doc(build_dir: Path):
    """The child's mount_at is relative to the parent, and the parent links
    the child's entry_doc ("landing"), not its index."""
    assert toctree_links(build_dir / PARENT_MOUNT / "index.html") == [
        "child/landing.html"
    ]
    assert toctree_links(build_dir / CHILD_MOUNT / "landing.html") == ["index.html"]


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_nested_page_edit_link_points_to_its_real_source(build_dir: Path):
    """The edit link uses the child's file in the repository, not the path
    the page gets from the two nested mounts."""
    link = edit_link(build_dir / CHILD_MOUNT / "landing.html")

    assert link is not None, "nested page has no edit link"
    assert link == f"{GITHUB_EDIT_URL}/{SCENARIO_PATH}/child/landing.rst"


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_mounted_page_reads_its_assets(build_dir: Path):
    """The mounted child page uses image, literalinclude, include and uml on
    asset files. The files are not next to the page; the asset table finds them."""
    page = (build_dir / CHILD_MOUNT / "index.html").read_text(encoding="utf-8")

    # image: a checked-in and a generated picture, copied to _images.
    for picture in ("diagram.svg", "logo.png"):
        assert f'src="../../../_images/{picture}"' in page
        assert (build_dir / "_images" / picture).is_file()
    # literalinclude of a code file, and include of an .rst snippet.
    assert "example_api" in page
    assert "This snippet is an asset" in page
    # literalinclude of a file in a generated folder asset. In the sandbox
    # (needs_json, see the ``needs`` fixture) the path check also accepts it.
    # Pygments puts each CSS token in its own tag, so compare the text only.
    assert "body { color: black; }" in re.sub(r"<[^>]+>", "", page)
    # uml of a .puml file: PlantUML made an SVG from it.
    assert '<object data="../../../_images/plantuml-' in page


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_plain_links_reach_the_copied_asset_files(build_dir: Path):
    """A plain link does not make Sphinx copy a file. The HTML build copies
    each asset to its mounted path, so the link to the Doxygen folder and to
    the PDF works."""
    page_file = build_dir / CHILD_MOUNT / "index.html"
    page = page_file.read_text(encoding="utf-8")

    for href in ("api/doxygen_html/index.html", "api/manual.pdf"):
        assert f'href="{href}"' in page
        assert (page_file.parent / href).is_file(), f"link target missing: {href}"


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_folder_asset_is_copied_with_all_its_files(build_dir: Path):
    """The output has every file of the Doxygen folder, also in subfolders."""
    doxygen = build_dir / CHILD_MOUNT / "api" / "doxygen_html"

    assert sorted(
        path.relative_to(doxygen).as_posix()
        for path in doxygen.rglob("*")
        if path.is_file()
    ) == ["doxygen.css", "files/page.html", "index.html"]


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_rst_and_md_assets_are_not_pages(build_dir: Path):
    """An .rst or .md asset can be included, but Sphinx never makes a page of it."""
    for name in ("snippet.html", "notes.html"):
        assert not list(build_dir.rglob(name)), f"asset became a page: {name}"


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_docs_build_reports_no_compatibility_findings(build_dir: Path):
    """The HTML build finds no compatibility problem in external Needs."""
    assert_no_compatibility_findings(build_dir)


@pytest.mark.bazel_cached
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_nested_needs_are_exported_once_below_the_parent_mount(
    needs: dict[str, dict[str, object]],
):
    """The export has each nested Need one time, below the mount of the parent."""
    assert {
        need_id: need["docname"] for need_id, need in needs.items()
    } == dict.fromkeys(
        [
            "gd_req__end_to_end_nested_bundle",
            "rl__end_to_end",
            "tool_req__end_to_end_nested_bundle",
            "wf__end_to_end",
            "wp__end_to_end",
        ],
        f"{PARENT_MOUNT}/index",
    )
    assert needs["tool_req__end_to_end_nested_bundle"]["satisfies"] == [
        "gd_req__end_to_end_nested_bundle"
    ]


@pytest.mark.bazel_cached
@add_test_properties(
    partially_verifies=["tool_req__docs_dd_link_source_code_link"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_code_target_sources_are_collected_transitively_and_once(
    needs: dict[str, dict[str, object]],
):
    """Source links come through cc_binary -> cc_library, nested filegroups and
    a py_binary that the root and the child both list (reported once). The
    untagged example_main.cc contributes nothing."""
    # source_code_link is one string of "<url><><file>:<line>" entries.
    links = cast("str", needs["tool_req__end_to_end_nested_bundle"]["source_code_link"])

    assert sorted(link.split("<>")[1] for link in links.split(", ")) == [
        f"{MODULE_PATH}/child/example.cc:1",
        f"{MODULE_PATH}/child/example.py:14",
        f"{MODULE_PATH}/child/filegroup_source.py:14",
    ]


@pytest.mark.bazel_cached
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_bundle_data_stays_with_the_mount_that_declares_it():
    """Only :parent declares data; the root and the child get none of it.

    The data file is not rendered into any page, so the mounts manifest is
    the only place that shows which mount owns it.
    """
    data = {
        mount["mount_at"]: [
            data_file["src_root"]
            for data_file in cast("list[dict[str, object]]", mount["data"])
        ]
        for mount in _manifest_mounts("_mounts_manifest")
    }

    assert data == {
        "": [],
        PARENT_MOUNT: [f"{MODULE_PATH}/generated/generated_output.txt"],
        CHILD_MOUNT: [],
    }


@pytest.mark.bazel_cached
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_mounts_manifest_places_each_mount_in_order():
    """Root, parent and child are listed in that order. The parent attaches to
    the second toctree of concepts/index, the child to the parent's mounted
    index, entering at its "landing" page."""
    mounts = _manifest_mounts("_mounts_manifest")

    assert [
        (m["mount_at"], m["attach_to"], m["entry_doc"], m["toctree_index"])
        for m in mounts
    ] == [
        ("", "", "index", 0),
        (PARENT_MOUNT, "concepts/index", "index", 1),
        (CHILD_MOUNT, f"{PARENT_MOUNT}/index", "landing", 0),
    ]


@pytest.mark.bazel_cached
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_aggregate_bundle_keeps_the_declared_bundle_order():
    """Bundles listed in a docs_bundle(bundles=...) keep their declaration order."""
    mounts = _manifest_mounts("ordered_aggregate_manifest")

    assert [(m["mount_at"], m["entry_doc"]) for m in mounts] == [
        ("first", "index"),
        ("second", "landing"),
    ]


@pytest.mark.bazel_cached
@pytest.mark.parametrize(
    ("target", "prefix"),
    [
        # The child's own Needs build.
        ("child.__internal__.local_manifest", "api"),
        # The host: child below parent below the host's mount.
        ("_mounts_manifest", f"{CHILD_MOUNT}/api"),
        # The same child mounted a second time, elsewhere.
        ("ordered_aggregate_manifest", "second/api"),
    ],
)
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_child_assets_follow_every_mount_of_the_child(target: str, prefix: str):
    """The mounted path of each asset type is <mount path>/api/<path relative
    to the package>, at each place where the child is mounted. The manifest
    lists .rst/.md assets as assets, not as pages. The child stays the owner
    of each asset, also when the asset goes through the parent."""
    assert _manifest_assets(target) == {
        f"{prefix}/{path}": flags for path, flags in CHILD_ASSETS.items()
    }
    assert _manifest_asset_owners(target) == {CHILD_LABEL}


@pytest.mark.bazel_cached
@pytest.mark.parametrize(
    "target",
    ["parent.__internal__.local_manifest", "docs_bundle.__internal__.local_manifest"],
)
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_own_only_manifests_skip_assets_of_child_bundles(target: str):
    """Parent and host mount no files themselves, so their own Needs builds
    list none of the child's assets."""
    assert _manifest_assets(target) == {}


# The child's asset files as an aquery input pattern.
_ASSET_INPUTS = (
    ".*nested_bundles/(child_assets/|doxygen_html|logo[.]png|manual[.]pdf).*"
)


@pytest.mark.bazel_cached
@pytest.mark.parametrize(
    ("target", "reads_assets"),
    [
        ("needs_json", True),
        # The child's own Needs build reads its own assets.
        ("child.__internal__.needs_local_builder", True),
        # The parent's own Needs build owns none of them.
        ("parent.__internal__.needs_local_builder", False),
    ],
)
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_needs_builds_read_the_assets_they_own(target: str, reads_assets: bool):
    """Needs builds fail on a missing image or literalinclude file, so the
    asset files are inputs of every Sphinx action that renders their pages."""
    package = bazel_package(PACKAGE)
    result = run_bazel(
        [
            "aquery",
            f"inputs('{_ASSET_INPUTS}', {package.label}:{target})",
            "--output=text",
        ],
        cwd=package.cwd,
    )
    assert ("Mnemonic:" in result.stdout) == reads_assets


@pytest.mark.bazel_cached
@pytest.mark.parametrize("target", ["docs", "live_preview"])
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_generated_assets_are_in_the_runfiles(target: str):
    """`bazel run` reads checked-in files from the workspace; generated assets
    exist only in bazel-out, so they must be in the runfiles."""
    package = bazel_package(PACKAGE)
    prefix = f"{package.label.removeprefix('//')}/"
    result = run_bazel(
        [
            "cquery",
            f"{package.label}:{target}",
            "--output=starlark",
            "--starlark:expr="
            "'\\n'.join([f.short_path for f in "
            "providers(target)['DefaultInfo'].default_runfiles.files.to_list()])",
        ],
        cwd=package.cwd,
    )
    runfiles = {
        line.removeprefix(prefix)
        for line in result.stdout.splitlines()
        if line.startswith(prefix)
    }
    missing = GENERATED_ASSETS - runfiles
    assert not missing, f"generated assets missing from runfiles: {missing}"


# Keep this test last in the file: docs_check writes into the same _build
# folder as :docs, with another builder.
@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_docs_check_passes_with_assets_in_a_mounted_page():
    """docs_check reads the asset files of the mounted child page, like
    needs_json (see the ``needs`` fixture)."""
    run_scenario("run", SCENARIO, ":docs_check")
