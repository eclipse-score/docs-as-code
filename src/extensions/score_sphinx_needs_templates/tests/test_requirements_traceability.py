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
"""Tests for the ``score-requirements-traceability`` matrix."""

import importlib.resources
import io
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

import pytest
from score_pytest.attribute_plugin import add_test_properties
from sphinx.testing.util import SphinxTestApp
from sphinx_needs.directives.needtable import DEFAULT_PAGE_SIZE, DEFAULT_PAGE_SIZES

_CONF = """
extensions = [
    "sphinx_design",
    "sphinx_needs",
    "score_sphinx_needs_templates",
    "score_metamodel",
]
master_doc = "index"
needs_id_regex = r"^[a-zA-Z0-9_]+$"
needs_table_page_size = 7
needs_table_page_sizes = [7, 14, 0]
show_warning_types = True
"""

_URL = "https://github.com/example/repo/blob/main"

_PAGES = {
    # ``testcase__core_integration`` is in ``tests/integration/``, so it is no Python test.
    "index": f"""
Matrix
======


.. mod:: Matrix module
   :id: mod__matrix
   :maturity: preview
   :version: 1
   :includes: comp__engine, comp__tools

.. feat:: Matrix feature
   :id: feat__matrix
   :security: NO
   :safety: QM
   :status: valid
   :version: 1

.. comp:: Engine
   :id: comp__engine
   :security: NO
   :safety: QM
   :status: valid
   :version: 1

.. comp:: Tools
   :id: comp__tools
   :security: NO
   :safety: QM
   :status: valid
   :version: 1

.. feat_req:: Feature requirement
   :id: feat_req__matrix__feature
   :reqtype: Functional
   :security: NO
   :safety: ASIL_B
   :status: valid
   :version: 1
   :satisfied_by: feat__matrix
   :valid_from: v1.0

   The feature shall work.

.. feat_req:: Later feature requirement
   :id: feat_req__matrix__later
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: valid
   :version: 1
   :satisfied_by: feat__matrix
   :valid_from: v2.0

   The feature shall work later.

.. comp_req:: Engine core
   :id: comp_req__engine__core
   :reqtype: Functional
   :security: NO
   :safety: ASIL_B
   :status: valid_inspected
   :version: 1
   :satisfied_by: comp__engine
   :derived_from: feat_req__matrix__feature
   :source_code_link: {_URL}/src/core.cpp#L3<>src/core.cpp:3, {_URL}/src/core.h#L1<>src/core.h:1

   The engine shall run.

.. comp_req:: Engine extra
   :id: comp_req__engine__extra
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: invalid
   :version: 1
   :satisfied_by: comp__engine
   :derived_from: feat_req__matrix__feature

   The engine shall do more.

.. comp_req:: Tools script
   :id: comp_req__tools__script
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: valid
   :version: 1
   :satisfied_by: comp__tools
   :derived_from: feat_req__matrix__later
   :source_code_link: {_URL}/tools/run.py#L7<>tools/run.py:7

   The tools shall run.

.. testcase:: test_core
   :id: testcase__core
   :file: src/core_test.cpp
   :result: passed
   :fully_verifies: comp_req__engine__core

.. testcase:: test_core_integration
   :id: testcase__core_integration
   :file: tests/integration/test_core.py
   :result: failed
   :partially_verifies: comp_req__engine__core, feat_req__matrix__feature

.. testcase:: test_script_data
   :id: testcase__script_data
   :file: tests/data/script.json
   :result: skipped
   :partially_verifies: comp_req__tools__script


.. mod_ver_report:: Matrix report
   :id: mod_vrep__matrix
   :version: 1
   :safety: QM
   :security: NO
   :status: valid
   :verification_method: Automated tests
   :belongs_to: mod__matrix
   :covers: feat__matrix

Before the matrix.

.. score-requirements-traceability:: mod_vrep__matrix

After the matrix.

.. toctree::

   versioned
   unknown
   plain
   empty
   not_a_report
""",
    # ``mod_vrep__matrix_v0`` applies to v0.1, so no requirement is in its scope.
    # Its matrix is on the page ``empty``, which holds no Need.
    "versioned": """
Versioned
=========

.. mod_ver_report:: Matrix report before any requirement
   :id: mod_vrep__matrix_v0
   :version: 1
   :safety: QM
   :security: NO
   :status: valid
   :verification_method: Automated tests
   :belongs_to: mod__matrix
   :covers: feat__matrix
   :applies_to_module_version: v0.1
""",
    "unknown": """
Unknown
=======

.. score-requirements-traceability:: mod_vrep__missing
""",
    "plain": """
Plain
=====

A page without a matrix.
""",
    "empty": """
Empty
=====

.. score-requirements-traceability:: mod_vrep__matrix_v0
""",
    # ``comp__engine`` exists, but is no module verification report.
    "not_a_report": """
Not a report
============

.. score-requirements-traceability:: comp__engine
""",
}


