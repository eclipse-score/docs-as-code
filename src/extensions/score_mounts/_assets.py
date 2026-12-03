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
"""Copy the assets into the HTML output.

Sphinx copies only the files that ``image`` or ``download`` use. Other assets,
for example a Doxygen folder or a PDF for a plain link, must also be at their
mounted path in the site. This module plans the copies, stops an asset that
would overwrite a file of Sphinx, and copies only changed files.
"""

import os
import shutil
from collections.abc import Iterable, Mapping
from pathlib import Path, PurePosixPath

# Folders that the HTML builder fills, relative to the output root.
# ``_modules`` has the source code pages of sphinx.ext.viewcode.
_SPHINX_RESERVED_DIRS = ("_static", "_images", "_sources", "_downloads", "_modules")
# Files that the HTML build writes at the output root, in addition to the
# pages. ``py-modindex.html`` is the Python module index. The second group
# comes from the docs-as-code extensions, sphinx-needs and docs_cli. Why: an
# asset with one of these names would replace a report, or a report written
# after the copy (for example ``metrics.json``) would replace the asset.
_SPHINX_ROOT_FILES = frozenset(
    {
        "genindex.html",
        "search.html",
        "searchindex.js",
        "objects.inv",
        ".buildinfo",
        "py-modindex.html",
        "compatibility-findings.html",
        "compatibility-findings.json",
        "coverage_summary.json",
        "metrics.json",
        "needs.json",
        "permalink.html",
        "schema_violations.json",
        "score_testcaseneeds_cache.json",
        "score_xml_parser_cache.json",
        "warnings.txt",
    }
)


def _directory_files(
    source: Path, destination: PurePosixPath
) -> list[tuple[str, Path]]:
    """List each file below ``source`` with its output path.

    In the runfiles tree, files and folders are symlinks into the Bazel output
    tree. So the walk follows symlinks.
    """
    planned: list[tuple[str, Path]] = []
    for root, _dirs, files in os.walk(source, followlinks=True):
        relative_root = Path(root).relative_to(source)
        for name in files:
            output_path = destination / PurePosixPath(*relative_root.parts, name)
            planned.append((output_path.as_posix(), Path(root) / name))
    return planned


def _add_copy(copies: dict[str, Path], output_path: str, source: Path) -> None:
    """Add one copy. Stop the build if another asset has the same output path.

    Why: the Bazel check compares only the mounted paths of the assets. A
    file inside a folder asset can still get the same output path as a file
    asset, for example ``x/html/index.html``. Then one file would replace the
    other, and the build would give no warning.
    """
    if output_path in copies:
        raise ValueError(
            f"score_mounts: assets {copies[output_path]} and {source} both have "
            f"the output path {output_path}; mount them at different places"
        )
    copies[output_path] = source


def plan_asset_copies(asset_paths: Mapping[str, Path]) -> dict[str, Path]:
    """Give the output path and the source file of each file to copy.

    ``asset_paths`` is the asset table (mounted path to location on disk).
    A file asset gives one entry, at its mounted path. A folder asset gives
    one entry for each file in it, below the mounted path of the folder.
    Why one entry for each file: the conflict check then sees each output
    file, also the files in a folder asset.
    """
    copies: dict[str, Path] = {}
    for mounted_path, location in asset_paths.items():
        if location.is_dir():
            for output_path, source in _directory_files(
                location, PurePosixPath(mounted_path)
            ):
                _add_copy(copies, output_path, source)
        else:
            _add_copy(copies, mounted_path, location)
    return copies


def check_asset_conflicts(
    copies: Mapping[str, Path], sphinx_pages: Iterable[str]
) -> None:
    """Stop the build if an asset would overwrite a file that Sphinx writes.

    ``sphinx_pages`` are the output paths of all pages (for example
    ``child/index.html``). The check does not look at the files on disk.
    Why: the copy of an asset from the previous build is on disk, and that
    copy is not a conflict.
    The check also stops an output path that is absolute or contains ``..``.
    Why: such a path is outside the output folder. sphinx-mounts stops such
    a ``mount_at`` for pages, but assets do not go through sphinx-mounts.
    It also stops an output path that is not in normal form, for example
    ``x/./index.html`` or ``x//index.html``. Why: the conflict check compares
    text, so such a path would pass it and then overwrite ``x/index.html``.
    """
    pages = set(sphinx_pages)
    for output_path, source in copies.items():
        path = PurePosixPath(output_path)
        if path.is_absolute() or ".." in path.parts:
            raise ValueError(
                f"score_mounts: asset {source} has the output path {output_path}, "
                "which is outside the HTML output; use a mount_at without '..' "
                "and without a leading '/'"
            )
        if path.as_posix() != output_path:
            raise ValueError(
                f"score_mounts: asset {source} has the output path {output_path}, "
                f"which is not in normal form ({path.as_posix()}); use a mount_at "
                "without '.' parts and without '//'"
            )
        first_part = path.parts[0]
        if (
            output_path in pages
            or output_path in _SPHINX_ROOT_FILES
            or first_part in _SPHINX_RESERVED_DIRS
        ):
            raise ValueError(
                f"score_mounts: asset {source} would overwrite Sphinx output "
                f"{output_path}; mount it at a different place"
            )


def copy_assets(copies: Mapping[str, Path], outdir: Path) -> int:
    """Copy each planned asset below ``outdir``. Give the number of copied files.

    If the target has the same size and modification time as its source, the
    function does not copy it. ``copy2`` keeps the modification time of the
    source, so the next build can skip the file.
    Why: a Doxygen folder can have many files, and live_preview builds again
    after each change.
    """
    copied = 0
    for output_path, source in copies.items():
        target = outdir / output_path
        source_stat = source.stat()
        if target.is_file():
            target_stat = target.stat()
            if (
                target_stat.st_size == source_stat.st_size
                and target_stat.st_mtime_ns == source_stat.st_mtime_ns
            ):
                continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        copied += 1
    return copied
