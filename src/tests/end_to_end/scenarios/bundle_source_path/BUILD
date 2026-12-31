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

exports_files(["metamodel.yaml"])

# The bundle's ID feature part ("thermal") is part of its Bazel package, not of
# its mount point. The ID check must accept it both here and in the build of
# this one bundle (``needs/parts``).
docs(
    bundles = [{
        "bundle": "//bundle_source_path/features/thermal:docs",
        "mount_at": "parts",
    }],
    metamodel = ":metamodel.yaml",
    project = "Bundle source path fixture",
    project_url = "https://example.invalid/bundle-source-path",
    source_dir = "platform",
)
