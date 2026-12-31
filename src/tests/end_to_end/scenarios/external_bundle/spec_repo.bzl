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

"""A repository rule that makes a docs_bundle() from plain RST files."""

_BUNDLE_BUILD = """\
load("@score_docs_as_code//:docs.bzl", "docs_bundle")

docs_bundle(
    name = "docs_bundle",
    source_dir = "src",
    visibility = ["//visibility:public"],
)
"""

_DOCS_BUILD = """\
load("@score_docs_as_code//:docs.bzl", "docs")

docs(source_dir = "src")
"""

def _spec_repo_impl(rctx):
    # Why the rule writes the BUILD file: the RST files have no Bazel files of
    # their own, as in a spec from another repository.
    rctx.file("BUILD.bazel", _DOCS_BUILD if rctx.attr.as_docs else _BUNDLE_BUILD)
    rctx.symlink(rctx.attr.index, "src/index.rst")

spec_repo = repository_rule(
    implementation = _spec_repo_impl,
    attrs = {
        # Write docs() instead of docs_bundle().
        "as_docs": attr.bool(default = False),
        "index": attr.label(allow_single_file = True),
    },
)
