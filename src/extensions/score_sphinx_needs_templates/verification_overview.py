# *******************************************************************************
# Copyright (c) 2026 Contributors to the Eclipse Foundation
#
# See the NOTICE file(s) distributed with this work for additional
# information regarding copyright ownership.
#
# This program and the accompanying materials are made available under the
# terms of the Apache License 2.0 which is available at
# https://www.apache.org/licenses/LICENSE-2.0
#
# SPDX-License-Identifier: Apache-2.0
# *******************************************************************************
"""``score-verification-overview``: one summary row per Feature.

The table condenses the platform and module verification reports. Every Feature
with a requirement in the ``:report_version:`` scope (all requirements without
the option) gets a row with its own requirements and the components that
``belongs_to`` it, summed over all modules including them. Component
requirements are counted with the helpers behind the module verification report
charts, so the figures agree. The same ``:report_version:`` selects the
platform and module verification reports that Feature and module names link to.

Like ``score-coverage-report``, the directive leaves a placeholder that is
resolved once all Needs, including test backlinks, are available.
"""

from __future__ import annotations

import html
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, cast

from docutils import nodes
from docutils.parsers.rst import directives
from sphinx.application import Sphinx
from sphinx.environment import BuildEnvironment
from sphinx.util import logging
from sphinx.util.docutils import SphinxDirective
from sphinx_needs.data import SphinxNeedsData
from sphinx_needs.need_item import NeedItem

from src.extensions.score_coverage import (
    note_coverage_dependency,
    read_coverage_summaries,
)
from src.helper_lib.verification_metrics import (
    count_coverage_filtered,
    count_status_filtered,
)

logger = logging.getLogger(__name__)

# NeedItem is no Mapping, but the shared helpers only use ``need[...]``/``get``.
Need = Mapping[str, Any]

# Same list as ``component_workproducts`` in module_verification_report.need.
WORKPRODUCTS = (
    "wp__requirements_inspect",
    "wp__sw_arch_verification",
    "wp__sw_implementation_inspection",
    "wp__sw_component_dfa",
    "wp__sw_component_fmea",
)
SAFETY_CLASSES = ("ASIL_B", "QM")

# Colours of the report charts; coverage bands as in the coverage report.
GREEN, YELLOW, ORANGE, RED = "#37a12d", "#f5c518", "#f0a500", "#ca2828"
COVERAGE_BANDS = ((85, GREEN), (44, YELLOW), (0, RED))

HEADERS = (
    "Feature",
    "Involved modules (maturity)",
    "Components",
    "Feature requirement status",
    "Feature requirement test coverage",
    "Component requirement status",
    "Component requirement test coverage",
    "Line coverage",
    "Branch coverage",
    "Work products",
)

_STYLE = """<style>
table.score-verification-overview { font-size: 0.85em; }
table.score-verification-overview td { vertical-align: middle; min-width: 5em; }
table.score-verification-overview tbody tr:last-child {
    border-top: 2px solid var(--pst-color-border);
}
.score-vo-bar {
    display: flex; width: 100%; min-width: 7em; height: 0.8em;
    border-radius: 3px; overflow: hidden; background: #e0e0e0;
}
.score-vo-caption { font-size: 0.85em; white-space: nowrap; }
.score-vo-dot {
    display: inline-block; width: 0.8em; height: 0.8em; margin-right: 0.35em;
    border-radius: 50%; vertical-align: -0.05em;
}
</style>"""


@dataclass
class Status:
    """``valid`` and ``valid_inspected`` both count as valid.

    The overview does not split by safety class, so it cannot tell an
    inspected ASIL B Need from a QM one that is not inspected by design.
    """

    valid: int = 0
    invalid: int = 0

    @property
    def total(self) -> int:
        return self.valid + self.invalid

    def add(self, counts: Mapping[str, int]) -> None:
        self.valid += counts["valid"] + counts["valid_inspected"]
        self.invalid += counts["invalid"]

    def __iadd__(self, other: Status) -> Status:
        self.valid += other.valid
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

    def __iadd__(self, other: Coverage) -> Coverage:
        self.fully += other.fully
        self.partially += other.partially
        self.not_covered += other.not_covered
        return self


