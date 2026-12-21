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

"""Shared verification metrics helpers for use in both metrics calculation and filtering.

These helpers are used by:
- traceability_metrics.py for pre-calculating verification_metrics in metrics.json
- sphinx_filters.py for on-the-fly filtering in needpie directives
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from enum import StrEnum
from typing import Any

from sphinx_needs.need_item import NeedItem

from src.helper_lib import base_need_id

# The requirement categories of the counting helpers and the Need type each
# counts: component requirements (module report) and, for the verification
# overview, a Feature's own requirements. Both are linked by ``satisfied_by``.
_REQUIREMENT_TYPES = {"requirements": "comp_req", "feature_requirements": "feat_req"}


def parse_version(value: str) -> tuple[int, int, int]:
    """Parse a ``valid_from``/``report_version``-style milestone string.

    Accepts ``vMAJOR.MINOR`` or ``vMAJOR.MINOR.PATCH`` (e.g. ``v0.8`` or
    ``v1.0.1``), matching the format enforced by the metamodel for
    ``valid_from``/``valid_until``/``report_version``.
    """
    numbers = [int(part) for part in value.strip().lstrip("vV").split(".")]
    while len(numbers) < 3:
        numbers.append(0)
    return (numbers[0], numbers[1], numbers[2])


def link_targets(need: NeedItem | Mapping[str, Any], field: str) -> list[str]:
    """The Need IDs a link field points to, without link conditions."""
    value: Any = need.get(field) or []
    if isinstance(value, str):
        value = [value]
    return [base_need_id(str(link)) for link in value]


def title_slug(title: str) -> str:
    """The title of a Component or Feature as it appears in document IDs.

    Document IDs are compared without underscores and in lower case, so that
    e.g. ``doc__my_component_fmea`` contains the slug of "My Component".
    """
    return title.replace("_", "").replace(" ", "").lower()


class CoverageState(StrEnum):
    """How well the tests of a Need verify it, in chart order."""

    FULLY_COVERED = "fully_covered"
    PARTIALLY_COVERED = "partially_covered"
    NOT_COVERED = "not_covered"


def coverage_state(need: NeedItem | Mapping[str, Any]) -> CoverageState:
    """Return the coverage state of a Need.

    One fully verifying test makes the Need fully covered.
    """
    if need.get("fully_verifies_back"):
        return CoverageState.FULLY_COVERED
    elif need.get("partially_verifies_back"):
        return CoverageState.PARTIALLY_COVERED
    else:
        return CoverageState.NOT_COVERED


class TestResult(StrEnum):
    """The result of a test, as the reports count it."""

    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"


def result_of(testcase: NeedItem | Mapping[str, Any]) -> TestResult:
    """Return the result of a test.

    Any other result than passed or failed, for example ``disabled``, is skipped.
    """
    result = testcase.get("result")
    if result == TestResult.PASSED:
        return TestResult.PASSED
    elif result == TestResult.FAILED:
        return TestResult.FAILED
    else:
        return TestResult.SKIPPED


def verifiers_by_target(
    needs: Iterable[NeedItem | Mapping[str, Any]],
) -> defaultdict[str, dict[str, list[str]]]:
    """Map each Need ID to the IDs of the tests that verify it.

    The keys of a value are ``fully_verifies_back`` and ``partially_verifies_back``.
    The values come from forward links, so they work before Sphinx-Needs creates
    backlinks.
    """
    links = ("fully_verifies", "partially_verifies")
    verifiers: defaultdict[str, dict[str, list[str]]] = defaultdict(
        lambda: {f"{link}_back": [] for link in links}
    )
    for need in needs:
        for link in links:
            for target in link_targets(need, link):
                verifiers[target][f"{link}_back"].append(str(need["id"]))
    return verifiers


def workproduct_document_matches(
    doc: NeedItem | Mapping[str, Any], wp_id: str, owner_id: str, owner_title: str
) -> bool:
    """The document filter of ``workproduct_rows`` for code outside needtables.

    A document realizing ``wp_id`` belongs to the owner it ``belongs_to``; only
    a document without that link is matched by the owner's title in its ID.
    """
    if doc.get("type") != "document" or wp_id not in link_targets(doc, "realizes"):
        return False
    owners = link_targets(doc, "belongs_to")
    if owners:
        return owner_id in owners
    return title_slug(owner_title) in str(doc["id"]).replace("_", "").lower()


def is_need_in_component(need: NeedItem, component_id: str, category: str) -> bool:
    """Check if a need belongs to a component for a given category.

    Args:
        need: The need item to check.
        component_id: The component ID (e.g., "comp__my_component"), or the
            Feature ID for ``feature_requirements``.
        category: "requirements", "feature_requirements" or "architecture".

    Returns:
        True if the need belongs to the component for that category.
    """
    need_type = str(need.get("type", ""))

    if category in _REQUIREMENT_TYPES:
        return need_type == _REQUIREMENT_TYPES[category] and component_id in (
            link_targets(need, "satisfied_by")
        )

    # architecture
    if need_type not in ("comp_arc_sta", "comp_arc_dyn"):
        return False
    return component_id in link_targets(need, "belongs_to")


def _in_scope(
    need: NeedItem,
    component_id: str,
    category: str,
    version: str | None,
    version_filter_func: Any,
    safety: str | None,
) -> bool:
    """Whether a need is counted for this component, category, version and safety."""
    if not is_need_in_component(need, component_id, category):
        return False
    if safety and need.get("safety") != safety:
        return False
    # Architecture elements have neither valid_from nor derived_from, so the
    # version scope applies to requirements only.
    return not (
        category in _REQUIREMENT_TYPES
        and version
        and not version_filter_func(need, version)
    )


def count_status_filtered(
    needs: list[Any],
    component_id: str,
    category: str,
    version: str | None,
    version_filter_func: Any,
    safety: str | None = None,
) -> dict[str, int]:
    """Count status distribution with version filtering.

    Args:
        needs: List of need items.
        component_id: The component ID.
        category: "requirements", "feature_requirements" or "architecture".
        version: Version string for filtering (only applied to requirements).
        version_filter_func: Callable like req_in_report_version(need, version).
        safety: Optional safety class (e.g. "ASIL_B", "QM") to restrict to.

    Returns:
        Dict with status counts: {valid: int, valid_inspected: int, invalid: int}
    """
    status = {"valid": 0, "valid_inspected": 0, "invalid": 0}

    for need in needs:
        if not _in_scope(
            need, component_id, category, version, version_filter_func, safety
        ):
            continue

        need_status = str(need.get("status", ""))
        if need_status in status:
            status[need_status] += 1

    return status


def count_coverage_filtered(
    needs: list[Any],
    component_id: str,
    category: str,
    version: str | None,
    version_filter_func: Any,
    safety: str | None = None,
) -> dict[str, int]:
    """Count verification coverage with version filtering.

    Uses the verification coverage axis (fully_verifies_back / partially_verifies_back),
    not the link coverage axis (testlink / source_code_link).

    Args:
        needs: List of need items.
        component_id: The component ID.
        category: "requirements", "feature_requirements" or "architecture".
        version: Version string for filtering (only applied to requirements).
        version_filter_func: Callable like req_in_report_version(need, version).
        safety: Optional safety class (e.g. "ASIL_B", "QM") to restrict to.

    Returns:
        Dict with coverage counts: {fully_covered: int, partially_covered: int, not_covered: int}
    """
    coverage = {"fully_covered": 0, "partially_covered": 0, "not_covered": 0}

    for need in needs:
        if not _in_scope(
            need, component_id, category, version, version_filter_func, safety
        ):
            continue

        # Use verification coverage axis (not link coverage axis)
        has_fully = bool(need.get("fully_verifies_back"))
        has_partially = bool(need.get("partially_verifies_back"))

        if has_fully:
            coverage["fully_covered"] += 1
        elif has_partially:
            coverage["partially_covered"] += 1
        else:
            coverage["not_covered"] += 1

    return coverage
