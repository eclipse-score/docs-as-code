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
import html
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

from sphinx.application import Sphinx
from sphinx.environment import BuildEnvironment
from sphinx_needs.config import NeedsSphinxConfig
from sphinx_needs.data import NeedsMutable, SphinxNeedsData
from sphinx_needs.directives import need as need_directive
from sphinx_needs.exceptions import NeedsInvalidFilter
from sphinx_needs.filter_common import quiet_filters
from sphinx_needs.need_item import NeedItem

from score_coverage import read_coverage_summaries
from score_mounts import get_document_bundle
from score_sphinx_needs_templates import (
    module_report,
    report_charts,
    requirements_traceability,
    verification_overview,
)
from score_sphinx_needs_templates.module_report import ModuleReport, ReportComponent
from score_sphinx_needs_templates.requirements_statistics import (
    Group,
    Need,
    RequirementStatistics,
)
from src.helper_lib import base_need_id, config_setdefault
from src.helper_lib.verification_metrics import parse_version

_application: Sphinx | None = None
_build_environment: BuildEnvironment | None = None

# Post-templates containing this marker need a second read after parallel Need
# collection has been merged.
_RENDER_AFTER_NEEDS_COLLECTION_MARKER = "score: render-after-needs-collection"

# All Needs as the templates see them during that second read, see
# ``_extended_needs``. Empty outside of it.
_needs_for_reread: dict[str, NeedItem] = {}


def _find_need(needs: Mapping[str, NeedItem], need_id: str) -> NeedItem | None:
    """Find a Need by its address, tolerating version-qualified collection keys."""
    base_id = base_need_id(need_id)
    for candidate_id in (need_id, base_id):
        candidate = needs.get(candidate_id)
        if candidate is not None:
            return candidate

    # Some imported collections use a qualified dictionary key even though the
    # NeedItem itself keeps the canonical, unqualified ID.
    for candidate_id, candidate in needs.items():
        if base_need_id(candidate_id) == base_id or candidate["id"] == base_id:
            return candidate
    return None


def _get_available_needs() -> Mapping[str, NeedItem]:
    """Return the Needs a template can query in the current build phase."""
    if _needs_for_reread:
        return _needs_for_reread
    if _build_environment is None:
        # The render helpers are registered before ``builder-inited`` captures
        # the environment. There is no Need collection to query before then.
        return {}

    needs_data = SphinxNeedsData(_build_environment)
    # ``get_needs_mutable()`` raises once the Needs are frozen, which is the
    # case in the write phase (e.g. ``doctree-resolved`` handlers). Calling
    # ``get_needs_view()`` earlier would freeze them prematurely.
    return (
        needs_data.get_needs_view()
        if needs_data.needs_is_post_processed
        else needs_data.get_needs_mutable()
    )


def _needs_template_folder() -> Path:
    """Locate the shared ``.need`` template directory for Sphinx-Needs."""
    template_folder = Path(__file__).parents[2] / "needs_templates"
    if not template_folder.is_dir():
        raise FileNotFoundError(
            f"Sphinx-Needs template folder does not exist: {template_folder}"
        )
    return template_folder


class _StableReprHelper:
    """Give a template helper a repr that is the same in every build.

    The repr is the qualified class name, the same text that Sphinx uses to
    hash a plain function.
    """

    def __repr__(self) -> str:
        # Why: Sphinx hashes ``needs_render_context`` with ``str(value)`` to
        # decide if the HTML pages are out of date. The default repr holds a
        # memory address, so the hash changes on each run and Sphinx writes
        # all pages again.
        cls = type(self)
        return f"{cls.__module__}.{cls.__qualname__}"


