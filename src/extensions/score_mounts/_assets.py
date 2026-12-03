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

import os
import shutil
from collections.abc import Iterable, Mapping
from pathlib import Path, PurePosixPath

# Folders the HTML builder fills itself, relative to the output root.
_SPHINX_RESERVED_DIRS = ("_static", "_images", "_sources", "_downloads", "_modules")
# Files the HTML builder writes at the output root besides the pages.
_SPHINX_ROOT_FILES = frozenset(
    {
        "genindex.html",
        "search.html",
        "searchindex.js",
        "objects.inv",
        ".buildinfo",
        "py-modindex.html",
    }
)


def _directory_files(
    source: Path, destination: PurePosixPath
) -> list[tuple[str, Path]]:
    """List every file below ``source`` with its output path.

    In the runfiles tree, files and directories are symlinks into Bazel's
    output tree, so the walk follows them.
    """
    planned: list[tuple[str, Path]] = []
    for root, _dirs, files in os.walk(source, followlinks=True):
        relative_root = Path(root).relative_to(source)
        for name in files:
            output_path = destination / PurePosixPath(*relative_root.parts, name)
            planned.append((output_path.as_posix(), Path(root) / name))
    return planned


def plan_asset_copies(asset_paths: Mapping[str, Path]) -> dict[str, Path]:
    copies: dict[str, Path] = {}
    for mounted_path, location in asset_paths.items():
        if location.is_dir():
            copies.update(_directory_files(location, PurePosixPath(mounted_path)))
        else:
            copies[mounted_path] = location
    return copies


def check_asset_conflicts(
    copies: Mapping[str, Path], sphinx_pages: Iterable[str]
) -> None:
    """Reject an asset that would overwrite output written by Sphinx.

    ``sphinx_pages`` are the output paths of all pages, as the builder's
    target URIs (for example ``child/index.html``). The previous build's
    copy of an asset is not a conflict, so this check never looks at what is
    already on disk.
    """
    pages = set(sphinx_pages)
    for output_path, source in copies.items():
        first_part = PurePosixPath(output_path).parts[0]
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
    """Copy every planned asset below ``outdir`` and return how many were copied.

    A target whose size and modification time match its source is left alone;
    copying keeps the source's metadata so the next build can skip it.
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
