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

docs(
    bundles = [{
        "bundle": ":feature",
        "mount_at": "features/linking",
    }],
    external_needs = ["//subdirectory_bundle/producer:docs"],
    project = "Project that mounts a bundle with external Needs",
    project_url = "https://example.invalid/mounts-linking-bundle",
    source_dir = "docs",
)

# The pages of this bundle link to a Need of another project and to a Need of
# the child bundle. The bundle's own Needs export does not contain the child,
# so ``external_needs`` names both.
docs_bundle(
    name = "feature",
    bundles = [{
        "bundle": ":child",
        "mount_at": "child",
    }],
    external_needs = [
        ":child",
        "//subdirectory_bundle/producer:docs",
    ],
    source_dir = "feature",
)

docs_bundle(
    name = "child",
    source_dir = "child",
)
