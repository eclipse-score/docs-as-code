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
"""JSON export of the charts and tables that a report page shows.

A report template wraps each chart or needtable to export in the directive
``score-report-data`` and names the path its values get in the JSON file, e.g.
``mod_vrep__kvs/components/comp__kvs/requirements/items``. The first segment is
the ID of the report Need.

The values are taken from the page that Sphinx is about to write as HTML, so
they are the ones a reader of the report sees. All reports of the documentation
end up in one file, ``module_verification_reports.json``.
"""

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, cast

from docutils import nodes
from docutils.parsers.rst import directives
from sphinx.application import Sphinx
from sphinx.util import logging
from sphinx.util.docutils import SphinxDirective
from sphinx_needs.data import SphinxNeedsData
from sphinx_needs.directives.needtable import Needtable, NeedtableRow

_OUTPUT_FILE = "module_verification_reports.json"

# Charts store their numbers in this node attribute, because the image that
# replaces a chart on the page cannot be read.
REPORT_DATA = "score_report_data"

# Sphinx-Needs marks every cell of a needtable with the class ``needs_<field>``.
_FIELD_CLASS = "needs_"
# Sphinx-Needs puts this text, as a node of its own, between the values of a field.
_LIST_SEPARATOR = "; "

logger = logging.getLogger(__name__)


def json_key(label: str) -> str:
    """Turn a chart label such as ``Test Coverage`` into ``test_coverage``."""
    return re.sub(r"\W+", "_", label.lower()).strip("_")


class ReportData(nodes.General, nodes.Element):
    """Wraps exported content while the page is built; not part of the output."""


class ReportDataDirective(SphinxDirective):
    """Export the chart or needtable in the content to a path in the JSON file.

    ``:lists:`` names the needtable columns that hold several values.
    ``:value:`` exports a text that the page does not show in a chart or table;
    an empty text becomes ``null``.
    """

    has_content = True
    required_arguments = 1
    option_spec = {"lists": directives.unchanged, "value": directives.unchanged}

    def run(self) -> Sequence[nodes.Node]:
        """Wrap the content, which is rendered as if it was not wrapped."""
        path = self.arguments[0].split("/")
        if len(path) < 2 or not all(path):
            raise self.error("score-report-data needs a path <report ID>/<key>[/...]")
        if bool(self.content) == ("value" in self.options):
            raise self.error("score-report-data takes either content or :value:")
        node = ReportData(
            path=path,
            value=self.options.get("value"),
            lists=re.split(r"[,\s]+", self.options.get("lists", "")),
        )
        self.set_source_info(node)
        self.state.nested_parse(self.content, self.content_offset, node)
        # Needtables without any row become a plain paragraph later on.
        node["is_table"] = next(iter(node.findall(Needtable)), None) is not None
        return [node]


def _cell_values(cell: nodes.entry) -> list[str]:
    """The single values of a needtable cell; a value may contain ``; `` itself."""
    values = [""]
    for paragraph in cell.findall(nodes.paragraph):
        for part in paragraph.children:
            text = part.astext()
            if isinstance(part, nodes.emphasis) and text == _LIST_SEPARATOR:
                values.append("")
            else:
                values[-1] += text
    return [value for value in values if value]


def _row_fields(row: NeedtableRow, lists: Sequence[str]) -> dict[str, Any]:
    """The cells of a needtable row by Need field, without the ID."""
    fields: dict[str, Any] = {}
    for cell in row.findall(nodes.entry):
        names = [c for c in cell["classes"] if c.startswith(_FIELD_CLASS)]
        field = names[0].removeprefix(_FIELD_CLASS)
        if field != "id":
            fields[field] = _cell_values(cell) if field in lists else cell.astext()
    return fields


def _exported_value(node: ReportData) -> Any:
    """What the page shows inside ``node``; ``None`` if it shows no data there."""
    if node["value"] is not None:
        return node["value"] or None
    elif node["is_table"]:
        return {
            row["html_attributes"]["data-need-id"]: _row_fields(row, node["lists"])
            for row in node.findall(NeedtableRow)
        }
    else:
        charts = (n for n in node.findall(nodes.Element) if n.hasattr(REPORT_DATA))
        chart = next(charts, None)
        return chart[REPORT_DATA] if chart is not None else None


