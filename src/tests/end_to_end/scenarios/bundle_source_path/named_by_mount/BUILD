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

# This project mounts the bundle ``part`` at "ventilation". The bundle's Need has
# "ventilation" as the feature part of its ID, and that part must occur in the
# path of the Need's page. Here only the mount path contains it: neither the
# package nor the folder of the bundle does. So the ID check accepts the Need
# only if it takes the mount path into account.
#
# The ``thermal`` bundle covers the opposite case: its package has the feature
# name.
docs(
    bundles = [{
        "bundle": ":part",
        "mount_at": "ventilation",
    }],
    metamodel = "//bundle_source_path:metamodel.yaml",
    project = "Bundle named by its mount fixture",
    project_url = "https://example.invalid/named-by-mount",
    source_dir = "docs",
)

docs_bundle(
    name = "part",
    root_docs = ":docs",
    source_dir = "part",
)