class _LinkedNeeds(_StableReprHelper):
    """Provide link traversal to Need templates as a pickleable callable.

    Calling the object with a Need ID and a link field returns the target
    ``NeedItem`` objects in the order declared by the source Need. Backlink
    fields ending in ``_back`` are also supported. This lets a template derive
    sections from the Need graph instead of embedding IDs.

    The object is deliberately a top-level class instance because Sphinx puts
    the render context into its parallel-reader configuration. A plain
    function would make that configuration unpickleable. The build environment
    is kept process-local and captured once Sphinx has created ``app.env``.
    """

    @staticmethod
    def _resolve_backlinks(
        needs: Mapping[str, NeedItem],
        source: NeedItem | None,
        need_id: str,
        link_type: str,
    ) -> list[NeedItem]:
        """Merge indexed backlinks with links found in the live Need fields."""
        linked: list[NeedItem] = []
        linked_ids: set[str] = set()
        if source is not None:
            # Prefer Sphinx-Needs' backlink index when the source Need is
            # present. Keep these results first, but do not assume that a
            # non-empty index is complete: links injected later in the build
            # may only be visible on the outgoing Need fields.
            for link in source.get_backlinks(link_type, as_str=False):
                target = _find_need(needs, link.to_link_string())
                if target is not None and target["id"] not in linked_ids:
                    linked.append(target)
                    linked_ids.add(target["id"])

        # During a post-template reread, Sphinx-Needs may not have rebuilt
        # backlink caches yet. The current Need may also be temporarily absent
        # from the live environment while its document is reread. Derive the
        # reverse relation from outgoing links in all cases and merge it with
        # the indexed results above. This catches new links while preserving
        # the index order and avoids duplicate Needs.
        source_id = base_need_id(need_id)
        for candidate in needs.values():
            points_to_source = any(
                base_need_id(link.to_link_string()) == source_id
                for link in candidate.get_links(link_type, as_str=False)
            )
            if points_to_source and candidate["id"] not in linked_ids:
                linked.append(candidate)
                linked_ids.add(candidate["id"])
        return linked

    def __call__(self, need_id: str, link_name: str) -> list[NeedItem]:
        needs = _get_available_needs()
        if not needs:
            return []

        source = _find_need(needs, need_id)
        if link_name.endswith("_back"):
            # A ``*_back`` name asks for the reverse of an ordinary outgoing
            # link. Strip the suffix because Sphinx-Needs stores backlinks
            # under the original link type.
            link_type = link_name.removesuffix("_back")
            return self._resolve_backlinks(needs, source, need_id, link_type)
        else:
            if source is None:
                return []
            # For an ordinary link name, Sphinx-Needs already stores the
            # outgoing links on the source Need. Resolve those links against
            # the combined live-and-snapshot collection below.
            links = source.get_links(link_name, as_str=False)

        linked: list[NeedItem] = []
        for link in links:
            target = _find_need(needs, link.to_link_string())
            if target is not None:
                linked.append(target)
        return linked


_linked_needs_callable = _LinkedNeeds()


class _NeedsOfType(_StableReprHelper):
    """Provide all Needs of a given type to graph-driven templates."""

    def __call__(self, need_type: str) -> list[NeedItem]:
        return [
            need
            for need in _get_available_needs().values()
            if need["type"] == need_type
        ]


_needs_of_type_callable = _NeedsOfType()


class _DocumentBazelModule(_StableReprHelper):
    """Provide the Bazel module of the bundle that supplied a document.

    A template cannot read ``bazel_module`` from its own Need: Sphinx-Needs
    renders a ``post_template`` while it creates the Need, and the field is
    only assigned once all documents have been collected. Document ownership
    is known by the time marked templates are rendered again, so they ask for
    it by document name instead.
    """

    def __call__(self, docname: str | None) -> str:
        if _application is None or docname is None:
            return ""
        owner = get_document_bundle(_application, docname)
        return owner.bazel_module if owner else ""


_document_bazel_module_callable = _DocumentBazelModule()


# Keep private alias for backwards compatibility with internal code
_parse_version = parse_version


