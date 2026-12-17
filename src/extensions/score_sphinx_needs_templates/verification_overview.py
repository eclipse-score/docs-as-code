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
"""Render helper of the ``verification_overview`` post-template.

The table condenses the platform and module verification reports. Every Feature
with a requirement in the ``report_version`` scope (all requirements without
one) gets a row with its own requirements and the components that
``belongs_to`` it, summed over all modules including them. Requirements are
counted with the shared helpers behind the module verification report charts,
so the figures agree. The same ``report_version`` selects the platform and
module verification reports that Feature and module names link to.

The post-template is rendered in the reread pass after Need collection, before
Sphinx-Needs builds its backlinks. Test backlinks are therefore derived from
the outgoing ``*_verifies`` links of the tests, like ``linked_needs`` does.

The package passes its ``report_version`` rules in a :class:`ReportScope`, so
this module does not import the package that imports it.
"""

from __future__ import annotations

import html
from collections import defaultdict
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from docutils import nodes
from sphinx.util import logging

from src.helper_lib.verification_metrics import (
    count_coverage_filtered,
    count_status_filtered,
    link_targets,
    parse_version,
    workproduct_document_matches,
)

logger = logging.getLogger(__name__)

# NeedItem is no Mapping, but the shared helpers only use ``need[...]``/``get``.
Need = Mapping[str, Any]

SAFETY_CLASSES = ("ASIL_B", "QM")
VERIFIES_LINKS = ("fully_verifies", "partially_verifies")

# Colours of the report charts; coverage bands as in the coverage report.
GREEN, YELLOW, ORANGE, RED = "#37a12d", "#f5c518", "#f0a500", "#ca2828"
COVERAGE_BANDS = ((85, GREEN), (44, YELLOW), (0, RED))
EMPTY = "—"

HEADERS = (
    "Feature",
    "Modules (maturity)",
    "Feature requirement status",
    "Feature requirement test coverage",
    "Component requirement status",
    "Component requirement test coverage",
    "Line coverage",
    "Branch coverage",
    "Work products",
)


@dataclass
class Status:
    """Count requirement statuses for one safety class."""

    valid: int = 0
    valid_inspected: int = 0
    invalid: int = 0

    @property
    def total(self) -> int:
        return self.valid + self.valid_inspected + self.invalid

    def add(self, counts: Mapping[str, int]) -> None:
        self.valid += counts["valid"]
        self.valid_inspected += counts["valid_inspected"]
        self.invalid += counts["invalid"]

    def __iadd__(self, other: Status) -> Status:
        self.valid += other.valid
        self.valid_inspected += other.valid_inspected
        self.invalid += other.invalid
        return self


@dataclass
class Coverage:
    fully: int = 0
    partially: int = 0
    not_covered: int = 0

    @property
    def total(self) -> int:
        return self.fully + self.partially + self.not_covered

    def add(self, counts: Mapping[str, int]) -> None:
        self.fully += counts["fully_covered"]
        self.partially += counts["partially_covered"]
        self.not_covered += counts["not_covered"]

    def __iadd__(self, other: Coverage) -> Coverage:
        self.fully += other.fully
        self.partially += other.partially
        self.not_covered += other.not_covered
        return self


@dataclass
class Measured:
    """Covered and total lines or branches, summed over the measured components.

    Each component adds the ``lines`` or ``branches`` entry of its summary in
    ``coverage_summary.json``, read with ``score_coverage``'s
    ``read_coverage_summaries`` like ``score-coverage-report`` does. The sum
    keeps fractions; only the shown percentage is rounded.
    """

    covered: float = 0
    total: int = 0

    def add(self, summary: Mapping[str, Any]) -> None:
        if summary.get("total") and summary.get("percent") is not None:
            self.covered += summary["total"] * summary["percent"] / 100
            self.total += summary["total"]

    def __iadd__(self, other: Measured) -> Measured:
        self.covered += other.covered
        self.total += other.total
        return self


