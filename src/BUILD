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
load("@rules_python//python:pip.bzl", "compile_pip_requirements")
load("@score_tools//score_pytest:pytest.bzl", "score_pytest")
load("//:bzl/needs_rules.bzl", "published_mount_lookup_flag")
load(":plantuml.bzl", "plantuml_binary")

# These are only exported because they're passed as files to the //docs.bzl
# macros, and thus must be visible to other packages. They should only be
# referenced by the //docs.bzl macros.

exports_files(
    [
        "requirements.txt",
        "requirements_py314.txt",
        "requirements.in",
        "dummy.py",
        "generate_sourcelinks_cli.py",
    ],
    visibility = ["//visibility:public"],
)

filegroup(
    name = "all_sources",
    srcs = glob(
        ["*.py"],
    ) + [
        "//src/docs_cli:all_sources",
        "//src/extensions:score_coverage",
        "//src/extensions/score_draw_uml_funcs:all_sources",
        "//src/extensions/score_layout:all_sources",
        "//src/extensions/score_metamodel:all_sources",
        "//src/extensions/score_metrics:all_sources",
        "//src/extensions/score_mounts:all_sources",
        "//src/extensions/score_source_code_linker:all_sources",
        "//src/extensions/score_sphinx_bundle:all_sources",
        "//src/extensions/score_sphinx_needs_templates:all_sources",
        "//src/extensions/score_sync_toml:all_sources",
        "//src/helper_lib:all_sources",
    ],
    visibility = ["//visibility:public"],
)

# On while a bundle's own Needs export looks up where a project mounts the
# bundle. Never set it by hand: bzl/needs_rules.bzl turns it on and explains why.
published_mount_lookup_flag(
    name = "published_mount_lookup",
    build_setting_default = False,
    visibility = ["//visibility:public"],
)

# The condition for select() in docs_bundle(), which runs in the packages of
# consumers. So it must be public.
config_setting(
    name = "is_published_mount_lookup",
    flag_values = {":published_mount_lookup": "True"},
    visibility = ["//visibility:public"],
)

# Sphinx executes PlantUML in its own configuration. For sandboxed Needs builds,
# the Sphinx executable and these data dependencies are transitioned to the
# execution platform; for `bazel run` and IDE use they follow the local build.
# Keep the executable and runtime selections together so they always come from
# the same native distribution.
config_setting(
    name = "plantuml_linux_x86_64",
    constraint_values = [
        "@platforms//os:linux",
        "@platforms//cpu:x86_64",
    ],
)

config_setting(
    name = "plantuml_linux_arm64",
    constraint_values = [
        "@platforms//os:linux",
        "@platforms//cpu:aarch64",
    ],
)

config_setting(
    name = "plantuml_macos_arm64",
    constraint_values = [
        "@platforms//os:macos",
        "@platforms//cpu:aarch64",
    ],
)

plantuml_binary(
    name = "plantuml",
    binary = select({
        ":plantuml_linux_x86_64": "@plantuml_native_linux_amd64//:plantuml",
        ":plantuml_linux_arm64": "@plantuml_native_linux_arm64//:plantuml",
        ":plantuml_macos_arm64": "@plantuml_native_macos_arm64//:plantuml",
    }),
    runtime = select({
        ":plantuml_linux_x86_64": "@plantuml_native_linux_amd64//:runtime",
        ":plantuml_linux_arm64": "@plantuml_native_linux_arm64//:runtime",
        ":plantuml_macos_arm64": "@plantuml_native_macos_arm64//:runtime",
    }),
    visibility = ["//visibility:public"],
)

score_pytest(
    name = "plantuml_regression_test",
    srcs = ["plantuml_regression_test.py"],
    data = [":plantuml"],
    pytest_config = "//:pyproject.toml",
)

# This makes it possible for py_venv to depend on plantuml.
# Note: py_venv can only depend on py_library.
# TODO: This can be removed with the next
# upgrade of `aspect_rules_py` since the py_venv rule now supports a data field
py_library(
    name = "plantuml_for_python",
    srcs = ["@score_docs_as_code//src:dummy.py"],
    data = [":plantuml"],
    visibility = ["//visibility:public"],
)

# In order to update the requirements, change the `requirements.in` file and run:
# `bazel run //src:requirements.update`.
# This will update the `requirements.txt` file.
# The additional Python 3.14 lock is maintained from the same input file with
# its matching Bazel toolchain selected:
# `bazel run --@rules_python//python/config_settings:python_version=3.14 //src:requirements_py314.update`.
# To upgrade all dependencies to their latest versions, run:
# `bazel run //src:requirements.update -- --upgrade`.
compile_pip_requirements(
    name = "requirements",
    srcs = [
        "requirements.in",
    ],
    requirements_txt = "requirements.txt",
    tags = [
        "manual",
    ],
)

compile_pip_requirements(
    name = "requirements_py314",
    srcs = [
        "requirements.in",
    ],
    # Keep the Python version selector in pip-compile's generated header so
    # developers regenerate this lock with its matching toolchain.
    env = {
        "CUSTOM_COMPILE_COMMAND": "bazel run --@rules_python//python/config_settings:python_version=3.14 //src:requirements_py314.update",
    },
    requirements_txt = "requirements_py314.txt",
    tags = [
        "manual",
    ],
)

# The dev locks hold the packages for tests and the IDE venv.
# Each one uses the docs lock of the same Python version as constraint.
# Regenerate them after each change to a docs lock.
compile_pip_requirements(
    name = "requirements_dev",
    srcs = [
        "requirements_dev.in",
    ],
    constraints = ["requirements.txt"],
    requirements_txt = "requirements_dev.txt",
    tags = [
        "manual",
    ],
)

compile_pip_requirements(
    name = "requirements_dev_py314",
    srcs = [
        "requirements_dev.in",
    ],
    constraints = ["requirements_py314.txt"],
    env = {
        "CUSTOM_COMPILE_COMMAND": "bazel run --@rules_python//python/config_settings:python_version=3.14 //src:requirements_dev_py314.update",
    },
    requirements_txt = "requirements_dev_py314.txt",
    tags = [
        "manual",
    ],
)

# Running this executes the `collect_source_files.bzl` aspect.
# Collects all source files from specified targets in 'deps', and makes them available for parsing for the source_code_linker

# Needed for Dash tool to check python dependency licenses.
filegroup(
    name = "requirements_lock",
    srcs = [
        "requirements.txt",
        "requirements_dev.txt",
        "requirements_dev_py314.txt",
        "requirements_py314.txt",
    ],
    visibility = ["//visibility:public"],
)
