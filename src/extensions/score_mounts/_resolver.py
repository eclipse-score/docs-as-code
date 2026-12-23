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

"""Load the composition manifest emitted by Bazel.

All mount and asset paths are authored by Bazel (where ``File`` objects have real paths)
and shipped in a small JSON manifest. This module only *reads* that manifest — it
performs no label-to-path reconstruction. The caller provides the Bazel execution
context needed to resolve the manifest's ``short_path`` values safely."""

from __future__ import annotations

import json
import os
import posixpath
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Protocol, cast


@dataclass(frozen=True)
class BazelTarget:
    """One direct code target associated with a bundle.

    This is deliberately not just a Bazel label: the label identifies the
    target, while ``type`` carries ``ctx.rule.kind`` (for example
    ``cc_library`` or ``filegroup``). Both values are needed by consumers of
    the composition manifest.
    """

    # Canonical Bazel label, for example
    # ``@@//score/components/memory:implementation``.
    label: str
    # Bazel rule kind, for example ``cc_library`` or ``filegroup``. The rule
    # kind is not encoded in the label itself.
    type: str

    @classmethod
    def from_manifest_entry(cls, entry: dict[str, str]) -> BazelTarget:
        """Create a target from the producer-owned manifest representation."""
        return cls(label=entry["label"], type=entry["type"])


@dataclass(frozen=True)
class BundleMetadata:
    """Identity, primary Need, and direct targets of one bundle in a composition.

    ``MountSpec`` describes one physical source entry and its placement.
    ``BundleMetadata`` describes the logical bundle that declared that entry.
    A bundle can produce several mount entries after nesting and rebasing, so
    each of those ``MountSpec`` objects carries the same bundle metadata while
    retaining its own source and placement fields.
    """

    # Canonical Bazel label of the declaring bundle, for example
    # ``@@//score/components/memory:docs``.
    label: str = ""
    # The name passed to ``docs_bundle(name = ...)``, for example ``docs``.
    name: str = ""
    bazel_module: str = ""
    # Bazel package of the declaring bundle, for example
    # ``score/components/memory``. The root package is the empty string.
    package: str = ""
    # Targets declared directly by this bundle, for example
    # ``(BazelTarget("@@//score/components/memory:implementation", "cc_library"),)``.
    # Targets inherited from dependencies or nested bundles do not belong here.
    code_targets: tuple[BazelTarget, ...] = ()
    # The local Sphinx-Needs ID representing the primary subject of this
    # bundle. A bundle may contain many other Needs; this identifies the one
    # that receives metadata belonging to the bundle itself.
    primary_need_id: str = ""

    @classmethod
    def from_manifest_entry(cls, entry: dict[str, object]) -> BundleMetadata:
        """Create bundle metadata from one producer-owned manifest entry."""
        bundle = cast("dict[str, object]", entry["bundle"])
        targets = cast("list[dict[str, str]]", bundle["code_targets"])
        return cls(
            label=cast("str", bundle["label"]),
            name=cast("str", bundle["name"]),
            bazel_module=cast("str", bundle.get("bazel_module", "")),
            package=cast("str", bundle.get("package", "")),
            # Older manifests do not carry an explicit primary Need. Treat
            # the field as absent so those manifests remain readable while
            # avoiding any name-based fallback.
            primary_need_id=cast("str", bundle.get("primary_need_id", "")),
            code_targets=tuple(
                BazelTarget.from_manifest_entry(target) for target in targets
            ),
        )


class ResolvableSpec(Protocol):
    """The fields that ``resolve_location`` reads.

    ``MountSpec``, ``AssetSpec`` and ``DataFileSpec`` have these fields.
    The fields are read-only properties, so that frozen dataclasses agree
    with the Protocol.
    """

    # Why: with this Protocol, one function finds the location of mounts,
    # assets and data files, so they cannot use different rules.
    @property
    def generated(self) -> bool: ...
    @property
    def external(self) -> bool: ...
    @property
    def src_root(self) -> str: ...
    @property
    def runtime_path(self) -> str: ...


@dataclass(frozen=True)
class DataFileSpec:
    """One data file of a mount entry in the Mounts manifest.

    A bundle gives a data file to the build, but the file never becomes a page.
    The location fields are the same as in ``MountSpec`` and ``AssetSpec``.
    ``is_directory`` is the same as in ``AssetSpec``.
    """

    # Why the same location fields: then ``resolve_location`` finds the file
    # with the same rules. For example, an external data file resolves through
    # the runfiles under ``bazel run``, not through the execroot.
    src_root: str
    runtime_path: str
    generated: bool
    external: bool
    is_directory: bool

    @classmethod
    def from_manifest_entry(cls, entry: dict[str, object]) -> DataFileSpec:
        """Make one data file spec from one ``data`` item of a mount entry."""
        return cls(
            src_root=cast("str", entry["src_root"]),
            runtime_path=cast("str", entry["runtime_path"]),
            generated=cast("bool", entry["generated"]),
            external=cast("bool", entry["external"]),
            is_directory=cast("bool", entry["is_directory"]),
        )


