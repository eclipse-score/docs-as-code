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
"""The Bazel manifest decides the mounts, not an outdated ``ubproject.toml``."""

import json
from pathlib import Path

import pytest
from score_pytest.attribute_plugin import add_test_properties
from sphinx.testing.util import SphinxTestApp

from src.extensions import score_mounts


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_manifest_decides_the_mounts_and_ubproject_toml_the_rest(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A ``ubproject.toml`` left over from an earlier build mounts the bundle at
    ``thermal``, while the current Bazel manifest mounts it at ``parts``.
    The bundle's pages must end up at ``parts``. The variant rule in the same
    file must still leave out the page of the other edition.
    """
    srcdir = tmp_path / "docs"
    srcdir.mkdir()
    (srcdir / "conf.py").write_text(
        'extensions = ["src.extensions.score_mounts", "sphinx_mounts"]\n',
        encoding="utf-8",
    )
    (srcdir / "index.rst").write_text(
        "Host\n====\n\n.. toctree::\n\n   parts/index\n", encoding="utf-8"
    )
    (srcdir / "ubproject.toml").write_text(
        """\
[[source.mounts]]
dir = "../bundle"
mount_at = "thermal"

[[source.variant_sources]]
if = "var.edition == 'pro'"
files = ["pro.rst"]

[variants.data]
edition = "basic"
""",
        encoding="utf-8",
    )
    (srcdir / "pro.rst").write_text(":orphan:\n\nPro\n===\n", encoding="utf-8")
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "index.rst").write_text("Thermal\n=======\n", encoding="utf-8")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "assets": [],
                "mounts": [
                    {
                        "src_root": "bundle",
                        "runtime_path": "bundle",
                        "mount_at": "parts",
                        "attach_to": "",
                        "entry_doc": "index",
                        "external": False,
                        "repository": "",
                        "generated": False,
                        "data": [],
                        "root_bundle": False,
                        "bundle": {
                            "label": "@@//:bundle",
                            "name": "bundle",
                            "code_targets": [],
                        },
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(score_mounts, "find_ws_root", lambda: tmp_path)
    monkeypatch.setattr(score_mounts, "get_runfiles_dir", lambda: tmp_path)

    app = SphinxTestApp(
        srcdir=srcdir,
        outdir=tmp_path / "_build",
        buildername="html",
        freshenv=True,
        confoverrides={"mounts_manifest": str(manifest)},
    )
    try:
        app.build(force_all=True)
        found_docs = set(app.env.found_docs)
    finally:
        app.cleanup()

    assert "parts/index" in found_docs
    assert "thermal/index" not in found_docs
    assert "pro" not in found_docs
