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
    source_dir = "docs",
)

# The same pages without external_needs. Its own Needs export fails on the
# unresolved links.
docs_bundle(
    name = "without_external_needs",
    source_dir = "docs",
)
