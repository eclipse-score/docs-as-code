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
"""The content of module verification reports and its JSON export.

The HTML report and the export share their inputs, so that they show the same:
``ModuleReport`` selects the components and requirements, the filters below
select the rows of the other tables, ``verification_metrics`` counts, and the
coverage and static analysis summaries are the files the HTML reads.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from sphinx_needs.need_item import NeedItem

from src.helper_lib.verification_metrics import (
    count_coverage_filtered,
    count_status_filtered,
)

from .verification_overview import SAFETY_CLASSES

ARCHITECTURE_TYPES = ("comp_arc_sta", "comp_arc_dyn")


def workproduct_filter(owner_id: str, slug_norm: str, workproduct_id: str) -> str:
    """Sphinx-Needs filter for the documents that realize a work product.

    A document's ``belongs_to`` link decides which Component or Feature it
    belongs to. Only a document without that link is matched by ``slug_norm``,
    the normalized title of the owner, in its ID.
    """
    return (
        f'type == "document"'
        f' and "{workproduct_id}" in [r.split("[")[0] for r in realizes]'
        f' and ("{owner_id}" in [b.split("[")[0] for b in belongs_to]'
        f' or (not belongs_to and "{slug_norm}" in id.replace("_", "").lower()))'
    )


@dataclass
class ReportComponent:
    """One component section of a module verification report."""

    need: NeedItem
    requirements: list[NeedItem]
    architecture: list[NeedItem]

    @property
    def slug(self) -> str:
        """The title as ``workproduct_filter`` looks for it in document IDs."""
        return self.need["title"].replace("_", "").replace(" ", "").lower()

    @property
    def architecture_filter(self) -> str:
        """Sphinx-Needs filter for the rows of the architecture table.

        ``architecture`` holds the same elements, except that the template reads
        it before ``needextend`` is applied. The filter runs afterwards.
        """
        return (
            f"type in {list(ARCHITECTURE_TYPES)}"
            f' and "{self.need["id"]}" in [b.split("[")[0] for b in belongs_to]'
        )


@dataclass
class ModuleReport:
    """The module a verification report covers and its component sections."""

    module_id: str
    version: str | None
    components: list[ReportComponent]


def _needs_section(
    needs: list[NeedItem], owner_id: str, category: str
) -> dict[str, Any]:
    """The bar chart numbers and the single Needs of one category of a component."""
    statistics: dict[str, Any] = {}
    for safety in SAFETY_CLASSES:
        # ``ModuleReport`` has already applied the version scope.
        args = (needs, owner_id, category, None, None, safety)
        statistics[safety] = {
            "status": count_status_filtered(*args),
            "test_coverage": count_coverage_filtered(*args),
        }
    return {
        "statistics": statistics,
        "items": {
            need["id"]: {
                "title": need["title"],
                "safety": need.get("safety"),
                "status": need.get("status"),
                "tags": list(need.get("tags") or []),
                # Can also be set by hand, so it may name tests that are not in
                # the two lists below and do not count as test coverage.
                "testlink": need.get("testlink") or "",
                "fully_verified_by": list(need.get("fully_verifies_back") or []),
                "partially_verified_by": list(
                    need.get("partially_verifies_back") or []
                ),
            }
            for need in needs
        },
    }


def _work_products(
    component: ReportComponent,
    workproducts: Sequence[Sequence[str]],
    filter_needs: Callable[[str], list[NeedItem]],
) -> dict[str, Any]:
    """The documents of a component by the work product they realize."""
    return {
        workproduct_id: {
            "kind": kind,
            "documents": {
                document["id"]: {"status": document.get("status")}
                for document in filter_needs(
                    workproduct_filter(
                        component.need["id"], component.slug, workproduct_id
                    )
                )
            },
        }
        for workproduct_id, kind in workproducts
    }


def report_data(
    need: NeedItem,
    report: ModuleReport,
    *,
    workproducts: Sequence[Sequence[str]],
    filter_needs: Callable[[str], list[NeedItem]],
    coverage: Mapping[str, Any],
    static_analysis: Mapping[str, Any],
) -> dict[str, Any]:
    """The content of the module verification report that ``need`` declares.

    ``filter_needs`` returns the Needs that match a Sphinx-Needs filter.
    ``coverage`` and ``static_analysis`` hold the summaries by component ID.
    """
    components: dict[str, Any] = {}
    for component in report.components:
        component_id = component.need["id"]
        components[component_id] = {
            "title": component.need["title"],
            "safety": component.need.get("safety"),
            "security": component.need.get("security"),
            "status": component.need.get("status"),
            "requirements": _needs_section(
                component.requirements, component_id, "requirements"
            ),
            "architecture": _needs_section(
                filter_needs(component.architecture_filter),
                component_id,
                "architecture",
            ),
            "code_coverage": coverage.get(component_id),
            "static_analysis": static_analysis.get(component_id),
            "work_products": _work_products(component, workproducts, filter_needs),
        }
    return {
        "title": need["title"],
        "status": need.get("status"),
        "docname": need["docname"],
        "module": report.module_id,
        "applies_to_module_version": report.version,
        "components": components,
    }