@dataclass
class FeatureRow:
    title: str
    # module ID -> (title, maturity, its module verification report if exactly one)
    modules: dict[str, tuple[str, str, Need | None]] = field(default_factory=dict)
    components: int = 0
    feat_status: dict[str, Status] = field(
        default_factory=lambda: {
            "ASIL_B": Status(),
            "QM": Status(),
        }
    )
    feat_coverage: dict[str, Coverage] = field(
        default_factory=lambda: {
            "ASIL_B": Coverage(),
            "QM": Coverage(),
        }
    )
    comp_status: dict[str, Status] = field(
        default_factory=lambda: {
            "ASIL_B": Status(),
            "QM": Status(),
        }
    )
    comp_coverage: dict[str, Coverage] = field(
        default_factory=lambda: {
            "ASIL_B": Coverage(),
            "QM": Coverage(),
        }
    )
    lines: Measured = field(default_factory=Measured)
    branches: Measured = field(default_factory=Measured)

    workproducts_valid: int = 0
    workproducts_draft: int = 0
    workproducts_invalid: int = 0
    workproducts_missing: int = 0

    def __iadd__(self, other: FeatureRow) -> FeatureRow:
        self.components += other.components
        for safety in SAFETY_CLASSES:
            self.feat_status[safety] += other.feat_status[safety]
        for safety in SAFETY_CLASSES:
            self.feat_coverage[safety] += other.feat_coverage[safety]
        for safety in SAFETY_CLASSES:
            self.comp_status[safety] += other.comp_status[safety]
        for safety in SAFETY_CLASSES:
            self.comp_coverage[safety] += other.comp_coverage[safety]
        self.lines += other.lines
        self.branches += other.branches
        self.workproducts_valid += other.workproducts_valid
        self.workproducts_draft += other.workproducts_draft
        self.workproducts_invalid += other.workproducts_invalid
        self.workproducts_missing += other.workproducts_missing

        return self


class _Verified(Mapping[str, Any]):
    """A requirement with ``*_verifies_back`` fields filled from the tests' links.

    The shared counting helpers read these fields, which Sphinx-Needs fills only
    after the reread pass. The test IDs come from one pass over the tests'
    outgoing ``fully_verifies``/``partially_verifies`` links (test to
    requirement), see :meth:`_Index.from_needs`.
    """

    def __init__(self, need: Need, backlinks: Mapping[str, list[str]]) -> None:
        self._need = need
        self._backlinks = backlinks

    def __getitem__(self, key: str) -> Any:
        if key in self._backlinks:
            return self._backlinks[key]
        return self._need[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._need)

    def __len__(self) -> int:
        return len(self._need)


def _by_target() -> dict[str, list[Need]]:
    return defaultdict(list)


@dataclass
class _Index:
    """The Needs the overview needs, grouped by the Need they link to.

    Built in one pass over all Needs, so each Feature, component and module is
    looked up instead of searched. ``comp_reqs_by_component["comp__x"]`` lists
    the component requirements ``satisfied_by`` ``comp__x``, and so on.
    """

    documents: list[Need] = field(default_factory=list)
    platform_reports: list[Need] = field(default_factory=list)
    comp_reqs_by_component: dict[str, list[Need]] = field(default_factory=_by_target)
    feat_reqs_by_feature: dict[str, list[Need]] = field(default_factory=_by_target)
    components_by_feature: dict[str, list[Need]] = field(default_factory=_by_target)
    modules_by_component: dict[str, list[Need]] = field(default_factory=_by_target)
    reports_by_module: dict[str, list[Need]] = field(default_factory=_by_target)
    # module ID -> its report for the overview's report_version, if exactly one
    module_reports: dict[str, Need | None] = field(default_factory=dict)

    @classmethod
    def from_needs(cls, needs: Mapping[str, Need]) -> _Index:
        verifiers: dict[str, dict[str, list[str]]] = defaultdict(
            lambda: {f"{link}_back": [] for link in VERIFIES_LINKS}
        )
        for need in needs.values():
            for link in VERIFIES_LINKS:
                for target in link_targets(need, link):
                    verifiers[target][f"{link}_back"].append(str(need["id"]))
        index = cls()
        for need in needs.values():
            kind = need["type"]
            if kind in ("comp_req", "feat_req"):
                need = _Verified(need, verifiers[str(need["id"])])
            elif kind == "document":
                index.documents.append(need)
            if need.get("post_template") == "platform_verification_report":
                index.platform_reports.append(need)
            link, targets = {
                "comp_req": ("satisfied_by", index.comp_reqs_by_component),
                "feat_req": ("satisfied_by", index.feat_reqs_by_feature),
                "comp": ("belongs_to", index.components_by_feature),
                "mod": ("includes", index.modules_by_component),
                "mod_ver_report": ("belongs_to", index.reports_by_module),
            }.get(kind, ("", {}))
            for target in dict.fromkeys(link_targets(need, link)):
                targets[target].append(need)
        return index


