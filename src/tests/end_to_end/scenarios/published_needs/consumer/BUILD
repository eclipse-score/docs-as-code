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

# Imports the Needs of one bundle, not of the whole publishing project.
docs(
    external_needs = ["//published_needs:needs/features/component"],
    metamodel = "//published_needs:metamodel.yaml",
    project = "Consumer of published bundle Needs",
    project_url = "https://example.invalid/consumer",
    source_dir = "docs",
)
