# *******************************************************************************
# Copyright (c) 2025 Contributors to the Eclipse Foundation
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

import subprocess
import sys
from enum import Enum
from pathlib import Path
from typing import Any

from python.runfiles import Runfiles
from sphinx.config import Config
from sphinx_needs.logging import get_logger
from sphinx_needs.need_item import NeedItem

from .env import Environment

LOGGER = get_logger(__name__)


class ExecutionEnvironment(Enum):
    BAZEL_RUN = "bazel_run"
    BAZEL_BUILD = "bazel_build"
    DIRECT = "direct"


def config_setdefault(config: Config, name: str, value: Any) -> None:
    """Set a Sphinx config value only if not explicitly set it in conf.py."""

    # Sphinx has no public API for this check. We use ``_raw_config`` which is the
    # de-facto standard across the ecosystem (Furo, RTD-theme, etc.). If Sphinx
    # ever adds a public alternative, update this single function.
    if name not in config._raw_config:  # pyright: ignore [reportPrivateUsage]
        setattr(config, name, value)


def base_need_id(need_id: str) -> str:
    """The Need ID of a link without its condition, e.g. ``[version==1]``."""
    return need_id.split("[", 1)[0]


def link_ids(need: NeedItem, link_name: str) -> list[str]:
    """Return the Need IDs of a link field, with their conditions."""
    if link_name not in need.iter_links_keys():
        return []
    return [str(target) for target in need.get_links(link_name, as_str=True)]


def find_ws_root() -> Path | None:
    """
    Find the current MODULE.bazel workspace root directory.

    Execution context behavior:
    - 'bazel run' => ✅ Full workspace path
    - 'bazel build' => ❌ None (sandbox isolation)
    - 'direct sphinx' => ❌ None (no Bazel environment)
    """
    return Environment().optional_path("BUILD_WORKSPACE_DIRECTORY")


def identify_environment(env: Environment | None = None) -> ExecutionEnvironment:
    """Identify how the current Python process was started."""
    env = env if env is not None else Environment()
    if env.optional_path("BUILD_WORKSPACE_DIRECTORY") is not None:
        return ExecutionEnvironment.BAZEL_RUN
    if Runfiles.Create() is not None:
        return ExecutionEnvironment.BAZEL_BUILD
    return ExecutionEnvironment.DIRECT


def find_git_root() -> Path | None:
    """
    Find the git root directory, starting from workspace root or current directory.

    Execution context behavior:
    - 'bazel run' => ✅ Git root path (starts from workspace)
    - 'bazel build' => ❌ None (sandbox has no .git)
    - 'direct sphinx' => ✅ Git root path (fallback to cwd)
    """
    match identify_environment():
        case ExecutionEnvironment.BAZEL_RUN:
            # A Bazel workspace can be nested inside a larger Git repository,
            # so the workspace is only the starting point for the search below.
            start_path = find_ws_root()
            assert start_path is not None
        case ExecutionEnvironment.BAZEL_BUILD:
            # Bazel build actions run inside a sandbox without a Git worktree.
            return None
        case ExecutionEnvironment.DIRECT:
            start_path = Path.cwd()

    return _git_root_above(start_path)


def _git_root_above(start_path: Path) -> Path | None:
    """Return the closest directory at or above ``start_path`` with a ``.git``."""
    git_root = start_path.resolve()
    while not (git_root / ".git").exists():
        git_root = git_root.parent
        if git_root == git_root.parent:
            return None
    return git_root


def ws_root_in_git_root(ws_root: Path | None = None) -> Path:
    """
    Return the Bazel workspace's path inside its Git repository.

    Bazel paths are relative to the workspace, GitHub URLs to the Git root. The
    two differ when a module lives below the Git root, for example a test
    module in a subdirectory. Returns ``Path(".")`` when they are the same or
    when either root is unknown (sandboxed build).
    """
    ws_root = ws_root or find_ws_root()
    if ws_root is None:
        return Path(".")
    git_root = _git_root_above(ws_root)
    if git_root is None:
        return Path(".")
    return ws_root.resolve().relative_to(git_root)