@dataclass(frozen=True)
class ReportScope:
    """A ``report_version`` (``None``: unscoped) and the reports' rules for it.

    ``req_in_version`` and ``any_req_in_version`` are the package's
    ``req_in_report_version`` and ``any_req_in_report_version``.
    """

    version: str | None
    req_in_version: Callable[[Any, str | None], bool]
    any_req_in_version: Callable[[Any, str | None], bool]

    def has_any(self, reqs: list[Need]) -> bool:
        return self.any_req_in_version(reqs, self.version)


def _same_version(value: Any, version: str) -> bool:
    try:
        return parse_version(str(value or "")) == parse_version(version)
    except ValueError:
        return False


def pick_report(
    reports: Sequence[Need],
    matches: Callable[[Need], bool],
    owner: str,
    wanted: str,
    warnings: list[str],
) -> Need | None:
    """The one report of ``owner`` that ``matches``, or ``None``.

    Used for the platform verification report (by ``report_version``) and for
    each module's verification report (by ``applies_to_module_version``).
    With no or several matches the name is not linked; if ``owner`` has
    reports at all, a message for the build log naming the candidates is
    added to ``warnings``.
    """
    matching = [r for r in reports if matches(r)]
    if len(matching) == 1:
        return matching[0]
    if reports:
        ids = ", ".join(sorted(str(r["id"]) for r in matching or reports))
        problem = "several reports" if matching else "no report"
        warnings.append(f"{owner}: {problem} for {wanted} ({ids}), not linked")
    return None


@dataclass
class Overview:
    rows: list[FeatureRow]
    # the platform verification report for the report_version, if exactly one
    report: Need | None
    warnings: list[str]


def _count(
    status: dict[str, Status],
    coverage: dict[str, Coverage],
    reqs: list[Need],
    owner_id: str,
    category: str,
    scope: ReportScope,
) -> None:
    """Add the requirements of one owner, counted like the report charts."""
    for safety in SAFETY_CLASSES:
        args = (reqs, owner_id, category, scope.version, scope.req_in_version, safety)
        status[safety].add(count_status_filtered(*args))
        coverage[safety].add(count_coverage_filtered(*args))


def _add_component(
    row: FeatureRow,
    index: _Index,
    component: Need,
    scope: ReportScope,
    summary: Mapping[str, Any],
    workproducts: Sequence[str],
) -> None:
    """Add one component, counted like its section in the module report."""
    component_id = str(component["id"])
    row.components += 1
    for module in index.modules_by_component[component_id]:
        module_id = str(module["id"])
        row.modules[module_id] = (
            str(module["title"]),
            str(module.get("maturity") or EMPTY),
            index.module_reports.get(module_id),
        )
    _count(
        row.comp_status,
        row.comp_coverage,
        index.comp_reqs_by_component[component_id],
        component_id,
        "requirements",
        scope,
    )
    row.lines.add(summary.get("lines", {}))
    row.branches.add(summary.get("branches", {}))
    # Same slug as module_verification_report.need for documents without owner.
    slug = str(component["title"]).replace("_", "").replace(" ", "").lower()
    for wp_id in workproducts:
        matching_documents = [
            doc
            for doc in index.documents
            if workproduct_document_matches(doc, wp_id, component_id, slug)
        ]

        if not matching_documents:
            row.workproducts_missing += 1
        elif any(doc.get("status") == "valid" for doc in matching_documents):
            row.workproducts_valid += 1
        elif any(doc.get("status") == "draft" for doc in matching_documents):
            row.workproducts_draft += 1
        else:
            row.workproducts_invalid += 1


