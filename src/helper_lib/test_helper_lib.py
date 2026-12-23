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
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import pytest
from score_pytest.attribute_plugin import add_test_properties

from src.helper_lib import (
    config_setdefault,
    find_git_root,
    get_current_git_hash,
    get_github_repo_info,
    get_runfiles_dir,
    parse_remote_git_output,
    ws_root_in_git_root,
)
from src.helper_lib.needlinks import code_link_paths
from src.helper_lib.verification_metrics import (
    coverage_state,
    result_of,
    verifiers_by_target,
)


class _FakeConfig:
    """Minimal stand-in for sphinx.config.Config."""

    def __init__(self, raw: dict[Any, Any]):
        self._raw_config = raw


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_config_setdefault_sets_when_not_in_raw_config():
    """A config key absent from the raw dict is set to the requested value."""
    cfg = _FakeConfig(raw={})
    config_setdefault(cfg, "html_copy_source", False)  # pyright: ignore [reportArgumentType]
    assert cfg.html_copy_source is False  # pyright: ignore [reportAttributeAccessIssue]


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_config_setdefault_does_not_overwrite_user_value():
    """A user-provided config value is never overwritten by the default."""
    cfg = _FakeConfig(raw={"html_copy_source": True})
    cfg.html_copy_source = True  # pyright: ignore[reportAttributeAccessIssue]
    config_setdefault(cfg, "html_copy_source", False)  # pyright: ignore [reportArgumentType]
    assert cfg.html_copy_source is True  # pyright: ignore[reportAttributeAccessIssue]


@pytest.fixture
def temp_dir():
    """Create a temporary directory for tests."""
    with tempfile.TemporaryDirectory() as temp_dir:
        yield Path(temp_dir)