@dataclass(frozen=True)
class MountSpec:
    """Describe one physical mount and its associated logical bundle.

    The source, path, and placement fields describe where this particular
    entry is read and mounted. ``bundle`` links that physical entry back to
    the logical bundle that declared it. For example, the bundle
    ``@@//score/components/memory:docs`` may be rebased to
    ``components/memory``: ``mount_at`` changes, while ``bundle.name`` remains
    ``docs`` and ``bundle.label`` remains the bundle's Bazel label.
    """

    src_root: str
    runtime_path: str
    mount_at: str
    attach_to: str | None = None
    toctree_index: int = 0
    entry_doc: str = "index"
    external: bool = False
    repository: str = ""
    # Generated roots use bazel-bin under ``bazel run`` and bazel-out in a
    # sandbox; source and external roots follow their normal path rules.
    generated: bool = False
    # Explicit source bundles provide paths relative to ``runtime_path`` so
    # the mount can use the original files without recursively walking peers.
    files: list[str] = field(default_factory=list)
    data: list[DataFileSpec] = field(default_factory=list)
    # Whether this physical entry belongs to the composition's root bundle.
    # Rebasing a nested bundle changes this to false while preserving the
    # logical bundle metadata below.
    root_bundle: bool = False
    # Logical bundle association and direct-target metadata for this physical
    # mount entry.
    bundle: BundleMetadata = field(default_factory=BundleMetadata)

    @classmethod
    def from_manifest_entry(cls, entry: dict[str, object]) -> MountSpec:
        """Create one mount spec from the producer-owned manifest entry."""
        attach_to = cast("str", entry["attach_to"])
        raw_toctree_index = entry.get("toctree_index", 0)
        # ``type is`` (not ``isinstance``) also rejects booleans, which are ints.
        if type(raw_toctree_index) is not int:
            raise ValueError(
                "mounts manifest entry field 'toctree_index' must be an int: "
                f"{raw_toctree_index!r}"
            )
        return cls(
            src_root=cast("str", entry["src_root"]),
            runtime_path=cast("str", entry["runtime_path"]),
            mount_at=cast("str", entry["mount_at"]),
            attach_to=attach_to or None,
            toctree_index=raw_toctree_index,
            entry_doc=cast("str", entry["entry_doc"]),
            external=cast("bool", entry["external"]),
            repository=cast("str", entry["repository"]),
            generated=cast("bool", entry["generated"]),
            files=cast("list[str]", entry.get("files", [])),
            data=[
                DataFileSpec.from_manifest_entry(data_file)
                for data_file in cast("list[dict[str, object]]", entry["data"])
            ],
            root_bundle=cast("bool", entry["root_bundle"]),
            bundle=BundleMetadata.from_manifest_entry(entry),
        )


@dataclass(frozen=True)
class AssetSpec:
    """One asset entry of the Mounts manifest.

    An asset is a file or folder that a bundle gives to the site, but that
    never becomes a page (picture, code, Doxygen HTML). ``mount_at`` is its
    mounted path: the path that a page uses to refer to it.
    The location fields are the same as in ``MountSpec``.
    ``bundle_label`` is the label of the bundle that mounts the asset itself,
    for example ``@@//nested_bundles:child``. Only the pages of this bundle
    can use the asset.
    """

    mount_at: str
    # Why the same location fields as ``MountSpec``: then the rules that find a
    # mount in the Bazel sandbox and under ``bazel run`` also apply to an asset.
    src_root: str
    runtime_path: str
    generated: bool
    external: bool
    is_directory: bool
    bundle_label: str

    @classmethod
    def from_manifest_entry(cls, entry: dict[str, object]) -> AssetSpec:
        """Make one asset spec from one ``assets`` entry of the Mounts manifest."""
        return cls(
            src_root=cast("str", entry["src_root"]),
            runtime_path=cast("str", entry["runtime_path"]),
            mount_at=cast("str", entry["mount_at"]),
            external=cast("bool", entry["external"]),
            generated=cast("bool", entry["generated"]),
            is_directory=cast("bool", entry["is_directory"]),
            bundle_label=cast(
                "str", cast("dict[str, object]", entry["bundle"])["label"]
            ),
        )


@dataclass(frozen=True)
class MountsManifest:
    mounts: list[MountSpec]
    # Empty by default, so that code that makes a manifest with mounts only
    # (for example the tests in test_data_mounts.py) stays correct.
    assets: list[AssetSpec] = field(default_factory=list)


