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
"""JSON export of the data shown on a report page rendered from a post-template.

The template decides what is exported. ``score-report-json:: <report id>``
starts the export of a report to ``_reports/<report id>.json``; every following
``score-report-data`` directive of the page names a path in that file, e.g.
``components/comp__kvs/requirements/items``, and wraps the chart or table whose
values go there. The values are read from the resolved page, i.e. from what
Sphinx is about to write as HTML, so the JSON cannot disagree with the rendered
report. Prose, headings and layout are not exported.
"""

import json
import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from docutils import nodes
from docutils.parsers.rst import directives
from sphinx.application import Sphinx
from sphinx.environment import BuildEnvironment
from sphinx.util import logging
from sphinx.util.docutils import SphinxDirective
from sphinx_needs.data import SphinxNeedsData

_OUTPUT_DIRECTORY = "_reports"

# A node carrying this attribute is exported as the attribute's value. Charts
# use it to hand over their numbers, which the image replacing them cannot.
REPORT_DATA = "score_report_data"

# Cells of the columns named by ``:lists:``: Sphinx-Needs separates the values
# of one field with this text.
_LIST_SEPARATOR = "; "

# Sphinx-Needs replaces a needtable without any match by this paragraph.
_EMPTY_NEEDTABLE_CLASS = "needs_filter_warning"

# The report that following ``score-report-data`` directives of a page belong to.
_CURRENT_REPORT = "score_report_json"
# The IDs of the reports each document exports data to, kept in the build
# environment so that an incremental build knows which reports are current.
_ENV_REPORTS = "score_report_json_reports"
# The report files written by the last HTML build, kept next to the doctrees,
# so that only those are ever removed from ``_reports``.
_MANIFEST = "score_report_json.json"

# A report ID becomes a file name.
_REPORT_ID = re.compile(r"\w[\w.-]*")

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Labelled:
    """Values under displayed labels; the export turns the labels into keys.

    Keys are derived only on export, so a chart that is not exported never
    warns about its labels.
    """

    items: tuple[tuple[str, Any], ...]


def json_key(label: str) -> str:
    """Turn a displayed label such as ``Test Coverage`` into ``test_coverage``."""
    return re.sub(r"\W+", "_", label.lower()).strip("_")


def json_keys(labels: Iterable[str], location: nodes.Node) -> list[str]:
    """``json_key`` of every label; warns about keys that are empty or repeated."""
    keys = [json_key(label) for label in labels]
    for key in sorted({key for key in keys if not key or keys.count(key) > 1}):
        logger.warning(
            "score-report-data: labels that become the key %r lose data",
            key,
            location=location,
            type="score_report_json",
        )
    return keys


def _declared_reports(env: BuildEnvironment) -> dict[str, set[str]]:
    if not hasattr(env, _ENV_REPORTS):
        setattr(env, _ENV_REPORTS, {})
    return getattr(env, _ENV_REPORTS)


class ReportData(nodes.General, nodes.Element):
    """Wraps the content exported to ``path``; unwrapped before writing."""


class ReportJsonDirective(SphinxDirective):
    """Export the following ``score-report-data`` of the page as this report."""

    required_arguments = 1

    def run(self) -> Sequence[nodes.Node]:
        report_id = self.arguments[0]
        if not _REPORT_ID.fullmatch(report_id):
            raise self.error(f"score-report-json: {report_id!r} is no file name")
        self.env.temp_data[_CURRENT_REPORT] = report_id
        return []


class ReportDataDirective(SphinxDirective):
    """Export the chart or table in the content to a path of the report's JSON.

    ``:key:`` turns the rows of a table into an object keyed by that column,
    so that later paths can extend a row. ``:lists:`` names the columns whose
    cells hold several values, e.g. ``testlink, tags``; they become lists.
    ``:value:`` exports a literal string instead of content and renders nothing.
    """

    has_content = True
    required_arguments = 1
    option_spec = {
        "key": directives.unchanged_required,
        "lists": directives.unchanged_required,
        "value": directives.unchanged,
    }

    def run(self) -> Sequence[nodes.Node]:
        report_id = self.env.temp_data.get(_CURRENT_REPORT)
        if report_id is None:
            raise self.error("score-report-data needs a score-report-json before it")
        path = self.arguments[0].split("/")
        if not all(path):
            raise self.error(f"score-report-data: empty segment in {self.arguments[0]}")
        value = self.options.get("value")
        if value is not None and (
            self.content or "key" in self.options or "lists" in self.options
        ):
            raise self.error("score-report-data takes content or :value:, not both")
        key = self.options.get("key")
        node = ReportData(
            report=report_id,
            path=path,
            key=json_key(key) if key else None,
            lists=[
                json_key(column)
                for column in self.options.get("lists", "").split(",")
                if column.strip()
            ],
            value=value,
        )
        _declared_reports(self.env).setdefault(self.env.docname, set()).add(report_id)
        self.set_source_info(node)
        self.state.nested_parse(self.content, self.content_offset, node)
        return [node]


