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

# The project publishes its bundles with its own URL and metamodel. Its
# conf.py deliberately allows an ID namespace that the published Needs of a
# single bundle must not see.
docs(
    bundles = [
        {
            "bundle": ":component",
            "mount_at": "features/component",
        },
        {
            "bundle": ":generated_overview",
            "mount_at": "overview",
        },
        {
            "bundle": ":conf_sensitive",
            "mount_at": "conf-sensitive",
        },
    ],
    metamodel = ":metamodel.yaml",
    project = "Publishing project",
    project_url = "https://example.invalid/publisher",
    published_needs = [
        {
            "bundle": ":nested_component",
            "mount_at": "features/component/nested",
        },
        {
            # ``component`` mounts nothing at this path. Only the build of
            # this one target fails.
            "bundle": ":nested_component",
            "mount_at": "features/component/moved",
        },
    ],
    source_dir = "platform",
)

docs_bundle(
    name = "component",
    bundles = [{
        "bundle": ":nested_component",
        "mount_at": "nested",
    }],
    source_dir = "component",
    visibility = ["//visibility:public"],
)

docs_bundle(
    name = "nested_component",
    source_dir = "nested_component",
    visibility = ["//visibility:public"],
)

# A page generated from the published Needs of ``component``. The project that
# publishes these Needs mounts this page as well. That is not a dependency
# cycle, because the published Needs depend on ``component`` only.
genrule(
    name = "generate_overview",
    srcs = [":needs/features/component"],
    outs = ["generated_overview/index.rst"],
    cmd = """
        need_count=$$(grep -o '"id": *"test_req__' $< | wc -l)
        printf 'Component overview\\n==================\\n\\nNumber of Needs: %s\\n' "$$need_count" > $@
    """,
)

docs_bundle(
    name = "generated_overview",
    srcs = [":generate_overview"],
)

# The Need ID of this bundle is valid only with the project's conf.py.
docs_bundle(
    name = "conf_sensitive",
    source_dir = "conf_sensitive",
)
