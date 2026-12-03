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

load("@aspect_rules_py//py:defs.bzl", "py_binary")
load("@score_docs_as_code//:bzl/mount_rules.bzl", "create_composition_manifest")
load("@score_docs_as_code//:docs.bzl", "docs", "docs_bundle")
load(":fake_doxygen.bzl", "fake_doxygen")

# Read by invalid_bundle_placements, as a file from outside its package.
exports_files(["child_assets/diagram.svg"])

docs_bundle(
    name = "child",
    # Assets of each type go with the child to each place where it is mounted.
    bundles = [{
        "bundle": ":child_asset_files",
        "mount_at": "api",
    }],
    code_targets = [
        ":example_binary",
        ":example_executable",
        ":nested_filegroup_sources",
    ],
    entry_doc = "landing",
    source_dir = "child",
)

# One asset entry with every kind of file: checked-in (picture, diagram, code,
# .rst/.md that must never become pages), generated, and a folder output.
# The mounted path of each file is api/<path relative to this package>.
filegroup(
    name = "child_asset_files",
    srcs = [
        "child_assets/diagram.svg",
        "child_assets/example_api.cpp",
        "child_assets/notes.md",
        "child_assets/sequence.puml",
        "child_assets/snippet.rst",
        ":doxygen_html",
        ":logo_png",
        ":manual_pdf",
    ],
)

# A folder output that does the work of a Doxygen run: api/doxygen_html/index.html, ...
fake_doxygen(name = "doxygen_html")

genrule(
    name = "manual_pdf",
    outs = ["manual.pdf"],
    cmd = "printf '%%PDF-1.4\\n%%%%EOF\\n' > $@",
)

genrule(
    name = "logo_png",
    outs = ["logo.png"],
    # A 1x1 pixel PNG.
    cmd = "echo iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg== | base64 -d > $@",
)

filegroup(
    name = "filegroup_sources",
    srcs = ["child/filegroup_source.py"],
)

# Intentionally reference the same file through a second filegroup to verify
# that code_targets resolves nested filegroups without duplicate links.
filegroup(
    name = "nested_filegroup_sources",
    srcs = [":filegroup_sources"],
)

# Simulated generated doc output consumed via the `data` attribute.
filegroup(
    name = "generated_doc_output",
    srcs = ["generated/generated_output.txt"],
    visibility = ["//visibility:private"],
)

py_binary(
    name = "example_binary",
    srcs = ["child/example.py"],
    main = "child/example.py",
)

cc_library(
    name = "example_library",
    srcs = ["child/example.cc"],
)

cc_binary(
    name = "example_executable",
    srcs = ["child/example_main.cc"],
    deps = [":example_library"],
)

# The child is nested below the parent bundle before the parent itself is
# mounted into the synthetic host tree below.
docs_bundle(
    name = "parent",
    bundles = [{
        "bundle": ":child",
        "mount_at": "child",
    }],
    data = [":generated_doc_output"],
    source_dir = "parent",
    visibility = ["//visibility:public"],
)

# An aggregator deliberately has no source_dir. It only propagates its child
# and must preserve the declaration order in the generated manifest.
docs_bundle(
    name = "ordered_aggregate",
    bundles = [
        {
            "bundle": ":other",
            "mount_at": "first",
        },
        {
            "bundle": ":child",
            "mount_at": "second",
        },
    ],
)

docs_bundle(
    name = "other",
    source_dir = "other",
)

create_composition_manifest(
    name = "ordered_aggregate_manifest",
    bundle = ":ordered_aggregate",
)

# A complete docs() invocation is the synthetic host project driven by the
# pytest integration test in //src/tests/end_to_end.
docs(
    bundles = [{
        "bundle": ":parent",
        "mount_at": "concepts/example_bundle",
        # Attach to the second toctree (index 1) of concepts/index.rst.
        "toctree_index": 1,
    }],
    code_targets = [":example_binary"],
    source_dir = "host_docs",
)
