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

from __future__ import annotations

from dataclasses import dataclass, field

from sphinx_needs.config import NeedType


@dataclass
class ProhibitedWordCheck:
    name: str
    option_check: dict[str, list[str]] = field(
        default_factory=dict
    )  # { Option: [Forbidden words]}
    types: list[str] = field(default_factory=list)


class ScoreNeedType(NeedType):
    tags: list[str]
    parts: int

    mandatory_options: dict[str, str]
    optional_options: dict[str, str]

    mandatory_links_str: dict[str, str]
    optional_links_str: dict[str, str]

    # At parse time these are None, as they need to be filled post-parsing when all types are available to resolve the link targets.
    # The dict maps the link name to a list of need types that are allowed as targets for that link.
    mandatory_links: None | dict[str, list[ScoreNeedType]]
    optional_links: None | dict[str, list[ScoreNeedType]]


def get_need_type(needs_types: list[ScoreNeedType], directive: str) -> ScoreNeedType:
    """Return the Need type with the given directive."""
    for need_type in needs_types:
        assert isinstance(need_type, dict), need_type
        if need_type["directive"] == directive:
            return need_type
    raise ValueError(f"Need type {directive} not found in needs_types")