class RequirementInReportVersion(_StableReprHelper):
    """Decide whether a requirement Need belongs to a ``report_version`` scope.

    ``feat_req`` (and ``stkh_req``) carry ``valid_from`` directly. ``comp_req``
    has no ``valid_from`` of its own, so its scope is inherited from the
    ``feat_req`` Need(s) it is ``derived_from``. A requirement without a
    resolvable ``valid_from`` (directly or through ``derived_from``) is
    excluded whenever a ``report_version`` scope is active, matching the rule
    that only requirements with ``valid_from`` set are considered relevant for
    a given release.

    Calling with an empty/``None`` ``report_version`` always returns ``True``,
    which keeps unscoped reports (e.g. "latest") showing every requirement as
    before.

    Public API for use by other extensions that need version-scoped filtering.
    """

    def __call__(self, need: NeedItem, report_version: str | None) -> bool:
        if not report_version:
            return True

        valid_from = need.get("valid_from")
        if valid_from:
            try:
                return _parse_version(valid_from) <= _parse_version(report_version)
            except ValueError:
                return False

        linked_feat_reqs = _linked_needs_callable(need["id"], "derived_from")
        return any(self(feat_req, report_version) for feat_req in linked_feat_reqs)


# Public instance for direct import
req_in_report_version = RequirementInReportVersion()

# Private alias for backwards compatibility with internal code
_req_in_report_version_callable = req_in_report_version


class AnyRequirementInReportVersion(_StableReprHelper):
    """Decide whether a Feature/Component has any requirement in scope.

    Used to drop an entire Feature/Component section from the report when
    ``report_version`` is set and none of its requirements qualify, instead of
    rendering an empty section. An empty/``None`` ``report_version`` always
    returns ``True`` (unscoped reports keep every Feature/Component, even
    ones without any requirement at all, as before).

    Public API for use by other extensions that need version-scoped filtering.
    """

    def __call__(self, reqs: list[NeedItem], report_version: str | None) -> bool:
        if not report_version:
            return True
        return any(_req_in_report_version_callable(req, report_version) for req in reqs)


# Public instance for direct import
any_req_in_report_version = AnyRequirementInReportVersion()

# Private alias for backwards compatibility with Jinja context
_any_req_in_report_version_callable = any_req_in_report_version


def _module_report(report_id: str, version: str | None = None) -> ModuleReport:
    """Select the content of a module verification report.

    The module is the report's ``belongs_to`` target. A ``document`` may also
    belong to a Component or Feature, so only a ``mod`` counts; without one the
    module ID is recovered from ``doc__<module>_verification_report``.

    The components are those the module ``includes``. With a version, only
    requirements in its scope are listed and a component without any is left
    out. Architecture elements have no version scope. The feature requirements
    come from the features the report ``covers``.

    The version is the ``applies_to_module_version`` of the collected report
    Need, which includes a version that ``needextend`` sets. Without one the
    report is not limited to a version. When a page is read for the first time,
    its report Need is not collected yet, so that read gives an unlimited
    report; the HTML build reads report pages again once all Needs are
    collected (see ``_reread_post_template_pages``).

    Templates may still pass the version, as second argument or as
    ``version=``. It is ignored, so that such templates keep working.
    """
    del version
    report = _find_need(_get_available_needs(), report_id)
    if report is not None:
        report_version = report.get("applies_to_module_version") or None
    else:
        report_version = None
    module_ids = [
        need["id"]
        for need in _linked_needs_callable(report_id, "belongs_to")
        if need["type"] == "mod"
    ]
    if module_ids:
        module_id = module_ids[0]
    else:
        name = report_id.replace("doc__", "").replace("_verification_report", "")
        module_id = f"mod__{name}"

    # A module may list a component more than once.
    included = {
        need["id"]: need for need in _linked_needs_callable(module_id, "includes")
    }
    components: list[ReportComponent] = []
    for component_id, component in included.items():
        requirements = [
            need
            for need in _linked_needs_callable(component_id, "satisfied_by_back")
            if need["type"] == "comp_req"
        ]
        if not any_req_in_report_version(requirements, report_version):
            continue
        elements = _linked_needs_callable(component_id, "belongs_to_back")
        components.append(
            ReportComponent(
                component,
                [n for n in requirements if req_in_report_version(n, report_version)],
                [n for n in elements if n["type"] in module_report.ARCHITECTURE_TYPES],
            )
        )

    features = [
        need["id"]
        for need in _linked_needs_callable(report_id, "covers")
        if need["type"] == "feat"
    ]
    # A requirement can belong to more than one covered feature.
    feature_requirements = {
        need["id"]: need
        for feature_id in features
        for need in _linked_needs_callable(feature_id, "satisfied_by_back")
        if need["type"] == "feat_req" and req_in_report_version(need, report_version)
    }
    return ModuleReport(
        module_id, report_version, components, list(feature_requirements.values())
    )


