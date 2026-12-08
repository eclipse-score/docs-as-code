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
"""Tests for the copy of asset files into the HTML output."""

import os
from pathlib import Path

import pytest
from score_pytest.attribute_plugin import add_test_properties

from src.extensions.score_mounts._assets import (
    check_asset_conflicts,
    copy_assets,
    plan_asset_copies,
)

CHILD = "concepts/example_bundle/child"


def _assets(tmp_path: Path) -> dict[str, Path]:
    """Make the asset table of the nested_bundles host: one file asset and one
    folder asset like Doxygen."""
    svg = tmp_path / "ws" / "nested_bundles" / "child_assets" / "diagram.svg"
    svg.parent.mkdir(parents=True)
    svg.write_text("<svg/>")
    doxygen = tmp_path / "ws" / "bazel-bin" / "nested_bundles" / "doxygen_html"
    (doxygen / "files").mkdir(parents=True)
    (doxygen / "index.html").write_text("index")
    (doxygen / "files" / "page.html").write_text("page")
    return {
        f"{CHILD}/api/child_assets/diagram.svg": svg,
        f"{CHILD}/api/doxygen_html": doxygen,
    }


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_plan_gives_one_entry_per_file(tmp_path: Path) -> None:
    """A file asset gives one entry. A folder asset gives one entry for each
    file in it, below its mounted path."""
    assets = _assets(tmp_path)
    doxygen = assets[f"{CHILD}/api/doxygen_html"]

    assert plan_asset_copies(assets) == {
        f"{CHILD}/api/child_assets/diagram.svg": assets[
            f"{CHILD}/api/child_assets/diagram.svg"
        ],
        f"{CHILD}/api/doxygen_html/index.html": doxygen / "index.html",
        f"{CHILD}/api/doxygen_html/files/page.html": doxygen / "files" / "page.html",
    }


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
@pytest.mark.parametrize(
    "output_path",
    [
        # A page of the site.
        f"{CHILD}/index.html",
        # A folder that the HTML builder fills.
        "_static/logo.svg",
        # A file that the HTML builder writes at the root.
        "search.html",
        # The source code pages of sphinx.ext.viewcode.
        "_modules/pkg.html",
        # The Python module index.
        "py-modindex.html",
        # Reports of the docs-as-code extensions at the output root.
        "metrics.json",
        "compatibility-findings.html",
        # The hash file that docs_cli writes after the build.
        ".module_bazel_hash",
        # The Sphinx cache of an interactive build (no ``-d``).
        ".doctrees/environment.pickle",
    ],
)
def test_asset_that_overwrites_sphinx_output_stops_the_build(output_path: str) -> None:
    """An asset must not replace a file that Sphinx writes."""
    with pytest.raises(ValueError, match="would overwrite Sphinx output"):
        check_asset_conflicts({output_path: Path("/ws/x")}, [f"{CHILD}/index.html"])


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_file_in_a_folder_asset_and_a_file_asset_on_one_path_stop_the_build(
    tmp_path: Path,
) -> None:
    """A folder asset at ``x/html`` and a file asset at ``x/html/index.html``
    have one output file. The plan stops, so that no file replaces the other."""
    folder = tmp_path / "doxygen"
    folder.mkdir()
    (folder / "index.html").write_text("folder")
    single = tmp_path / "index.html"
    single.write_text("file")

    with pytest.raises(ValueError, match="both have the output path x/html/index.html"):
        plan_asset_copies({"x/html": folder, "x/html/index.html": single})


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_asset_next_to_pages_is_accepted() -> None:
    """An asset with its own path is not a conflict."""
    check_asset_conflicts(
        {f"{CHILD}/api/manual.pdf": Path("/ws/manual.pdf")}, [f"{CHILD}/index.html"]
    )


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_copy_puts_files_at_their_output_path_and_skips_unchanged_files(
    tmp_path: Path,
) -> None:
    """The first copy writes all files. The second copy writes none, because
    size and modification time did not change."""
    copies = plan_asset_copies(_assets(tmp_path))
    outdir = tmp_path / "_build"

    assert copy_assets(copies, outdir) == 3
    assert (
        outdir / CHILD / "api" / "doxygen_html" / "files" / "page.html"
    ).read_text() == "page"
    assert copy_assets(copies, outdir) == 0

    # A changed source is copied again.
    svg = copies[f"{CHILD}/api/child_assets/diagram.svg"]
    svg.write_text("<svg>changed</svg>")
    os.utime(svg, ns=(1, 1))
    assert copy_assets(copies, outdir) == 1


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
@pytest.mark.parametrize(
    ("asset_paths", "pages", "message"),
    [
        # An asset file at the path of the folder of a page.
        (["guide"], ["guide/index.html"], "other output files are in a folder"),
        # An asset file at the path of the folder of another asset.
        (["guide", "guide/child.txt"], [], "other output files are in a folder"),
        # An asset below the output file of a page.
        (["guide.html/logo.svg"], ["guide.html"], "guide.html is an output file"),
        # An asset below a root file that Sphinx writes.
        (["search.html/manual.pdf"], [], "search.html is an output file"),
    ],
)
def test_file_and_folder_on_one_path_stop_the_build(
    asset_paths: list[str], pages: list[str], message: str
) -> None:
    """A file and a folder can not have the same path. The check stops the
    build before the copy fails or puts the asset at a different path."""
    copies = {path: Path("/ws") / path for path in asset_paths}

    with pytest.raises(ValueError, match=message):
        check_asset_conflicts(copies, pages)


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_read_only_source_is_copied_again_after_a_change(tmp_path: Path) -> None:
    """A Bazel output is read-only. Its copy must stay writable, so that the
    next build can copy the changed file."""
    source = tmp_path / "bazel-bin" / "manual.pdf"
    source.parent.mkdir()
    source.write_text("v1")
    source.chmod(0o444)
    outdir = tmp_path / "_build"
    copies = {"api/manual.pdf": source}

    assert copy_assets(copies, outdir) == 1
    source.chmod(0o644)
    source.write_text("v2, longer")
    source.chmod(0o444)

    assert copy_assets(copies, outdir) == 1
    assert (outdir / "api" / "manual.pdf").read_text() == "v2, longer"
