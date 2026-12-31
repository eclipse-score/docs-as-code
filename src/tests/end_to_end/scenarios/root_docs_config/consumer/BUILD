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

# Another project that links to Needs of ``root_docs_config``. It names two
# single bundles and not the whole project (``//root_docs_config:docs``). The
# Needs of a whole project already contain the published paths of all pages.
# The Needs of a single bundle do not, and that is the case to test here.
docs(
    external_needs = [
        "//root_docs_config:component",
        "//root_docs_config:nested_component",
    ],
    metamodel = "//root_docs_config:metamodel.yaml",
    project = "Consumer of published bundle Needs",
    project_url = "https://example.invalid/consumer",
    source_dir = "docs",
)
