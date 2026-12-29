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
"""Tests for the shared layout and mounted-document source controls."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import Mock

import pytest
from score_pytest.attribute_plugin import add_test_properties
from sphinx.application import Sphinx

from score_layout import configure_mounted_source_controls, update_config
from score_layout.html_options import return_html_theme_options


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_default_logo_assets_are_available() -> None:
    """The default logo assets shipped with the docs theme are reachable."""
    app = cast(
        Sphinx,
        SimpleNamespace(
            config=SimpleNamespace(
                html_context={"github_user": "dummy"},
                score_doc_name="score",
                score_doc_ref="main",
            )
        ),
    )

    logo = return_html_theme_options(app)["logo"]

    assert Path(logo["image_light"]).name == "Eclipse-S-CORE-colour-horizontal.png"
    assert Path(logo["image_dark"]).name == "Eclipse-S-CORE-dark.png"
    assert Path(logo["image_light"]).is_file()
    assert Path(logo["image_dark"]).is_file()
    assert logo["alt_text"] == "Eclipse S-CORE documentation - Home"
    assert logo["text"] == "score | main"


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="equivalence-classes",
)
def test_logo_override_preserves_documentation_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A custom logo preserves its fields and receives documentation metadata."""

    # Arrange
    custom_logo = "custom-logo.png"

    config = SimpleNamespace(
        _raw_config={},
        needs_layouts={},
        needs_default_layout="",
        html_theme="",
        html_context={
            "github_user": "dummy",
            "github_repo": "dummy",
        },
        html_theme_options={
            "logo": {
                "image_light": custom_logo,
            },
        },
        html_static_path=[],
        needs_flow_configs={},
        score_doc_name="score",
        score_doc_ref="main",
    )

    app = cast(
        Sphinx,
        SimpleNamespace(
            config=config,
            add_css_file=Mock(),
        ),
    )

    # Prevent unrelated Sphinx configuration handling from affecting
    # this test of the logo merge.
    monkeypatch.setattr(
        "src.extensions.score_layout.config_setdefault",
        lambda config, name, value: None,
    )

    # Act
    update_config(app, config)

    # Assert
    logo = config.html_theme_options["logo"]

    assert logo["image_light"] == custom_logo
    assert "image_dark" not in logo
    assert "alt_text" not in logo
    assert logo["text"] == "score | main"


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="equivalence-classes",
)
def test_logo_override_preserves_explicit_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Explicitly configured logo text must not be overwritten."""

    config = SimpleNamespace(
        _raw_config={},
        needs_layouts={},
        needs_default_layout="",
        html_theme="",
        html_context={
            "github_user": "dummy",
            "github_repo": "dummy",
        },
        html_theme_options={
            "logo": {
                "image_light": "custom-logo.png",
                "text": "Custom documentation",
            },
        },
        html_static_path=[],
        needs_flow_configs={},
        score_doc_name="score",
        score_doc_ref="main",
    )

    app = cast(
        Sphinx,
        SimpleNamespace(
            config=config,
            add_css_file=Mock(),
        ),
    )

    monkeypatch.setattr(
        "src.extensions.score_layout.config_setdefault",
        lambda config, name, value: None,
    )

    update_config(app, config)

    logo = config.html_theme_options["logo"]

    assert logo["image_light"] == "custom-logo.png"
    assert logo["text"] == "Custom documentation"
    assert "image_dark" not in logo
    assert "alt_text" not in logo


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="equivalence-classes",
)
def test_version_switcher_is_not_fetched_at_build_time() -> None:
    """The switcher is rendered, but the build never downloads versions.json."""
    app = cast(
        Sphinx,
        SimpleNamespace(
            config=SimpleNamespace(
                html_context={"github_user": "eclipse-score", "github_repo": "repo"},
                release="1.0.0",
                score_doc_name="score",
                score_doc_ref="v0.8.0",
            )
        ),
    )

    options = return_html_theme_options(app)

    assert options["switcher"]["json_url"] == (
        "https://eclipse-score.github.io/repo/versions.json"
    )
    assert "version-switcher" in options["navbar_end"]
    assert options["check_switcher"] is False


def _app(source_path: str) -> Sphinx:
    """Create the minimal Sphinx stub used by the page-context handler."""
    env = SimpleNamespace(doc2path=lambda _pagename, base: Path(source_path))
    return cast(Sphinx, SimpleNamespace(env=env))


def _context() -> dict[str, Any]:
    """Create a page context as the PyData theme leaves it behind."""
    return {
        "page_source_suffix": ".rst",
        "sourcename": "index.rst.txt",
        "secondary_sidebar_items": [
            "page-toc.html",
            "edit-this-page.html",
            "sourcelink.html",
        ],
    }


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="equivalence-classes",
)
def test_local_page_keeps_all_source_controls() -> None:
    """A page with a relative source path is not a mounted page."""
    context = _context()

    configure_mounted_source_controls(
        _app("index.rst"), "index", "page.html", context, None
    )

    assert context == _context()


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="equivalence-classes",
)
def test_mounted_page_keeps_page_toc(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Only the controls that need a resolvable source file are removed."""
    monkeypatch.delenv("BUILD_WORKSPACE_DIRECTORY", raising=False)
    context = _context()

    configure_mounted_source_controls(
        _app(str(tmp_path / "mounted.rst")), "mounted", "page.html", context, None
    )

    assert context["page_source_suffix"] == ""
    assert context["sourcename"] == ""
    assert context["secondary_sidebar_items"] == ["page-toc.html"]
