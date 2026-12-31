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
"""The ``score-requirements-traceability`` directive.

It shows a table with every requirement of a module verification report and
counts its code links, tests and failed tests. ``needstable.js`` of Sphinx-Needs
adds search, sorting and paging. Filters above the table select rows by class.
"""

from __future__ import annotations

import html
import json
from collections.abc import Callable, Sequence
from enum import StrEnum
from functools import partial
from typing import cast

from docutils import nodes
from sphinx.application import Sphinx
from sphinx.util import logging
from sphinx.util.docutils import SphinxDirective
from sphinx_needs.config import NeedsSphinxConfig
from sphinx_needs.data import SphinxNeedsData
from sphinx_needs.directives.needtable import (
    DEFAULT_PAGE_SIZE,
    DEFAULT_PAGE_SIZES,
    HAS_INTERACTIVE_TABLE,
    validate_page_size,
    validate_page_sizes,
)
from sphinx_needs.need_item import NeedItem
from sphinx_needs.utils import row_col_maker
from sphinx_needs.views import NeedsView

from score_sphinx_needs_templates.requirements_statistics import (
    Language,
    RequirementRow,
    RequirementStatistics,
    TestKind,
    kind_key,
    kind_title,
)
from src.helper_lib.verification_metrics import CoverageState, TestResult, result_of

#: Returns the statistics of a report, or None if the ID is not a report.
StatisticsOf = Callable[[str], RequirementStatistics | None]

logger = logging.getLogger(__name__)


class Tone(StrEnum):
    """The colour and icon of a badge, see the CSS of the template."""

    GOOD = "good"
    WARNING = "warning"
    CRITICAL = "critical"
    NEUTRAL = "neutral"
    MUTED = "muted"


class RequirementsTraceability(nodes.General, nodes.Element):
    """Replaced by the matrix at ``doctree-resolved``."""


class RequirementsTraceabilityDirective(SphinxDirective):
    """Show the traceability matrix of a module verification report."""

    required_arguments = 1

    def run(self) -> Sequence[nodes.Node]:
        """Return a placeholder for the matrix."""
        node = RequirementsTraceability(report_id=self.arguments[0])
        self.set_source_info(node)
        return [node]


# req-Id: tool_req__docs_test_linkage_metrics
def render_matrix(
    app: Sphinx, fromdocname: str, statistics: RequirementStatistics
) -> nodes.container:
    """Return the filters, the table and the script of the matrix."""
    block = nodes.container(classes=["score-traceability"])
    link_columns = [
        *(
            (_code_key(language), f"{language.label} code")
            for language in statistics.languages
        ),
        *((_tests_key(kind), kind_title(kind)) for kind in statistics.test_kinds),
        (_FAILED_KEY, "Failed tests"),
    ]
    headers = [
        "Requirement",
        "Group",
        "Safety",
        "Status",
        *(title for _, title in link_columns),
        "Verification",
    ]
    config = NeedsSphinxConfig(app.config)
    needs = SphinxNeedsData(app.env).get_needs_view()

    tgroup = nodes.tgroup(cols=len(headers))
    tgroup += [nodes.colspec() for _ in headers]
    tgroup += nodes.thead(
        "", nodes.row("", *(nodes.entry("", nodes.paragraph(text=h)) for h in headers))
    )
    tbody = nodes.tbody()
    for row in statistics.rows:
        tbody += _matrix_row(app, fromdocname, needs, statistics, row)
    tgroup += tbody
    # The script adds NEEDS_DATATABLES after it saves the rows for the filters.
    table_classes = [c for c in config.table_classes if c != "NEEDS_DATATABLES"]
    table = nodes.table(
        "", tgroup, classes=["score-traceability-matrix", *table_classes]
    )

    block += nodes.raw("", _filters(statistics, link_columns), format="html")
    block += table
    options: dict[str, int | list[int]] = {
        "pageSize": validate_page_size(config.table_page_size) or DEFAULT_PAGE_SIZE,
        "pageSizes": validate_page_sizes(config.table_page_sizes)
        or list(DEFAULT_PAGE_SIZES),
    }
    # The script saves the rows at once, before the deferred needstable.js runs.
    script = """<script>
(function () {
  const root = document.currentScript.closest(".score-traceability");
  const table = root.querySelector("table.score-traceability-matrix");
  const body = table.tBodies[0];
  const rows = Array.from(body.rows);
  document.addEventListener("DOMContentLoaded", () => {
    const api = window.needstable;
    if (!api || api.version !== "1") return;
    const filters = Array.from(root.querySelectorAll("select.score-traceability-filter"));
    const options = OPTIONS;
    table.classList.add("NEEDS_DATATABLES");
    let instance = api.init(table, options);
    filters.forEach((filter) => filter.addEventListener("change", () => {
      instance.destroy();
      body.replaceChildren(...rows.filter((row) =>
        filters.every((f) => !f.value || row.classList.contains(f.value))));
      instance = api.init(table, options);
    }));
    root.querySelector(".score-traceability-filters").hidden = false;
  });
})();
</script>""".replace("OPTIONS", json.dumps(options))
    block += nodes.raw("", script, format="html")
    return block