@pytest.fixture
def git_repo(temp_dir: Path) -> Path:
    """Create a real git repository for testing."""
    git_dir: Path = temp_dir / "test_repo"
    git_dir.mkdir()

    # Initialize git repo
    subprocess.run(["git", "init"], cwd=git_dir, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"], cwd=git_dir, check=True
    )
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=git_dir, check=True)

    # Create a test file and commit
    test_file: Path = git_dir / "test_file.py"
    test_file.write_text("# Test file\nprint('hello')\n")
    subprocess.run(["git", "add", "."], cwd=git_dir, check=True)
    subprocess.run(["git", "commit", "-m", "Initial commit"], cwd=git_dir, check=True)

    # Add a remote
    subprocess.run(
        ["git", "remote", "add", "origin", "git@github.com:test-user/test-repo.git"],
        cwd=git_dir,
        check=True,
    )
    return git_dir


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_find_git_root_ignores_bazel_sandbox_ancestor_git_repo(
    temp_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A sandbox must not discover a Git repository outside its execroot."""
    (temp_dir / ".git").mkdir()
    sandbox_dir = temp_dir / "sandbox" / "linux-sandbox" / "1" / "execroot" / "_main"
    sandbox_dir.mkdir(parents=True)
    monkeypatch.chdir(sandbox_dir)
    monkeypatch.delenv("BUILD_WORKSPACE_DIRECTORY", raising=False)
    monkeypatch.delenv("RUNFILES_MANIFEST_FILE", raising=False)
    monkeypatch.setenv("RUNFILES_DIR", str(temp_dir / "runfiles"))

    assert find_git_root() is None


@pytest.fixture
def git_repo_multiple_remotes(temp_dir: Path) -> Path:
    """Create a git repository with multiple remotes for testing."""
    git_dir: Path = temp_dir / "test_repo_multiple"
    git_dir.mkdir()

    # Initialize git repo
    subprocess.run(["git", "init"], cwd=git_dir, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"], cwd=git_dir, check=True
    )
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=git_dir, check=True)

    # Create a test file and commit
    test_file: Path = git_dir / "test_file.py"
    test_file.write_text("# Test file\nprint('hello')\n")
    subprocess.run(["git", "add", "."], cwd=git_dir, check=True)
    subprocess.run(["git", "commit", "-m", "Initial commit"], cwd=git_dir, check=True)

    # Add multiple remotes
    subprocess.run(
        ["git", "remote", "add", "upstream", "git@github.com:upstream/test-repo.git"],
        cwd=git_dir,
        check=True,
    )
    subprocess.run(
        ["git", "remote", "add", "origin", "git@github.com:test-user/test-repo.git"],
        cwd=git_dir,
        check=True,
    )

    return git_dir


@pytest.fixture
def git_repo_with_https_remote(temp_dir: Path) -> Path:
    """Create a git repository with HTTPS remote for testing."""
    git_dir: Path = temp_dir / "test_repo_https"
    git_dir.mkdir()

    # Initialize git repo
    subprocess.run(["git", "init"], cwd=git_dir, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"], cwd=git_dir, check=True
    )
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=git_dir, check=True)

    # Create a test file and commit
    test_file: Path = git_dir / "test_file.py"
    test_file.write_text("# Test file\nprint('hello')\n")
    subprocess.run(["git", "add", "."], cwd=git_dir, check=True)
    subprocess.run(["git", "commit", "-m", "Initial commit"], cwd=git_dir, check=True)

    # Add HTTPS remote
    subprocess.run(
        [
            "git",
            "remote",
            "add",
            "origin",
            "https://github.com/test-user/test-repo.git",
        ],
        cwd=git_dir,
        check=True,
    )

    return git_dir


# Test error handling
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="error-guessing",
)
def test_git_operations_with_no_commits(
    temp_dir: Path, monkeypatch: pytest.MonkeyPatch
):
    """Test git operations on repo with no commits."""
    git_dir: Path = temp_dir / "empty_repo"
    git_dir.mkdir()

    # Initialize git repo but don't commit anything
    subprocess.run(["git", "init"], cwd=git_dir, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"], cwd=git_dir, check=True
    )
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=git_dir, check=True)

    # Should raise an exception when trying to get hash
    with pytest.raises(subprocess.CalledProcessError):
        get_current_git_hash(git_dir)


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="error-guessing",
)
def test_git_repo_with_no_remotes(temp_dir: Path):
    """Test git repository with no remotes."""
    git_dir: Path = temp_dir / "no_remote_repo"
    git_dir.mkdir()

    # Initialize git repo
    subprocess.run(["git", "init"], cwd=git_dir, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"], cwd=git_dir, check=True
    )
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=git_dir, check=True)

    # Create a test file and commit
    test_file: Path = git_dir / "test_file.py"
    test_file.write_text("# Test file\nprint('hello')\n")
    subprocess.run(["git", "add", "."], cwd=git_dir, check=True)
    subprocess.run(["git", "commit", "-m", "Initial commit"], cwd=git_dir, check=True)

    # Should raise an exception when trying to get repo info
    with pytest.raises(AssertionError):
        get_github_repo_info(git_dir)


# Test git-related functions
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="equivalence-classes",
)
def test_parse_git_output_ssh_format():
    """Test parsing git remote output in SSH format."""
    git_line = "origin	git@github.com:test-user/test-repo.git (fetch)"
    result = parse_remote_git_output(git_line)
    assert result == "test-user/test-repo"


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="equivalence-classes",
)
def test_parse_git_output_https_format():
    """Test parsing git remote output in HTTPS format."""
    git_line = "origin	https://github.com/test-user/test-repo.git (fetch)"
    result = parse_remote_git_output(git_line)
    assert result == "test-user/test-repo"


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="equivalence-classes",
)
def test_parse_git_output_ssh_format_without_git_suffix():
    """Test parsing git remote output in SSH format without .git suffix."""
    git_line = "origin	git@github.com:test-user/test-repo (fetch)"
    result = parse_remote_git_output(git_line)
    assert result == "test-user/test-repo"


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="error-guessing",
)
def test_parse_git_output_invalid_format():
    """Test parsing invalid git remote output."""
    git_line = "invalid"
    result = parse_remote_git_output(git_line)
    assert result == ""


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="error-guessing",
)
def test_parse_git_output_empty_string():
    """Test parsing empty git remote output."""
    git_line = ""
    result = parse_remote_git_output(git_line)
    assert result == ""


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="equivalence-classes",
)
def test_get_github_repo_info_ssh_remote(git_repo: Path):
    """Test getting GitHub repository information with SSH remote."""
    result = get_github_repo_info(git_repo)
    assert result == "test-user/test-repo"


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="equivalence-classes",
)
def test_get_github_repo_info_https_remote(git_repo_with_https_remote: Path):
    """Test getting GitHub repository information with HTTPS remote."""
    result = get_github_repo_info(git_repo_with_https_remote)
    assert result == "test-user/test-repo"


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="equivalence-classes",
)
def test_get_github_repo_info_multiple_remotes(git_repo_multiple_remotes: Path):
    """Test GitHub repo info retrieval with multiple remotes (origin preferred)."""
    result = get_github_repo_info(git_repo_multiple_remotes)
    assert result == "test-user/test-repo"


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_get_current_git_hash(git_repo: Path):
    """Test getting current git hash."""
    result = get_current_git_hash(git_repo)

    # Verify it's a valid git hash (40 hex characters)
    assert len(result) == 40
    assert all(c in "0123456789abcdef" for c in result)


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="error-guessing",
)
def test_get_current_git_hash_invalid_repo(temp_dir: Path):
    """Test getting git hash from invalid repository."""
    with pytest.raises(subprocess.CalledProcessError):
        get_current_git_hash(temp_dir)


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_runfiles_dir_found(temp_dir: Path, monkeypatch: pytest.MonkeyPatch):
    """Test Runfiles dir found when provided and it's actually there"""
    runfiles_dir = temp_dir / "runfiles_here"
    runfiles_dir.mkdir(parents=True)
    monkeypatch.setenv("RUNFILES_DIR", str(runfiles_dir))
    # No chdir needed: get_runfiles_dir() reads the env var directly and never consults CWD.
    result = get_runfiles_dir()
    assert Path(result) == runfiles_dir


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="error-guessing",
)
def test_runfiles_dir_missing_triggers_exit(
    temp_dir: Path, monkeypatch: pytest.MonkeyPatch
):
    """Testing if the runfiles exit via sys.exit if runfiles are set but don't exist"""
    runfiles_dir = temp_dir / "does_not_exist"
    monkeypatch.setenv("RUNFILES_DIR", str(runfiles_dir))
    with pytest.raises(SystemExit) as e:
        # No chdir needed: get_runfiles_dir() reads the env var directly and never consults CWD.
        get_runfiles_dir()
    assert "Could not find runfiles_dir" in str(e.value)


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_git_root_search_success(git_repo: Path, monkeypatch: pytest.MonkeyPatch):
    """Testing if Git Root can be found successfully with unset RUNFILES"""
    docs_dir = git_repo / "docs"
    runfiles_dir = git_repo / "bazel-bin" / "ide_support.runfiles"
    docs_dir.mkdir()
    runfiles_dir.mkdir(parents=True)
    os.environ.pop("RUNFILES_DIR", None)

    # Have to monkeypatch in order to allow us to test
    # the 'else' path inside 'get_runfiles_dir'
    monkeypatch.setattr(Path, "cwd", lambda: docs_dir)
    result = get_runfiles_dir()
    assert Path(result) == runfiles_dir
    os.environ.pop("RUNFILES_DIR", None)


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="error-guessing",
)
def test_git_root_search_not_found(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """
    Test fallback when no .git is found (should sys.exit).
    """
    nowhere = tmp_path / "nowhere"
    nowhere.mkdir(parents=True)
    os.environ.pop("RUNFILES_DIR", None)
    # Have to monkeypatch in order to allow us to
    # test the 'else' path inside 'get_runfiles_dir'
    monkeypatch.setattr(Path, "cwd", lambda: nowhere)
    with pytest.raises(SystemExit) as excinfo:
        get_runfiles_dir()
    assert "Could not find git root" in str(excinfo.value)
    os.environ.pop("RUNFILES_DIR", None)


@pytest.mark.parametrize(
    ("workspace", "expected"),
    [("", "."), ("src/tests/consumer", "src/tests/consumer")],
    ids=["workspace_is_git_root", "workspace_below_git_root"],
)
def test_ws_root_in_git_root(tmp_path: Path, workspace: str, expected: str):
    """GitHub paths need the workspace's path inside the Git repository."""
    (tmp_path / ".git").mkdir()
    ws_root = tmp_path / workspace
    ws_root.mkdir(parents=True, exist_ok=True)

    assert ws_root_in_git_root(ws_root) == Path(expected)


def test_ws_root_in_git_root_without_workspace(monkeypatch: pytest.MonkeyPatch):
    """Outside of 'bazel run' the workspace is unknown, so there is no prefix."""
    monkeypatch.delenv("BUILD_WORKSPACE_DIRECTORY", raising=False)

    assert ws_root_in_git_root() == Path(".")


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
@pytest.mark.parametrize(
    ("backlinks", "expected"),
    [
        (
            {"fully_verifies_back": ["tc__a"], "partially_verifies_back": []},
            "fully_covered",
        ),
        (
            {"fully_verifies_back": ["tc__a"], "partially_verifies_back": ["tc__b"]},
            "fully_covered",
        ),
        (
            {"fully_verifies_back": [], "partially_verifies_back": ["tc__b"]},
            "partially_covered",
        ),
        ({"fully_verifies_back": [], "partially_verifies_back": []}, "not_covered"),
        ({}, "not_covered"),
    ],
    ids=["fully", "fully_and_partially", "partially", "none", "no_backlink_fields"],
)
def test_coverage_state_follows_the_strongest_verifying_test(
    backlinks: dict[str, list[str]], expected: str
):
    """The strongest verifying test sets the coverage state of a Need."""
    assert coverage_state({"id": "comp_req__a", **backlinks}) == expected


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
@pytest.mark.parametrize(
    ("testcase", "expected"),
    [
        ({"id": "tc__a", "result": "passed"}, "passed"),
        ({"id": "tc__a", "result": "failed"}, "failed"),
        ({"id": "tc__a", "result": "skipped"}, "skipped"),
        ({"id": "tc__a", "result": "disabled"}, "skipped"),
        ({"id": "tc__a", "result": "error"}, "skipped"),
        ({"id": "tc__a", "result": ""}, "skipped"),
        ({"id": "tc__a"}, "skipped"),
    ],
    ids=["passed", "failed", "skipped", "disabled", "other", "empty", "missing"],
)
def test_result_of_counts_every_other_result_as_skipped(
    testcase: dict[str, Any], expected: str
):
    """Every result other than passed and failed counts as skipped."""
    assert result_of(testcase) == expected


def _testcase(
    need_id: str, fully: list[str] | None = None, partially: list[str] | None = None
) -> dict[str, Any]:
    """Return a ``testcase`` Need with verification links."""
    return {
        "id": need_id,
        "type": "testcase",
        "fully_verifies": fully or [],
        "partially_verifies": partially or [],
    }


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
def test_verifiers_by_target_collects_fully_and_partially_verifying_tests():
    """Each test appears under the backlink field of its link, in input order."""
    needs: list[dict[str, Any]] = [
        {"id": "comp_req__a", "type": "comp_req"},
        _testcase("tc__1", fully=["comp_req__a"]),
        _testcase("tc__2", partially=["comp_req__a"]),
        _testcase("tc__3", fully=["comp_req__a", "comp_req__b"]),
        _testcase("tc__4", partially=["comp_req__b"]),
    ]

    verifiers = verifiers_by_target(needs)

    assert verifiers["comp_req__a"] == {
        "fully_verifies_back": ["tc__1", "tc__3"],
        "partially_verifies_back": ["tc__2"],
    }
    assert verifiers["comp_req__b"] == {
        "fully_verifies_back": ["tc__3"],
        "partially_verifies_back": ["tc__4"],
    }


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
def test_verifiers_by_target_files_a_version_qualified_link_under_the_plain_id():
    """A link to ``comp_req__a[version==1]`` verifies ``comp_req__a``."""
    verifiers = verifiers_by_target(
        [_testcase("tc__1", partially=["comp_req__a[version==1]"])]
    )

    assert verifiers["comp_req__a"]["partially_verifies_back"] == ["tc__1"]
    assert "comp_req__a[version==1]" not in verifiers


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="boundary-values",
)
@pytest.mark.parametrize(
    "needs",
    [[], [_testcase("tc__1", fully=["comp_req__other"])]],
    ids=["no_needs", "test_of_another_need"],
)
def test_verifiers_by_target_maps_an_unverified_need_to_two_empty_lists(
    needs: list[dict[str, Any]],
):
    """A Need that nothing verifies maps to an empty list per backlink field."""
    verifiers = verifiers_by_target(needs)

    assert verifiers["comp_req__a"] == {
        "fully_verifies_back": [],
        "partially_verifies_back": [],
    }