def _build(
    root: Path,
    buildername: str,
    conf: str,
    pages: Mapping[str, str],
    warning: io.StringIO | None = None,
) -> dict[str, str]:
    """Build ``pages`` and return the output of each page by name."""
    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setenv("BUILD_WORKSPACE_DIRECTORY", str(root))
        (root / "conf.py").write_text(conf, encoding="utf-8")
        for name, text in pages.items():
            (root / f"{name}.rst").write_text(text, encoding="utf-8")
        app = SphinxTestApp(
            srcdir=root,
            outdir=root / "_build",
            buildername=buildername,
            freshenv=True,
            warning=warning,
        )
        try:
            app.build(force_all=True)
            suffix = ".html" if buildername == "html" else ".txt"
            return {
                name: (app.outdir / f"{name}{suffix}").read_text(encoding="utf-8")
                for name in pages
            }
        finally:
            app.cleanup()


@pytest.fixture(scope="module")
def html_build(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict[str, str], str]:
    """The HTML pages of the matrix project and the build warnings."""
    warning = io.StringIO()
    pages = _build(
        tmp_path_factory.mktemp("matrix_html"), "html", _CONF, _PAGES, warning=warning
    )
    return pages, warning.getvalue()


@pytest.fixture(scope="module")
def pages(html_build: tuple[dict[str, str], str]) -> dict[str, str]:
    """Return the HTML of each page of the HTML build."""
    return html_build[0]


@pytest.fixture(scope="module")
def alternate_page(tmp_path_factory: pytest.TempPathFactory) -> str:
    """Return the HTML of a report built with other table settings."""
    pages = _build(
        tmp_path_factory.mktemp("matrix_alternate_html"),
        "html",
        # The page sizes are invalid, and the table classes hold ``NEEDS_DATATABLES``.
        """
extensions = [
    "sphinx_design",
    "sphinx_needs",
    "score_sphinx_needs_templates",
    "score_metamodel",
]
master_doc = "index"
needs_id_regex = r"^[a-zA-Z0-9_]+$"
needs_table_classes = ["NEEDS_DATATABLES", "matrix-test-table"]
needs_table_page_size = 0
needs_table_page_sizes = [10, -1]
""",
        {
            "index": """
Mixed
=====

.. mod:: Mixed module
   :id: mod__mixed
   :maturity: preview
   :version: 1
   :includes: comp__mixed

.. comp:: Mixed component
   :id: comp__mixed
   :security: NO
   :safety: QM
   :status: valid
   :version: 1

.. comp_req:: Failed and passed
   :id: comp_req__mixed__failed
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: valid
   :version: 1
   :satisfied_by: comp__mixed

   The component shall survive a failure.

.. comp_req:: Passed and disabled
   :id: comp_req__mixed__passed
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: valid
   :version: 1
   :satisfied_by: comp__mixed

   The component shall pass.

.. testcase:: test_mixed_passes
   :id: testcase__mixed_passes
   :file: src/mixed_test.cpp
   :result: passed
   :fully_verifies: comp_req__mixed__failed, comp_req__mixed__passed

.. testcase:: test_mixed_fails
   :id: testcase__mixed_fails
   :file: src/mixed_test.cpp
   :result: failed
   :partially_verifies: comp_req__mixed__failed

.. testcase:: test_mixed_disabled
   :id: testcase__mixed_disabled
   :file: src/mixed_test.cpp
   :result: disabled
   :partially_verifies: comp_req__mixed__passed

.. mod_ver_report:: Mixed report
   :id: mod_vrep__mixed
   :version: 1
   :safety: QM
   :security: NO
   :status: valid
   :verification_method: Automated tests
   :belongs_to: mod__mixed

.. score-requirements-traceability:: mod_vrep__mixed
"""
        },
    )
    return pages["index"]


