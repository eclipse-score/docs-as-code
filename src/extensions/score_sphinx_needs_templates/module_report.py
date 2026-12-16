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
"""The content of module verification reports."""

from dataclasses import dataclass

from sphinx_needs.need_item import NeedItem


@dataclass(frozen=True)
class ReportComponent:
    """One component section of a module verification report."""

    need: NeedItem
    requirements: list[NeedItem]
    architecture: list[NeedItem]


@dataclass(frozen=True)
class ModuleReport:
    """The module a verification report covers and its component sections."""

    module_id: str
    version: str | None
    components: list[ReportComponent]
