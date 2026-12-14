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

docs_bundle(
    name = "part",
    source_dir = "part",
)

docs(
    bundles = [{
        "bundle": ":part",
        "mount_at": "parts",
    }],
    project = "Stale ubproject.toml",
    project_url = "https://example.invalid/stale-ubproject-toml",
    source_dir = "docs",
)