def collect_feature_rows(
    needs: Mapping[str, Need],
    coverage: Mapping[str, Mapping[str, Any]],
    workproducts: Sequence[str],
    scope: ReportScope,
) -> Overview:
    """Summarise every Feature with a requirement in ``scope`` (all if unscoped).

    The platform report is linked if exactly one has the scope's version as its
    ``report_version``; a module report if exactly one of the module has it as
    ``applies_to_module_version`` (any version if unscoped).
    """
    version = scope.version
    index = _Index.from_needs(needs)
    warnings: list[str] = []
    report = pick_report(
        index.platform_reports,
        # The Feature anchors only exist in a report with the same scope.
        lambda r: (
            _same_version(r.get("report_version"), version)
            if version
            else not r.get("report_version")
        ),
        "platform verification report",
        f"report_version {version or '(none)'}",
        warnings,
    )
    for module_id, reports in sorted(index.reports_by_module.items()):
        index.module_reports[module_id] = pick_report(
            reports,
            lambda r: (
                not version
                or _same_version(r.get("applies_to_module_version"), version)
            ),
            module_id,
            f"applies_to_module_version {version}" if version else "any version",
            warnings,
        )

    rows: list[FeatureRow] = []
    for feature in needs.values():
        feature_id = str(feature["id"])
        feat_reqs = index.feat_reqs_by_feature[feature_id]
        if feature["type"] != "feat" or not scope.has_any(feat_reqs):
            continue
        row = FeatureRow(title=str(feature["title"]))
        _count(
            row.feat_status,
            row.feat_coverage,
            feat_reqs,
            feature_id,
            "feature_requirements",
            scope,
        )
        components = {str(c["id"]): c for c in index.components_by_feature[feature_id]}
        for component_id, component in components.items():
            if scope.has_any(index.comp_reqs_by_component[component_id]):
                _add_component(
                    row,
                    index,
                    component,
                    scope,
                    coverage.get(component_id, {}),
                    workproducts,
                )
        rows.append(row)
    return Overview(sorted(rows, key=lambda r: r.title.lower()), report, warnings)


def _percent(part: float, total: int) -> str:
    return f"{round(100 * part / total)}%" if total else EMPTY


def _bar(segments: Sequence[tuple[int, str, str]], caption: str) -> str | None:
    """HTML of a 100 % bar in the report colours, with a caption below."""
    shown = [s for s in segments if s[0]]
    total = sum(value for value, _, _ in shown)
    if not total:
        return None
    parts = "".join(
        f'<span style="width:{100 * value / total:.2f}%;background:{color}"'
        f' title="{html.escape(label)}: {value}"></span>'
        for value, color, label in shown
    )
    return (
        f'<div class="score-vo-bar">{parts}</div>'
        f'<div class="score-vo-caption">{html.escape(caption)}</div>'
    )


def _dot(text: str, color: str) -> str:
    return (
        f'<span class="score-vo-dot" style="background:{color}"></span>'
        f"{html.escape(text)}"
    )


def _status_bar(status: dict[str, Status]) -> str | None:
    """Render ASIL B above QM using the shared report status colours."""
    asil = status["ASIL_B"]
    qm = status["QM"]

    asil_bar = _bar(
        [
            (asil.valid_inspected, GREEN, "valid_inspected"),
            (asil.valid, YELLOW, "valid"),
            (asil.invalid, RED, "invalid"),
        ],
        (
            f"ASIL B: {_percent(asil.valid, asil.total)} valid, "
            f"{_percent(asil.valid_inspected, asil.total)} inspected, "
            f"{_percent(asil.invalid, asil.total)} invalid"
        ),
    )

    qm_valid = qm.valid + qm.valid_inspected
    qm_bar = _bar(
        [
            (qm_valid, GREEN, "valid"),
            (qm.invalid, RED, "invalid"),
        ],
        (
            f"QM: {_percent(qm_valid, qm.total)} valid, "
            f"{_percent(qm.invalid, qm.total)} invalid"
        ),
    )

    if asil_bar is None and qm_bar is None:
        return None

    return f'<div class="score-vo-safety-status">{asil_bar or ""}{qm_bar or ""}</div>'


def _test_coverage_bar(coverage: dict[str, Coverage]) -> str | None:
    """Render separate test coverage bars for ASIL B and QM."""

    bars = []

    for safety, label in (("ASIL_B", "ASIL B"), ("QM", "QM")):
        values = coverage[safety]

        bar = _bar(
            [
                (values.fully, GREEN, "fully covered"),
                (values.partially, ORANGE, "partially covered"),
                (values.not_covered, RED, "not covered"),
            ],
            (
                f"{label}: "
                f"{_percent(values.fully, values.total)} fully, "
                f"{_percent(values.partially, values.total)} partially, "
                f"{_percent(values.not_covered, values.total)} not covered"
            ),
        )

        if bar is not None:
            bars.append(bar)

    if not bars:
        return None

    return '<div class="score-vo-safety-coverage">' + "".join(bars) + "</div>"


def _measured_dot(measured: Measured) -> str | None:
    if not measured.total:
        return None
    percent = 100 * measured.covered / measured.total
    color = next(c for limit, c in COVERAGE_BANDS if percent >= limit)
    return _dot(f"{round(percent)}%", color)


