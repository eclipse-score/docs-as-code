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

# The producer's docs() target gives the Needs of its own pages and of the
# bundle that it mounts.
docs(
    external_needs = [
        "//subdirectory_bundle/producer:docs",
    ],
    project = "Project that names a producer",
    project_url = "https://example.invalid/names_producer",
    source_dir = "docs",
)
