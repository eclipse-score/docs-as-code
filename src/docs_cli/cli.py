# *******************************************************************************
# Copyright (c) 2024 Contributors to the Eclipse Foundation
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

"""Run local documentation builds and live preview from Bazel's docs targets."""

import argparse
import hashlib
import json
import logging
import os
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

import debugpy
from sphinx.cmd.build import main as sphinx_main
from sphinx_autobuild.__main__ import (
    main as sphinx_autobuild_main,  # type: ignore[reportUnknownVariableType] # sphinx_autobuild doesn't provide complete type annotations
)

from src.docs_cli import sarif_summary
from src.docs_cli.lcov_summary import generate_summary
from src.extensions.score_mounts._resolver import (
    AssetSpec,
    DataFileSpec,
    load_mounts_manifest,
    resolve_location,
)
from src.helper_lib import (
    Environment,
    find_git_root,
    get_runfiles_dir,
    ws_root_in_git_root,
)
from src.helper_lib.config import DocsCliConfig

logger = logging.getLogger(__name__)


_MODULE_HASH_FILE = ".module_bazel_hash"
env = Environment()


def _compute_hash(files: list[Path]) -> str:
    h = hashlib.sha256()
    for f in sorted(files, key=str):
        h.update(f.read_bytes())
    return h.hexdigest()


def _build_has_warnings(build_dir: Path) -> bool:
    """Return whether the previous build recorded any warnings."""
    warnings_txt = build_dir / "warnings.txt"
    return warnings_txt.exists() and warnings_txt.stat().st_size > 0


def _module_hash_changed(build_dir: Path, sentinel_files: list[Path]) -> bool:
    """Return whether the build's recorded module-input hash is stale."""
    hash_file = build_dir / _MODULE_HASH_FILE
    return not hash_file.exists() or hash_file.read_text().strip() != _compute_hash(
        sentinel_files
    )


def clean_builddir_if_stale(build_dir: Path, sentinel_files: list[Path]) -> None:
    """Clear stale output, retaining generated sentinel files in its root."""
    if not build_dir.exists():
        return

    if _build_has_warnings(build_dir) or _module_hash_changed(
        build_dir, sentinel_files
    ):
        print(
            f"Previous build had warnings or the hash changed. Cleaning {build_dir} to ensure a clean build."
        )
        # Generated root-level inputs participate in the cache check but must
        # survive removal of stale HTML, doctrees and diagnostics.
        inputs = {file for file in sentinel_files if file.parent == build_dir}
        if inputs:
            for entry in build_dir.iterdir():
                if entry in inputs:
                    continue
                if entry.is_dir() and not entry.is_symlink():
                    shutil.rmtree(entry)
                else:
                    entry.unlink()
        else:
            shutil.rmtree(build_dir)


def update_module_hash(build_dir: Path, sentinel_files: list[Path]) -> None:
    (build_dir / _MODULE_HASH_FILE).write_text(_compute_hash(sentinel_files))


def mounted_watch_dirs(
    manifest_path: Path, ws_root: Path | None, runfiles_dir: Path | None = None
) -> list[str]:
    """Return the directories provided by docs bundles for ``sphinx-autobuild``.

    This deliberately uses the same manifest and path-resolution rules as the
    ``score_mounts`` extension.  The extension consumes the paths during a
    Sphinx build; autobuild needs them separately to notice edits that happen
    outside the primary Sphinx source directory.
    """
    manifest = load_mounts_manifest(manifest_path)
    watch_dirs: list[str] = []
    seen: set[str] = set()

    def add_watch_dir(path: Path) -> None:
        path_string = str(path)
        if path_string not in seen:
            seen.add(path_string)
            watch_dirs.append(path_string)

    for spec in manifest.mounts:
        # The root entry describes the primary source tree already passed to
        # Sphinx. It is present so Python receives complete bundle metadata,
        # but it is not an additional external mount for live preview. In
        # particular, its data paths are action inputs and must not be
        # reinterpreted as generated files below bazel-bin.
        if spec.root_bundle:
            continue
        # A data-only bundle has no source directory. Passing its empty
        # ``src_root`` to resolve_location would watch the workspace root,
        # which makes sphinx-autobuild observe unrelated files (including its
        # own output). Watch the data file locations instead.
        if spec.src_root:
            add_watch_dir(resolve_location(spec, ws_root, runfiles_dir))

        for data_file in spec.data:
            add_watch_dir(_file_watch_path(data_file, ws_root, runfiles_dir))

    # Why no root_bundle skip: an asset of the host can be outside its source folder.
    for asset in manifest.assets:
        add_watch_dir(_file_watch_path(asset, ws_root, runfiles_dir))
    return watch_dirs


