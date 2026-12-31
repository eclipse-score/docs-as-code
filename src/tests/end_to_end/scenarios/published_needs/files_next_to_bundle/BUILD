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

# Mounts a bundle and a plain file at the same path. Both paths look like the
# parent of the nested bundle, but only the bundle can mount it.
docs(
    bundles = [
        {
            "bundle": "//published_needs:component",
            "mount_at": "api",
        },
        {
            "bundle": ":notes.txt",
            "mount_at": "api",
        },
    ],
    metamodel = "//published_needs:metamodel.yaml",
    project = "Project with files next to a bundle",
    project_url = "https://example.invalid/files-next-to-bundle",
    published_needs = [{
        "bundle": "//published_needs:nested_component",
        "mount_at": "api/nested",
    }],
    source_dir = "docs",
)