@dataclass
class _Cell:
    """A cell of a parsed table."""

    classes: list[str]
    text: str = ""
    hrefs: list[str] = field(default_factory=list[str])
    #: The tone of the cell's ``score-badge``, or empty without a badge.
    tone: str = ""


@dataclass
class _Row:
    """A body row of a parsed table."""

    classes: list[str]
    cells: list[_Cell] = field(default_factory=list[_Cell])


@dataclass
class _Table:
    """A parsed table."""

    classes: list[str]
    header: list[str] = field(default_factory=list[str])
    rows: list[_Row] = field(default_factory=list[_Row])
    #: Whether the table is inside a ``score-traceability`` block.
    in_block: bool = False


@dataclass
class _Select:
    """A parsed ``select`` element."""

    attributes: dict[str, str | None]
    #: Each option as ``(optgroup label, value, text)``, the label empty outside a group.
    options: list[tuple[str, str, str]] = field(
        default_factory=list[tuple[str, str, str]]
    )


class _PageParser(HTMLParser):
    """Collect the tables, filters, options and inline scripts of a page."""

    def __init__(self) -> None:
        super().__init__()
        self.tables: list[_Table] = []
        #: The attributes of each ``score-traceability-filters`` block.
        self.filters: list[dict[str, str | None]] = []
        self.options: list[str] = []
        self.selects: list[_Select] = []
        self.inline_scripts: list[str] = []
        self.filters_in_block: list[bool] = []
        self.scripts_in_block: list[bool] = []
        #: The classes of each open ``div``, outermost first.
        self._divs: list[list[str]] = []
        self._optgroup = ""
        self._option: list[str] | None = None
        self._table: _Table | None = None
        self._in_head = False
        self._row: _Row | None = None
        self._cell: _Cell | None = None
        self._in_inline_script = False

    def _in_block(self) -> bool:
        """Return whether the parser is inside a ``score-traceability`` block."""
        return any("score-traceability" in classes for classes in self._divs)

    def _start_filter_tag(
        self, tag: str, attributes: dict[str, str | None], classes: list[str]
    ) -> None:
        """Collect a start tag of the filters."""
        if tag == "div":
            if "score-traceability-filters" in classes:
                self.filters.append(attributes)
                self.filters_in_block.append(self._in_block())
            self._divs.append(classes)
        elif tag == "select":
            self.selects.append(_Select(attributes))
        elif tag == "optgroup":
            self._optgroup = attributes.get("label") or ""
        elif tag == "option":
            if attributes.get("value"):
                self.options.append(str(attributes["value"]))
            if self.selects:
                self._option = [self._optgroup, attributes.get("value") or "", ""]

    def _end_filter_tag(self, tag: str) -> None:
        """Collect an end tag of the filters."""
        if tag == "div" and self._divs:
            self._divs.pop()
        elif tag == "optgroup":
            self._optgroup = ""
        elif tag == "option" and self._option is not None:
            group, value, text = self._option
            self.selects[-1].options.append((group, value, " ".join(text.split())))
            self._option = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        classes = (attributes.get("class") or "").split()
        self._start_filter_tag(tag, attributes, classes)
        if tag == "table":
            self._table = _Table(classes, in_block=self._in_block())
            self.tables.append(self._table)
        elif tag == "thead":
            self._in_head = True
        elif tag == "tr" and self._table is not None:
            self._row = _Row(classes)
        elif tag in ("td", "th") and self._row is not None:
            self._cell = _Cell(classes)
        elif tag == "a" and self._cell is not None:
            self._cell.hrefs.append(attributes.get("href") or "")
        elif tag == "span" and self._cell is not None and "score-badge" in classes:
            self._cell.tone = " ".join(
                name.removeprefix("score-")
                for name in classes
                if name.startswith("score-") and name != "score-badge"
            )
        elif tag == "script" and "src" not in attributes:
            self._in_inline_script = True
            self.inline_scripts.append("")
            self.scripts_in_block.append(self._in_block())

    def handle_endtag(self, tag: str) -> None:
        self._end_filter_tag(tag)
        if tag == "table":
            self._table = None
        elif tag == "thead":
            self._in_head = False
        elif tag in ("td", "th") and self._row is not None and self._cell is not None:
            self._cell.text = " ".join(self._cell.text.split())
            self._row.cells.append(self._cell)
            self._cell = None
        elif tag == "tr" and self._table is not None and self._row is not None:
            if self._in_head:
                self._table.header = [cell.text for cell in self._row.cells]
            else:
                self._table.rows.append(self._row)
            self._row = None
        elif tag == "script":
            self._in_inline_script = False

    def handle_data(self, data: str) -> None:
        if self._option is not None:
            self._option[2] += data
        if self._cell is not None:
            self._cell.text += data
        if self._in_inline_script:
            self.inline_scripts[-1] += data


