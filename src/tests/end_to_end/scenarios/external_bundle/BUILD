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

load("@score_docs_as_code//:docs.bzl", "docs")

# The source of the bundle in @repo_rule_spec (see MODULE.bazel).
exports_files(["spec/index.rst"])

# This fixture exercises the public Bzlmod contract. In particular, the
# sandboxed :needs_json target must be able to walk an external bundle rather
# than silently omitting it. The host has no Needs of its own; the mounted
# bundle and the imported inventory come from other modules/packages.
#
# The mount point shares nothing with the bundle's ID feature parts
# (testcase__tool_report_mounted__*), so those IDs pass only because the
# bundle's own module, score_tool_report_mounted, stays allowed.
#
# The second bundle is in a repository from use_repo_rule. Bazel gives no
# module name there, so the bundle uses its canonical repository name.
docs(
    bundles = [
        {
            "bundle": "@score_tool_report_mounted//:docs_bundle",
            "mount_at": "external",
        },
        {
            "bundle": "@repo_rule_spec//:docs_bundle",
            "mount_at": "spec",
        },
    ],
    # The mounted tool requirement satisfies a process guideline need.
    external_needs = ["//reference_integration/process:needs_json"],
    source_dir = "host_docs",
)
