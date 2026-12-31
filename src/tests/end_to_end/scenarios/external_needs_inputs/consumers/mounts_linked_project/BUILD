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
# Publishes a bundle of another project at a place of its own.

load("@score_docs_as_code//:docs.bzl", "docs", "docs_bundle")

docs(
    bundles = [{
        "bundle": ":feature",
        "mount_at": "feature",
    }],
    project = "Project that mounts another project",
    project_url = "https://example.invalid/mounts-linked-project",
    source_dir = "docs",
)

# This bundle mounts all pages of another project and links to one of its Needs.
# The bundle's own Needs export does not contain the mounted pages, so
# ``external_needs`` names the project as well.
docs_bundle(
    name = "feature",
    bundles = [{
        "bundle": "//subdirectory_bundle/producer:docs_bundle",
        "mount_at": "producer",
    }],
    external_needs = ["//subdirectory_bundle/producer:docs"],
    source_dir = "feature",
)