def _file_watch_path(
    file_spec: AssetSpec | DataFileSpec,
    ws_root: Path | None,
    runfiles_dir: Path | None,
) -> Path:
    """Give the path that live preview watches for one asset or data file.

    The location comes from resolve_location, as for the asset table.
    A folder is watched as a folder. For a file, the function gives its folder.
    Exception: a file directly in the workspace root is watched as a file.
    """
    location = resolve_location(file_spec, ws_root, runfiles_dir)
    # Why the workspace root exception: a watch is recursive and follows the
    # bazel-* symlinks, so a watch on the workspace root also watches the full
    # Bazel output tree.
    if file_spec.is_directory or location.parent == ws_root:
        return location
    # Why the folder of a file: an editor saves a file through a new file
    # and a rename. A watch on the file itself then misses a save.
    return location.parent


def _resolve_runfiles_relative_path(config: DocsCliConfig, value: Path) -> Path:
    """Resolve a Bazel-provided path that may be runfiles-relative.

    Build actions and direct calls already receive an absolute or
    execroot/cwd-relative path. ``bazel run`` instead passes an
    rlocationpath, which must be joined with the launcher's own runfiles
    directory before use.
    """
    if not config.is_bazel_build and not value.is_absolute():
        runfiles_dir = env.optional_path("RUNFILES_DIR")
        ws_root = config.ws_root or Path()
        value = runfiles_dir / value if runfiles_dir is not None else ws_root / value
    return value.absolute()


def _external_needs_files(config: DocsCliConfig) -> list[str]:
    """Return the absolute paths of the declared external Needs inventories.

    Bazel sets ``EXTERNAL_NEEDS_FILES`` in two places, with the same format:
    each path in shell quotes, separated by spaces (a path may contain
    spaces).

    - ``bazel run //:docs``: ``$(rlocationpaths)`` gives runfiles paths.
      They are made absolute against ``RUNFILES_DIR``.
    - The Needs build action: execroot paths. The action runs in the
      execroot, so they are made absolute against the current directory.

    Each file is returned once. Why: Sphinx-Needs would load the same file
    twice, and each of its Needs would then warn as a duplicate ID.
    """
    paths = (
        str(_resolve_runfiles_relative_path(config, Path(path)))
        for path in shlex.split(env.get("EXTERNAL_NEEDS_FILES", ""))
    )
    return list(dict.fromkeys(paths))


