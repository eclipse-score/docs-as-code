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

load("@score_docs_as_code//:docs.bzl", "docs_bundle")

# A bundle that links to Needs it does not own. The producer's docs() target
# gives the Needs of the producer and of the bundle that it mounts.
docs_bundle(
    name = "docs_bundle",
    external_needs = ["//subdirectory_bundle/producer:docs"],
    source_dir = "content",
)

# The same pages without external_needs. Its own Needs export fails on the
# unresolved links.
docs_bundle(
    name = "without_external_needs",
    source_dir = "content",
)

# A bundle without pages of its own that mounts the producer's embedded
# bundle.
docs_bundle(
    name = "mounts_embedded",
    bundles = [{
        "bundle": "//subdirectory_bundle/producer/docs/embedded:docs_bundle",
        "mount_at": "embedded",
    }],
)

# Names only the mounting bundle, and still gets the Needs of the bundle
# below it.
docs_bundle(
    name = "names_mounting_bundle",
    external_needs = [":mounts_embedded"],
    source_dir = "linking",
)

# Mounts the producer's docs() project. It passes none of the producer's
# Needs on: they come from the producer's :docs.
docs_bundle(
    name = "mounts_producer",
    bundles = [{
        "bundle": "//subdirectory_bundle/producer:docs_bundle",
        "mount_at": "producer",
    }],
    external_needs = ["//subdirectory_bundle/producer:docs"],
    source_dir = "content",
)

# Names both: each Need of the producer comes once.
docs_bundle(
    name = "names_project_and_mounting_bundle",
    external_needs = [
        ":mounts_producer",
        "//subdirectory_bundle/producer:docs",
    ],
    source_dir = "both",
)

# ``srcs`` resolves to no files. The bundle only mounts another one, so it
# must still build; only its own Needs export fails.
filegroup(
    name = "no_pages",
    srcs = [],
)

docs_bundle(
    name = "empty_srcs",
    srcs = [":no_pages"],
    bundles = [{
        "bundle": "//subdirectory_bundle/producer/docs/embedded:docs_bundle",
        "mount_at": "embedded",
    }],
)

# A test-only bundle with test-only sources. Its internal targets must be
# test-only too, or the bundle itself does not build.
filegroup(
    name = "test_pages",
    testonly = True,
    srcs = ["linking/index.rst"],
)

docs_bundle(
    name = "test_only",
    testonly = True,
    srcs = [":test_pages"],
    external_needs = [":mounts_embedded"],
)
