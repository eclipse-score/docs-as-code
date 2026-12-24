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
"""Load the Needs of other documentation as external Needs.

Bazel declares these inventories through ``external_needs`` in ``docs()``.
The documentation CLI resolves them to absolute paths and passes them as the
JSON list ``external_needs_files``. Sphinx-Needs loads each
file as external context: links to its Needs resolve, but they are not part of
this project's own export.
"""

import json
from pathlib import Path
from typing import cast
from urllib.parse import quote

from sphinx.application import Sphinx
from sphinx.config import Config
from sphinx.util import logging
from sphinx_needs.needsfile import NeedsList

logger = logging.getLogger(__name__)

# Sphinx-Needs needs a base URL for every external inventory: a link to an
# external Need points to that URL. The own Needs export of a ``docs_bundle``
# may have no ``project_url``, because the bundle is not published on its own.
# Such an export gets this URL instead. ``.invalid`` is a reserved top-level
# domain, so the URL can never point to a real site. docs.bzl writes such an
# export to ``<name>.__internal__.needs_local/needs.json``; the folder name
# tells the export apart from other inventories.
_UNPUBLISHED_BASE_URL = "https://score-needs.invalid"
_BUNDLE_EXPORT_DIR_SUFFIX = ".__internal__.needs_local"


def extend_needs_json_exporter(
    config: Config,
    params: list[str],
    *,
    log_missing: bool = True,
    export_values: dict[str, str] | None = None,
) -> None:
    """
    This will add each param to app.config as a config value.
    Then it will overwrite the needs.json exporter to include these values.
    """

    for p in params:
        # Note: we are currently addinig these values to config after config-inited.
        # This is wrong. But good enough.
        # Core configuration can register a value before this exporter hook
        # runs. Keep that registration (and any CLI override attached to it)
        # instead of trying to add the same Sphinx setting twice.
        if p not in config:
            config.add(p, default="", rebuild="env", types=(), description="")

        if log_missing and not getattr(config, p):
            logger.error(
                f"Config value '{p}' is not set. "
                + "Please set it in your Sphinx config."
            )

    # Patch json exporter to include our custom fields
    # Note: yeah, NeedsList is the json exporter!
    orig_function = NeedsList._finalise  # pyright: ignore[reportPrivateUsage]

    def temp(self: NeedsList):
        for p in params:
            if export_values is not None and p in export_values:
                self.needs_list[p] = export_values[p]
            else:
                self.needs_list[p] = getattr(config, p)  # pyright: ignore[reportUnknownMemberType]

        orig_function(self)

    NeedsList._finalise = temp  # pyright: ignore[reportPrivateUsage]


def parse_external_needs_files(raw: str) -> list[Path]:
    """Parse the ``external_needs_files`` config value: a JSON list of paths.

    An empty value means that no external Needs are declared, for example in a
    Sphinx run outside Bazel.
    """
    if not raw:
        return []
    try:
        paths: object = json.loads(raw)
    except json.JSONDecodeError as e:
        raise ValueError(f"external_needs_files is not valid JSON: {raw!r}") from e
    if not isinstance(paths, list) or not all(
        isinstance(path, str) for path in cast(list[object], paths)
    ):
        raise ValueError(f"external_needs_files must be a list of paths: {raw!r}")
    return [Path(path) for path in cast(list[str], paths)]


def _needs_json_path(path: Path) -> Path:
    """Return the needs.json file of an inventory.

    The deprecated ``needs_json`` target gives a directory, with needs.json
    in it. Every other inventory target (``needs_json_file``, the own Needs
    export of a ``docs_bundle``) gives the needs.json file itself.
    """
    return path / "needs.json" if path.is_dir() else path


def _base_url(json_file: Path, needs_json_data: dict[str, object]) -> str:
    """Return the base URL passed to Sphinx-Needs for this inventory.

    The base is the producing project's URL plus the published version,
    currently ``/main``. The published Needs of one mounted bundle additionally
    supply the path where the project publishes the pages of the bundle.

    The own Needs export of a ``docs_bundle`` without ``project_url`` gets
    the reserved ``_UNPUBLISHED_BASE_URL``. Any other inventory without
    ``project_url`` gets just ``/main``.
    """
    project_url = cast(str, needs_json_data.get("project_url", "")).rstrip("/")
    if not project_url and json_file.parent.name.endswith(_BUNDLE_EXPORT_DIR_SUFFIX):
        project_url = _UNPUBLISHED_BASE_URL
    # The version part is always "main" for now.
    # Sphinx-Needs uses the base URL as it is. Encode the path, because a "#" in
    # it would otherwise start the fragment of the link.
    published_mount = quote(cast(str, needs_json_data.get("published_mount", "")))
    base_url = project_url + "/main"
    return f"{base_url}/{published_mount}" if published_mount else base_url


def _read_inventory(json_file: Path) -> dict[str, object] | None:
    """Read one inventory, or log an error and return None."""
    try:
        return cast(
            dict[str, object], json.loads(json_file.read_text(encoding="utf-8"))
        )
    except FileNotFoundError:
        logger.error("Could not find external needs JSON file %s.", json_file)
    except json.JSONDecodeError as exc:
        logger.error(f"Failed to parse external needs JSON file {json_file}: {exc}")
    # Continue; the exit code is non-zero after a logged error anyway.
    return None


def connect_external_needs(app: Sphinx, config: Config):
    """Give Sphinx-Needs the external Needs inventories of this build.

    The docs CLI passes the paths of the inventories in
    ``external_needs_files``. Each file becomes one entry of
    ``needs_external_needs``, with its base URL. Without the docs CLI (for
    example in a plain ``sphinx-build`` run), the value is empty and no
    external Needs are loaded.
    """
    # Standalone exports keep bundle-relative docnames. Record their published
    # mount separately from the project URL to reconstruct external links.
    bundle_export = bool(config.score_bundle_needs_export)
    export_fields = ["project_url"]
    if bundle_export and config.published_mount:
        export_fields.append("published_mount")
    extend_needs_json_exporter(
        config,
        export_fields,
        log_missing=not bundle_export,
    )

    inventories: list[tuple[Path, dict[str, object]]] = []
    for path in parse_external_needs_files(app.config.external_needs_files):
        json_file = _needs_json_path(path)
        needs_json_data = _read_inventory(json_file)
        if needs_json_data is not None:
            inventories.append((json_file, needs_json_data))

    # Two inventories with the same Need ID fail the build: Sphinx-Needs
    # refuses the second Need with a ``needs.load_external_need`` warning,
    # and the docs CLI runs Sphinx with ``-W``.
    # Also sets the default value, which the needs-config-writer setting
    # 'needscfg_exclude_defaults = True' needs to see the diff.
    config.needs_external_needs = [
        {"base_url": _base_url(json_file, needs_json_data), "json_path": str(json_file)}
        for json_file, needs_json_data in inventories
    ]
