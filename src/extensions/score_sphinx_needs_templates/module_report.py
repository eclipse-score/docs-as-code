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

from src.helper_lib.verification_metrics import title_slug

ARCHITECTURE_TYPES = ("comp_arc_sta", "comp_arc_dyn")


def workproduct_filter(owner_id: str, owner_title: str, workproduct_id: str) -> str:
    """Sphinx-Needs filter for the documents that realize a work product.

    A document's ``belongs_to`` link decides which Component or Feature it
    belongs to. Only a document without that link is matched by the title of the
    owner in its ID.
    """
    realizes_workproduct = f'"{workproduct_id}" in [r.split("[")[0] for r in realizes]'
    linked_to_owner = f'"{owner_id}" in [b.split("[")[0] for b in belongs_to]'
    named_after_owner = (
        f'not belongs_to and "{title_slug(owner_title)}" in id.replace("_", "").lower()'
    )
    return (
        f'type == "document" and {realizes_workproduct}'
        f" and ({linked_to_owner} or ({named_after_owner}))"
    )


@dataclass
class ReportComponent:
    """One component section of a module verification report."""

    need: NeedItem
    requirements: list[NeedItem]
    architecture: list[NeedItem]

    @property
    def architecture_filter(self) -> str:
        """Sphinx-Needs filter for the rows of the architecture table.

        ``architecture`` holds the same elements, except that the template reads
        it before ``needextend`` is applied. The filter runs afterwards.
        """
        return (
            f'type in {list(ARCHITECTURE_TYPES)} and "{self.need["id"]}" in belongs_to'
        )


@dataclass
class ModuleReport:
    """The module a verification report belongs to and its component sections.

    ``feature_requirements`` come from the features the report ``covers``.
    """

    module_id: str
    version: str | None
    components: list[ReportComponent]
    feature_requirements: list[NeedItem]