@dataclass
class Measured:
    """Covered and total lines or branches, summed over the measured components."""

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
    anchor: str
    # module ID -> (title, maturity, its module verification report if exactly one)
    modules: dict[str, tuple[str, str, Need | None]] = field(default_factory=dict)
    components: int = 0
    feat_status: Status = field(default_factory=Status)
    feat_coverage: Coverage = field(default_factory=Coverage)
    comp_status: Status = field(default_factory=Status)
    comp_coverage: Coverage = field(default_factory=Coverage)
    lines: Measured = field(default_factory=Measured)
    branches: Measured = field(default_factory=Measured)
    workproducts_found: int = 0
    workproducts_expected: int = 0

    def __iadd__(self, other: FeatureRow) -> FeatureRow:
        self.components += other.components
        self.feat_status += other.feat_status
        self.feat_coverage += other.feat_coverage
        self.comp_status += other.comp_status
        self.comp_coverage += other.comp_coverage
        self.lines += other.lines
        self.branches += other.branches
        self.workproducts_found += other.workproducts_found
        self.workproducts_expected += other.workproducts_expected
        return self


def _as_list(value: Any) -> list[str]:
    if not value:
        return []
    return [value] if isinstance(value, str) else [str(v) for v in value]


def _base(link: str) -> str:
    """Strip a link condition such as ``[version==1]``."""
    return link.split("[", 1)[0]


class _PlainLinks(Mapping[str, Any]):
    """A Need whose ``satisfied_by``/``belongs_to`` links carry no condition.

    The shared counting helpers compare these links with the plain component
    ID, so a ``comp__x[version==1]`` link would otherwise not count.
    """

    def __init__(self, need: Need) -> None:
        self._need = need

    def __getitem__(self, key: str) -> Any:
        value = self._need[key]
        if key in ("satisfied_by", "belongs_to"):
            return [_base(link) for link in _as_list(value)]
        return value

    def __iter__(self) -> Any:
        return iter(self._need)

    def __len__(self) -> int:
        return len(self._need)


def _workproduct_present(
    documents: Iterable[Need], wp_id: str, component: Need
) -> bool:
    """Mirror the document filter of the ``workproduct_rows`` helper."""
    slug = str(component["title"]).replace("_", "").replace(" ", "").lower()
    for doc in documents:
        if wp_id not in map(_base, _as_list(doc.get("realizes"))):
            continue
        owners = [_base(owner) for owner in _as_list(doc.get("belongs_to"))]
        if component["id"] in owners or (
            not owners and slug in str(doc["id"]).replace("_", "").lower()
        ):
            return True
    return False


def _tally(
    reqs: Iterable[Need], in_scope: Callable[[Need], bool]
) -> tuple[Status, Coverage]:
    """Status and test coverage of requirements in scope, over all safety classes."""
    status, coverage = Status(), Coverage()
    states = ("valid", "valid_inspected", "invalid")
    for req in reqs:
        if req.get("safety") not in SAFETY_CLASSES or not in_scope(req):
            continue
        state = req.get("status")
        if state not in states:
            continue
        status.add({s: int(s == state) for s in states})
        if req.get("fully_verifies_back"):
            coverage.fully += 1
        elif req.get("partially_verifies_back"):
            coverage.partially += 1
        else:
            coverage.not_covered += 1
    return status, coverage


def _by_target() -> dict[str, list[Need]]:
    return defaultdict(list)


@dataclass
class _Index:
    """The links the overview follows, resolved once for all Features.

    Every ``*_of`` maps a link target to the Needs pointing at it.
    """

    documents: list[Need] = field(default_factory=list)
    platform_reports: list[Need] = field(default_factory=list)
    reqs_of: dict[str, list[Need]] = field(default_factory=_by_target)
    feat_reqs_of: dict[str, list[Need]] = field(default_factory=_by_target)
    components_of: dict[str, list[Need]] = field(default_factory=_by_target)
    modules_of: dict[str, list[Need]] = field(default_factory=_by_target)
    reports_of: dict[str, list[Need]] = field(default_factory=_by_target)
    # module ID -> its report for the overview's report_version, if exactly one
    module_reports: dict[str, Need | None] = field(default_factory=dict)

    def add(self, need: Need) -> None:
        kind = need["type"]
        if kind == "comp_req":
            need = _PlainLinks(need)
        elif kind == "document":
            self.documents.append(need)
        if need.get("post_template") == "platform_verification_report":
            self.platform_reports.append(need)
        link, targets = {
            "comp_req": ("satisfied_by", self.reqs_of),
            "feat_req": ("satisfied_by", self.feat_reqs_of),
            "comp": ("belongs_to", self.components_of),
            "mod": ("includes", self.modules_of),
            "mod_ver_report": ("belongs_to", self.reports_of),
        }.get(kind, ("", {}))
        for target in dict.fromkeys(map(_base, _as_list(need.get(link)))):
            targets[target].append(need)


