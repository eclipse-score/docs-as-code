# *******************************************************************************
# Copyright (c) 2026 Contributors to the Eclipse Foundation
#
# See the NOTICE file(s) distributed with this work for additional
# information regarding copyright ownership.
#
# This program and the accompanying materials are made available under the
# terms of the Apache License, Version 2.0 which is available at
# https://www.apache.org/licenses/LICENSE-2.0
#
# SPDX-License-Identifier: Apache-2.0
# *******************************************************************************
"""Tests for the relfn2path wrapper that finds asset files."""

import os
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
from score_pytest.attribute_plugin import add_test_properties
from sphinx.application import Sphinx
from sphinx.environment import BuildEnvironment

from src.extensions.score_mounts import (
    _WRAPPED_RELFN2PATH,  # pyright: ignore[reportPrivateUsage] - white-box unit test
    _install_asset_lookup,  # pyright: ignore[reportPrivateUsage] - white-box unit test
    _make_asset_lookup,  # pyright: ignore[reportPrivateUsage] - white-box unit test
    _remove_asset_lookup,  # pyright: ignore[reportPrivateUsage] - white-box unit test
)

# The Sphinx function, before a test puts a wrapper on the class.
_SPHINX_RELFN2PATH = BuildEnvironment.relfn2path

# The mounted page. Its file on disk is in another folder (see _FakeEnv).
DOCNAME = "concepts/child/landing"


class _FakeEnv:
    """The 3 parts of BuildEnvironment that relfn2path uses.

    sphinx-mounts keeps the absolute path of a mounted page, so ``doc2path``
    gives the file on disk and not a path below ``srcdir``.
    """

    def __init__(self, tmp_path: Path) -> None:
        self.srcdir = tmp_path / "src"
        self.docname = DOCNAME
        self.page_file = tmp_path / "bundle" / "child" / "landing.rst"

    def doc2path(self, docname: str, base: bool = True) -> Path:  # noqa: ARG002
        return self.page_file


def _env(tmp_path: Path) -> tuple[BuildEnvironment, dict[str, Path], Path]:
    """Make a fake env, a file next to the page and an asset table. The table
    has an existing asset, a missing asset and an asset with the same path as
    the file next to the page. Give the env, the table and the existing asset
    file."""
    asset = tmp_path / "bazel-bin" / "pkg" / "logo.png"
    asset.parent.mkdir(parents=True)
    asset.write_bytes(b"png")
    next_to_page = tmp_path / "bundle" / "child" / "local.png"
    next_to_page.parent.mkdir(parents=True)
    next_to_page.write_bytes(b"png")
    (tmp_path / "src").mkdir()
    table = {
        # An asset with the same path as the file next to the page.
        "concepts/child/local.png": asset,
        "concepts/child/api/logo.png": asset,
        "concepts/child/api/gone.png": tmp_path / "bazel-bin" / "pkg" / "gone.png",
    }
    return cast(BuildEnvironment, _FakeEnv(tmp_path)), table, asset


@pytest.fixture(autouse=True)
def _restore_relfn2path() -> Iterator[None]:
    """Put the Sphinx function back after each test, also after a failure."""
    yield
    BuildEnvironment.relfn2path = _SPHINX_RELFN2PATH


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
@pytest.mark.parametrize(
    "filename",
    [
        # A file next to the page wins over the asset table.
        "local.png",
        # No asset agrees with the path.
        "api/missing.png",
        # The asset is in the table, but its file does not exist.
        "api/gone.png",
    ],
)
def test_sphinx_result_stays_when_no_asset_file_is_found(
    tmp_path: Path, filename: str
) -> None:
    """The wrapper gives the same result as Sphinx."""
    env, table, _ = _env(tmp_path)
    page_dir = tmp_path / "bundle" / "child"
    expected_abs = (page_dir / filename).resolve()

    rel_path, abs_path = _make_asset_lookup(_SPHINX_RELFN2PATH, table)(
        env, filename, DOCNAME
    )

    assert abs_path == os.fspath(expected_abs)
    assert Path(env.srcdir, rel_path).resolve() == expected_abs


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
@pytest.mark.parametrize(
    ("filename", "docname"),
    [
        # A path from the folder of the page.
        ("api/logo.png", DOCNAME),
        # No docname: the wrapper uses the page that Sphinx reads now.
        ("api/logo.png", None),
    ],
)
def test_asset_file_is_found_through_its_mounted_path(
    tmp_path: Path, filename: str, docname: str | None
) -> None:
    """The wrapper gives the asset file, relative to srcdir and absolute."""
    env, table, asset = _env(tmp_path)

    assert _make_asset_lookup(_SPHINX_RELFN2PATH, table)(env, filename, docname) == (
        os.path.relpath(asset, env.srcdir),
        str(asset),
    )


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_path_from_the_root_of_the_site_keeps_the_sphinx_result(
    tmp_path: Path,
) -> None:
    """A path that starts with "/" does not find the asset at the same mounted path."""
    env, table, _ = _env(tmp_path)
    filename = "/concepts/child/api/logo.png"

    assert _make_asset_lookup(_SPHINX_RELFN2PATH, table)(
        env, filename, DOCNAME
    ) == _SPHINX_RELFN2PATH(env, filename, DOCNAME)


def _app(asset_paths: dict[str, Path]) -> Sphinx:
    """Make a fake app with only the asset table."""
    return cast(Sphinx, SimpleNamespace(_score_asset_paths=asset_paths))


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_build_without_assets_keeps_the_sphinx_function(tmp_path: Path) -> None:
    """A site without assets does not get the wrapper."""
    env, _, _ = _env(tmp_path)

    _install_asset_lookup(_app({}), env, [])

    assert BuildEnvironment.relfn2path is _SPHINX_RELFN2PATH


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
@pytest.mark.parametrize("exception", [None, RuntimeError("build failed")])
def test_wrapper_is_on_the_class_only_during_the_build(
    tmp_path: Path, exception: Exception | None
) -> None:
    """The wrapper finds the asset during the build. After the build, also
    after a failed build, the class has the Sphinx function again."""
    env, table, asset = _env(tmp_path)
    app = _app(table)

    _install_asset_lookup(app, env, [])
    assert BuildEnvironment.relfn2path(env, "api/logo.png", DOCNAME)[1] == str(asset)

    _remove_asset_lookup(app, exception)
    assert BuildEnvironment.relfn2path is _SPHINX_RELFN2PATH


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_second_install_replaces_the_wrapper(tmp_path: Path) -> None:
    """A second build in the same process gets one wrapper with its own
    table, not a wrapper around the old wrapper."""
    env, table, asset = _env(tmp_path)
    _install_asset_lookup(_app({"concepts/child/api/old.png": asset}), env, [])

    _install_asset_lookup(_app(table), env, [])

    wrapper = BuildEnvironment.relfn2path
    assert getattr(wrapper, _WRAPPED_RELFN2PATH) is _SPHINX_RELFN2PATH
    assert BuildEnvironment.relfn2path(env, "api/logo.png", DOCNAME)[1] == str(asset)
    assert BuildEnvironment.relfn2path(env, "api/old.png", DOCNAME)[1] != str(asset)


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_remove_without_wrapper_does_nothing() -> None:
    """Another extension's function on the class stays."""
    _remove_asset_lookup(_app({}), None)

    assert BuildEnvironment.relfn2path is _SPHINX_RELFN2PATH
