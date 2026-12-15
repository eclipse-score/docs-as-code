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

from sphinx.application import Sphinx
from sphinx.config import Config

project = "Stale ubproject.toml"
project_url = "https://example.invalid/stale-ubproject-toml"
extensions = ["score_sphinx_bundle"]


def _allow_file_outside_part(_app: Sphinx, config: Config) -> None:
    """The part includes a file outside its bundle; allow that for its mount."""
    mounts: list[dict[str, object]] = config.mounts
    for mount in mounts:
        if mount.get("mount_at") == "parts":
            mount["path_check"] = "off"


def setup(app: Sphinx) -> None:
    # Like the reference integration: after score_mounts (300) has filled
    # config.mounts, before sphinx_mounts (400) reads ubproject.toml.
    app.connect("config-inited", _allow_file_outside_part, priority=350)