def _parse(page: str) -> _PageParser:
    """Return the parser after it has read the page."""
    parser = _PageParser()
    parser.feed(page)
    return parser


def _matrix(page: str) -> _Table:
    """Return the only traceability matrix of the page."""
    tables = [
        table
        for table in _parse(page).tables
        if "score-traceability-matrix" in table.classes
    ]
    assert len(tables) == 1, "expected exactly one traceability matrix"
    return tables[0]


def _row_id(row: _Row) -> str:
    """Return the requirement ID of a row."""
    ids = [
        need_id
        for need_id in (
            "feat_req__matrix__feature",
            "feat_req__matrix__later",
            "comp_req__engine__core",
            "comp_req__engine__extra",
            "comp_req__tools__script",
            "comp_req__mixed__failed",
            "comp_req__mixed__passed",
        )
        if need_id in row.cells[0].text
    ]
    assert len(ids) == 1, f"expected one requirement ID in {row.cells[0].text!r}"
    return ids[0]


def _cells_by_column(table: _Table) -> dict[str, dict[str, _Cell]]:
    """The cells of each row by column title, keyed by requirement ID."""
    return {
        _row_id(row): dict(zip(table.header, row.cells, strict=True))
        for row in table.rows
    }


def _filter_classes(row: _Row) -> set[str]:
    """Return the classes of a row that the filters select."""
    return {
        name
        for name in row.classes
        if name.startswith(("group-", "safety-", "status-", "state-", "has-", "lacks-"))
    }


def _tones(page: str, columns: Sequence[str]) -> dict[str, list[str]]:
    """The badge tone of each cell in ``columns``, keyed by requirement ID."""
    return {
        need_id: [row[column].tone for column in columns]
        for need_id, row in _cells_by_column(_matrix(page)).items()
    }


def _matrix_script(page: str) -> str:
    """Return the only matrix script of the page."""
    scripts = [
        script
        for script in _parse(page).inline_scripts
        if ".score-traceability" in script
    ]
    assert len(scripts) == 1, "expected exactly one matrix script"
    return scripts[0]


def _script_options(page: str) -> object:
    """The options that the matrix script passes to ``needstable.js``."""
    match = re.search(r"const options = (.*);", _matrix_script(page))
    assert match, "expected the options in the matrix script"
    return json.loads(match[1])