class _ModuleReport(_StableReprHelper):
    """Give ``_module_report`` to the Need templates as a callable."""

    def __call__(self, report_id: str, version: str | None = None) -> ModuleReport:
        return _module_report(report_id, version)


_module_report_callable = _ModuleReport()


def _requirements_statistics(report: ModuleReport) -> RequirementStatistics:
    """Return the requirements statistics of a module report."""
    groups = [
        Group(
            "features",
            "Feature requirements",
            cast(list[Need], report.feature_requirements),
            is_feature=True,
        ),
        *(
            Group(
                component.need["id"],
                component.need["title"],
                cast(list[Need], component.requirements),
            )
            for component in report.components
        ),
    ]
    needs = cast(Mapping[str, Need], _get_available_needs())
    return RequirementStatistics.build(groups, needs.values())


class _RequirementsStatistics(_StableReprHelper):
    """Give ``_requirements_statistics`` to the Need templates as a callable."""

    def __call__(self, report: ModuleReport) -> RequirementStatistics:
        return _requirements_statistics(report)


_requirements_statistics_callable = _RequirementsStatistics()


def _statistics_of_report(report_id: str) -> RequirementStatistics | None:
    """Return the statistics of a report, or None if the ID is not a report."""
    report = _find_need(_get_available_needs(), report_id)
    if report is None or (
        report["type"] != "mod_ver_report"
        and report.get("post_template") != "module_verification_report"
    ):
        return None
    return _requirements_statistics(_module_report(report["id"]))


class _ReferencedIds(_StableReprHelper):
    """Collect the IDs that in-scope lower-level requirements point at.

    Reference coverage asks the reverse question ("is this requirement
    referenced?"), but answering it per requirement means rescanning the Need
    graph for every row. Walking the lower requirements once and following
    their cheap outgoing link instead turns that into a single pass.

    Returned as a sorted list because the result travels back through the
    template; ``split_by_reference`` turns it into a set again for lookups.
    """

    def __call__(
        self, lower_type: str, link_name: str, report_version: str | None
    ) -> list[str]:
        referenced: set[str] = set()
        for lower in _needs_of_type_callable(lower_type):
            if not _req_in_report_version_callable(lower, report_version):
                continue
            for upper in _linked_needs_callable(lower["id"], link_name):
                referenced.add(upper["id"])
        return sorted(referenced)


_referenced_ids_callable = _ReferencedIds()


class _SplitByReference(_StableReprHelper):
    """Partition requirement IDs into referenced and unreferenced ones.

    Doing this in Python keeps the membership tests out of the template: every
    ``in`` test evaluated by MiniJinja crosses the Rust/Python boundary, which
    costs far more than the lookup itself.
    """

    def __call__(self, ids: list[str], referenced: list[str]) -> dict[str, list[str]]:
        index = set(referenced)
        return {
            "referenced": [need_id for need_id in ids if need_id in index],
            "missing": [need_id for need_id in ids if need_id not in index],
        }


_split_by_reference_callable = _SplitByReference()


class _IdFilterList(_StableReprHelper):
    """Render Need IDs as a quoted list for an ``id in`` filter.

    A test ID contains the test name, which can contain ``"``, ``\\`` or a
    line break, so the IDs are escaped.
    """

    def __call__(self, ids: list[str]) -> str:
        # A JSON list of strings is also a Python list. Python reads a JSON
        # surrogate pair as two characters, so ``ensure_ascii`` is off.
        # ``str.splitlines()`` splits at these characters, but JSON does not escape them.
        line_breaks = {0x85: "\\x85", 0x2028: "\\u2028", 0x2029: "\\u2029"}
        return json.dumps(list(ids), ensure_ascii=False).translate(line_breaks)