_FAILED_KEY = "failed-tests"


def _code_key(language: Language) -> str:
    """Return the name of the code column of a language."""
    return f"{language.key}-code"


def _tests_key(kind: TestKind) -> str:
    """Return the name of the test column of a kind."""
    return f"{kind_key(kind)}-tests"


def _state_label(state: CoverageState) -> str:
    """Return the text of a coverage state, for example ``fully covered``."""
    return state.replace("_", " ")


def _presence_class(key: str, present: object) -> str:
    """Return the row class that the Links filter selects."""
    return f"{'has' if present else 'lacks'}-{key}"


def _cell(
    text: str = "", tone: Tone | None = None, classes: Sequence[str] = ()
) -> nodes.entry:
    """Return a table cell. With a ``tone`` the text is a badge."""
    entry = nodes.entry(classes=list(classes))
    if tone is not None:
        badge = nodes.inline("", text, classes=["score-badge", f"score-{tone}"])
        entry += nodes.paragraph("", "", badge)
    elif text:
        entry += nodes.paragraph(text=text)
    return entry


def _count_cell(count: int, tone: Tone) -> nodes.entry:
    """Return a cell with a count. A count of 0 is muted."""
    return _cell(str(count), tone if count else Tone.MUTED)


def _matrix_row(
    app: Sphinx,
    fromdocname: str,
    needs: NeedsView,
    statistics: RequirementStatistics,
    row: RequirementRow,
) -> nodes.row:
    """Return the table row of a requirement, with the classes for the filters."""
    need = row.need
    safety = str(need.get("safety", ""))
    status = str(need.get("status", ""))
    classes = [
        f"group-{row.group.key}",
        f"safety-{safety}",
        f"status-{status}",
        f"state-{row.coverage}",
    ]
    entry = row_col_maker(
        app,
        fromdocname,
        needs,
        cast(NeedItem, need),
        "id",
        make_ref=True,
    )
    entry += nodes.paragraph(
        "", str(need.get("title", "")), classes=["score-req-title"]
    )
    cells: list[nodes.entry] = [
        entry,
        _cell(row.group.title),
        _cell(safety),
        _cell(status),
    ]
    for language in statistics.languages:
        if not statistics.code_applies(row, language):
            # The CSS shows "n/a" in this cell.
            cells.append(_cell(classes=["na"]))
            continue
        count = row.code_counts.get(language, 0)
        classes.append(_presence_class(_code_key(language), count))
        cells.append(_cell(str(count), Tone.GOOD if count else Tone.CRITICAL))
    for kind in statistics.test_kinds:
        tests = row.tests_of(kind)
        results = {result_of(test) for test in tests}
        if TestResult.FAILED in results:
            tone = Tone.CRITICAL
        elif TestResult.PASSED in results:
            tone = Tone.GOOD
        else:
            tone = Tone.NEUTRAL
        classes.append(_presence_class(_tests_key(kind), tests))
        cells.append(_count_cell(len(tests), tone))
    failed = sum(1 for test in row.tests if result_of(test) == TestResult.FAILED)
    classes.append(_presence_class(_FAILED_KEY, failed))
    cells.append(_count_cell(failed, Tone.CRITICAL))
    coverage_tone = {
        CoverageState.FULLY_COVERED: Tone.GOOD,
        CoverageState.PARTIALLY_COVERED: Tone.WARNING,
        CoverageState.NOT_COVERED: Tone.CRITICAL,
    }[row.coverage]
    cells.append(_cell(_state_label(row.coverage), coverage_tone))
    return nodes.row("", *cells, classes=classes)