def parse_remote_git_output(str_line: str) -> str:
    """
    Parse git remote output and extract <user/org>/<repository> format.

    Example:
        Input:  'origin git@github.com:MaximilianSoerenPollak/docs-as-code.git'
        Output: 'MaximilianSoerenPollak/docs-as-code'
    """
    parts = str_line.split(
        maxsplit=2
    )  # split into up to three parts [remote, url, ...]
    if len(parts) < 2:
        LOGGER.warning(
            f"Got wrong input line from 'get_github_repo_info'. Input: {str_line}. "
            + "Expected example: 'origin git@github.com:user/repo.git'"
        )
        return ""

    url = parts[1]  # Get the URL part

    # Handle SSH vs HTTPS formats directly
    if url.startswith("git@"):
        path = url.split(":", 1)[-1]
    else:
        path = "/".join(url.split("/")[3:])

    return path.removesuffix(".git")


def get_github_repo_info(git_root_cwd: Path) -> str:
    """
    Query git for the github remote repository (based on heuristic).

    Execution context behavior:
    - Works consistently across all contexts when given valid git directory
    - Fails only when input path has no git repository

    Args:
        git_root_cwd: Path to directory containing .git folder

    Returns:
        Repository in format 'user/repo' or 'org/repo'
    """
    process = subprocess.run(
        ["git", "remote", "-v"], capture_output=True, text=True, cwd=git_root_cwd
    )
    repo = ""
    for line in process.stdout.split("\n"):
        if "origin" in line and "(fetch)" in line:
            repo = parse_remote_git_output(line)
            break
    else:
        # If we do not find 'origin' we just take the first line
        LOGGER.info(
            "Did not find origin remote name. Will now take first result from:"
            + "'git remote -v'"
        )
        repo = parse_remote_git_output(process.stdout.split("\n")[0])
    assert repo != "", (
        "Remote repository is not defined. Make sure you have a remote set. "
        + "Check this via 'git remote -v'"
    )
    return repo


def get_github_base_url(git_root: Path) -> str:
    """
    Generate GitHub base URL for the current repository.

    Execution context behavior:
    - 'bazel run' => ✅ Correct GitHub URL
    - 'bazel build' => ⚠️ git_root must be provided by the caller; no auto-detection here
    - 'direct sphinx' => ✅ Correct GitHub URL

    Returns:
        GitHub URL in format 'https://github.com/user/repo'
    """
    repo_info = get_github_repo_info(git_root)
    return f"https://github.com/{repo_info}"


def get_current_git_hash(git_root: Path) -> str:
    """
    Get the current git commit hash.

    Execution context behavior:
    - Works consistently across all contexts when given valid git directory
    - Fails only when input path has no git repository

    Args:
        git_root: Path to directory containing .git folder

    Returns:
        Full commit hash (40 character hex string)
    """
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--verify", "HEAD^{commit}"],
            cwd=git_root,
            text=True,  # ✅ decode automatically
            capture_output=True,
            check=True,
        )
        decoded_result = result.stdout.strip()

        if len(decoded_result) != 40:
            raise ValueError(f"Unexpected git hash length: {decoded_result}")

        if not all(c in "0123456789abcdef" for c in decoded_result):
            raise ValueError(f"Invalid characters in git hash: {decoded_result}")

        return decoded_result
    except Exception as e:
        LOGGER.warning(
            f"Unexpected error while trying to get git_hash. Executed in: {git_root}",
            exc_info=e,
        )
        raise


def get_runfiles_dir() -> Path:
    """
    Find the Bazel runfiles directory using bazel_runfiles convention,
    fallback to RUNFILES_DIR or relative traversal if needed.
    """
    runfiles = Runfiles.Create()
    runfiles_dir = (
        Environment(runfiles.EnvVars()).optional_path("RUNFILES_DIR")
        if runfiles is not None
        else None
    )
    if runfiles_dir is None:
        # The only way to land here is when running from within the virtual
        # environment created by the `:ide_support` rule in the BUILD file.
        # i.e. esbonio or manual sphinx-build execution within the virtual
        # environment.
        # We'll still use the plantuml binary from the bazel build.
        # But we need to find it first.
        LOGGER.debug("Running outside bazel.")

        git_root = find_git_root()
        if git_root is None:
            sys.exit("Could not find git root.")

        runfiles_dir = git_root / "bazel-bin" / "ide_support.runfiles"

    if not runfiles_dir.exists():
        sys.exit(
            f"Could not find runfiles_dir at {runfiles_dir}. "
            "Have a look at README.md for instructions on how to build docs."
        )
    return runfiles_dir
