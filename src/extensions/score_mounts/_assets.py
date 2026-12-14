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
would overwrite a file of Sphinx, copies only changed files, and removes the
copies of assets that the previous build had and this build does not have.
"""

import json
import os
import shutil
from collections.abc import Iterable, Mapping
from pathlib import Path, PurePosixPath

# Folders that the HTML builder fills, relative to the output root.
# ``_modules`` has the source code pages of sphinx.ext.viewcode.
# ``.doctrees`` has the environment and doctree cache of Sphinx. Why: an
# interactive build gives no ``-d`` (docs_cli), so the cache is in the output.
_RESERVED_DIRS = (
    "_static",
    "_images",
    "_sources",
    "_downloads",
    "_modules",
    ".doctrees",
)
# Files that the HTML build writes at the output root, in addition to the
# pages. ``py-modindex.html`` is the Python module index. The second group
# comes from the docs-as-code extensions, sphinx-needs and docs_cli. Why: an
# asset with one of these names would replace a report, or a report written
# after the copy (for example ``metrics.json``) would replace the asset.
_RESERVED_ROOT_FILES = frozenset(
    {
        "genindex.html",
        "search.html",
        "searchindex.js",
        "objects.inv",
        ".buildinfo",
        ".module_bazel_hash",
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
    """Add one copy. Stop the build if another asset has the same output path."""
    # Why: the Bazel check compares only the mounted paths of the assets. A
    # file inside a folder asset can still get the same output path as a file
    # asset, for example ``x/html/index.html``. Then one file would replace the
    # other, and the build would give no warning.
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
    """
    copies: dict[str, Path] = {}
    for mounted_path, location in asset_paths.items():
        # Why one entry for each file: the conflict check then sees each output
        # file, also the files in a folder asset.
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
    The check compares the text of the paths. This is correct, because each
    output path is relative and in normal form: Bazel stops a ``mount_at``
    with ``..``, a leading ``/``, an empty part or a ``.`` part.

    The check also stops a path that is a file and a folder at the same time,
    for example the asset ``guide`` and the page ``guide/index.html``.
    """
    # Why not the files on disk: the copy of an asset from the previous build
    # is on disk, and that copy is not a conflict.
    pages = set(sphinx_pages)
    output_files = pages | _RESERVED_ROOT_FILES | set(copies)
    # Each folder that contains an output file, for example ``guide`` for
    # ``guide/index.html``.
    # Why the file and folder check: a file and a folder can not have the same
    # path on disk. The copy would fail, or put the asset at a different path
    # without a warning.
    output_folders = {
        parent.as_posix()
        for output_file in output_files
        for parent in PurePosixPath(output_file).parents
    }
    for output_path, source in copies.items():
        path = PurePosixPath(output_path)
        if (
            output_path in pages
            or output_path in _RESERVED_ROOT_FILES
            or path.parts[0] in _RESERVED_DIRS
        ):
            raise ValueError(
                f"score_mounts: asset {source} would overwrite Sphinx output "
                f"{output_path}; mount it at a different place"
            )
        if output_path in output_folders:
            raise ValueError(
                f"score_mounts: asset {source} has the output path {output_path}, "
                "but other output files are in a folder with this path; mount it "
                "at a different place"
            )
        for parent in path.parents:
            if parent.as_posix() in output_files:
                raise ValueError(
                    f"score_mounts: asset {source} has the output path "
                    f"{output_path}, but {parent} is an output file, not a "
                    "folder; mount it at a different place"
                )


def copy_assets(copies: Mapping[str, Path], outdir: Path) -> int:
    """Copy each planned asset below ``outdir``. Give the number of copied files.

    If the target has the same size and modification time as its source, the
    function does not copy it. The copy gets the modification time of the
    source, so the next build can skip the file.

    The function copies only the content, not the mode. The function first
    removes an old target.
    """
    copied = 0
    for output_path, source in copies.items():
        target = outdir / output_path
        source_stat = source.stat()
        # Why skip: a Doxygen folder can have many files, and live_preview
        # builds again after each change.
        if target.is_file():
            target_stat = target.stat()
            if (
                target_stat.st_size == source_stat.st_size
                and target_stat.st_mtime_ns == source_stat.st_mtime_ns
            ):
                continue
        target.parent.mkdir(parents=True, exist_ok=True)
        # Why remove first and copy only the content: a Bazel output is
        # read-only. A read-only copy would stop the next copy of a changed
        # file with ``PermissionError``, and a copy from an older build can be
        # read-only.
        target.unlink(missing_ok=True)
        shutil.copyfile(source, target)
        os.utime(target, ns=(source_stat.st_atime_ns, source_stat.st_mtime_ns))
        copied += 1
    return copied


def read_copied_paths(record: Path) -> set[str]:
    """Give the output paths that the previous build copied.

    ``record`` is the file that :func:`write_copied_paths` wrote. If the file
    does not exist, the function gives an empty set.
    """
    if not record.is_file():
        return set()
    return set(json.loads(record.read_text(encoding="utf-8")))


def write_copied_paths(record: Path, copies: Mapping[str, Path]) -> None:
    """Write the output paths of ``copies`` to ``record``.

    If ``copies`` is empty, the function removes ``record``.
    """
    # Why remove: a project without assets then gets no record file.
    if not copies:
        record.unlink(missing_ok=True)
        return
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text(json.dumps(sorted(copies), indent=0), encoding="utf-8")


def remove_stale_assets(
    previous: Iterable[str],
    copies: Mapping[str, Path],
    sphinx_pages: Iterable[str],
    outdir: Path,
) -> int:
    """Remove the copies of assets that are not in this build. Give the number
    of removed files.

    ``previous`` are the output paths that the previous build copied. The
    function removes each of these files that is not in ``copies`` and not a
    page of this build. Then it removes the folders that became empty, up to
    ``outdir``.
    """
    # Why: an interactive build (live_preview) uses the same output folder
    # again. Without this, a file that a folder asset (for example Doxygen) no
    # longer has stays in the site.
    # Why not the pages: a page of this build can have the output path of an
    # old asset. Sphinx wrote that page before this function runs.
    keep = set(copies) | set(sphinx_pages)
    removed = 0
    for output_path in sorted(set(previous) - keep):
        target = outdir / output_path
        # Why only a file: the path can now be a folder of other output files.
        if not target.is_file():
            continue
        target.unlink()
        removed += 1
        _remove_empty_folders(target.parent, outdir)
    return removed


def _remove_empty_folders(folder: Path, outdir: Path) -> None:
    """Remove ``folder`` and each parent folder below ``outdir`` while it is empty."""
    while folder != outdir and outdir in folder.parents and not any(folder.iterdir()):
        folder.rmdir()
        folder = folder.parent
