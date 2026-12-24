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

# Publishes a bundle of another project at a place of its own.
docs(
    bundles = [
        {
            "bundle": "//published_needs:component",
            "mount_at": "imported",
        },
        {
            "bundle": "@score_tool_report_mounted//:mounts_third_module",
            "mount_at": "other_module",
        },
        {
            # Bazel does not allow ":" in a target name, so this bundle has
            # no published Needs. The project must build nevertheless.
            "bundle": ":colon_in_path",
            "mount_at": "v1:beta",
        },
    ],
    metamodel = "//published_needs:metamodel.yaml",
    project = "Second publishing project",
    project_url = "https://example.invalid/second-publisher",
    source_dir = "docs",
)

docs_bundle(
    name = "colon_in_path",
    source_dir = "colon_in_path",
)
