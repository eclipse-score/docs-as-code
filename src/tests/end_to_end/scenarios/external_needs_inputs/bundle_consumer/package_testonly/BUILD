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

# Every target here is test-only by default, also the internal targets of the
# bundle. The test-only sources prove it: a non-test-only target could not
# depend on them.
package(default_testonly = True)

filegroup(
    name = "pages",
    srcs = ["index.rst"],
)

docs_bundle(
    name = "docs_bundle",
    srcs = [":pages"],
)
