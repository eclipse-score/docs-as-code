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

from sphinx.application import Sphinx
from sphinx.config import Config
from sphinx.util import logging
from sphinx_needs.logging import log_warning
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
    export of ``docs()`` or a ``docs_bundle``) gives the needs.json file
    itself.
    """
    return path / "needs.json" if path.is_dir() else path


def _base_url(json_file: Path, needs_json_data: dict[str, object]) -> str:
    """Return the base URL passed to Sphinx-Needs for this inventory.

    The URL is the ``project_url`` that the producing build wrote into its
    needs.json, plus ``/main``. A trailing ``/`` of ``project_url`` is
    dropped, so ``https://x/`` and ``https://x`` give the same URL.

    The own Needs export of a ``docs_bundle`` without ``project_url`` gets
    the reserved ``_UNPUBLISHED_BASE_URL``. Any other inventory without
    ``project_url`` gets just ``/main``.
    """
    project_url = cast(str, needs_json_data.get("project_url", "")).rstrip("/")
    if not project_url and json_file.parent.name.endswith(_BUNDLE_EXPORT_DIR_SUFFIX):
        project_url = _UNPUBLISHED_BASE_URL
    # Sphinx-Needs also uses this URL to decide whether a newly loaded
    # external Need replaces an earlier one (see _warn_for_duplicate_need_ids).
    # The version part is always "main" for now.
    return project_url + "/main"


def _need_ids(needs_json_data: dict[str, object]) -> list[str]:
    """Return the IDs of the current-version Needs of an inventory.

    The Sphinx-Needs build creates these inventories, so follow its JSON
    structure instead of validating the full file.
    """
    current_version = cast(str, needs_json_data["current_version"])
    versions = cast(dict[str, object], needs_json_data["versions"])
    version = cast(dict[str, object], versions[current_version])
    needs = cast(dict[str, object], version["needs"])
    need_ids = [cast(dict[str, object], need)["id"] for need in needs.values()]
    if not all(isinstance(need_id, str) for need_id in need_ids):
        raise TypeError("Need ID must be a string")
    return cast(list[str], need_ids)


# Work around https://github.com/useblocks/sphinx-needs/issues/2003: importing
# separate inventories with the same base URL can silently replace duplicate IDs.
def _warn_for_duplicate_need_ids(
    inventories: list[tuple[Path, dict[str, object]]],
) -> None:
    """Warn when two inventories with the same base URL have the same Need ID.

    Sphinx-Needs loads the inventories one after the other. For each Need, it
    looks for an earlier external Need with the same ID. If the URL of that
    earlier Need contains the base URL of the file being loaded, it treats
    the new Need as an update and silently replaces the earlier one. Its
    normal duplicate-ID check only runs after that. So two inventories with
    the same base URL and the same ID lose one Need without any message.
    This happens, for example, when two own Needs exports of ``docs_bundle``
    targets both use ``_UNPUBLISHED_BASE_URL``.

    This check reads all files first and warns for each such pair.
    """
    first_file: dict[tuple[str, str], Path] = {}
    for json_file, needs_json_data in inventories:
        try:
            base_url = _base_url(json_file, needs_json_data)
            need_ids = _need_ids(needs_json_data)
        except (AttributeError, KeyError, TypeError):
            log_warning(
                logger,
                f"Could not inspect external Needs inventory {json_file} for "
                "duplicate IDs because its JSON does not match the generated "
                "needs.json structure. The regular external-Needs loader will "
                "handle the file.",
                "load_external_need",
                location=None,
            )
            continue
        for need_id in need_ids:
            key = (base_url, need_id)
            if key not in first_file:
                first_file[key] = json_file
                continue
            log_warning(
                logger,
                f"External need ID {need_id!r} is present in both "
                f"{first_file[key]} and {json_file}. Both inventories use base "
                f"URL {base_url!r}, so Sphinx-Needs would otherwise replace the "
                "earlier need without reporting the duplicate. To fix this, "
                "give one of the Needs a different ID, or declare the Needs "
                "only once in external_needs.",
                "load_external_need",
                location=None,
            )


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
    # Export each bundle's resolved project URL. The Bazel bundle provider
    # supplies the package-relative value, so inventories from different
    # bundles retain stable links to their own documentation roots.
    bundle_export = bool(config.score_bundle_needs_export)
    extend_needs_json_exporter(
        config,
        ["project_url"],
        log_missing=not bundle_export,
    )

    inventories: list[tuple[Path, dict[str, object]]] = []
    for path in parse_external_needs_files(app.config.external_needs_files):
        json_file = _needs_json_path(path)
        needs_json_data = _read_inventory(json_file)
        if needs_json_data is not None:
            inventories.append((json_file, needs_json_data))

    # Inspect the files before registering them: Sphinx-Needs may replace
    # matching Needs as it loads a later source with the same base URL.
    _warn_for_duplicate_need_ids(inventories)

    # Also sets the default value, which the needs-config-writer setting
    # 'needscfg_exclude_defaults = True' needs to see the diff.
    config.needs_external_needs = [
        {"base_url": _base_url(json_file, needs_json_data), "json_path": str(json_file)}
        for json_file, needs_json_data in inventories
    ]
