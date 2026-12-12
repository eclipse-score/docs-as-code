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

# The three entries come from different producers, so no Need comes twice.
docs(
    external_needs = [
        # A docs() label gives the Needs of that project as it is published.
        "//reference_integration/score_platform:docs",
        # A docs_bundle() label gives the Needs of that bundle's own pages.
        "//external_needs_inputs/bundle:docs_bundle",
        # needs_json_file gives the same Needs as the project's :docs.
        "//subdirectory_bundle/producer:needs_json_file",
    ],
    project = "External Needs Inputs",
    project_url = "https://example.invalid/external-needs-inputs",
    source_dir = "docs",
)