def _same_version(value: Any, version: str) -> bool:
    from . import parse_version

    try:
        return parse_version(str(value or "")) == parse_version(version)
    except ValueError:
        return False


def pick_report(
    reports: Sequence[Need],
    version_field: str,
    version: str | None,
    owner: str,
    warnings: list[str],
) -> Need | None:
    """The one report for ``version`` (any version if ``None``).

    Without exactly one match there is no link; if the owner has reports at
    all, a warning names the candidates.
    """
    matching = [
        r
        for r in reports
        if not version or _same_version(r.get(version_field), version)
    ]
    if len(matching) == 1:
        return matching[0]
    if reports:
        ids = ", ".join(sorted(str(r["id"]) for r in matching or reports))
        problem = "several reports" if matching else "no report"
        wanted = f"{version_field} {version}" if version else "any version"
        warnings.append(f"{owner}: {problem} for {wanted} ({ids}), not linked")
    return None


@dataclass
class Overview:
    rows: list[FeatureRow]
    # the platform verification report for the report_version, if exactly one
    report: Need | None
    warnings: list[str]


def _add_component(
    row: FeatureRow,
    index: _Index,
    component: Need,
    scope: str | None,
    summary: Mapping[str, Any],
) -> None:
    """Add one component, counted like its section in the module report."""
    from . import req_in_report_version

    component_id = str(component["id"])
    row.components += 1
    for module in index.modules_of[component_id]:
        module_id = str(module["id"])
        row.modules[module_id] = (
            str(module["title"]),
            str(module.get("maturity") or "—"),
            index.module_reports.get(module_id),
        )
    for safety in SAFETY_CLASSES:
        args = (
            index.reqs_of[component_id],
            component_id,
            "requirements",
            scope,
            req_in_report_version,
            safety,
        )
        row.comp_status.add(count_status_filtered(*args))
        counts = count_coverage_filtered(*args)
        row.comp_coverage += Coverage(
            counts["fully_covered"], counts["partially_covered"], counts["not_covered"]
        )
    row.lines.add(summary.get("lines", {}))
    row.branches.add(summary.get("branches", {}))
    row.workproducts_expected += len(WORKPRODUCTS)
    row.workproducts_found += sum(
        _workproduct_present(index.documents, wp, component) for wp in WORKPRODUCTS
    )


def collect_feature_rows(
    needs: Mapping[str, Need],
    coverage: Mapping[str, Mapping[str, Any]],
    scope: str | None,
) -> Overview:
    """Summarise every Feature with a requirement in ``scope`` (all if ``None``).

    Platform and module verification reports are linked if exactly one matches
    ``scope`` in its ``report_version`` or ``applies_to_module_version``.
    """
    # This module is imported by the package, so import its helpers at call time.
    from . import any_req_in_report_version, req_in_report_version

    index = _Index()
    for need in needs.values():
        index.add(need)
    warnings: list[str] = []
    report = pick_report(
        index.platform_reports,
        "report_version",
        scope,
        "platform verification report",
        warnings,
    )
    for module_id, reports in sorted(index.reports_of.items()):
        index.module_reports[module_id] = pick_report(
            reports, "applies_to_module_version", scope, module_id, warnings
        )

    rows: list[FeatureRow] = []
    for feature in needs.values():
        feature_id = str(feature["id"])
        feat_reqs = index.feat_reqs_of[feature_id]
        if feature["type"] != "feat" or not any_req_in_report_version(
            cast(list[NeedItem], feat_reqs), scope
        ):
            continue
        title = str(feature["title"])
        # Same label as the Feature section of platform_verification_report.need.
        anchor = nodes.make_id("feat-" + title.replace("_", "-").replace(" ", "-"))
        row = FeatureRow(title=title, anchor=anchor)
        row.feat_status, row.feat_coverage = _tally(
            feat_reqs, lambda r: req_in_report_version(cast(NeedItem, r), scope)
        )
        components = {str(c["id"]): c for c in index.components_of[feature_id]}
        for component_id, component in components.items():
            reqs = cast(list[NeedItem], index.reqs_of[component_id])
            if any_req_in_report_version(reqs, scope):
                _add_component(
                    row, index, component, scope, coverage.get(component_id, {})
                )
        rows.append(row)
    return Overview(sorted(rows, key=lambda r: r.title.lower()), report, warnings)


