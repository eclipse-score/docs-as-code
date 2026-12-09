# *******************************************************************************
# Copyright (c) 2026 Contributors to the Eclipse Foundation
#
# See the NOTICE file(s) distributed with this work for additional
# information regarding copyright ownership.
#
# This program and the accompanying materials are made available under the
# terms of the Apache License, Version 2.0 which is available at
# https://www.apache.org/licenses/LICENSE-2.0
#
# SPDX-License-Identifier: Apache-2.0
# *******************************************************************************
"""Tests for the handler that lets the sphinx-mounts path check accept assets."""

import inspect
from pathlib import Path
from types import SimpleNamespace
from typing import cast

from score_pytest.attribute_plugin import add_test_properties
from sphinx.application import Sphinx
from sphinx.environment import BuildEnvironment
from sphinx_mounts import extension
from sphinx_mounts.mounter import (
    DocRoot,
    _is_within_any,  # pyright: ignore[reportPrivateUsage] - the function the path check uses
)

from src.extensions.score_mounts import (
    _allow_asset_roots,  # pyright: ignore[reportPrivateUsage] - white-box unit test
)
from src.extensions.score_mounts._resolver import (
    AssetSpec,
    BundleMetadata,
    MountsManifest,
    MountSpec,
)

# Two mounted pages as in the nested_bundles scenario: the child page and
# the page of the parent that mounts the child.
DOCNAME = "concepts/child/index"
PARENT_DOCNAME = "concepts/index"
CHILD = "@@//nested_bundles:child"
PARENT = "@@//nested_bundles:parent"


def _mount_of(bundle_label: str) -> MountSpec:
    """The mount entry of a bundle; only its bundle matters here."""
    return MountSpec(
        src_root="",
        runtime_path="",
        mount_at="",
        bundle=BundleMetadata(label=bundle_label),
    )


def _asset(
    mount_at: str, *, is_directory: bool = False, bundle: str = CHILD
) -> AssetSpec:
    """Make an asset entry. The location fields are not used by the handler."""
    return AssetSpec(
        mount_at=mount_at,
        src_root="",
        runtime_path="",
        generated=False,
        external=False,
        is_directory=is_directory,
        bundle_label=bundle,
    )