#: ``(value, text)``, or ``(label, options)`` for an ``<optgroup>``.
_Option = tuple[str, str | Sequence[tuple[str, str]]]


def _options(options: Sequence[_Option]) -> str:
    """Return the HTML of the options of a filter."""
    return "".join(
        f'<option value="{html.escape(value)}">{html.escape(text)}</option>'
        if isinstance(text, str)
        else f'<optgroup label="{html.escape(value)}">{_options(text)}</optgroup>'
        for value, text in options
    )


def _select(label: str, options: Sequence[_Option]) -> str:
    """Return a filter. The value of an option is the row class it selects."""
    return (
        f'<select class="score-traceability-filter" aria-label="{html.escape(label)}"'
        # The script reads the filters only on change, so no restore on reload.
        ' autocomplete="off">'
        f"{_options(options)}</select>"
    )


def _filters(
    statistics: RequirementStatistics, link_columns: Sequence[tuple[str, str]]
) -> str:
    """Return the filters. They stay hidden until the script runs."""
    rows = statistics.rows
    safeties = sorted({str(row.need.get("safety", "")) for row in rows})
    statuses = sorted({str(row.need.get("status", "")) for row in rows})
    links: list[_Option] = [("", "Any links")]
    for present, label in ((True, "With"), (False, "Without")):
        links.append(
            (
                label,
                [
                    (_presence_class(key, present), f"{label} {title}")
                    for key, title in link_columns
                ],
            )
        )
    return (
        '<div class="score-traceability-filters" hidden>'
        + _select(
            "Group",
            [
                ("", "All groups"),
                *((f"group-{g.key}", g.title) for g in statistics.groups),
            ],
        )
        + _select(
            "Safety", [("", "Any safety"), *((f"safety-{s}", s) for s in safeties)]
        )
        + _select(
            "Status", [("", "Any status"), *((f"status-{s}", s) for s in statuses)]
        )
        + _select(
            "Verification",
            [
                ("", "Any verification"),
                *((f"state-{s}", _state_label(s)) for s in CoverageState),
            ],
        )
        + _select("Links", links)
        + "</div>"
    )


def process_matrices(
    app: Sphinx, doctree: nodes.document, docname: str, statistics_of: StatisticsOf
) -> None:
    """Replace each matrix placeholder with the matrix.

    Builders other than HTML remove the placeholders. An unknown report ID logs
    a warning.
    """
    matrices = list(doctree.findall(RequirementsTraceability))
    if app.builder.format != "html":
        for matrix in matrices:
            matrix.replace_self([])
        return
    for matrix in matrices:
        report_id = str(matrix["report_id"])
        statistics = statistics_of(report_id)
        if statistics is None:
            logger.warning(
                f"score-requirements-traceability: no module verification report "
                f"{report_id}",
                location=matrix,
                type="score_requirements_traceability",
            )
            matrix.replace_self(
                nodes.paragraph(text=f"No module verification report {report_id}.")
            )
        elif not statistics.rows:
            matrix.replace_self(
                nodes.paragraph(text="No requirement is in the scope of this report.")
            )
        else:
            matrix.replace_self(render_matrix(app, docname, statistics))
            doctree[HAS_INTERACTIVE_TABLE] = True


def setup(app: Sphinx, statistics_of: StatisticsOf) -> None:
    """Register the directive and the handler that renders the matrices."""
    app.add_node(RequirementsTraceability)
    app.add_directive(
        "score-requirements-traceability", RequirementsTraceabilityDirective
    )
    app.connect(
        "doctree-resolved",
        partial(process_matrices, statistics_of=statistics_of),
        priority=600,
    )