_CODE_URL = "https://github.com/example/repo/blob/main"


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (f"{_CODE_URL}/src/a.cpp#L3<>src/a.cpp:3", ["src/a.cpp"]),
        ("src/a.rs:10", ["src/a.rs"]),
        (
            f"{_CODE_URL}/src/a.cpp#L3<>src/a.cpp:3, include/a.h:2, "
            f"{_CODE_URL}/tools/run.py#L7<>tools/run.py:7",
            ["src/a.cpp", "include/a.h", "tools/run.py"],
        ),
        ("src/a.cpp", ["src/a.cpp"]),
        (f"{_CODE_URL}/src/a.cpp<>src/a.cpp", ["src/a.cpp"]),
        (f"{_CODE_URL}/src/a.cpp#L1", [f"{_CODE_URL}/src/a.cpp"]),
        ("src/a.cpp:1; src/b.rs:2", ["src/a.cpp", "src/b.rs"]),
        ("", []),
        ("   ", []),
        ("src/a.cpp:1, , src/b.rs:2", ["src/a.cpp", "src/b.rs"]),
        ("src/a.cpp:1, ", ["src/a.cpp"]),
    ],
    ids=[
        "with_url",
        "without_url",
        "several",
        "without_line",
        "url_without_line",
        "plain_url",
        "semicolon",
        "empty",
        "blank",
        "blank_entry",
        "trailing_separator",
    ],
)
def test_code_link_paths_returns_the_path_of_each_code_link(
    value: str, expected: list[str]
):
    """Each code link gives its path, and an empty value or entry gives none."""
    assert code_link_paths(value) == expected
