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
import re
from pathlib import PurePosixPath

from score_metamodel import (
    CheckLogger,
    local_check,
)
from sphinx.application import Sphinx
from sphinx_needs.need_item import NeedItem

from src.extensions.score_mounts import get_document_bundle, get_document_source_path


def _legacy_path(docname: str) -> str:
    """LEGACY COMPATIBILITY: the path this check used before bundle paths.

    Not backed by tool_req__docs_common_attr_id_scheme. Accepted only so that
    existing IDs keep passing; remove it with the next major release (#1166).

    - The docname's directory depends on where a composition mounts a bundle,
      so the same ID can pass mounted and fail in the bundle's own build.
    - A top-level document has no directory and falls back to its own name.
    """
    return os.path.dirname(docname) or docname


# req-Id: tool_req__docs_common_attr_id_scheme
@local_check
def id_contains_feature(app: Sphinx, need: NeedItem, log: CheckLogger):
    """
    The ID is expected to be in the format '<Req Type>__<feature>__<Title>'.
    Most of this is ensured via regex in the metamodel.
    However the feature part is checked here.
    """

    parts = need["id"].split("__")

    if len(parts) != 3 or need["id"].startswith("stkh_req__"):
        # No warning needed here, as this is already checked in the metamodel.
        return

    if parts[0] == "dec_rec":
        # Decision records are intentionally not located within their components
        return

    # Get the part of the string after the first two underscores: the path
    feature = parts[1]
    if feature == "example_feature":
        return
    featureparts = re.split(r"[_-]", feature)

    # Look for the feature in the bundle's Bazel package followed by the
    # document's path within the bundle. Unlike the docname, which depends on
    # where the bundle is mounted, this path is the same whether the bundle is
    # built by itself or mounted elsewhere.
    docname = str(need.get("docname") or "")
    source = get_document_source_path(app, docname) or PurePosixPath(docname)
    # A top-level document has no directory.
    path = "" if source.parent == PurePosixPath(".") else source.parent.as_posix()
    # The build of the published Needs of one bundle has docnames without the
    # mount path of the bundle. Add it, so that this build accepts the same IDs
    # as the full build of the project.
    mount = str(app.config.published_mount)
    legacy_path = _legacy_path(f"{mount}/{docname}" if mount else docname)
    paths = [p.lower() for p in (path, legacy_path) if p]

    # allow if any feature part is contained in UID
    foundfeatpart = any(
        featurepart.lower() in p
        for p in paths
        for featurepart in featureparts
        if featurepart
    )
    allowed_parts = list(app.config.required_in_id)
    # docs() allows X in score_X's own build. Keep allowing it wherever another
    # module mounts score_X's bundle.
    bundle = get_document_bundle(app, docname)
    if bundle and bundle.bazel_module:
        allowed_parts.append(bundle.bazel_module.split("_", 1)[-1])
    found_allowed_part = any(
        part.lower() in feature.lower() for part in allowed_parts if part
    )

    # allow abbreviation of the feature
    initials = (
        "".join(fp[0].lower() for fp in featureparts) if len(featureparts) > 1 else ""
    )
    foundinitials = bool(initials) and any(initials in p for p in paths)
    if not (foundfeatpart or foundinitials or found_allowed_part):
        parts_display = ", ".join(f"'{p}'" for p in featureparts)
        config_display = ", ".join(f"'{p}'" for p in app.config.required_in_id) or "[]"

        shown_path = path or legacy_path
        fix_options = [f"rename the feature part to match a segment of '{shown_path}'"]
        if initials:
            fix_options.append(f"use correct abbreviation '{initials}'")
        fix_options.append(
            f"Add an allowed part to `required_in_id` in conf.py (currently: {config_display})"
        )

        combined_msg = (
            f"Feature part {parts_display} not found in path '{shown_path}'. "
            "\nHow can you fix this:\n=>"
            f"{'\n=> '.join(fix_options)}.\n"
        )
        log.warning_for_option(need, "id", combined_msg)