_id_filter_list_callable = _IdFilterList()


# (heading, ((colour, label, explanation), ...)); colours match _SafetyChartRow.
_LEGEND_GROUPS = (
    (
        "Status ASIL B",
        (
            ("#37a12d", "valid_inspected", "agreed and formally inspected"),
            ("#f5c518", "valid", "agreed, formal inspection still outstanding"),
            ("#ca2828", "invalid", "not agreed; metamodel checks are skipped"),
        ),
    ),
    (
        "Status QM",
        (
            (
                "#37a12d",
                "valid",
                "agreed; QM needs are not formally inspected, so this is their "
                "final state (valid_inspected counts here too)",
            ),
            ("#ca2828", "invalid", "not agreed; metamodel checks are skipped"),
        ),
    ),
    (
        "Test coverage",
        (
            ("#37a12d", "fully", "at least one test fully verifies the need"),
            ("#f0a500", "partially", "only partially verifying tests"),
            ("#ca2828", "not covered", "no verifying test at all"),
        ),
    ),
)
_REFERENCE_LEGEND_GROUP = (
    "Reference coverage",
    (
        (
            "#37a12d",
            "referenced",
            "a requirement one level down derives from it",
        ),
        ("#ca2828", "not referenced", "nothing on the level below derives from it"),
    ),
)


class _ChartLegend(_StableReprHelper):
    """Render the one-line colour legend shown above each pair of charts.

    The legend stays a single line even though it is repeated for every
    Component or Feature; the explanation of every colour is its tooltip and,
    for keyboard and screen reader users, a collapsed ``<details>`` below it.
    """

    def __call__(self, with_reference: bool = False) -> str:
        groups = (
            (*_LEGEND_GROUPS, _REFERENCE_LEGEND_GROUP)
            if with_reference
            else _LEGEND_GROUPS
        )
        spans = "".join(
            '<span class="chart-legend-group">'
            f'<span class="chart-legend-head">{html.escape(heading)}</span>'
            + "".join(
                f'<span title="{html.escape(explanation)}">'
                f'<span class="chart-legend-dot" style="background: {color};">'
                f"</span>{html.escape(label)}</span>"
                for color, label, explanation in items
            )
            + "</span>"
            for heading, items in groups
        )
        explanations = "".join(
            f'<p><span class="chart-legend-head">{html.escape(heading)}</span><br>'
            + "<br>".join(
                f'<span class="chart-legend-dot" style="background: {color};"></span>'
                f"<code>{html.escape(label)}</code> — {html.escape(explanation)}"
                for color, label, explanation in items
            )
            + "</p>"
            for heading, items in groups
        )
        return (
            f'\n.. raw:: html\n\n   <div class="chart-legend">{spans}</div>'
            '<details class="chart-legend-details"><summary>What the colours mean'
            f"</summary>{explanations}</details>\n"
        )


_chart_legend_callable = _ChartLegend()


class _WorkproductRows(_StableReprHelper):
    """Render work-product rows for a six-space indented ``list-table``.

    Each row links the work product, its kind, the realising document and its
    status. Both document cells are needtables over the same filter, differing
    only in ``:columns:``, so a missing document renders as an empty cell.

    ``module_report.workproduct_filter`` selects the documents; the same rule
    in Python is ``verification_metrics.workproduct_document_matches``.
    """

    def __call__(
        self, owner_id: str, owner_title: str, workproducts: list[list[str]]
    ) -> str:
        rows: list[str] = []
        for wp_id, kind in workproducts:
            doc_filter = module_report.workproduct_filter(owner_id, owner_title, wp_id)
            rows.append(
                "\n".join(
                    [
                        f"      * - :need:`{wp_id}`",
                        f"        - {kind}",
                        "        - .. needtable::",
                        f"             :filter: {doc_filter}",
                        "             :columns: id",
                        "             :style: table",
                        "        - .. needtable::",
                        f"             :filter: {doc_filter}",
                        "             :columns: status",
                        "             :style: table",
                    ]
                )
            )
        return "".join(f"\n{row}" for row in rows) + "\n"


