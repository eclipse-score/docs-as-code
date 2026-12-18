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
from pathlib import Path
from typing import Any, cast

import pytest
from score_pytest.attribute_plugin import add_test_properties
from sphinx.application import Sphinx

from src.extensions import score_sync_toml
from src.extensions.score_sync_toml import _mounts
from src.extensions.score_sync_toml._mounts import materialize_mounts


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_materialize_mounts_serializes_structured_entries(tmp_path: Path) -> None:
    """Test materialize mounts serializes structured entries."""
    fragment = materialize_mounts(
        [
            {
                "dir": 'docs/with "quotes"',
                "mount_at": "guide",
                "attach_to": "index",
                "entry_doc": "start",
            }
        ],
        tmp_path / "doctrees",
    )

    assert fragment is not None
    assert fragment.read_text(encoding="utf-8") == (
        "[[source.mounts]]\n"
        'dir = "docs/with \\"quotes\\""\n'
        'mount_at = "guide"\n'
        'attach_to = "index"\n'
        'entry_doc = "start"\n'
    )


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_materialize_mounts_writes_the_same_path_on_each_run(tmp_path: Path) -> None:
    """Two runs write one file at the same path, so the config hash is stable."""
    outdir = tmp_path / "doctrees"
    entries = [{"dir": "docs", "mount_at": "guide"}]

    first = materialize_mounts(entries, outdir)
    second = materialize_mounts(entries, outdir)

    assert first == second == outdir / "score_mounts.toml"
    assert [path.name for path in outdir.iterdir()] == ["score_mounts.toml"]


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_materialize_mounts_omits_default_fields(tmp_path: Path) -> None:
    """Test materialize mounts omits default fields."""
    fragment = materialize_mounts(
        [{"dir": "docs", "mount_at": "guide", "attach_to": None, "entry_doc": "index"}],
        tmp_path / "doctrees",
    )

    assert fragment is not None
    assert (
        fragment.read_text(encoding="utf-8")
        == '[[source.mounts]]\ndir = "docs"\nmount_at = "guide"\n'
    )


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_materialize_mounts_maps_external_runfiles_path_to_bazel_bin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test materialize mounts maps external runfiles path to bazel bin."""
    runfiles_dir = tmp_path / "runfiles"
    walk_dir = runfiles_dir / "score_process_description+" / "process"
    walk_dir.mkdir(parents=True)
    monkeypatch.setattr(_mounts, "find_git_root", lambda: None)
    monkeypatch.setattr(_mounts, "get_runfiles_dir", lambda: runfiles_dir)

    fragment = materialize_mounts(
        [
            {
                "dir": str(walk_dir),
                "mount_at": "process",
            }
        ],
        tmp_path / "doctrees",
    )

    assert fragment is not None
    assert fragment.read_text(encoding="utf-8") == (
        '[[source.mounts]]\ndir = "bazel-bin/external/score_process_description+/process"\nmount_at = "process"\n'
    )


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_materialize_mounts_preserves_explicit_source_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Serialize explicit mounts as files instead of widening them to dirs."""
    git_root = tmp_path / "workspace"
    git_root.mkdir()
    monkeypatch.setattr(_mounts, "find_git_root", lambda: git_root)

    fragment = materialize_mounts(
        [
            {
                "files": [
                    str(git_root / "generated" / "index.rst"),
                    str(git_root / "generated" / "guide.rst"),
                ],
                "mount_at": "generated",
            }
        ],
        tmp_path / "doctrees",
    )

    assert fragment is not None
    assert fragment.read_text(encoding="utf-8") == (
        "[[source.mounts]]\n"
        'files = ["generated/index.rst", "generated/guide.rst"]\n'
        'mount_at = "generated"\n'
    )


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_setup_skips_toml_sync_without_git_worktree(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test setup skips toml sync without git worktree."""

    class ConfigWithoutTomlSync:
        suppress_warnings: list[str] = []

        @property
        def _raw_config(self) -> Any:
            raise AssertionError(
                "setup must not configure TOML sync without a Git worktree"
            )

    class AppWithoutGitWorktree:
        config = ConfigWithoutTomlSync()

        def connect(self, *args: Any, **kwargs: Any) -> None:
            raise AssertionError(
                "setup must not register TOML sync without a Git worktree"
            )

    monkeypatch.setattr(score_sync_toml, "find_git_root", lambda: None)

    metadata = score_sync_toml.setup(cast(Sphinx, AppWithoutGitWorktree()))

    assert metadata == {
        "version": "0.1",
        "parallel_read_safe": True,
        "parallel_write_safe": True,
    }
    assert AppWithoutGitWorktree.config.suppress_warnings == [
        "needs_config_writer.unsupported_type",
        "needs_config_writer.path_conversion",
    ]