def _run_handler(
    tmp_path: Path, asset_paths: dict[str, Path], assets: list[AssetSpec] | None = None
) -> dict[str, DocRoot]:
    """Run the handler for a child page and a parent page. Give the new doc roots.

    ``assets`` defaults to one file asset of the child for each table entry.
    """
    if assets is None:
        assets = [_asset(mount_at) for mount_at in asset_paths]
    roots: dict[str, DocRoot] = {}
    for docname, folder in ((DOCNAME, "child"), (PARENT_DOCNAME, "parent")):
        bundle_dir = tmp_path / "bundle" / folder
        bundle_dir.mkdir(parents=True, exist_ok=True)
        roots[docname] = DocRoot(roots=(bundle_dir,), path_check="error", label="x")
    project = SimpleNamespace(_doc_roots=roots)
    env = SimpleNamespace(
        project=project,
        _score_document_mounts={
            DOCNAME: _mount_of(CHILD),
            PARENT_DOCNAME: _mount_of(PARENT),
        },
    )
    app = SimpleNamespace(
        _score_mounts_manifest=MountsManifest(mounts=[], assets=assets),
        _score_asset_paths=asset_paths,
        env=env,
    )
    _allow_asset_roots(cast(Sphinx, app), cast(BuildEnvironment, env))
    return cast(dict[str, DocRoot], project._doc_roots)


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_asset_location_becomes_a_root_of_the_page_of_its_bundle(
    tmp_path: Path,
) -> None:
    """The handler adds the resolved asset location. The other fields stay."""
    real_asset = tmp_path / "workspace" / "pkg" / "logo.png"
    real_asset.parent.mkdir(parents=True)
    real_asset.write_bytes(b"png")
    # In the sandbox, an asset file is a symlink into the workspace.
    sandbox_asset = tmp_path / "sandbox" / "pkg" / "logo.png"
    sandbox_asset.parent.mkdir(parents=True)
    sandbox_asset.symlink_to(real_asset)

    doc_root = _run_handler(tmp_path, {"concepts/child/api/logo.png": sandbox_asset})[
        DOCNAME
    ]

    assert doc_root.roots == (tmp_path / "bundle" / "child", real_asset)
    assert (doc_root.path_check, doc_root.label) == ("error", "x")


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_sandbox_folder_asset_allows_the_files_in_it(tmp_path: Path) -> None:
    """In the sandbox, a folder asset is a real folder, and each file in it is
    a symlink to the execroot. The files resolve to the execroot, so the
    execroot folder must be the root, not the sandbox folder."""
    execroot_dir = tmp_path / "execroot" / "bazel-out" / "doxygen_html"
    (execroot_dir / "files").mkdir(parents=True)
    (execroot_dir / "doxygen.css").write_text("body {}", encoding="utf-8")
    (execroot_dir / "files" / "page.html").write_text("<html/>", encoding="utf-8")
    sandbox_dir = tmp_path / "sandbox" / "bazel-out" / "doxygen_html"
    (sandbox_dir / "files").mkdir(parents=True)
    for relative in ("doxygen.css", "files/page.html"):
        (sandbox_dir / relative).symlink_to(execroot_dir / relative)

    roots = _run_handler(
        tmp_path,
        {"concepts/child/api/doxygen_html": sandbox_dir},
        [_asset("concepts/child/api/doxygen_html", is_directory=True)],
    )[DOCNAME].roots

    assert roots == (tmp_path / "bundle" / "child", execroot_dir)
    # The path check resolves each file before it compares.
    for relative in ("doxygen.css", "files/page.html"):
        assert _is_within_any(roots, (sandbox_dir / relative).resolve())


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_files_outside_the_bundle_and_the_assets_still_escape(tmp_path: Path) -> None:
    """Only the asset itself is allowed, not its folder or the bundle's parent."""
    asset = tmp_path / "workspace" / "pkg" / "logo.png"
    asset.parent.mkdir(parents=True)
    asset.write_bytes(b"png")

    roots = _run_handler(tmp_path, {"concepts/child/api/logo.png": asset})[
        DOCNAME
    ].roots

    assert _is_within_any(roots, asset)
    assert _is_within_any(roots, tmp_path / "bundle" / "child" / "page.rst")
    # A page that uses ``../BUILD`` or a file next to the asset still fails.
    assert not _is_within_any(roots, tmp_path / "bundle" / "BUILD")
    assert not _is_within_any(roots, tmp_path / "workspace" / "pkg" / "BUILD")


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_no_assets_leaves_the_doc_roots_unchanged(tmp_path: Path) -> None:
    """Without assets, the handler does not change the roots."""
    roots = _run_handler(tmp_path, {})[DOCNAME].roots

    assert roots == (tmp_path / "bundle" / "child",)


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_host_without_mounts_is_left_alone(tmp_path: Path) -> None:
    """Without mounts, sphinx-mounts keeps the Sphinx ``Project``. It has no
    ``_doc_roots`` and no path check, so the handler does nothing."""
    project = SimpleNamespace()
    app = SimpleNamespace(
        _score_mounts_manifest=MountsManifest(
            mounts=[], assets=[_asset("x/assets/index.html")]
        ),
        _score_asset_paths={"x/assets/index.html": tmp_path / "index.html"},
    )
    env = SimpleNamespace(project=project)

    _allow_asset_roots(cast(Sphinx, app), cast(BuildEnvironment, env))

    assert not hasattr(project, "_doc_roots")


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_each_page_allows_only_the_assets_of_its_own_bundle(tmp_path: Path) -> None:
    """The child page gets the child's asset, the parent page gets the
    parent's asset. A parent page that uses the child's asset escapes."""
    child_asset = tmp_path / "workspace" / "child" / "logo.png"
    parent_asset = tmp_path / "workspace" / "parent" / "manual.pdf"
    for asset in (child_asset, parent_asset):
        asset.parent.mkdir(parents=True)
        asset.write_bytes(b"x")

    doc_roots = _run_handler(
        tmp_path,
        {
            "concepts/child/api/logo.png": child_asset,
            "concepts/manual.pdf": parent_asset,
        },
        [
            _asset("concepts/child/api/logo.png", bundle=CHILD),
            _asset("concepts/manual.pdf", bundle=PARENT),
        ],
    )

    assert doc_roots[DOCNAME].roots == (tmp_path / "bundle" / "child", child_asset)
    assert doc_roots[PARENT_DOCNAME].roots == (
        tmp_path / "bundle" / "parent",
        parent_asset,
    )
    assert not _is_within_any(doc_roots[PARENT_DOCNAME].roots, child_asset)
    assert not _is_within_any(doc_roots[DOCNAME].roots, parent_asset)


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_page_without_a_bundle_keeps_its_doc_root(tmp_path: Path) -> None:
    """A mounted page that has no bundle (a data mount) gets no asset."""
    asset = tmp_path / "workspace" / "logo.png"
    asset.parent.mkdir(parents=True)
    asset.write_bytes(b"png")
    doc_root = DocRoot(roots=(tmp_path / "data",), path_check="error", label="x")
    project = SimpleNamespace(_doc_roots={"data/page": doc_root})
    env = SimpleNamespace(project=project, _score_document_mounts={})
    app = SimpleNamespace(
        _score_mounts_manifest=MountsManifest(mounts=[], assets=[_asset("logo.png")]),
        _score_asset_paths={"logo.png": asset},
        env=env,
    )

    _allow_asset_roots(cast(Sphinx, app), cast(BuildEnvironment, env))

    assert project._doc_roots == {"data/page": doc_root}


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_sphinx_mounts_still_checks_paths_with_doc_roots() -> None:
    """The handler uses private names of sphinx-mounts 0.2.0.

    If this test fails, sphinx-mounts changed how its path check finds the
    allowed folders. Then ``_allow_asset_roots`` must change too.
    """
    assert {"roots", "path_check"} <= set(DocRoot._fields)
    check = inspect.getsource(
        extension._on_check_path_confinement  # pyright: ignore[reportPrivateUsage] - see docstring
    )
    assert "_doc_roots" in check
    assert "doc_root.roots" in check
