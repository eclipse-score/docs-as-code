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
load("@aspect_rules_py//py:defs.bzl", "py_library")
load("@docs_as_code_hub_env//:requirements.bzl", "requirement")
load("@score_tools//score_pytest:pytest.bzl", "score_pytest")

filegroup(
    name = "all_sources",
    srcs = [
        "__init__.py",
        "module_report.py",
        "report_charts.py",
        "requirements_statistics.py",
        "requirements_traceability.py",
        "verification_overview.py",
    ],
    visibility = ["//visibility:public"],
)

py_library(
    name = "score_sphinx_needs_templates",
    srcs = [":all_sources"],
    data = ["@score_docs_as_code//src/needs_templates:files"],
    visibility = ["//visibility:public"],
    deps = [
        requirement("docutils"),
        requirement("matplotlib"),
        requirement("sphinx"),
        requirement("sphinx-needs"),
        # Why: the .need templates in src/needs_templates use sphinx-design directives.
        requirement("sphinx-design"),
        "//src/extensions:score_coverage",
        "//src/extensions/score_mounts",
        "@score_docs_as_code//src/helper_lib",
    ],
)

score_pytest(
    name = "unit_tests",
    # The template regression test builds a temporary Sphinx HTML project,
    # so it needs more time than a pure Python unit test.
    size = "medium",
    srcs = [
        "tests/test_module_report.py",
        "tests/test_needs_templates.py",
        "tests/test_report_charts.py",
        "tests/test_requirements_statistics.py",
        "tests/test_requirements_traceability.py",
        "tests/test_verification_overview.py",
    ],
    pytest_config = "//:pyproject.toml",
    deps = [
        ":score_sphinx_needs_templates",
        "//src/extensions/score_metamodel",
    ],
)