_workproduct_rows_callable = _WorkproductRows()

# The work products checked per component, as ``[wp_id, label]`` pairs; used by
# module_verification_report.need and the verification overview.
COMPONENT_WORKPRODUCTS = [
    ["wp__requirements_inspect", "Requirements Inspection"],
    ["wp__sw_arch_verification", "Architecture Inspection"],
    ["wp__sw_implementation_inspection", "Implementation Inspection"],
    ["wp__sw_component_dfa", "DFA"],
    ["wp__sw_component_fmea", "FMEA"],
]


class _VerificationOverviewTable(_StableReprHelper):
    """``verification_overview_table(report_version, docname)`` for the template."""

    def __call__(self, report_version: str | None, docname: str | None) -> str:
        coverage = read_coverage_summaries(_application) if _application else {}
        # NeedItem is no Mapping, but the overview only uses ``need[...]``/``get``.
        needs = cast(Mapping[str, Mapping[str, Any]], _get_available_needs())
        scope = verification_overview.ReportScope(
            report_version or None, req_in_report_version, any_req_in_report_version
        )
        workproducts = [wp_id for wp_id, _ in COMPONENT_WORKPRODUCTS]
        return verification_overview.overview_table(
            needs, coverage, workproducts, scope, docname
        )


_verification_overview_table_callable = _VerificationOverviewTable()


class _SafetyChartRow(_StableReprHelper):
    """Render one bar chart restricted to a single safety class.

    Shared by the module and platform verification reports, so that QM and
    ASIL figures are never mixed in one chart. QM Needs are not formally
    inspected, so there ``valid`` already is the green "done" segment rather
    than the yellow "not inspected yet" one; a QM Need that is nevertheless
    ``valid_inspected`` counts as ``valid``, as in the metamodel graph checks.

    The status and test-coverage bars share one figure; ``with_reference``
    adds a third, reference-coverage bar. ``referenced`` and ``missing`` must
    already be partitioned over this safety class alone.

    ``count`` decides between bars and placeholder only; it is deliberately
    not shown, because it is resolved through the Need graph while the bars
    count through Sphinx-Needs filters, and the two can disagree on links
    carrying a ``[version==N]`` selector.

    With ``component`` and ``category`` the status and coverage bars are
    counted by the shared ``score_metrics`` filter functions instead of the
    inline ``base`` filters; ``version`` then scopes the requirements.

    ``indent`` nests the output, e.g. into a ``grid-item`` that puts the ASIL
    and QM charts side by side.

    This is a render helper instead of a Jinja macro because the MiniJinja
    environment has no template loader, so macros cannot be shared between
    templates.
    """

    def __call__(
        self,
        title: str,
        subject: str,
        base: str,
        safety: str,
        safety_label: str,
        count: int,
        with_reference: bool = False,
        referenced: list[str] | None = None,
        missing: list[str] | None = None,
        component: str | None = None,
        category: str | None = None,
        version: str | None = None,
        indent: int = 0,
    ) -> str:
        scope = f'{base} and safety == "{safety}"'
        # (segment label, status condition) per bar segment; green "done" first.
        statuses = (
            [
                ("valid", '(status == "valid" or status == "valid_inspected")'),
                ("invalid", 'status == "invalid"'),
            ]
            if safety == "QM"
            else [
                (state, f'status == "{state}"')
                for state in ("valid_inspected", "valid", "invalid")
            ]
        )
        status_colors = (
            "#37a12d, #ca2828" if safety == "QM" else "#37a12d, #f5c518, #ca2828"
        )
        # docutils normalises ``:class:`` values, so avoid underscores in them.
        safety_css = safety.lower().replace("_", "-")
        chart_prefix = f"{title} {subject}".strip()

        def rendered() -> str:
            return "".join(
                f"{' ' * indent}{line}\n" if line else "\n" for line in lines
            )

        lines = [
            "",
            f".. rubric:: {safety_label} — {subject}",
            f"   :class: safety-class-heading safety-{safety_css}",
            "",
        ]
        if count == 0:
            lines.extend(
                [
                    ".. raw:: html",
                    "",
                    f'   <div class="empty-chart">no {safety_label} {subject.lower()}</div>',
                ]
            )
            return rendered()

        lines.append(f".. score-report-bars:: {chart_prefix} ({safety_label})")

        def add_bar(name: str, bar: list[str]) -> None:
            lines.extend(["", f"   .. score-report-bar:: {name}"])
            lines.extend(f"      {line}".rstrip() for line in bar)

        def counted_by(func: str) -> list[str]:
            # sphinx-needs splits the call on its last ".", so encode the version.
            encoded_version = (version or "").replace(".", "_")
            return [
                f":filter-func: score_metrics.sphinx_filters.{func}"
                f"({component}, {category}, {encoded_version}, {safety})"
            ]

        add_bar(
            "Status",
            [
                f":labels: {', '.join(label for label, _ in statuses)}",
                f":colors: {status_colors}",
                *(
                    counted_by("get_component_status_metrics")
                    if component
                    else [
                        "",
                        *(f"{scope} and {condition}" for _, condition in statuses),
                    ]
                ),
            ],
        )
        add_bar(
            "Test Coverage",
            [
                ":labels: fully covered, partially covered, not covered",
                ":colors: #37a12d, #f0a500, #ca2828",
                *(
                    counted_by("get_component_coverage_metrics")
                    if component
                    else [
                        "",
                        f"{scope} and fully_verifies_back",
                        f"{scope} and partially_verifies_back and not fully_verifies_back",
                        f"{scope} and not fully_verifies_back and not partially_verifies_back",
                    ]
                ),
            ],
        )
        if with_reference:
            add_bar(
                "Reference Coverage",
                [
                    ":labels: referenced by lower, not referenced",
                    ":colors: #37a12d, #ca2828",
                    "",
                    f"id in {_id_filter_list_callable(referenced or [])}",
                    f"id in {_id_filter_list_callable(missing or [])}",
                ],
            )
        return rendered()