def _warn(message: str, node: ReportData) -> None:
    """Report a mistake in a template at the directive that causes it."""
    logger.warning(
        "score-report-data %s: %s",
        "/".join(node["path"]),
        message,
        location=node,
        type="score_report_data",
    )


def _insert(reports: dict[str, Any], node: ReportData) -> None:
    """Store the value of ``node`` at its path, creating the objects on the way."""
    *parents, key = node["path"]
    target: Any = reports
    for parent in parents:
        if isinstance(target, dict):
            target = cast(dict[str, Any], target).setdefault(parent, {})
    if not isinstance(target, dict) or key in target:
        _warn("the path or a part of it already has another value", node)
    else:
        target[key] = _exported_value(node)


def _page_reports(
    needs: Mapping[str, Any], exported: Sequence[ReportData], docname: str
) -> dict[str, Any]:
    """The reports of one page by the ID of their Need."""
    reports: dict[str, Any] = {}
    # Short paths first, so that a table can be extended by longer paths no
    # matter where it is on the page.
    for node in sorted(exported, key=lambda node: len(node["path"])):
        report_id = node["path"][0]
        need = needs.get(report_id)
        if need is None or need["docname"] != docname:
            _warn("the path must start with the ID of a Need on the same page", node)
            continue
        reports.setdefault(
            report_id,
            {"title": need["title"], "status": need.get("status"), "docname": docname},
        )
        _insert(reports, node)
    return reports


def _page_file(app: Sphinx, docname: str) -> Path:
    """Where the reports of one page are kept between builds."""
    # Page names can be too long for a file name, or contain directories.
    name = hashlib.sha256(docname.encode("utf-8")).hexdigest()
    return Path(app.doctreedir, "score_report_data", f"{name}.json")


def _export_page(app: Sphinx, doctree: nodes.document, docname: str) -> None:
    """Keep the exported values of a page that Sphinx is about to write.

    An incremental build writes only some pages, and a parallel build writes
    them in several processes. Therefore every page has its own file until
    ``_write_reports`` joins them.
    """
    exported = list(doctree.findall(ReportData))
    if app.builder.name == "html":
        needs = SphinxNeedsData(app.env).get_needs_view()
        reports = _page_reports(needs, exported, docname)
        page_file = _page_file(app, docname)
        if reports:
            page_file.parent.mkdir(parents=True, exist_ok=True)
            page_file.write_text(json.dumps(reports), encoding="utf-8")
        else:
            page_file.unlink(missing_ok=True)
    for node in exported:
        if not node.children and node["ids"]:
            # Keeps a label that is placed right before a ``:value:`` export.
            node += nodes.target()
        node.replace_self(node.children)
    for element in doctree.findall(nodes.Element):
        if element.hasattr(REPORT_DATA):
            del element[REPORT_DATA]


def _write_reports(app: Sphinx, exception: Exception | None) -> None:
    """Join the reports of all current pages to one file next to the HTML."""
    if exception is not None or app.builder.name != "html":
        return
    reports: dict[str, Any] = {}
    for docname in sorted(app.env.all_docs):
        page_file = _page_file(app, docname)
        if page_file.is_file():
            reports.update(json.loads(page_file.read_text(encoding="utf-8")))
    output: dict[str, Any] = {
        "schema_version": "1",
        "generated_by": "sphinx_build",
        "reports": reports,
    }
    Path(app.outdir, _OUTPUT_FILE).write_text(
        json.dumps(output, indent=2) + "\n", encoding="utf-8"
    )


def setup(app: Sphinx) -> None:
    """Register the directive and the export."""
    app.add_node(ReportData)
    app.add_directive("score-report-data", ReportDataDirective)
    # After the charts (priority 600) have stored their numbers.
    app.connect("doctree-resolved", _export_page, priority=700)
    app.connect("build-finished", _write_reports)
