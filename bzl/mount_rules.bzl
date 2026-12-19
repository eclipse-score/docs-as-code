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
"""
Conversion of documentation bundles from Bazel into mount and asset metadata.
"""

load("@score_docs_as_code//:bzl/bundle_rules.bzl", "DocsBundleInfo")

def _file_location(file):
    """Give the fields that Python uses to find and watch a file at runtime.

    Assets and data files use the same fields. ``is_directory`` tells live
    preview whether to watch the path as a folder.
    """

    # Why the same fields: then Python finds both with ``resolve_location``,
    # in the Bazel sandbox and under ``bazel run``.
    return {
        "src_root": file.path,
        "runtime_path": file.short_path,
        "generated": not file.is_source,
        "external": file.short_path.startswith("../"),
        "is_directory": file.is_directory,
    }

def _composition_manifest_impl(ctx):
    """Generate the bundle composition manifest."""
    bundle_info = ctx.attr.bundle[DocsBundleInfo]
    entries = bundle_info.entries

    json_mounts = []
    for entry in entries:
        mount = {
            "src_root": entry.src_root,
            "runtime_path": entry.runtime_path,
            "mount_at": entry.mount_at,
            "attach_to": entry.attach_to,
            "toctree_index": entry.toctree_index,
            "entry_doc": entry.entry_doc,
            "external": entry.external,
            "repository": entry.repository,
            # Tell the runtime resolver whether src_root is a generated output
            # tree rather than a workspace or external-repository directory.
            "generated": entry.generated,
            # Each data file has the same location fields as an asset. Why:
            # an external data file is in the runfiles under ``bazel run``,
            # and its execroot path is not always available.
            "data": [_file_location(f) for f in entry.data.to_list()],
            # Keep identity and direct-target metadata in the same manifest as
            # placement so all runtime consumers use one composition snapshot.
            "root_bundle": entry.root_bundle,
            "bundle": {
                "label": entry.bundle_label,
                "name": entry.bundle_name,
                # The declaring Bazel package, e.g. "score/components/memory".
                # Documents keep their path below it wherever the bundle is
                # mounted.
                "package": entry.bundle_package,
                # The declaring module is independent of the mount path and
                # uses the same module name in standalone and composed builds.
                "bazel_module": entry.bazel_module,
                # This explicit ID identifies the primary Need represented by
                # the bundle. It is intentionally independent of the Bazel
                # target name and of any other Need IDs in the bundle.
                "primary_need_id": entry.primary_need_id,
                # Each direct target contributes its Bazel label and rule kind
                # to the bundle metadata consumed by Python.
                "code_targets": [
                    {
                        "label": target.label,
                        "type": target.type,
                    }
                    for target in entry.code_targets
                ],
            },
        }

        # Explicit source targets are mounted as a file allowlist. Directory
        # bundles omit this key and retain the existing recursive behavior.
        if entry.files:
            mount["files"] = entry.files
        json_mounts.append(mount)

    # The manifest gives the location of each asset. It does not copy assets.
    # Why: nested bundles run Sphinx at more than one level, and a copy of a
    # large folder (Doxygen) at each level costs much time.
    # ``generated`` and ``external`` tell Python where to find each file, the
    # same as for mounts.
    json_assets = []

    for asset in bundle_info.assets:
        asset_dict = _file_location(asset.file) | {
            "mount_at": asset.path,
            # The bundle that mounts the asset itself, in the same shape as
            # the ``bundle`` of a mount entry. Python allows the asset only
            # for the pages of this bundle.
            "bundle": {"label": asset.bundle_label},
        }
        json_assets.append(asset_dict)

    out = ctx.actions.declare_file(ctx.label.name + ".json")
    ctx.actions.write(out, json.encode({"mounts": json_mounts, "assets": json_assets}))
    return [DefaultInfo(files = depset([out]))]

_composition_manifest = rule(
    implementation = _composition_manifest_impl,
    attrs = {
        # The full bundle, for a composed build. Or the own-only view of a
        # bundle, for the bundle's own Needs export: then the manifest lists
        # only the pages and assets of this bundle, without child bundles.
        "bundle": attr.label(providers = [DocsBundleInfo]),
    },
    doc = "Writes the bundle composition consumed by runtime documentation tools.",
)

def create_composition_manifest(name, bundle, visibility = None, tags = None):
    """Create a mount manifest for composed builds or local Needs document mapping."""
    _composition_manifest(
        name = name,
        bundle = bundle,
        visibility = visibility,
        tags = tags,
    )
    return ":" + name