_safety_chart_row_callable = _SafetyChartRow()


def _post_templates_requiring_reread(app: Sphinx) -> set[str]:
    """Return post-template names opting into the post-merge rendering pass."""
    template_folder = _needs_template_folder()
    return {
        template.stem
        for template in template_folder.glob("*.need")
        if (
            _RENDER_AFTER_NEEDS_COLLECTION_MARKER
            in template.read_text(encoding="utf-8")
        )
    }


def _extended_needs(app: Sphinx, needs_data: SphinxNeedsData) -> dict[str, NeedItem]:
    """Copies of all Needs with every ``needextend`` applied.

    Sphinx-Needs applies ``needextend`` only after the post-templates are
    rendered, but the tables and charts of a report are filled after that. A
    template that selects its content from the original Needs would therefore
    miss links that the rest of the report knows.

    The originals stay unchanged, because Sphinx-Needs extends them itself later.
    The copies also keep the Needs of a page available while ``env.clear_doc()``
    removes the originals to reread that page.
    """
    needs = {
        need_id: need.copy() for need_id, need in needs_data.get_needs_mutable().items()
    }
    # Problems are reported when Sphinx-Needs extends the originals.
    try:
        with quiet_filters():
            # Looked up in the module that Sphinx-Needs calls it from, because
            # ``score_metamodel`` replaces it there with its own version.
            need_directive.extend_needs_data(  # pyright: ignore[reportPrivateImportUsage]
                NeedsMutable(needs),
                needs_data.get_or_create_extends(),
                NeedsSphinxConfig(app.config),
                schema=needs_data.get_schema(),
            )
    except NeedsInvalidFilter:
        # A ``:strict:`` needextend whose ID matches no Need. Sphinx-Needs raises
        # the same error when it extends the originals and stops the build there.
        # Until then the reports are rendered from partly extended copies.
        pass
    return needs


