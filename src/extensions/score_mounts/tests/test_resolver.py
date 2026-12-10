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
"""Unit tests for the mounts manifest loader (``_resolver``).

These cover the pure parsing layer only: reading the synchronized producer
format into ``MountSpec`` objects and resolving source roots in runfiles versus
an exec root."""

import json
from pathlib import Path
from typing import cast

import pytest
from score_pytest.attribute_plugin import add_test_properties

from src.extensions.score_mounts._resolver import (
    AssetSpec,
    BazelTarget,
    BundleMetadata,
    MountSpec,
    find_asset,
    load_mounts_manifest,
    resolve_asset_paths,
    resolve_location,
    resolve_source_files,
)


def _write_manifest(
    tmp_path: Path,
    payload: dict[str, object],
) -> Path:
    """Write one complete producer-shaped manifest fixture."""
    # The producer always writes ``assets``; a test's own list overrides it.
    payload = {"assets": [], **payload}
    if isinstance(payload.get("mounts"), list):
        mounts: list[object] = []
        for raw_entry in cast("list[object]", payload["mounts"]):
            if isinstance(raw_entry, dict):
                entry = cast("dict[str, object]", raw_entry)
                mounts.append(
                    {
                        "src_root": "",
                        "runtime_path": "",
                        "mount_at": "",
                        "attach_to": "",
                        "entry_doc": "index",
                        "external": False,
                        "repository": "",
                        "generated": False,
                        "data": [],
                        "root_bundle": False,
                        "bundle": {
                            "label": "@@//:test_bundle",
                            "name": "test_bundle",
                            "code_targets": [],
                        },
                        **entry,
                    }
                )
            else:
                mounts.append(raw_entry)
        payload = {**payload, "mounts": mounts}
    tmp_path.mkdir(parents=True, exist_ok=True)
    manifest = tmp_path / "_mounts_manifest.json"
    manifest.write_text(json.dumps(payload), encoding="utf-8")
    return manifest


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_load_single_entry(tmp_path: Path) -> None:
    """Load one mount from a manifest."""
    manifest = _write_manifest(
        tmp_path,
        {
            "mounts": [
                {
                    "src_root": "src/docs",
                    "runtime_path": "src/docs_dir",
                    "mount_at": "internals/code_docs",
                }
            ],
        },
    )
    result = load_mounts_manifest(str(manifest))
    assert result is not None
    assert result.mounts == [
        MountSpec(
            src_root="src/docs",
            runtime_path="src/docs_dir",
            mount_at="internals/code_docs",
            bundle=BundleMetadata(
                label="@@//:test_bundle",
                name="test_bundle",
            ),
        )
    ]


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_load_manifest_without_assets(tmp_path: Path) -> None:
    """An empty ``assets`` list loads as no assets."""
    manifest = _write_manifest(tmp_path, {"mounts": []})

    assert load_mounts_manifest(manifest).assets == []


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_load_assets_in_manifest_order(tmp_path: Path) -> None:
    """Load a source file and a generated folder as asset specs, in order."""
    manifest = _write_manifest(
        tmp_path,
        {
            "mounts": [],
            "assets": [
                {
                    "mount_at": "api/assets/logo.svg",
                    "src_root": "extra/assets/logo.svg",
                    "runtime_path": "extra/assets/logo.svg",
                    "generated": False,
                    "external": False,
                    "is_directory": False,
                    "bundle": {"label": "@@//extra:docs"},
                },
                {
                    "mount_at": "api/doxygen",
                    "src_root": "bazel-out/k8-fastbuild/bin/extra/doxygen",
                    "runtime_path": "extra/doxygen",
                    "generated": True,
                    "external": False,
                    "is_directory": True,
                    "bundle": {"label": "@@//extra:docs"},
                },
            ],
        },
    )

    assert load_mounts_manifest(manifest).assets == [
        AssetSpec(
            mount_at="api/assets/logo.svg",
            src_root="extra/assets/logo.svg",
            runtime_path="extra/assets/logo.svg",
            generated=False,
            external=False,
            is_directory=False,
            bundle_label="@@//extra:docs",
        ),
        AssetSpec(
            mount_at="api/doxygen",
            src_root="bazel-out/k8-fastbuild/bin/extra/doxygen",
            runtime_path="extra/doxygen",
            generated=True,
            external=False,
            is_directory=True,
            bundle_label="@@//extra:docs",
        ),
    ]


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_load_entry_with_attach_to_and_entry_doc(tmp_path: Path) -> None:
    """Load mount attachment and entry-document metadata."""
    manifest = _write_manifest(
        tmp_path,
        {
            "mounts": [
                {
                    "src_root": "src/docs",
                    "runtime_path": "src/docs_dir",
                    "mount_at": "x",
                    "attach_to": "internals/index",
                    "entry_doc": "start",
                }
            ],
        },
    )
    spec = load_mounts_manifest(str(manifest)).mounts[0]
    assert spec.attach_to == "internals/index"
    assert spec.entry_doc == "start"


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_load_bundle_metadata_and_direct_targets(tmp_path: Path) -> None:
    """Decode bundle identity and direct target pairs from the manifest."""
    manifest = _write_manifest(
        tmp_path,
        {
            "mounts": [
                {
                    "src_root": "docs",
                    "runtime_path": "docs",
                    "mount_at": "component",
                    "root_bundle": True,
                    "bundle": {
                        "label": "@@//pkg:memory",
                        "name": "memory",
                        "bazel_module": "score_memory",
                        "package": "pkg",
                        "primary_need_id": "comp__memory",
                        "code_targets": [
                            {"label": "@@//pkg:memory_core", "type": "cc_library"},
                            {"label": "@@//pkg:memory_api", "type": "cc_library"},
                        ],
                    },
                }
            ],
        },
    )

    result = load_mounts_manifest(manifest)

    assert result.mounts[0].root_bundle is True
    assert result.mounts[0].bundle == BundleMetadata(
        label="@@//pkg:memory",
        name="memory",
        bazel_module="score_memory",
        package="pkg",
        primary_need_id="comp__memory",
        code_targets=(
            BazelTarget(label="@@//pkg:memory_core", type="cc_library"),
            BazelTarget(label="@@//pkg:memory_api", type="cc_library"),
        ),
    )


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_load_entry_with_toctree_index(tmp_path: Path) -> None:
    """Load the configured toctree index."""
    manifest = _write_manifest(
        tmp_path,
        {
            "mounts": [
                {
                    "src_root": "src/docs",
                    "runtime_path": "src/docs_dir",
                    "mount_at": "x",
                    "attach_to": "internals/index",
                    "toctree_index": 1,
                }
            ],
        },
    )
    spec = load_mounts_manifest(str(manifest)).mounts[0]
    assert spec.toctree_index == 1


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_load_entry_without_toctree_index_defaults_to_zero(tmp_path: Path) -> None:
    """Older manifests lack the field; they must extend the first toctree."""
    manifest = _write_manifest(
        tmp_path,
        {
            "mounts": [
                {
                    "src_root": "src/docs",
                    "runtime_path": "src/docs_dir",
                    "mount_at": "x",
                    "attach_to": "internals/index",
                }
            ],
        },
    )
    spec = load_mounts_manifest(str(manifest)).mounts[0]
    assert spec.toctree_index == 0


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_external_mount_keeps_execroot_and_runfiles_locations(tmp_path: Path) -> None:
    """Preserve both source locations for an external mount."""
    manifest = _write_manifest(
        tmp_path,
        {
            "mounts": [
                {
                    "src_root": "src/docs",
                    "runtime_path": "src/docs_dir",
                    "mount_at": "x",
                },
                {
                    "src_root": "external/score_process_description+/docs_as_mount",
                    "runtime_path": "../score_process_description+/docs_as_mount",
                    "mount_at": "process",
                    "external": True,
                    "repository": "score_process_description+",
                },
            ],
        },
    )
    specs = load_mounts_manifest(str(manifest)).mounts
    assert specs[0].src_root == "src/docs"
    assert specs[1].src_root == "external/score_process_description+/docs_as_mount"
    assert specs[1].external is True
    assert specs[1].repository == "score_process_description+"


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_external_mount_uses_execroot_path_in_sandbox(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Resolve external mount paths from the execroot in a sandbox."""
    monkeypatch.chdir(tmp_path)
    manifest = _write_manifest(
        tmp_path,
        {
            "mounts": [
                {
                    "src_root": "external/score_process_description+/docs_as_mount",
                    "runtime_path": "../score_process_description+/docs_as_mount",
                    "mount_at": "process",
                    "external": True,
                }
            ]
        },
    )
    spec = load_mounts_manifest(manifest).mounts[0]
    assert resolve_location(spec, None) == (
        tmp_path / "external" / "score_process_description+" / "docs_as_mount"
    )


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_external_mount_uses_runfiles_root_under_bazel_run(tmp_path: Path) -> None:
    """Resolve external mount paths from the runfiles root."""
    manifest = _write_manifest(
        tmp_path / "_main" / "package",
        {
            "mounts": [
                {
                    "src_root": "external/score_process_description+/docs_as_mount",
                    "runtime_path": "../score_process_description+/docs_as_mount",
                    "mount_at": "process",
                    "external": True,
                }
            ]
        },
    )
    spec = load_mounts_manifest(manifest).mounts[0]
    assert resolve_location(
        spec,
        tmp_path / "workspace",
        tmp_path,
    ) == (tmp_path / "score_process_description+" / "docs_as_mount")


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_generated_source_mount_uses_bazel_bin_under_bazel_run(tmp_path: Path) -> None:
    """Translate an execroot-relative generated source to workspace bazel-bin."""
    manifest = _write_manifest(
        tmp_path,
        {
            "mounts": [
                {
                    "src_root": "bazel-out/k8-fastbuild/bin/pkg/generated",
                    "runtime_path": "bazel-out/k8-fastbuild/bin/pkg/generated",
                    "mount_at": "generated",
                    "generated": True,
                }
            ]
        },
    )
    spec = load_mounts_manifest(manifest).mounts[0]

    assert (
        resolve_location(
            spec,
            tmp_path / "workspace",
            tmp_path / "workspace" / "docs.runfiles",
        )
        == tmp_path / "workspace" / "bazel-bin" / "pkg" / "generated"
    )


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_generated_root_source_mount_uses_bazel_bin_under_bazel_run(
    tmp_path: Path,
) -> None:
    """Translate a generated root-level source to the bazel-bin directory."""
    manifest = _write_manifest(
        tmp_path,
        {
            "mounts": [
                {
                    "src_root": "bazel-out/k8-fastbuild/bin",
                    "runtime_path": "bazel-out/k8-fastbuild/bin",
                    "mount_at": "generated",
                    "generated": True,
                }
            ]
        },
    )
    spec = load_mounts_manifest(manifest).mounts[0]

    assert (
        resolve_location(spec, tmp_path / "workspace")
        == tmp_path / "workspace" / "bazel-bin"
    )


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_explicit_source_files_resolve_below_original_root(tmp_path: Path) -> None:
    """Resolve an explicit file allowlist without copying its source files."""
    source_root = tmp_path / "workspace" / "docs"
    source_root.mkdir(parents=True)
    (source_root / "index.rst").write_text("Index", encoding="utf-8")
    (source_root / "guide.rst").write_text("Guide", encoding="utf-8")
    manifest = _write_manifest(
        tmp_path,
        {
            "mounts": [
                {
                    "src_root": "docs",
                    "runtime_path": "docs",
                    "mount_at": "generated",
                    "files": ["index.rst", "guide.rst"],
                }
            ]
        },
    )
    spec = load_mounts_manifest(manifest).mounts[0]

    assert resolve_source_files(
        spec,
        tmp_path / "workspace",
    ) == [source_root / "index.rst", source_root / "guide.rst"]


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_generated_source_mount_uses_execroot_in_sandbox(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keep the generated source's execroot path inside a sandbox."""
    monkeypatch.chdir(tmp_path)
    manifest = _write_manifest(
        tmp_path,
        {
            "mounts": [
                {
                    "src_root": "bazel-out/k8-fastbuild/bin/pkg/generated",
                    "runtime_path": "bazel-out/k8-fastbuild/bin/pkg/generated",
                    "mount_at": "generated",
                    "generated": True,
                }
            ]
        },
    )
    spec = load_mounts_manifest(manifest).mounts[0]

    assert resolve_location(spec, None) == (
        tmp_path / "bazel-out" / "k8-fastbuild" / "bin" / "pkg" / "generated"
    )


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_asset_paths_map_mounted_paths_to_real_locations(tmp_path: Path) -> None:
    """The table gives a checked-in asset in the workspace and a generated asset in bazel-bin."""
    manifest = _write_manifest(
        tmp_path,
        {
            "mounts": [],
            "assets": [
                {
                    "mount_at": "api/logo.svg",
                    "src_root": "pkg/logo.svg",
                    "runtime_path": "pkg/logo.svg",
                    "generated": False,
                    "external": False,
                    "is_directory": False,
                    "bundle": {"label": "@@//extra:docs"},
                },
                {
                    "mount_at": "api/doxygen",
                    "src_root": "bazel-out/k8-fastbuild/bin/pkg/doxygen",
                    "runtime_path": "pkg/doxygen",
                    "generated": True,
                    "external": False,
                    "is_directory": True,
                    "bundle": {"label": "@@//extra:docs"},
                },
            ],
        },
    )
    workspace = tmp_path / "workspace"

    assert resolve_asset_paths(load_mounts_manifest(manifest).assets, workspace) == {
        "api/logo.svg": workspace / "pkg" / "logo.svg",
        "api/doxygen": workspace / "bazel-bin" / "pkg" / "doxygen",
    }


_ASSET_PATHS = {
    "api/logo.svg": Path("/ws/pkg/logo.svg"),
    "api/doxygen": Path("/ws/bazel-bin/pkg/doxygen"),
}


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
@pytest.mark.parametrize(
    ("mounted_path", "expected"),
    [
        # The path is a file asset.
        ("api/logo.svg", Path("/ws/pkg/logo.svg")),
        # The path is a folder asset, or a file in that folder.
        ("api/doxygen", Path("/ws/bazel-bin/pkg/doxygen")),
        (
            "api/doxygen/files/page.html",
            Path("/ws/bazel-bin/pkg/doxygen/files/page.html"),
        ),
        # A path that starts with "/" is not an asset path.
        ("/api/logo.svg", None),
        # The function removes "x/../" before it looks for the path.
        ("api/x/../logo.svg", Path("/ws/pkg/logo.svg")),
        # No asset agrees with these paths. Sphinx uses its own result.
        ("api/missing.png", None),
        ("other/logo.svg", None),
    ],
)
def test_find_asset(mounted_path: str, expected: Path | None) -> None:
    """Find a mounted path in the asset table."""
    assert find_asset(_ASSET_PATHS, mounted_path) == expected