def _workproduct_bar(row: FeatureRow) -> str | None:
    """Render work-product status distribution as a proportional bar."""

    valid = row.workproducts_valid
    draft = row.workproducts_draft
    invalid = row.workproducts_invalid
    missing = row.workproducts_missing

    total = valid + draft + invalid + missing

    if total == 0:
        return None

    return _bar(
        [
            (valid, GREEN, "valid"),
            (draft, YELLOW, "draft"),
            (invalid, ORANGE, "invalid"),
            (missing, RED, "missing"),
        ],
        (
            f"{_percent(valid, total)} valid, "
            f"{_percent(draft, total)} draft, "
            f"{_percent(invalid, total)} invalid, "
            f"{_percent(missing, total)} missing"
        ),
    )


def _rst(text: str) -> str:
    """Escape text for an RST paragraph or a role's title."""
    for char in "\\`*_|<>":
        text = text.replace(char, f"\\{char}")
    return text


def feature_anchor(title: str) -> str:
    """The label of a Feature's section in platform_verification_report.need."""
    return "feat-" + title.replace("_", "-").replace(" ", "-").lower()


def _report_link(title: str, report: Need | None, anchor: str = "") -> str:
    if report is None:
        return _rst(title)
    if report.get("is_external"):
        url = str(report.get("external_url") or "")
        if not url:
            return _rst(title)
        if anchor:
            url = f"{url.split('#', 1)[0]}#{nodes.make_id(anchor)}"
        return f"`{_rst(title)} <{url}>`__"
    if anchor:
        return f":ref:`{_rst(title)} <{anchor}>`"
    return f":doc:`{_rst(title)} </{report['docname']}>`"


def _text_cells(row: FeatureRow, feature: str, total: bool = False) -> list[str]:
    modules = "\n\n".join(
        f"{_report_link(title, report)} ({_rst(maturity)})"
        for title, maturity, report in sorted(
            row.modules.values(), key=lambda m: (m[0], m[1])
        )
    )
    return [
        feature,
        # Every module is already listed in the rows above the total.
        "" if total else modules or EMPTY,
    ]


def _html_cells(row: FeatureRow) -> list[str | None]:
    return [
        _status_bar(row.feat_status),
        _test_coverage_bar(row.feat_coverage),
        _status_bar(row.comp_status),
        _test_coverage_bar(row.comp_coverage),
        _measured_dot(row.lines),
        _measured_dot(row.branches),
        _workproduct_bar(row),
    ]


def _cell_lines(content: str | None, first: bool) -> list[str]:
    """One list-table cell; ``None`` is an empty figure, ``<`` starts HTML."""
    bullet = "   * - " if first else "     - "
    if content is None or not content.startswith("<"):
        text = EMPTY if content is None else content
        parts = text.split("\n")
        return [
            f"{bullet}{parts[0]}".rstrip(),
            *(f"       {part}" if part else "" for part in parts[1:]),
        ]
    return [f"{bullet}.. raw:: html", "", f"          {content}"]


def render_overview(overview: Overview) -> str:
    """The overview as one ``list-table``; the template styles it."""
    table_rows: list[list[str | None]] = [list(HEADERS)]
    total = FeatureRow(title="All features")
    for row in overview.rows:
        total += row
        feature = _report_link(row.title, overview.report, feature_anchor(row.title))
        table_rows.append([*_text_cells(row, feature), *_html_cells(row)])
    table_rows.append(
        [*_text_cells(total, f"**{total.title}**", total=True), *_html_cells(total)]
    )
    lines = [
        "",
        ".. list-table::",
        "   :header-rows: 1",
        "   :class: score-verification-overview",
        "",
    ]
    for cells in table_rows:
        for i, cell in enumerate(cells):
            lines += _cell_lines(cell, first=i == 0)
    return "\n".join(lines) + "\n"


def overview_table(
    needs: Mapping[str, Need],
    coverage: Mapping[str, Mapping[str, Any]],
    workproducts: Sequence[str],
    scope: ReportScope,
    docname: str | None,
) -> str:
    """The rendered overview; report selection problems go to the build log."""
    overview = collect_feature_rows(needs, coverage, workproducts, scope)
    # Not a warning: -W would fail every build on one module's report metadata.
    for warning in overview.warnings:
        logger.info(f"verification overview: {warning}", location=docname)
    return render_overview(overview)