def _text(node: nodes.Node) -> str:
    return " ".join(node.astext().split())


def _is_empty_needtable(node: nodes.Node) -> bool:
    return (
        isinstance(node, nodes.paragraph) and _EMPTY_NEEDTABLE_CLASS in node["classes"]
    )


def _is_table(node: nodes.Node) -> bool:
    return isinstance(node, nodes.table) or _is_empty_needtable(node)


def _data_blocks(node: nodes.Element) -> Iterator[nodes.Element]:
    """Yield the outermost charts and tables below ``node``."""
    for child in node.children:
        if not isinstance(child, nodes.Element) or isinstance(child, ReportData):
            continue
        if REPORT_DATA in child or _is_table(child):
            yield child
        else:
            yield from _data_blocks(child)


def _rows(table: nodes.Element, tag: type[nodes.Element]) -> Iterator[nodes.Element]:
    for group in table.children:
        if not isinstance(group, nodes.tgroup):
            continue
        for part in group.children:
            if isinstance(part, tag):
                yield from (row for row in part.children if isinstance(row, nodes.row))


def _table_rows(table: nodes.Element) -> list[Any]:
    """One object per row, keyed by the column headings.

    A table without headings has a list of cells per row instead.
    """
    if _is_empty_needtable(table):
        return []
    header_rows = list(_rows(table, nodes.thead))
    header = header_rows[0] if header_rows else None
    if len(header_rows) > 1:
        logger.warning(
            "score-report-data: only the first of several header rows names the "
            "columns",
            location=table,
            type="score_report_json",
        )
    columns = (
        json_keys((_text(entry) for entry in header.children), table) if header else []
    )
    rows: list[Any] = []
    for row in _rows(table, nodes.tbody):
        entries = [e for e in row.children if isinstance(e, nodes.entry)]
        if any(e.get("morecols") or e.get("morerows") for e in entries):
            logger.warning(
                "score-report-data: cells spanning several columns or rows are "
                "exported under the wrong column",
                location=table,
                type="score_report_json",
            )
        cells = [_cell(e) for e in entries]
        rows.append(dict(zip(columns, cells, strict=False)) if columns else cells)
    return rows


def _values(rows: list[Any]) -> list[Any]:
    """Reduce rows of a single column, e.g. a needtable of IDs, to their values."""
    if not all(isinstance(row, dict | list) and len(row) == 1 for row in rows):
        return rows
    return [
        next(iter(row.values())) if isinstance(row, dict) else row[0] for row in rows
    ]


def _split_lists(rows: list[Any], columns: list[str]) -> list[Any]:
    """Turn the text of the cells in ``columns`` into lists of values."""
    for row in rows:
        if not isinstance(row, dict):
            continue
        fields = cast(dict[str, Any], row)
        for column in columns:
            text = fields.get(column)
            if isinstance(text, str):
                fields[column] = [v for v in text.split(_LIST_SEPARATOR) if v]
    return rows


def _exported(value: Any, location: nodes.Node) -> Any:
    """``value`` with the labels of ``Labelled`` values turned into keys."""
    if not isinstance(value, Labelled):
        return value
    keys = json_keys((label for label, _ in value.items), location)
    return {
        key: _exported(item, location)
        for key, (_, item) in zip(keys, value.items, strict=True)
    }


def _cell(entry: nodes.Element) -> str | list[Any]:
    """A cell is its text, or the rows of the tables nested in it."""
    tables = [block for block in _data_blocks(entry) if _is_table(block)]
    if not tables:
        return _text(entry)
    return _values([row for table in tables for row in _table_rows(table)])


def _keyed(rows: list[Any], key: str, location: nodes.Node) -> Any:
    keyed: dict[str, Any] = {}
    for row in rows:
        if not isinstance(row, dict) or key not in row:
            logger.warning(
                "score-report-data: table has no column %r",
                key,
                location=location,
                type="score_report_json",
            )
            return None
        fields = cast(dict[str, Any], row)
        name = str(fields.pop(key))
        if name in keyed:
            logger.warning(
                "score-report-data: %r appears twice in column %r",
                name,
                key,
                location=location,
                type="score_report_json",
            )
        keyed[name] = fields
    return keyed


def _value(node: ReportData) -> Any:
    """The exported value of one ``score-report-data``; ``None`` if it is empty."""
    if node["value"] is not None:
        return node["value"]
    blocks = list(_data_blocks(node))
    if len(blocks) > 1:
        logger.warning(
            "score-report-data: %d charts or tables instead of one",
            len(blocks),
            location=node,
            type="score_report_json",
        )
    if not blocks:
        return None
    block = blocks[0]
    if REPORT_DATA in block:
        return _exported(block[REPORT_DATA], node)
    rows = _split_lists(_table_rows(block), node["lists"])
    return _keyed(rows, node["key"], node) if node["key"] else _values(rows)


