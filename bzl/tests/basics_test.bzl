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
"""Unit tests for the small Starlark helpers in ``bzl/basics.bzl``."""

load("@bazel_skylib//lib:partial.bzl", "partial")
load("@bazel_skylib//lib:unittest.bzl", "analysistest", "asserts", "unittest")
load("//:bzl/basics.bzl", "get_relative_path", "join_path", "visible_through")

def _join_path_test_impl(ctx):
    """Check path joining and normalization at the Starlark level."""
    env = unittest.begin(ctx)

    # Each tuple contains ``prefix``, ``rest``, and the expected result.
    cases = [
        ("docs", "index", "docs/index"),
        ("", "docs", "docs"),
        (".", "docs", "docs"),
        ("docs", "", "docs"),
        ("docs", None, "docs"),
        (None, "docs", "docs"),
        ("", None, ""),
        (None, "", ""),
        ("package/docs", ".", "package/docs"),
        ("package/", None, "package"),
        (None, "docs/", "docs"),
        ("package/", "docs/", "package/docs"),
    ]
    for prefix, rest, expected in cases:
        asserts.equals(env, expected, join_path(prefix, rest))
    return unittest.end(env)

join_path_test = unittest.make(_join_path_test_impl)

def _get_relative_path_test_impl(ctx):
    """Check the package-relative path of a file, or why it is outside."""
    env = unittest.begin(ctx)

    outside = (None, "file outside the package")
    other_repo = (None, "File can not be from another repo")

    # Each tuple contains ``target_repo``, ``target_package``, ``short_path``,
    # and the expected ``(path, reason)`` pair.
    cases = [
        # Checked-in file, generated file and folder output have the same shape.
        ("", "pkg", "pkg/assets/a.txt", ("assets/a.txt", None)),
        ("", "pkg", "pkg/gen/g.txt", ("gen/g.txt", None)),
        ("", "pkg", "pkg/html", ("html", None)),
        ("", "", "a.txt", ("a.txt", None)),
        ("repo+", "", "../repo+/a.txt", ("a.txt", None)),
        ("repo+", "pkg", "../repo+/pkg/a.txt", ("a.txt", None)),
        # A package name that is only a prefix of another folder.
        ("", "pkg", "pkg2/a.txt", outside),
        ("", "pkg", "other/a.txt", outside),
        ("repo+", "pkg", "../repo+/other/a.txt", outside),
        ("repo+", "", "pkg/a.txt", outside),
        ("", "", "../repo+/a.txt", other_repo),
    ]
    for target_repo, target_package, short_path, expected in cases:
        asserts.equals(
            env,
            expected,
            get_relative_path(target_repo, target_package, short_path),
        )
    return unittest.end(env)

get_relative_path_test = unittest.make(_get_relative_path_test_impl)

def _visible_through_test_impl(ctx):
    """Check which items a child bundle passes to its parent."""
    env = unittest.begin(ctx)

    own = struct(repository = "a+")
    also_own = struct(repository = "a+")
    third = struct(repository = "b+")
    main = struct(repository = "")

    # Each tuple contains ``parent_repo``, ``child_repo``, ``items``, and the
    # expected visible items.
    cases = [
        # Same repo: everything stays, including items from other repos.
        ("", "", [main, own], [main, own]),
        # Other repo: the parent gets the items of that repo.
        ("", "a+", [own, also_own], [own, also_own]),
        # Other repo: the parent does not get the items that it mounted from a third repo.
        ("", "a+", [own, third], [own]),
    ]
    for parent_repo, child_repo, items, expected in cases:
        asserts.equals(
            env,
            expected,
            visible_through(parent_repo, child_repo, items),
        )
    return unittest.end(env)

visible_through_test = unittest.make(_visible_through_test_impl)

def _join_path_none_none_target_impl(ctx):
    """Invoke the invalid input so the analysis test can inspect its failure."""
    join_path(None, None)
    return []

_join_path_none_none_target = rule(
    implementation = _join_path_none_none_target_impl,
)

def _join_path_none_none_test_impl(ctx):
    """Require ``join_path(None, None)`` to fail during analysis."""
    env = analysistest.begin(ctx)
    asserts.expect_failure(env, "join_path requires at least one non-None segment")
    return analysistest.end(env)

join_path_none_none_test = analysistest.make(
    _join_path_none_none_test_impl,
    expect_failure = True,
)

def basics_test_suite(name):
    """Declare the unit-test suite for the basic Starlark helpers."""
    _join_path_none_none_target(
        name = name + "_none_none_target",
        # This target is intentionally invalid; it is consumed only by the
        # analysis test that asserts the expected loading-phase failure.
        tags = ["manual"],
    )
    unittest.suite(
        name,
        join_path_test,
        get_relative_path_test,
        visible_through_test,
        partial.make(
            join_path_none_none_test,
            target_under_test = ":" + name + "_none_none_target",
        ),
    )
