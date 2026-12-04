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
from pathlib import Path
from typing import cast

import pytest
from score_pytest.attribute_plugin import add_test_properties
from sphinx.environment import BuildEnvironment

from src.extensions.score_mounts import score_relfn2path

# The mounted page. Its file on disk is in another folder (see _FakeEnv).
DOCNAME = "concepts/child/landing"


class _FakeEnv:
    """The 3 parts of BuildEnvironment that relfn2path uses.

    sphinx-mounts keeps the absolute path of a mounted page, so ``doc2path``
    gives the file on disk and not a path below ``srcdir``.
    """

    def __init__(self, tmp_path: Path, asset_paths: dict[str, Path]) -> None:
        self.srcdir = tmp_path / "src"
        self.docname = DOCNAME
        self.page_file = tmp_path / "bundle" / "child" / "landing.rst"
        self._score_asset_paths = asset_paths

    def doc2path(self, docname: str, base: bool = True) -> Path:  # noqa: ARG002
        return self.page_file


def _env(tmp_path: Path) -> tuple[BuildEnvironment, Path]:
    """Make a fake env with one existing asset, one missing asset and a file
    next to the page. Give the env and the existing asset file."""
    asset = tmp_path / "bazel-bin" / "pkg" / "logo.png"
    asset.parent.mkdir(parents=True)
    asset.write_bytes(b"png")
    next_to_page = tmp_path / "bundle" / "child" / "local.png"
    next_to_page.parent.mkdir(parents=True)
    next_to_page.write_bytes(b"png")
    (tmp_path / "src").mkdir()
    fake = _FakeEnv(
        tmp_path,
        {
            "concepts/child/api/logo.png": asset,
            "concepts/child/api/gone.png": tmp_path / "bazel-bin" / "pkg" / "gone.png",
        },
    )
    return cast(BuildEnvironment, fake), asset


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
    env, _ = _env(tmp_path)
    page_dir = tmp_path / "bundle" / "child"
    expected_abs = (page_dir / filename).resolve()

    rel_path, abs_path = score_relfn2path(env, filename, DOCNAME)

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
        # A path from the root of the site.
        ("/concepts/child/api/logo.png", DOCNAME),
        # No docname: the wrapper uses the page that Sphinx reads now.
        ("api/logo.png", None),
    ],
)
def test_asset_file_is_found_through_its_mounted_path(
    tmp_path: Path, filename: str, docname: str | None
) -> None:
    """The wrapper gives the asset file, relative to srcdir and absolute."""
    env, asset = _env(tmp_path)

    assert score_relfn2path(env, filename, docname) == (
        os.path.relpath(asset, env.srcdir),
        str(asset),
    )
