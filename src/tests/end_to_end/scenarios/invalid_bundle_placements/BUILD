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
load("@score_docs_as_code//:docs.bzl", "docs", "docs_bundle")

docs_bundle(
    name = "child",
    entry_doc = "a",
    source_dir = "child",
)

docs_bundle(
    name = "wrapper_x",
    bundles = [
        {
            "bundle": ":child",
            "mount_at": "x",
        },
    ],
    source_dir = "_empty",
)

docs_bundle(
    name = "wrapper_y",
    bundles = [
        {
            "bundle": ":child",
            "mount_at": "y",
        },
    ],
    source_dir = "_empty",
)

# These wrappers have the same final document location, but disagree about
# metadata that the manifest can represent only once.
docs_bundle(
    name = "attach_to_a",
    bundles = [
        {
            "bundle": ":child",
            "mount_at": "same",
            "attach_to": "a/index",
        },
    ],
    source_dir = "_empty",
)

docs_bundle(
    name = "attach_to_b",
    bundles = [
        {
            "bundle": ":child",
            "mount_at": "same",
            "attach_to": "b/index",
        },
    ],
    source_dir = "_empty",
)

# The child reaches the final bundle at two different locations, so analysis
# must stop before Sphinx would receive two copies of the same pages.
docs_bundle(
    name = "bad",
    bundles = [
        {
            "bundle": ":wrapper_x",
            "mount_at": "root",
        },
        {
            "bundle": ":wrapper_y",
            "mount_at": "root",
        },
    ],
    source_dir = "_empty",
    # Tagged manual so `bazel build //...` never expands to it;
    # the test builds it explicitly and asserts the analysis error.
    tags = ["manual"],
)

docs_bundle(
    name = "bad_attach_to",
    bundles = [
        {
            "bundle": ":attach_to_a",
            "mount_at": "root",
        },
        {
            "bundle": ":attach_to_b",
            "mount_at": "root",
        },
    ],
    source_dir = "_empty",
    tags = ["manual"],
)

# Invalid asset entries. Each :bad_asset_* bundle is manual like :bad above,
# and the test checks its analysis error message.

filegroup(
    name = "asset_files",
    srcs = ["assets/note.txt"],
)

# The same file through a second target: Bazel rejects a label listed twice,
# so a path clash needs two targets.
filegroup(
    name = "asset_files_again",
    srcs = ["assets/note.txt"],
)

# A file from a sibling package is not below this target's folder, so it has
# no relative path here. (Files of a subpackage are below it and allowed.)
filegroup(
    name = "foreign_files",
    srcs = ["//nested_bundles:child_assets/diagram.svg"],
)

genrule(
    name = "tool",
    outs = ["tool.sh"],
    cmd = "echo 'echo tool' > $@",
    executable = True,
)

docs_bundle(
    name = "bad_asset_attach_to",
    bundles = [{
        "bundle": ":asset_files",
        "mount_at": "x",
        "attach_to": "index",
    }],
    source_dir = "_empty",
    tags = ["manual"],
)

docs_bundle(
    name = "bad_asset_toctree_index",
    bundles = [{
        "bundle": ":asset_files",
        "mount_at": "x",
        "toctree_index": 1,
    }],
    source_dir = "_empty",
    tags = ["manual"],
)

docs_bundle(
    name = "bad_asset_outside_package",
    bundles = [{
        "bundle": ":foreign_files",
        "mount_at": "x",
    }],
    source_dir = "_empty",
    tags = ["manual"],
)

docs_bundle(
    name = "bad_asset_same_path",
    bundles = [
        {
            "bundle": ":asset_files",
            "mount_at": "x",
        },
        {
            "bundle": ":asset_files_again",
            "mount_at": "x",
        },
    ],
    source_dir = "_empty",
    tags = ["manual"],
)

docs_bundle(
    name = "bad_asset_executable",
    bundles = [{
        "bundle": ":tool",
        "mount_at": "x",
    }],
    source_dir = "_empty",
    tags = ["manual"],
)

# A mount_at that is not a relative path. The asset would go out of the site
# or get a second spelling of a page path.
docs_bundle(
    name = "bad_asset_mount_at_up",
    bundles = [{
        "bundle": ":asset_files",
        "mount_at": "../x",
    }],
    source_dir = "_empty",
    tags = ["manual"],
)

docs_bundle(
    name = "bad_asset_mount_at_absolute",
    bundles = [{
        "bundle": ":asset_files",
        "mount_at": "/x",
    }],
    source_dir = "_empty",
    tags = ["manual"],
)

# Only "/": the leading "/" rule applies also when nothing follows it.
docs_bundle(
    name = "bad_asset_mount_at_slash",
    bundles = [{
        "bundle": ":asset_files",
        "mount_at": "/",
    }],
    source_dir = "_empty",
    tags = ["manual"],
)

docs_bundle(
    name = "bad_asset_mount_at_dot",
    bundles = [{
        "bundle": ":asset_files",
        "mount_at": "x/./y",
    }],
    source_dir = "_empty",
    tags = ["manual"],
)

docs_bundle(
    name = "bad_asset_mount_at_empty_part",
    bundles = [{
        "bundle": ":asset_files",
        "mount_at": "x//y",
    }],
    source_dir = "_empty",
    tags = ["manual"],
)

# A page of the bundle's own source_dir as an asset: Sphinx would make a
# page of it, but an asset must never become a page.
filegroup(
    name = "own_page_file",
    srcs = ["child/a.rst"],
)

docs_bundle(
    name = "bad_asset_in_source_dir",
    bundles = [{
        "bundle": ":own_page_file",
        "mount_at": "x",
    }],
    source_dir = "child",
    tags = ["manual"],
)

# An asset that overwrites a page. Only the HTML build (`bazel run :docs`) copies
# assets, so `bazel build //...` stays green and the test runs :docs.
filegroup(
    name = "page_conflict_files",
    srcs = ["assets/index.html"],
)

docs(
    bundles = [{
        "bundle": ":page_conflict_files",
        "mount_at": "x",
    }],
    project = "Asset overwrites a page",
    project_url = "https://github.com/eclipse-score/docs-as-code",
    source_dir = "conflict_docs",
)