def _reread_post_template_pages(app: Sphinx, env: BuildEnvironment) -> list[str]:
    """Re-read marked post-template pages after Need environments are merged.

    Post-templates are expanded while source documents are read. A parallel
    worker cannot see Needs collected by other workers at that point. Marked
    pages are therefore purged and read once more from the main environment
    before Sphinx-Needs post-processing begins.
    """
    if app.builder.name != "html":
        return []

    post_templates_requiring_reread = _post_templates_requiring_reread(app)
    if not post_templates_requiring_reread:
        return []

    needs_data = SphinxNeedsData(env)
    if needs_data.needs_is_post_processed:
        return []

    post_template_docs: set[str] = set()
    for need in needs_data.get_needs_mutable().values():
        post_template = need.get("post_template")
        if (
            not isinstance(post_template, str)
            or post_template not in post_templates_requiring_reread
        ):
            continue
        docname = need["docname"]
        if isinstance(docname, str) and docname:
            post_template_docs.add(docname)

    pages_to_reread = sorted(post_template_docs)
    if not pages_to_reread:
        return []
    global _needs_for_reread
    _needs_for_reread = _extended_needs(app, needs_data)
    try:
        for docname in pages_to_reread:
            app.emit("env-purge-doc", env, docname)
            env.clear_doc(docname)
            app.builder.read_doc(docname)
    finally:
        # Always clear the copies, whether rereading succeeds or fails. Any
        # reread exception still propagates after this cleanup.
        _needs_for_reread = {}

    return pages_to_reread


def _capture_build_environment(app: Sphinx) -> None:
    """Give the template helpers the application and its build environment.

    The helpers are registered during ``setup()``, but Sphinx creates ``app.env``
    only after extension setup has completed. ``builder-inited`` is the first
    lifecycle event at which the final build environment is available.
    """
    global _application, _build_environment
    _application = app
    _build_environment = app.env


def setup(app: Sphinx) -> dict[str, object]:
    """Install Sphinx-Needs template helpers and the marked-page second pass."""
    app.setup_extension("sphinx_needs")

    config_setdefault(
        app.config, "needs_template_folder", str(_needs_template_folder())
    )
    app.config.needs_render_context.setdefault("linked_needs", _linked_needs_callable)
    app.config.needs_render_context.setdefault("needs_of_type", _needs_of_type_callable)
    app.config.needs_render_context.setdefault(
        "document_bazel_module", _document_bazel_module_callable
    )
    app.config.needs_render_context.setdefault(
        "req_in_report_version", _req_in_report_version_callable
    )
    app.config.needs_render_context.setdefault(
        "any_req_in_report_version", _any_req_in_report_version_callable
    )
    app.config.needs_render_context.setdefault("module_report", _module_report_callable)
    app.config.needs_render_context.setdefault(
        "requirements_statistics", _requirements_statistics_callable
    )
    app.config.needs_render_context.setdefault(
        "referenced_ids", _referenced_ids_callable
    )
    app.config.needs_render_context.setdefault(
        "split_by_reference", _split_by_reference_callable
    )
    app.config.needs_render_context.setdefault(
        "id_filter_list", _id_filter_list_callable
    )
    app.config.needs_render_context.setdefault(
        "workproduct_rows", _workproduct_rows_callable
    )
    app.config.needs_render_context.setdefault(
        "safety_chart_row", _safety_chart_row_callable
    )
    app.config.needs_render_context.setdefault("chart_legend", _chart_legend_callable)
    app.config.needs_render_context.setdefault(
        "verification_overview_table", _verification_overview_table_callable
    )
    app.config.needs_render_context.setdefault(
        "component_workproducts", COMPONENT_WORKPRODUCTS
    )
    # The overview reads the coverage summary config, even without data.
    app.setup_extension("score_coverage")
    report_charts.setup(app)
    requirements_traceability.setup(app, _statistics_of_report)
    app.connect("builder-inited", _capture_build_environment)
    # Run after the source-code linker has injected generated testcase Needs and
    # their verification backlinks (priority 525), so report templates can
    # include those testcases in their traceability tables.
    app.connect("env-updated", _reread_post_template_pages, priority=600)

    return {
        "version": "1.0.0",
        "parallel_read_safe": True,
        "parallel_write_safe": True,
    }
