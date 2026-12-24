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

docs_bundle(
    name = "docs_bundle",
    source_dir = "docs",
    visibility = ["//visibility:public"],
)

# A bundle that mounts a bundle of a third module. A project that mounts this
# bundle does not get the pages of the third module.
docs_bundle(
    name = "mounts_third_module",
    bundles = [{
        "bundle": "@score_docs_as_code//src/extensions/score_metamodel/docs:metamodel",
        "mount_at": "third",
    }],
    source_dir = "mounts_third_module",
    visibility = ["//visibility:public"],
)
