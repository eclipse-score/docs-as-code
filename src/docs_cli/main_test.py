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

import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from pyfakefs.fake_filesystem import FakeFilesystem as FFS
from score_pytest.attribute_plugin import add_test_properties

from src.docs_cli import cli as docs_cli
from src.docs_cli.cli import sphinx_arguments
from src.helper_lib import config as config_module
from src.helper_lib.config import DocsCliConfig


@pytest.fixture
def workspace(fs: FFS, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Create the minimum Bazel workspace needed by the CLI tests."""

    # The CLI reads its configuration from the process environment, so remove
    # optional values left behind by the test runner before setting the basics.
    ENVIRONMENT_OVERRIDES = (
        "EXTERNAL_NEEDS_FILES",
        "TEST_SOURCES",
        "SCORE_CODE_FILE_LISTS",
        "MOUNTS_MANIFEST",
        "SPHINX_CONFIG_FILE",
        "SPHINX_CONFIG_OPTS",
        "SCORE_METAMODEL_YAML",
        "GITHUB_REPOSITORY",
        "GITHUB_REF",
        "GITHUB_HEAD_REF",
        "KNOWN_GOOD_JSON",
        "RUNFILES_DIR",
        "RUNFILES_MANIFEST_FILE",
        "DOCS_BUILD_DIR",
    )
    for name in ENVIRONMENT_OVERRIDES:
        monkeypatch.delenv(name, raising=False)

    workspace = Path("/workspace")
    monkeypatch.setenv("BUILD_WORKSPACE_DIRECTORY", str(workspace))
    monkeypatch.setenv("PACKAGE_DIR", "component")
    monkeypatch.setenv("SOURCE_DIRECTORY", "docs")
    monkeypatch.setenv("RUNFILES_DIR", str(workspace / "runfiles"))

    fs.create_dir(workspace / "component")
    fs.create_dir(workspace / "runfiles")
    for name in ("MODULE.bazel", "MODULE.bazel.lock", "component/BUILD"):
        fs.create_file(workspace / name, contents="stable")
    return workspace


@pytest.mark.parametrize(
    "action,builder",
    [
        ("incremental", "html"),
        ("check", "needs"),
        ("linkcheck", "linkcheck"),
        ("build_needs_json", "needs"),
    ],
)
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_build_action_selects_sphinx_builder(
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    action: str,
    builder: str,
) -> None:
    """Each public action invokes Sphinx with its corresponding builder."""

    # Arrange
    monkeypatch.setenv("ACTION", action)
    build_dir = workspace / "component/_build"
    if action == "build_needs_json":
        # The sandboxed action uses its declared output, not the package cache.
        # BUILD_WORKSPACE_DIRECTORY is available to ``bazel run`` only; leaving
        # it unset lets DocsCliConfig identify this as the build environment.
        monkeypatch.delenv("BUILD_WORKSPACE_DIRECTORY")
        monkeypatch.chdir(workspace)
        monkeypatch.setenv("OUTPUT_DIRECTORY", "outputs/needs")
        build_dir = Path("outputs/needs")
    noop_sphinx = Mock(return_value=0)
    update_hash = Mock()
    monkeypatch.setattr(docs_cli, "sphinx_main", noop_sphinx)
    monkeypatch.setattr(docs_cli, "update_module_hash", update_hash)

    # Act
    exit_code = docs_cli.main([])

    # Assert
    # The CLI propagates Sphinx's successful result.
    assert exit_code == 0
    noop_sphinx.assert_called_once()
    arguments = noop_sphinx.call_args.args[0]
    # Build actions pass their source and output paths relative to the execroot.
    if action == "build_needs_json":
        assert arguments[:2] == ["docs", str(build_dir)]
        update_hash.assert_not_called()
    else:
        assert arguments[:2] == [str(workspace / "component/docs"), str(build_dir)]
    # The action selects the builder exposed by its public Bazel target.
    assert arguments[-2:] == ["-b", builder]


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
@pytest.mark.parametrize(
    "value,expected",
    [
        (None, "/workspace/component/_build"),
        ("", "/workspace/component/_build"),
        ("docs_build_tmp", "/workspace/component/docs_build_tmp"),
        ("/tmp/docs_out", "/tmp/docs_out"),
    ],
)
def test_docs_build_dir_overrides_interactive_output_dir(
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    value: str | None,
    expected: str,
) -> None:
    """DOCS_BUILD_DIR selects the output directory; ``_build`` is the default."""
    monkeypatch.setenv("ACTION", "incremental")
    if value is not None:
        monkeypatch.setenv("DOCS_BUILD_DIR", value)

    assert DocsCliConfig.from_environment().output_dir == Path(expected)


@pytest.mark.parametrize("value", [".", "..", "/", "/workspace", "docs"])
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="equivalence-classes",
)
def test_docs_build_dir_rejects_paths_that_cleanup_could_destroy(
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    value: str,
) -> None:
    """Stale-cache cleanup removes the build dir, so it must not hold sources."""
    monkeypatch.setenv("ACTION", "incremental")
    monkeypatch.setenv("DOCS_BUILD_DIR", value)

    with pytest.raises(ValueError, match="DOCS_BUILD_DIR"):
        DocsCliConfig.from_environment()


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="error-guessing",
)
def test_failed_build_returns_exit_code_and_forces_next_build_clean(
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failure without Sphinx warnings must still invalidate partial output."""

    # Arrange
    monkeypatch.setenv("ACTION", "incremental")
    build_dir = workspace / "component/_build"

    def failing_sphinx_mock(arguments: list[str]) -> int:
        build_dir.mkdir()
        # Simulate a partial build by creating a dummy output file.
        # That file must not survive a failed build.
        (build_dir / "partial-output").touch()
        return 2

    monkeypatch.setattr(docs_cli, "sphinx_main", failing_sphinx_mock)

    # Act
    exit_code = docs_cli.main([])

    # Assert
    # The original Sphinx failure is returned to Bazel.
    assert exit_code == 2
    # The failure marker explains why the partial output must not be reused.
    assert "Build failed with exit code 2" in (build_dir / "warnings.txt").read_text()
    # Failed builds must not record a successful input hash.
    assert not (build_dir / ".module_bazel_hash").exists()

    # Arrange
    # Use a second replacement to observe whether the failed output was removed.
    def rebuild(arguments: list[str]) -> int:
        assert not build_dir.exists()
        build_dir.mkdir()
        return 0

    monkeypatch.setattr(docs_cli, "sphinx_main", rebuild)

    # Act
    rebuild_exit_code = docs_cli.main([])

    # Assert
    # The marker from the failed build causes the next invocation to start clean.
    assert rebuild_exit_code == 0


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_live_preview_uses_port_and_bundle_watches(
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    """Test live preview uses port and bundle watches."""
    monkeypatch.setenv("ACTION", "live_preview")
    manifest = workspace / "runfiles/mounts.json"
    manifest.write_text(
        json.dumps(
            {
                "assets": [],
                "mounts": [
                    {
                        "src_root": "extra/docs",
                        "runtime_path": "extra/docs",
                        "mount_at": "extra",
                        "attach_to": "",
                        "entry_doc": "index",
                        "external": False,
                        "repository": "",
                        "generated": False,
                        "data": [],
                        "root_bundle": False,
                        "bundle": {
                            "label": "@@//:extra_bundle",
                            "name": "extra_bundle",
                            "code_targets": [],
                        },
                    }
                ],
            }
        )
    )
    monkeypatch.setenv("MOUNTS_MANIFEST", "mounts.json")
    autobuild = Mock()
    monkeypatch.setattr(docs_cli, "sphinx_autobuild_main", autobuild)

    # Act
    exit_code = docs_cli.main(["--port", "42424242424"])

    # Assert
    # Live preview exits after handing control to sphinx-autobuild.
    assert exit_code == 0
    autobuild.assert_called_once()
    arguments = autobuild.call_args.args[0]
    # The requested port and source-linker setting are forwarded unchanged.
    assert "--port=42424242424" in arguments
    assert "--define=skip_rescanning_via_source_code_linker=1" in arguments
    assert f"--define=mounts_manifest={manifest}" in arguments
    # Mounted bundle sources are watched in addition to the main docs tree.
    assert arguments[-2:] == ["--watch", str(workspace / "extra/docs")]
    # Live preview does not write the successful-build hash.
    assert not (workspace / "component/_build/.module_bazel_hash").exists()


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_bazel_configuration_resolves_runfiles_and_preserves_repo_relative_edit_path(
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    """Test bazel configuration resolves runfiles and preserves repo relative edit path."""
    monkeypatch.setenv("SPHINX_CONFIG_FILE", "config/conf.py")
    monkeypatch.setenv("SCORE_METAMODEL_YAML", "config/metamodel.yaml")
    monkeypatch.setenv("MOUNTS_MANIFEST", "mounts.json")
    # ``$(rlocationpaths)`` of two targets, one of them with two files.
    monkeypatch.setenv(
        "EXTERNAL_NEEDS_FILES",
        "vendor+/needs.json _main/a/needs.json _main/b/needs.json",
    )
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("KNOWN_GOOD_JSON", "baseline.json")
    monkeypatch.setenv("ACTION", "incremental")

    # Act
    arguments = sphinx_arguments(DocsCliConfig.from_environment())

    # Assert
    external_needs = json.dumps(
        [
            f"{workspace}/runfiles/vendor+/needs.json",
            f"{workspace}/runfiles/_main/a/needs.json",
            f"{workspace}/runfiles/_main/b/needs.json",
        ]
    )
    expected_arguments = {
        # Configuration and metamodel paths use the runfiles tree.
        "-c",
        str(workspace / "runfiles/config"),
        f"--define=score_metamodel_yaml={workspace}/runfiles/config/metamodel.yaml",
        f"--define=mounts_manifest={workspace}/runfiles/mounts.json",
        # EXTERNAL_NEEDS_FILES are passed as one Sphinx define.
        f"--define=external_needs_files={external_needs}",
        # GitHub metadata must keep edit links repository-relative.
        "-A=github_user=owner",
        "-A=github_repo=repo",
        "-A=doc_path=component/docs",
        f"--define=KNOWN_GOOD_JSON={workspace}/runfiles/baseline.json",
    }
    # Every expected option is present; their relative order is irrelevant here.
    assert expected_arguments <= set(arguments)


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_configuration_free_build_forwards_structured_sphinx_options(
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Configuration-free targets pass macro values directly to Sphinx."""

    monkeypatch.setenv("ACTION", "incremental")
    monkeypatch.setenv(
        "SPHINX_CONFIG_OPTS",
        '["--define=project=Basic Test", "--define=extensions=score_sphinx_bundle"]',
    )

    arguments = sphinx_arguments(DocsCliConfig.from_environment())

    assert "-C" in arguments
    assert "--define=project=Basic Test" in arguments
    assert "--define=extensions=score_sphinx_bundle" in arguments


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_bazel_build_resolves_mount_manifest_from_execroot(
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    """Test bazel build resolves mount manifest from execroot."""
    monkeypatch.delenv("BUILD_WORKSPACE_DIRECTORY")
    monkeypatch.chdir(workspace)
    monkeypatch.setenv("ACTION", "build_needs_json")
    monkeypatch.setenv("OUTPUT_DIRECTORY", "outputs/needs")
    monkeypatch.setenv(
        "MOUNTS_MANIFEST",
        "bazel-out/k8-fastbuild/bin/component/mounts.json",
    )

    # Act
    config = DocsCliConfig.from_environment()
    arguments = sphinx_arguments(config)

    # Assert
    assert config.is_bazel_build
    assert (
        f"--define=mounts_manifest={workspace}/bazel-out/k8-fastbuild/bin/component/mounts.json"
        in arguments
    )


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_bazel_needs_action_passes_execroot_external_needs_files(
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    """The Needs action passes execroot paths, which resolve from its cwd."""
    monkeypatch.delenv("BUILD_WORKSPACE_DIRECTORY")
    monkeypatch.chdir(workspace)
    monkeypatch.setenv("ACTION", "build_needs_json")
    monkeypatch.setenv("OUTPUT_DIRECTORY", "outputs/needs")
    monkeypatch.setenv("EXTERNAL_NEEDS_FILES", "bazel-out/bin/needs.json")

    # Act
    arguments = sphinx_arguments(DocsCliConfig.from_environment())

    # Assert
    expected = json.dumps([f"{workspace}/bazel-out/bin/needs.json"])
    assert f"--define=external_needs_files={expected}" in arguments


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_external_needs_file_listed_twice_is_passed_once(
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The same needs.json twice would give a duplicate-ID warning per Need."""
    # Arrange
    monkeypatch.delenv("BUILD_WORKSPACE_DIRECTORY")
    monkeypatch.chdir(workspace)
    monkeypatch.setenv("ACTION", "build_needs_json")
    monkeypatch.setenv("OUTPUT_DIRECTORY", "outputs/needs")
    monkeypatch.setenv(
        "EXTERNAL_NEEDS_FILES",
        "bazel-out/bin/a.json bazel-out/bin/b.json bazel-out/bin/b.json",
    )

    # Act
    arguments = sphinx_arguments(DocsCliConfig.from_environment())

    # Assert
    expected = json.dumps(
        [
            f"{workspace}/bazel-out/bin/a.json",
            f"{workspace}/bazel-out/bin/b.json",
        ]
    )
    assert f"--define=external_needs_files={expected}" in arguments


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="boundary-values",
)
def test_external_needs_file_path_with_a_space_stays_one_path(
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A Bazel package name may contain a space; its path stays one path."""
    # Arrange
    monkeypatch.delenv("BUILD_WORKSPACE_DIRECTORY")
    monkeypatch.chdir(workspace)
    monkeypatch.setenv("ACTION", "build_needs_json")
    monkeypatch.setenv("OUTPUT_DIRECTORY", "outputs/needs")
    monkeypatch.setenv(
        "EXTERNAL_NEEDS_FILES",
        "'bazel-out/bin/producer docs/needs.json' 'bazel-out/bin/other.json'",
    )

    # Act
    arguments = sphinx_arguments(DocsCliConfig.from_environment())

    # Assert
    expected = json.dumps(
        [
            f"{workspace}/bazel-out/bin/producer docs/needs.json",
            f"{workspace}/bazel-out/bin/other.json",
        ]
    )
    assert f"--define=external_needs_files={expected}" in arguments


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_direct_invocation_resolves_paths_relative_to_cwd(
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    # A direct invocation has neither Bazel's workspace marker nor a runfiles
    # tree. PACKAGE_DIR is a docs.bzl value and must not be needed here.
    """Test direct invocation resolves paths relative to cwd."""
    monkeypatch.delenv("BUILD_WORKSPACE_DIRECTORY")
    monkeypatch.delenv("PACKAGE_DIR")
    monkeypatch.delenv("RUNFILES_DIR", raising=False)
    monkeypatch.delenv("RUNFILES_MANIFEST_FILE", raising=False)
    monkeypatch.setattr(
        config_module.Runfiles,
        "Create",
        staticmethod(lambda: None),
    )
    monkeypatch.chdir(workspace)
    monkeypatch.setenv("SCORE_METAMODEL_YAML", "metamodel.yaml")
    monkeypatch.setenv("ACTION", "incremental")

    # Act
    config = DocsCliConfig.from_environment()
    arguments = sphinx_arguments(config)

    # Assert
    assert config.is_direct
    assert arguments[:2] == ["docs", "_build"]
    # Without Bazel metadata, relative inputs are resolved from cwd.
    assert f"--define=score_metamodel_yaml={workspace}/metamodel.yaml" in arguments
    # A direct invocation has no Sphinx config path to resolve.
    assert "-c" not in arguments


# Test cases:
# - A GitHub Actions build triggered by a push to main must identify the
#   documentation version as "main".
# - A GitHub Actions build triggered by publishing release v0.8.0 must
#   identify the documentation version as "v0.8.0".
# Both cases must resolve the repository name and version without requiring
# access to the local Git worktree.


@pytest.mark.parametrize(
    ("github_ref", "expected_ref"),
    [
        ("refs/heads/main", "main"),
        ("refs/heads/feat/logo-version", "feat/logo-version"),
        ("refs/tags/v0.8.0", "v0.8.0"),
    ],
)
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="equivalence-classes",
)
def test_github_ref_is_forwarded_as_documentation_metadata(
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    github_ref: str,
    expected_ref: str,
) -> None:
    """GitHub branch and release refs become Sphinx branding metadata."""

    # Arrange
    monkeypatch.setenv("GITHUB_REPOSITORY", "eclipse-score/score")
    monkeypatch.setenv("GITHUB_REF", github_ref)
    monkeypatch.setenv("ACTION", "incremental")

    # CI metadata must work without access to a Git worktree.
    monkeypatch.setattr(docs_cli, "find_git_root", lambda: None)

    # Act
    arguments = sphinx_arguments(DocsCliConfig.from_environment())

    # Assert
    assert "--define=score_doc_name=score" in arguments
    assert f"--define=score_doc_ref={expected_ref}" in arguments


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="equivalence-classes",
)
def test_github_pr_head_ref_is_forwarded_as_documentation_metadata(
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PR builds display the source branch instead of the merge ref."""

    # Arrange
    monkeypatch.setenv("GITHUB_REPOSITORY", "eclipse-score/score")
    monkeypatch.setenv("GITHUB_REF", "refs/pull/1187/merge")
    monkeypatch.setenv("GITHUB_HEAD_REF", "feat/logo-version")
    monkeypatch.setenv("ACTION", "incremental")

    # CI metadata must work without access to a Git worktree.
    monkeypatch.setattr(docs_cli, "find_git_root", lambda: None)

    # Act
    arguments = sphinx_arguments(DocsCliConfig.from_environment())

    # Assert
    assert "--define=score_doc_name=score" in arguments
    assert "--define=score_doc_ref=feat/logo-version" in arguments