def resolve_documentation_metadata(
    config: DocsCliConfig,
) -> tuple[str, str]:
    """Resolve the consuming repository name and documentation Git ref."""

    repository = env.get("GITHUB_REPOSITORY", "")
    git_root = find_git_root()

    if repository:
        doc_name = repository.rsplit("/", 1)[-1]
    elif git_root:
        doc_name = git_root.name
    elif config.ws_root:
        doc_name = config.ws_root.name
    else:
        doc_name = ""

    github_head_ref = env.get("GITHUB_HEAD_REF", "").strip()
    github_ref = env.get("GITHUB_REF", "").strip()

    if github_head_ref and github_ref.startswith("refs/pull/"):
        doc_ref = github_head_ref
    elif github_ref.startswith("refs/tags/"):
        doc_ref = github_ref.removeprefix("refs/tags/")
    elif github_ref.startswith("refs/heads/"):
        doc_ref = github_ref.removeprefix("refs/heads/")
    else:
        doc_ref = ""

    if not doc_ref and git_root:
        tag = subprocess.run(
            [
                "git",
                "-C",
                str(git_root),
                "describe",
                "--tags",
                "--exact-match",
                "HEAD",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if tag.returncode == 0:
            doc_ref = tag.stdout.strip()
        else:
            branch = subprocess.run(
                [
                    "git",
                    "-C",
                    str(git_root),
                    "symbolic-ref",
                    "--quiet",
                    "--short",
                    "HEAD",
                ],
                capture_output=True,
                text=True,
                check=False,
            )

            if branch.returncode == 0:
                doc_ref = branch.stdout.strip()

    return doc_name, doc_ref


def sphinx_arguments(
    config: DocsCliConfig,
) -> list[str]:
    """Build Sphinx arguments from the resolved launcher configuration."""
    output_dir = config.output_dir
    mounts_manifest = env.optional_path("MOUNTS_MANIFEST")
    if mounts_manifest:
        mounts_manifest = _resolve_runfiles_relative_path(config, mounts_manifest)

    base_arguments = [
        str(config.source_dir),
        str(output_dir),
        "-W",  # treat warning as errors
        "--keep-going",  # do not abort after one error
        "-T",  # show details in case of errors in extensions
        "--jobs",
        "auto",
        # Forward the declared external Needs inventories to score_metamodel.
        f"--define=external_needs_files={json.dumps(_external_needs_files(config))}",
        f"--define=testcase_source_dirs={env.get('TEST_SOURCES', '[]')}",
        # Path to the Bazel-emitted mounts manifest (empty when no mounts are
        # configured); consumed by the score_mounts extension.
        f"--define=mounts_manifest={mounts_manifest or ''}",
    ]

    doc_name, doc_ref = resolve_documentation_metadata(config)

    base_arguments.extend(
        [
            f"--define=score_doc_name={doc_name}",
            f"--define=score_doc_ref={doc_ref}",
        ]
    )

    if config.is_bazel_build:
        # The Bazel action declares ``output_dir`` as its output tree, and that
        # tree must contain only the Needs inventory consumed by downstream
        # actions. Keep Sphinx's internal doctree cache beside it instead of
        # mixing action state into the declared output.
        base_arguments.extend(["-d", str(output_dir) + "_doctrees"])

        # The sandboxed Needs rule transports options as JSON so spaces, quotes and
        # equals signs survive the environment boundary. Append them last so an
        # action-specific value can override one of the shared defaults above.
        base_arguments.extend(env.string_list("SPHINX_EXTRA_OPTS", "[]"))
    else:
        # Interactive builds keep warnings in the workspace so developers can
        # inspect them after a failed build. A Bazel action reports failure
        # through its exit code and must leave its declared output tree free of
        # this diagnostic side file.
        base_arguments.extend(["--warning-file", str(output_dir / "warnings.txt")])

    config_options = env.string_list("SPHINX_CONFIG_OPTS", "[]")
    if config_file := env.optional_path("SPHINX_CONFIG_FILE"):
        config_file = _resolve_runfiles_relative_path(config, config_file)
        base_arguments.extend(["-c", str(config_file.parent)])
    elif config_options:
        # Sphinx normally expects a conf.py. ``-C`` explicitly selects the
        # configuration-free mode used by Bazel targets whose structured
        # options are supplied through ``SPHINX_CONFIG_OPTS``.
        base_arguments.append("-C")
        base_arguments.extend(config_options)
    else:
        # Interactive builds with a checked-in ``conf.py`` intentionally leave
        # both variables empty and let Sphinx discover the file below the
        # source directory. Bazel Needs actions validate their structured
        # configuration earlier in ``needs_rules.bzl``.
        pass

    if metamodel_yaml := env.optional_path("SCORE_METAMODEL_YAML"):
        metamodel_yaml = _resolve_runfiles_relative_path(config, metamodel_yaml)
        base_arguments.append(f"--define=score_metamodel_yaml={metamodel_yaml}")

    if sourcelinks_json := env.optional_path("SCORE_SOURCELINKS"):
        # The sandboxed Needs action and ``bazel run`` both set this env var;
        # only the extension reads ``app.config.score_sourcelinks_json``.
        sourcelinks_json = _resolve_runfiles_relative_path(config, sourcelinks_json)
        base_arguments.append(f"--define=score_sourcelinks_json={sourcelinks_json}")

    if github_repository := env.get("GITHUB_REPOSITORY", ""):
        # GITHUB_REPOSITORY is expected as "owner/repo"; partition("/") splits
        # once into (owner, separator, repo), so we can ignore the separator.
        github_user, _, github_repo = github_repository.partition("/")

        base_arguments.append(f"-A=github_user={github_user}")
        base_arguments.append(f"-A=github_repo={github_repo}")
        base_arguments.append("-A=github_version=main")
        # doc_path must be repo-relative so the edit URL does not contain the
        # absolute runner filesystem path (e.g. /home/runner/work/…/docs). The
        # workspace can sit below the Git root, so prefix its path in the repo.
        relative_doc_path = (
            ws_root_in_git_root(config.ws_root) / config.source_dir_relative_to_ws
        )
        base_arguments.append(f"-A=doc_path={relative_doc_path}")

    if known_good_json := env.optional_path("KNOWN_GOOD_JSON"):
        known_good_json = _resolve_runfiles_relative_path(config, known_good_json)
        base_arguments.append(f"--define=KNOWN_GOOD_JSON={known_good_json}")

    return base_arguments


def watch_arguments(config: DocsCliConfig) -> list[str]:
    """Build autobuild options using the same runfiles resolution as Sphinx."""
    mounts_manifest = env.optional_path("MOUNTS_MANIFEST")
    watch_arguments: list[str] = []
    if mounts_manifest:
        manifest_path = _resolve_runfiles_relative_path(config, mounts_manifest)
        runfiles_dir = get_runfiles_dir() if config.is_bazel_run else None
        for watch_dir in mounted_watch_dirs(
            manifest_path,
            config.ws_root,
            runfiles_dir,
        ):
            watch_arguments.extend(["--watch", watch_dir])
    return watch_arguments


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "-dp", "--debug_port", help="port to listen to debugging client", default=5678
    )
    parser.add_argument(
        "--debug", help="Enable Debugging via debugpy", action="store_true"
    )
    parser.add_argument("--github_user", help=argparse.SUPPRESS)
    parser.add_argument("--github_repo", help=argparse.SUPPRESS)
    parser.add_argument(
        "--port",
        type=int,
        help="Port to use for the live_preview ACTION. Default is 8000. "
        "Use 0 for auto detection of a free port.",
        default=8000,
    )

    return parser.parse_args(argv)


def _coverage_summary_for_run(config: DocsCliConfig) -> Path | None:
    """Summarize the workspace report using this project's exported file lists."""
    code_file_lists = env.optional_path("SCORE_CODE_FILE_LISTS")
    if (
        not config.is_bazel_run
        or config.action not in ("incremental", "live_preview")
        or code_file_lists is None
    ):
        return None
    code_file_lists = _resolve_runfiles_relative_path(config, code_file_lists)
    assert config.ws_root is not None
    report = config.ws_root / "coverage-report/coverage_report.dat"
    summary = config.output_dir / "coverage_summary.json"
    return generate_summary(code_file_lists, report, summary)


def _static_analysis_summary_for_run(config: DocsCliConfig) -> Path | None:
    """Summarize the workspace SARIF reports like the coverage report."""
    code_file_lists = env.optional_path("SCORE_CODE_FILE_LISTS")
    if (
        not config.is_bazel_run
        or config.action not in ("incremental", "live_preview")
        or code_file_lists is None
    ):
        return None
    code_file_lists = _resolve_runfiles_relative_path(config, code_file_lists)
    assert config.ws_root is not None
    return sarif_summary.generate_summary(
        code_file_lists,
        config.ws_root / "static-analysis-report",
        config.output_dir / "static_analysis_summary.json",
        source_root=config.ws_root,
    )


def main(argv: list[str] | None = None) -> int:
    """Run the requested builder and record whether its output can be reused."""
    args = parse_args(argv)
    if args.debug:
        debugpy.listen(("0.0.0.0", args.debug_port))
        logger.info("Waiting for client to connect on port: " + str(args.debug_port))
        debugpy.wait_for_client()

    config = DocsCliConfig.from_environment(env)
    # cli.py is only ever invoked via `bazel run` (a _declare_docs_binary
    # target) or as the sandboxed Needs action's executable; see
    # src/docs_cli/README.md. ExecutionEnvironment.DIRECT exists so
    # DocsCliConfig/sphinx_arguments stay unit-testable without a real
    # runfiles tree (see main_test.py) and should never occur here.
    assert not config.is_direct, "cli.py must run via bazel run or a Bazel action"
    ws_root = config.ws_root or Path()
    package_dir = config.package_dir
    output_dir = config.output_dir

    sentinel_files = [
        ws_root / "MODULE.bazel",
        ws_root / "MODULE.bazel.lock",
        package_dir / "BUILD",
    ]
    coverage_summary = _coverage_summary_for_run(config)
    static_analysis_summary = _static_analysis_summary_for_run(config)
    sentinel_files += [
        summary
        for summary in (coverage_summary, static_analysis_summary)
        if summary is not None
    ]
    if not config.is_bazel_build:
        clean_builddir_if_stale(output_dir, sentinel_files)

    warning_file = output_dir / "warnings.txt"
    base_arguments = sphinx_arguments(config)

    if config.action == "live_preview":
        sphinx_autobuild_main(
            base_arguments
            + [
                # Note: bools need to be passed via '0' and '1' from the command line.
                "--define=skip_rescanning_via_source_code_linker=1",
                f"--port={args.port}",
            ]
            + watch_arguments(config)
        )
        return 0

    if config.action == "incremental":
        builder = "html"
    elif config.action in ("check", "build_needs_json"):
        builder = "needs"
    elif config.action == "linkcheck":
        builder = "linkcheck"
    else:
        raise ValueError(f"Unknown action: {config.action}")

    base_arguments.extend(["-b", builder])

    start_time = time.perf_counter()
    exit_code = sphinx_main(base_arguments)
    end_time = time.perf_counter()
    print(f"docs ({config.action}) finished in {end_time - start_time:.1f} seconds")

    if config.is_bazel_build:
        # The declared output is owned by the action. Do not record an
        # interactive cache hash or write a warning marker into the workspace.
        return exit_code

    if exit_code == 0:
        update_module_hash(output_dir, sentinel_files)
    else:
        with warning_file.open("a", encoding="utf-8") as f:
            f.write("-" * 80 + "\n")
            f.write(f"Build failed with exit code {exit_code}\n")

    return exit_code


if __name__ == "__main__":
    # Extensions need stable runfiles paths even when Sphinx changes directory.
    for variable in ("RUNFILES_DIR", "JAVA_RUNFILES"):
        value = env.optional_path(variable)
        if value:
            os.environ[variable] = str(value.absolute())

    sys.exit(main())