def _percent(part: int, total: int) -> str:
    return f"{round(100 * part / total)}%" if total else "—"


def _raw(markup: str) -> nodes.raw:
    return nodes.raw("", markup, format="html")


def _bar(segments: Sequence[tuple[int, str, str]], caption: str) -> nodes.Node:
    """A 100 % bar in the report colours, with a caption below."""
    shown = [s for s in segments if s[0]]
    total = sum(value for value, _, _ in shown)
    if not total:
        return nodes.Text("—")
    parts = "".join(
        f'<span style="width:{100 * value / total:.2f}%;background:{color}"'
        f' title="{html.escape(label)}: {value}"></span>'
        for value, color, label in shown
    )
    return _raw(
        f'<div class="score-vo-bar">{parts}</div>'
        f'<div class="score-vo-caption">{html.escape(caption)}</div>'
    )


def _dot(text: str, color: str) -> nodes.Node:
    return _raw(
        f'<span class="score-vo-dot" style="background:{color}"></span>'
        f"{html.escape(text)}"
    )


def _status_bar(status: Status) -> nodes.Node:
    return _bar(
        [(status.valid, GREEN, "valid"), (status.invalid, RED, "invalid")],
        f"{_percent(status.valid, status.total)} valid",
    )


def _test_coverage_bar(coverage: Coverage) -> nodes.Node:
    return _bar(
        [
            (coverage.fully, GREEN, "fully covered"),
            (coverage.partially, ORANGE, "partially covered"),
            (coverage.not_covered, RED, "not covered"),
        ],
        f"{_percent(coverage.fully, coverage.total)} fully, "
        f"{_percent(coverage.partially, coverage.total)} partly",
    )


def _measured_cell(measured: Measured) -> nodes.Node:
    if not measured.total:
        return nodes.Text("—")
    percent = 100 * measured.covered / measured.total
    color = next(c for limit, c in COVERAGE_BANDS if percent >= limit)
    return _dot(f"{round(percent)}%", color)


def _workproduct_cell(found: int, expected: int) -> nodes.Node:
    if not expected:
        return nodes.Text("—")
    color = GREEN if found == expected else (YELLOW if found else RED)
    return _dot(f"{found}/{expected}", color)


def _cells(
    row: FeatureRow,
    feature_cell: nodes.Node,
    module_link: Callable[[str, Need | None], nodes.Node],
) -> list[nodes.Node]:
    modules = nodes.inline()
    shown = sorted(row.modules.values(), key=lambda m: (m[0], m[1]))
    for i, (title, maturity, report) in enumerate(shown):
        if i:
            modules += nodes.Text(", ")
        modules += module_link(title, report)
        modules += nodes.Text(f" ({maturity})")
    return [
        feature_cell,
        modules if row.modules else nodes.Text("—"),
        nodes.Text(str(row.components)),
        _status_bar(row.feat_status),
        _test_coverage_bar(row.feat_coverage),
        _status_bar(row.comp_status),
        _test_coverage_bar(row.comp_coverage),
        _measured_cell(row.lines),
        _measured_cell(row.branches),
        _workproduct_cell(row.workproducts_found, row.workproducts_expected),
    ]


def _row(cells: Sequence[nodes.Node]) -> nodes.row:
    row = nodes.row()
    for cell in cells:
        entry = nodes.entry()
        entry += nodes.paragraph("", "", cell)
        row += entry
    return row


def _table(rows: Sequence[Sequence[nodes.Node]]) -> nodes.table:
    table = nodes.table(classes=["score-verification-overview"])
    group = nodes.tgroup(cols=len(HEADERS))
    table += group
    group.extend(nodes.colspec(colwidth=1) for _ in HEADERS)
    head = nodes.thead()
    head += _row([nodes.Text(h) for h in HEADERS])
    body = nodes.tbody()
    body.extend(_row(r) for r in rows)
    group += [head, body]
    return table


