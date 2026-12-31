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

# Mounts a bundle whose Need has a feature part that is not in its package.
docs(
    bundles = [{
        "bundle": "//bundle_source_path/features/misnamed:docs",
        "mount_at": "parts",
    }],
    metamodel = "//bundle_source_path:metamodel.yaml",
    project = "Misnamed bundle fixture",
    project_url = "https://example.invalid/misnamed-bundle",
    source_dir = "docs",
)