def _put(report: dict[str, Any], node: ReportData) -> None:
    """Set the value of ``node`` at its path, creating the objects on the way."""
    *parents, name = node["path"]
    target = report
    for depth, part in enumerate(parents, start=1):
        child: Any = target.setdefault(part, {})
        if not isinstance(child, dict):
            logger.warning(
                "score-report-data: %s is no object, so %s is not exported",
                "/".join(parents[:depth]),
                "/".join(node["path"]),
                location=node,
                type="score_report_json",
            )
            return
        target = cast(dict[str, Any], child)
    if name in target:
        logger.warning(
            "score-report-data: %s is exported twice",
            "/".join(node["path"]),
            location=node,
            type="score_report_json",
        )
        return
    target[name] = _value(node)


def _unwrap(node: ReportData) -> None:
    """Replace ``node`` by its content, keeping a target that docutils moved to it."""
    content: list[nodes.Node] = list(node.children)
    if not content and any(node[name] for name in node.basic_attributes):
        content = [nodes.container()]
    node.replace_self(content)


def _export_reports(app: Sphinx, doctree: nodes.document, docname: str) -> None:
    exported = list(doctree.findall(ReportData))
    if exported and app.builder.name == "html":
        _write_reports(app, docname, exported)
    # Every builder writes the wrapped content as if it was not wrapped.
    for node in exported:
        _unwrap(node)
    for element in doctree.findall(nodes.Element):
        if REPORT_DATA in element:
            del element[REPORT_DATA]


def _write_reports(app: Sphinx, docname: str, exported: list[ReportData]) -> None:
    needs = SphinxNeedsData(app.env).get_needs_view()
    reports: dict[str, dict[str, Any]] = {}
    for node in exported:
        report_id = node["report"]
        if report_id not in reports:
            need = needs.get(report_id)
            reports[report_id] = {
                "id": report_id,
                **(
                    {
                        "type": need["type"],
                        "title": need["title"],
                        "template": need["post_template"],
                    }
                    if need
                    else {}
                ),
                "docname": docname,
            }
        _put(reports[report_id], node)
    # Written per page instead of collected, so parallel writers need no merge.
    for report_id, report in reports.items():
        path = Path(app.outdir, _OUTPUT_DIRECTORY, f"{report_id}.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def _remove_stale_reports(app: Sphinx, exception: Exception | None) -> None:
    """Delete the files written before for reports that no page exports any more."""
    if exception is not None or app.builder.name != "html":
        return
    current = {
        report_id
        for report_ids in _declared_reports(app.env).values()
        for report_id in report_ids
    }
    manifest = Path(app.doctreedir, _MANIFEST)
    if manifest.is_file():
        for report_id in set(json.loads(manifest.read_text("utf-8"))) - current:
            Path(app.outdir, _OUTPUT_DIRECTORY, f"{report_id}.json").unlink(
                missing_ok=True
            )
    manifest.write_text(json.dumps(sorted(current)), encoding="utf-8")


def _check_reports(app: Sphinx, env: BuildEnvironment) -> None:
    """Warn about a report exported by more than one page."""
    pages: dict[str, list[str]] = {}
    for docname, report_ids in _declared_reports(env).items():
        for report_id in report_ids:
            pages.setdefault(report_id, []).append(docname)
    for report_id, docnames in pages.items():
        if len(docnames) > 1:
            logger.warning(
                "score-report-json: %s is exported by %s",
                report_id,
                ", ".join(sorted(docnames)),
                type="score_report_json",
            )


def _purge_reports(app: Sphinx, env: BuildEnvironment, docname: str) -> None:
    _declared_reports(env).pop(docname, None)


def _merge_reports(
    app: Sphinx, env: BuildEnvironment, docnames: set[str], other: BuildEnvironment
) -> None:
    theirs = _declared_reports(other)
    _declared_reports(env).update(
        {docname: theirs[docname] for docname in docnames if docname in theirs}
    )


def setup(app: Sphinx) -> None:
    app.add_node(ReportData)
    app.add_directive("score-report-json", ReportJsonDirective)
    app.add_directive("score-report-data", ReportDataDirective)
    app.connect("env-purge-doc", _purge_reports)
    app.connect("env-merge-info", _merge_reports)
    app.connect("env-check-consistency", _check_reports)
    # After the charts (priority 600) have attached their numbers.
    app.connect("doctree-resolved", _export_reports, priority=700)
    app.connect("build-finished", _remove_stale_reports)