class VerificationOverview(nodes.General, nodes.Element):
    """Placeholder resolved once all Needs are collected."""


# Document metadata is purged and merged with its document, also in parallel reads.
_PAGE_MARKER = "score_verification_overview"


def _rewrite_overview_pages(app: Sphinx, env: BuildEnvironment) -> list[str]:
    """Write overview pages on every build; any document's Needs can change them."""
    del app
    return sorted(
        docname
        for docname, metadata in env.metadata.items()
        if metadata.get(_PAGE_MARKER)
    )


class VerificationOverviewDirective(SphinxDirective):
    """Show one summary row per Feature.

    ``:report_version:`` limits the requirements like the reports do and selects
    the platform and module verification reports to link to.
    """

    option_spec = {"report_version": directives.unchanged_required}

    def run(self) -> Sequence[nodes.Node]:
        from . import parse_version

        version = self.options.get("report_version")
        if version:
            try:
                parse_version(version)
            except ValueError:
                raise self.error(
                    f"Invalid :report_version: {version!r}, expected e.g. v1.0"
                ) from None
        note_coverage_dependency(self.env.app)
        self.env.metadata[self.env.docname][_PAGE_MARKER] = True
        node = VerificationOverview(report_version=version)
        self.set_source_info(node)
        return [node]


def _link(
    app: Sphinx, fromdocname: str, text: str, report: Need | None, anchor: str = ""
) -> nodes.Node:
    if report is None:
        return nodes.Text(text)
    if report.get("is_external"):
        url = str(report.get("external_url") or "")
        if not url:
            return nodes.Text(text)
        if anchor:
            url = f"{url.split('#', 1)[0]}#{anchor}"
        return nodes.reference("", text, refuri=url)
    uri = app.builder.get_relative_uri(fromdocname, str(report["docname"]))
    return nodes.reference(
        "", text, refuri=uri + (f"#{anchor}" if anchor else ""), internal=True
    )


def _process_overviews(app: Sphinx, doctree: nodes.document, docname: str) -> None:
    placeholders = list(doctree.findall(VerificationOverview))
    if not placeholders:
        return
    if app.builder.format != "html":
        for placeholder in placeholders:
            placeholder.replace_self([])
        return
    needs = cast(Mapping[str, Need], SphinxNeedsData(app.env).get_needs_view())
    coverage = read_coverage_summaries(app)
    for placeholder in placeholders:
        placeholder.replace_self(_overview(app, docname, placeholder, needs, coverage))


def _overview(
    app: Sphinx,
    docname: str,
    placeholder: VerificationOverview,
    needs: Mapping[str, Need],
    coverage: Mapping[str, Mapping[str, Any]],
) -> list[nodes.Node]:
    overview = collect_feature_rows(needs, coverage, placeholder.get("report_version"))
    # Not a warning: -W would fail every build on one module's report metadata.
    for warning in overview.warnings:
        logger.info(f"score-verification-overview: {warning}", location=placeholder)
    rows, report = overview.rows, overview.report
    total = FeatureRow(title="All features", anchor="")
    for row in rows:
        total += row
    table_rows = [
        _cells(
            row,
            _link(app, docname, row.title, report, row.anchor),
            lambda title, module_report: _link(app, docname, title, module_report),
        )
        for row in rows
    ]
    total_cells = _cells(
        total, nodes.strong(text=total.title), lambda title, _report: nodes.Text(title)
    )
    # Every module is already listed in the rows above.
    total_cells[1] = nodes.Text("")
    table_rows.append(total_cells)
    return [_raw(_STYLE), _table(table_rows)]


def setup(app: Sphinx) -> None:
    # Registers the coverage summary config the directive reads, even without data.
    app.setup_extension("score_coverage")
    app.add_node(VerificationOverview)
    app.add_directive("score-verification-overview", VerificationOverviewDirective)
    # After score_coverage and the report charts (600); Needs are final by then.
    app.connect("doctree-resolved", _process_overviews, priority=650)
    app.connect("env-get-updated", _rewrite_overview_pages)
