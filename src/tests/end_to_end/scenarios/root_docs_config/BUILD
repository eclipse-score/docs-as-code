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

exports_files(["metamodel.yaml"])

# The root documentation target owns the structured configuration. Its legacy
# conf.py deliberately contains a value that must not cross the root-docs
# configuration boundary.
docs(
    bundles = [
        {
            "bundle": ":component",
            "mount_at": "component",
        },
        {
            "bundle": ":generated_component_overview",
            "mount_at": "component-overview",
        },
    ],
    metamodel = ":metamodel.yaml",
    project = "Root docs configuration fixture",
    project_url = "https://example.invalid/root-docs-config",
    source_dir = "platform",
)

# The child has no conf.py of its own. Its Needs export must receive the root
# project's structured configuration, ID namespace, and custom metamodel
# through the independent internal config target.
docs_bundle(
    name = "component",
    bundles = [{
        "bundle": ":nested_component",
        "mount_at": "published-child",
    }],
    root_docs = "//root_docs_config:docs",
    source_dir = "component",
    visibility = ["//visibility:public"],
)

docs_bundle(
    name = "nested_component",
    root_docs = "//root_docs_config:docs",
    source_dir = "nested_component",
    visibility = ["//visibility:public"],
)

# A page generated from the Needs export of ``component``. The root project
# mounts this page next to ``component``. So the export looks up its mount in a
# project that itself contains a page made from the export. Bazel must still
# be able to build the export: the lookup must not lead back to it.
genrule(
    name = "generate_component_overview",
    srcs = [":component.__internal__.needs_local"],
    outs = ["generated_overview/index.rst"],
    cmd = """
        need_count=$$(grep -c '"id": "test_req__' $<)
        printf 'Component overview\\n==================\\n\\nNumber of Needs: %s\\n' "$$need_count" > $@
    """,
)

docs_bundle(
    name = "generated_component_overview",
    srcs = [":generate_component_overview"],
)

# Reuse a published bundle's sources under a different, unpublished label.
docs_bundle(
    name = "unmounted_component",
    root_docs = "//root_docs_config:docs",
    source_dir = "nested_component",
)

# This bundle's Need ID is valid only when the root's legacy conf.py is
# propagated. The expected failure documents that conf.py is not part of the
# root-docs configuration interface.
docs_bundle(
    name = "conf_sensitive_child",
    root_docs = "//root_docs_config:docs",
    source_dir = "conf_sensitive_child",
)