def load_mounts_manifest(manifest_path: str | Path) -> MountsManifest:
    """Read the manifest JSON at ``manifest_path`` (an already-resolved path).

    Context-dependent path resolution (runfiles under ``bazel run`` vs. the
    exec root in a sandbox) is the caller's responsibility.
    """
    manifest_path = Path(manifest_path)
    data = cast(
        "dict[str, object]",
        json.loads(manifest_path.read_text(encoding="utf-8")),
    )
    entries = cast("list[dict[str, object]]", data["mounts"])
    assets = cast("list[dict[str, object]]", data["assets"])
    return MountsManifest(
        mounts=[MountSpec.from_manifest_entry(entry) for entry in entries],
        assets=[AssetSpec.from_manifest_entry(asset) for asset in assets],
    )


def resolve_location(
    spec: ResolvableSpec,
    ws_root: Path | None,
    runfiles_dir: Path | None = None,
) -> Path:
    """Resolve a mount, asset or data file location for ``bazel run`` or a sandbox build.

    Generated source roots are recorded with their execroot-relative bazel-out
    path, while ``bazel run`` exposes the same artifacts below ``bazel-bin`` in
    the workspace. The ``generated`` flag selects that translation.

    For example, a generated ``bazel-out/k8-fastbuild/bin/pkg/docs`` root
    resolves to ``<workspace>/bazel-bin/pkg/docs`` under ``bazel run`` and to
    ``<execroot>/bazel-out/k8-fastbuild/bin/pkg/docs`` in a sandbox. A regular
    workspace source resolves to ``<workspace>/<src_root>`` under ``bazel run``
    and ``<execroot>/<src_root>`` in a sandbox.
    """
    if spec.generated:
        if ws_root is not None:
            # Generated source files are exposed through bazel-bin at runtime,
            # while their manifest paths are execroot-relative bazel-out paths.
            output_parts = spec.src_root.split("/")
            if (
                # A generated file may be directly below the configuration's
                # ``bin`` directory, so the source root itself can end there.
                len(output_parts) >= 3
                and output_parts[0] == "bazel-out"
                and output_parts[2] == "bin"
            ):
                return ws_root / "bazel-bin" / "/".join(output_parts[3:])
            return ws_root / spec.src_root
        return Path.cwd() / spec.src_root
    if spec.external and ws_root is not None:
        if runfiles_dir is None:
            raise ValueError("external files under bazel run require RUNFILES_DIR")
        # External short paths begin with ``../<repo>+`` relative to the
        # runfiles ``_main`` directory, not relative to a manifest nested in a
        # Bazel package. Prefixing ``_main`` preserves that Bazel convention.
        return Path(os.path.abspath(runfiles_dir / "_main" / spec.runtime_path))
    if ws_root is not None:
        return ws_root / spec.src_root
    return Path.cwd() / spec.src_root


def resolve_asset_paths(
    assets: list[AssetSpec],
    ws_root: Path | None,
    runfiles_dir: Path | None = None,
) -> dict[str, Path]:
    """Make a lookup dictionary that gives the location on disk of each asset.

    A key in the table is a mounted path, for example ``api/logo.png``.
    A page uses this path to refer to the asset.
    A value in the table is the location of the file on disk.
    This location is different in a sandbox build and under ``bazel run``.
    ``resolve_location`` finds the correct location for each type of build.
    """
    return {
        asset.mount_at: resolve_location(asset, ws_root, runfiles_dir)
        for asset in assets
    }


def find_asset(asset_paths: Mapping[str, Path], mounted_path: str) -> Path | None:
    """Find the location on disk of a mounted path. Use the table from ``resolve_asset_paths``.

    The mounted path can be an asset, for example ``api/logo.png``.
    The mounted path can also be in an asset folder,
    for example ``api/doxygen/files/page.html``.
    For this path, the function adds ``files/page.html`` to the location of the folder.
    If no asset agrees with the mounted path, the function gives ``None``.
    A path that starts with ``/`` never agrees with an asset.
    """
    # Why no asset for a path with a leading ``/``: this path is correct only
    # at one mount location, and an asset path must work at each mount
    # location. The asset table has only relative keys, so no key agrees.
    path = PurePosixPath(posixpath.normpath(mounted_path))
    # Look for the full path first. Then look for each folder above it,
    # the deepest folder first.
    for candidate in (path, *path.parents):
        location = asset_paths.get(str(candidate))
        if location is not None:
            return location / path.relative_to(candidate)
    return None


def resolve_source_files(
    spec: MountSpec,
    ws_root: Path | None,
    runfiles_dir: Path | None = None,
) -> list[Path]:
    """Resolve an explicit source allowlist below its original parent.

    ``src_root`` uses the same context-dependent resolution as directory
    mounts. The manifest's relative file names then identify only the Bazel
    artifacts declared by ``docs_bundle(srcs = [...])``.
    """
    walk_dir = resolve_location(spec, ws_root, runfiles_dir)
    resolved_files: list[Path] = []
    for relative_path in spec.files:
        source_file = walk_dir / relative_path
        if not source_file.is_file():
            raise ValueError(
                "score_mounts: resolved source file does not exist: "
                f"{source_file} (mount_at={spec.mount_at})"
            )
        resolved_files.append(source_file)
    return resolved_files
