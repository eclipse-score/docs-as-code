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

"""Pip dependency list for the docs binaries that docs() declares.

Each name is a direct dependency from //src:requirements.in.
The pip hub adds the transitive dependencies of each package.
Libraries, tools and tests list only the packages that they import.
The IDE venv uses all_requirements of the pip hub.
"""

load("@docs_as_code_hub_env//:requirements.bzl", "requirement")

# Why: the Python launcher builds a venv from all pip deps on each start.
# basedpyright brings nodejs, which doubles the venv size (22,535 -> 10,413
# entries without it), so docs targets must not get the development tools.
DOCS_PACKAGES = [
    "bazel-runfiles",
    # Why: src/docs_cli/cli.py imports debugpy at module level.
    "debugpy",
    "myst-parser",
    "needs-config-writer",
    "pydata-sphinx-theme",
    "pygithub",
    "rich",
    "ruamel.yaml",
    "sphinx",
    "sphinx-autobuild",
    "sphinx-design",
    "sphinx-mounts",
    "sphinx-needs",
    "sphinxcontrib-mermaid",
    "sphinxcontrib-plantuml",
]

# Pip deps for libraries and binaries that run in a docs build.
DOCS_REQUIREMENTS = [requirement(name) for name in DOCS_PACKAGES]