_NEEDSTABLE_JS = re.compile(
    r'<script[^>]*src="[^"]*sphinx-needs/libs/html/needstable\.js'
)


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_matrix_has_a_column_per_module_language_and_occurring_test_kind(
    pages: dict[str, str],
) -> None:
    """The matrix has columns only for module languages and occurring test kinds."""
    assert _matrix(pages["index"]).header == [
        "Requirement",
        "Group",
        "Safety",
        "Status",
        "C++ code",
        "Python code",
        "C++ tests",
        "Integration tests",
        "Other tests",
        "Failed tests",
        "Verification",
    ]


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_matrix_lists_the_rows_by_group_and_id(pages: dict[str, str]) -> None:
    """Feature requirements come first, then each component, each sorted by ID."""
    assert [_row_id(row) for row in _matrix(pages["index"]).rows] == [
        "feat_req__matrix__feature",
        "feat_req__matrix__later",
        "comp_req__engine__core",
        "comp_req__engine__extra",
        "comp_req__tools__script",
    ]


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_matrix_requirement_cell_links_the_need_and_shows_its_title(
    pages: dict[str, str],
) -> None:
    """The first cell references the requirement and names its title."""
    cell = _cells_by_column(_matrix(pages["index"]))["comp_req__engine__core"][
        "Requirement"
    ]

    assert "Engine core" in cell.text
    assert any(href.endswith("#comp_req__engine__core") for href in cell.hrefs)


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
def test_matrix_counts_hold_plain_numbers(pages: dict[str, str]) -> None:
    """Code and test cells hold only a count, so they sort as numbers."""
    cells = _cells_by_column(_matrix(pages["index"]))
    columns = (
        "C++ code",
        "Python code",
        "C++ tests",
        "Integration tests",
        "Other tests",
        "Failed tests",
    )

    assert {
        need_id: [row[column].text for column in columns]
        for need_id, row in cells.items()
    } == {
        "feat_req__matrix__feature": ["", "", "0", "1", "0", "1"],
        "feat_req__matrix__later": ["", "", "0", "0", "0", "0"],
        "comp_req__engine__core": ["2", "", "1", "1", "0", "1"],
        "comp_req__engine__extra": ["0", "", "0", "0", "0", "0"],
        "comp_req__tools__script": ["", "1", "0", "0", "1", "0"],
    }


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
def test_matrix_marks_a_code_cell_that_does_not_apply_as_na(
    pages: dict[str, str],
) -> None:
    """Only code cells that do not apply to the row are ``na`` cells."""
    cells = _cells_by_column(_matrix(pages["index"]))

    assert {
        need_id: [
            column
            for column in ("C++ code", "Python code")
            if "na" in row[column].classes
        ]
        for need_id, row in cells.items()
    } == {
        "feat_req__matrix__feature": ["C++ code", "Python code"],
        "feat_req__matrix__later": ["C++ code", "Python code"],
        "comp_req__engine__core": ["Python code"],
        "comp_req__engine__extra": ["Python code"],
        "comp_req__tools__script": ["C++ code"],
    }
    assert not any(
        "na" in cell.classes
        for row in cells.values()
        for column, cell in row.items()
        if column not in ("C++ code", "Python code")
    )


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
def test_matrix_shows_group_and_verification_of_each_row(
    pages: dict[str, str],
) -> None:
    """Each row shows its group and its coverage state."""
    cells = _cells_by_column(_matrix(pages["index"]))

    assert {
        need_id: (row["Group"].text, row["Verification"].text)
        for need_id, row in cells.items()
    } == {
        "feat_req__matrix__feature": ("Feature requirements", "partially covered"),
        "feat_req__matrix__later": ("Feature requirements", "not covered"),
        "comp_req__engine__core": ("Engine", "fully covered"),
        "comp_req__engine__extra": ("Engine", "not covered"),
        "comp_req__tools__script": ("Tools", "partially covered"),
    }


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
@pytest.mark.parametrize(
    ("columns", "expected"),
    [
        (
            ("C++ code", "Python code"),
            {
                "feat_req__matrix__feature": ["", ""],
                "feat_req__matrix__later": ["", ""],
                "comp_req__engine__core": ["good", ""],
                "comp_req__engine__extra": ["critical", ""],
                "comp_req__tools__script": ["", "good"],
            },
        ),
        (
            ("C++ tests", "Integration tests", "Other tests"),
            {
                "feat_req__matrix__feature": ["muted", "critical", "muted"],
                "feat_req__matrix__later": ["muted", "muted", "muted"],
                "comp_req__engine__core": ["good", "critical", "muted"],
                "comp_req__engine__extra": ["muted", "muted", "muted"],
                "comp_req__tools__script": ["muted", "muted", "neutral"],
            },
        ),
        (
            ("Failed tests",),
            {
                "feat_req__matrix__feature": ["critical"],
                "feat_req__matrix__later": ["muted"],
                "comp_req__engine__core": ["critical"],
                "comp_req__engine__extra": ["muted"],
                "comp_req__tools__script": ["muted"],
            },
        ),
        (
            ("Verification",),
            {
                "feat_req__matrix__feature": ["warning"],
                "feat_req__matrix__later": ["critical"],
                "comp_req__engine__core": ["good"],
                "comp_req__engine__extra": ["critical"],
                "comp_req__tools__script": ["warning"],
            },
        ),
    ],
    ids=["code", "tests", "failed_tests", "verification"],
)
def test_matrix_cell_tone_follows_the_links_results_and_coverage_of_the_row(
    pages: dict[str, str], columns: tuple[str, ...], expected: dict[str, list[str]]
) -> None:
    """The tone of a count or verification cell follows the links, results and coverage of its row."""
    assert _tones(pages["index"], columns) == expected


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
def test_matrix_test_cell_with_mixed_results_takes_the_worst(
    alternate_page: str,
) -> None:
    """In a test cell, failed outweighs passed and passed outweighs disabled."""
    cells = _cells_by_column(_matrix(alternate_page))

    assert {
        need_id: (row["C++ tests"].text, row["C++ tests"].tone)
        for need_id, row in cells.items()
    } == {
        "comp_req__mixed__failed": ("2", "critical"),
        "comp_req__mixed__passed": ("2", "good"),
    }


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_matrix_rows_carry_the_classes_the_filters_select_by(
    pages: dict[str, str],
) -> None:
    """Each row has a class for each filter option that selects it."""
    table = _matrix(pages["index"])

    assert {_row_id(row): _filter_classes(row) for row in table.rows} == {
        "feat_req__matrix__feature": {
            "group-features",
            "safety-ASIL_B",
            "status-valid",
            "state-partially_covered",
            "lacks-cpp-tests",
            "has-integration-tests",
            "lacks-other-tests",
            "has-failed-tests",
        },
        "feat_req__matrix__later": {
            "group-features",
            "safety-QM",
            "status-valid",
            "state-not_covered",
            "lacks-cpp-tests",
            "lacks-integration-tests",
            "lacks-other-tests",
            "lacks-failed-tests",
        },
        "comp_req__engine__core": {
            "group-comp__engine",
            "safety-ASIL_B",
            "status-valid_inspected",
            "state-fully_covered",
            "has-cpp-code",
            "has-cpp-tests",
            "has-integration-tests",
            "lacks-other-tests",
            "has-failed-tests",
        },
        "comp_req__engine__extra": {
            "group-comp__engine",
            "safety-QM",
            "status-invalid",
            "state-not_covered",
            "lacks-cpp-code",
            "lacks-cpp-tests",
            "lacks-integration-tests",
            "lacks-other-tests",
            "lacks-failed-tests",
        },
        "comp_req__tools__script": {
            "group-comp__tools",
            "safety-QM",
            "status-valid",
            "state-partially_covered",
            "has-python-code",
            "lacks-cpp-tests",
            "lacks-integration-tests",
            "has-other-tests",
            "lacks-failed-tests",
        },
    }


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_matrix_filters_offer_every_row_class_as_an_option(
    pages: dict[str, str],
) -> None:
    """Every filter class of a row is the value of a filter option."""
    page = pages["index"]
    row_classes = set[str]().union(
        *(_filter_classes(row) for row in _matrix(page).rows)
    )

    assert row_classes - set(_parse(page).options) == set()


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_matrix_filters_are_labelled_drop_downs_the_browser_does_not_restore(
    pages: dict[str, str],
) -> None:
    """Each of the five filters has an ``aria-label`` and disables autocomplete."""
    selects = _parse(pages["index"]).selects

    assert [select.attributes.get("aria-label") for select in selects] == [
        "Group",
        "Safety",
        "Status",
        "Verification",
        "Links",
    ]
    for select in selects:
        assert select.attributes.get("class") == "score-traceability-filter"
        assert select.attributes.get("autocomplete") == "off"


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_matrix_links_filter_groups_its_options_by_presence(
    pages: dict[str, str],
) -> None:
    """The links filter has a "With" and a "Without" option per link column."""
    links = _parse(pages["index"]).selects[-1].options

    assert links[0] == ("", "", "Any links")
    assert ("With", "has-cpp-code", "With C++ code") in links
    assert ("Without", "lacks-cpp-code", "Without C++ code") in links
    assert {group for group, _, _ in links[1:]} == {"With", "Without"}
    with_values = [value for group, value, _ in links if group == "With"]
    without_values = [value for group, value, _ in links if group == "Without"]
    assert [value.removeprefix("has-") for value in with_values] == [
        value.removeprefix("lacks-") for value in without_values
    ]


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_matrix_filters_table_and_script_share_one_block(
    pages: dict[str, str],
) -> None:
    """The filters, the table and the script share one ``score-traceability`` block."""
    parser = _parse(pages["index"])
    matrix_tables = [
        table for table in parser.tables if "score-traceability-matrix" in table.classes
    ]
    scripts_in_block = [
        script
        for script, in_block in zip(
            parser.inline_scripts, parser.scripts_in_block, strict=True
        )
        if in_block
    ]

    assert parser.filters_in_block == [True]
    assert [table.in_block for table in matrix_tables] == [True]
    assert len(scripts_in_block) == 1
    assert "needstable" in scripts_in_block[0]


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="error-guessing",
)
def test_matrix_filters_are_hidden_until_the_script_shows_them(
    pages: dict[str, str],
) -> None:
    """The page hides the filters until the script shows them."""
    filters = _parse(pages["index"]).filters

    assert len(filters) == 1
    assert "hidden" in filters[0]


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_matrix_is_followed_by_its_inline_script(pages: dict[str, str]) -> None:
    """An inline script follows the matrix in the same section."""
    index = pages["index"]
    after_table = index.split("score-traceability-matrix", 1)[1].split("</table>", 1)[1]
    # The theme's own inline scripts follow outside the page's sections.
    in_section = after_table.split("</section>", 1)[0]

    assert [script for script in _parse(in_section).inline_scripts if script.strip()]


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_matrix_script_pages_by_the_configured_page_sizes(
    pages: dict[str, str],
) -> None:
    """The script passes the configured page sizes to ``needstable.js``."""
    script = _matrix_script(pages["index"])

    assert "OPTIONS" not in script
    assert '"pageSize": 7' in script
    assert _script_options(pages["index"]) == {
        "pageSize": 7,
        "pageSizes": [7, 14, 0],
    }


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="error-guessing",
)
def test_matrix_script_uses_the_sphinx_needs_defaults_for_invalid_page_sizes(
    alternate_page: str,
) -> None:
    """Invalid page sizes give the Sphinx-Needs defaults, as for a needtable."""
    assert _script_options(alternate_page) == {
        "pageSize": DEFAULT_PAGE_SIZE,
        "pageSizes": list(DEFAULT_PAGE_SIZES),
    }


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_matrix_page_loads_needstable_js(pages: dict[str, str]) -> None:
    """Only a page with a matrix loads ``needstable.js``."""
    assert _NEEDSTABLE_JS.search(pages["index"])
    assert not _NEEDSTABLE_JS.search(pages["plain"])


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="error-guessing",
)
def test_matrix_table_drops_needs_datatables_from_the_configured_table_classes(
    alternate_page: str,
) -> None:
    """The table drops ``NEEDS_DATATABLES`` from ``needs_table_classes``."""
    classes = _matrix(alternate_page).classes

    assert "matrix-test-table" in classes
    assert "NEEDS_DATATABLES" not in classes


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="error-guessing",
)
@pytest.mark.parametrize(
    ("page", "section_id", "report_id"),
    [
        ("unknown", "unknown", "mod_vrep__missing"),
        ("not_a_report", "not-a-report", "comp__engine"),
    ],
    ids=["unknown_id", "need_of_another_type"],
)
def test_matrix_of_an_id_of_no_module_verification_report_is_a_sentence(
    pages: dict[str, str], page: str, section_id: str, report_id: str
) -> None:
    """A matrix of an unknown ID or of a Need of another type is a sentence that names the ID."""
    body = pages[page].split(f'<section id="{section_id}">', 1)[1]

    assert "<table" not in body
    assert f"<p>No module verification report {report_id}.</p>" in body


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="boundary-values",
)
def test_matrix_of_a_report_without_requirements_in_scope_is_a_sentence(
    pages: dict[str, str],
) -> None:
    """A matrix without rows is one sentence without ``needstable.js``."""
    page = pages["empty"]
    body = page.split('<section id="empty">', 1)[1]

    assert "<p>No requirement is in the scope of this report.</p>" in body
    assert "<table" not in body
    assert "score-traceability-filters" not in body
    assert not _NEEDSTABLE_JS.search(page)


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
def test_matrix_is_dropped_by_other_builders(tmp_path: Path) -> None:
    """The text builder writes the page without the matrix."""
    pages = _build(tmp_path, "text", _CONF, _PAGES)

    assert "Before the matrix." in pages["index"]
    assert "After the matrix." in pages["index"]
    for name in ("index", "unknown"):
        assert "Integration tests" not in pages[name]
        assert "Failed tests" not in pages[name]
    assert "mod_vrep__missing" not in pages["unknown"]
    assert "No requirement is in the scope" not in pages["empty"]
    assert "comp__engine" not in pages["not_a_report"]


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="error-guessing",
)
def test_matrix_warns_only_about_wrong_ids_with_their_type_and_location(
    html_build: tuple[dict[str, str], str],
) -> None:
    """Only wrong IDs warn, each with its page and a warning type."""
    _, warnings = html_build
    lines = [
        line
        for line in warnings.splitlines()
        if "no module verification report" in line
    ]

    assert len(lines) == 2
    assert any(
        "unknown.rst" in line
        and "no module verification report mod_vrep__missing" in line
        for line in lines
    )
    assert any(
        "not_a_report.rst" in line
        and "no module verification report comp__engine" in line
        for line in lines
    )
    for line in lines:
        assert "[score_requirements_traceability]" in line


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="interface-test",
    derivation_technique="requirements-analysis",
)
def test_needstable_js_offers_the_api_the_matrix_script_uses() -> None:
    """``needstable.js`` offers the API that the matrix script uses."""
    script = (
        importlib.resources.files("sphinx_needs") / "libs" / "html" / "needstable.js"
    ).read_text(encoding="utf-8")

    assert 'const NEEDSTABLE_VERSION = "1";' in script
    assert (
        "const api = { init: init, initAll: initAll, version: NEEDSTABLE_VERSION };"
        in script
    )
    assert ").needstable = api;" in script
    assert "destroy() {" in script
