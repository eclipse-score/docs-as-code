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
"""Tests for joining the exported reports of several builds and pages.

The content of the JSON file is checked by the end-to-end golden file of the
scenario ``reference_integration/modern_module``.
"""

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from docutils import nodes
from docutils.utils import new_document
from score_pytest.attribute_plugin import add_test_properties
from score_sphinx_needs_templates import report_json
from sphinx_needs.directives.needtable import NeedtableRow


@pytest.fixture
def app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """An HTML build whose pages ``a`` and ``b`` have a report Need each."""

    class FakeNeedsData:
        """Knows the report Needs ``report_a`` and ``report_b``."""

        def __init__(self, env: object):
            del env

        def get_needs_view(self) -> dict[str, dict[str, str]]:
            return {
                f"report_{page}": {"title": page, "status": "valid", "docname": page}
                for page in ("a", "b")
            }

    monkeypatch.setattr(report_json, "SphinxNeedsData", FakeNeedsData)
    (tmp_path / "doctrees").mkdir()
    return SimpleNamespace(
        builder=SimpleNamespace(name="html"),
        env=SimpleNamespace(all_docs={"a": 0, "b": 0}),
        doctreedir=tmp_path / "doctrees",
        outdir=tmp_path,
    )


def _write_page(app: Any, docname: str, **values: str) -> None:
    """Let Sphinx write a page that exports ``values`` for its report."""
    page = new_document(docname)
    page += [
        report_json.ReportData(path=[f"report_{docname}", key], value=value)
        for key, value in values.items()
    ]
    report_json._export_page(app, page, docname)  # pyright: ignore[reportPrivateUsage]
    assert not list(page.findall(report_json.ReportData)), "wrapper left on the page"


def _finish_build(app: Any) -> dict[str, Any]:
    """End the build and return the exported reports."""
    report_json._write_reports(app, None)  # pyright: ignore[reportPrivateUsage]
    output = Path(app.outdir, "module_verification_reports.json")
    return json.loads(output.read_text(encoding="utf-8"))["reports"]


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_incremental_build_keeps_reports_of_unchanged_pages(app: Any) -> None:
    """Sphinx does not write unchanged pages again, but their reports stay valid."""
    # Given a build that has written two pages with a report each
    _write_page(app, "a", module="old")
    _write_page(app, "b", module="b")
    _finish_build(app)

    # When the next build writes only one of them
    _write_page(app, "a", module="new")
    reports = _finish_build(app)

    # Then the file has the new values of that page and still the other report
    assert {key: report["module"] for key, report in reports.items()} == {
        "report_a": "new",
        "report_b": "b",
    }


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="equivalence-classes",
)
@pytest.mark.parametrize("change", ["report_removed", "page_removed"])
def test_incremental_build_drops_removed_reports(app: Any, change: str) -> None:
    """A report that the HTML no longer shows must not stay in the JSON."""
    # Given a build that has written two pages with a report each
    _write_page(app, "a", module="a")
    _write_page(app, "b", module="b")
    _finish_build(app)

    # When the report or its whole page is gone in the next build
    if change == "report_removed":
        _write_page(app, "a")
    else:
        del app.env.all_docs["a"]

    # Then only the other report is left
    assert list(_finish_build(app)) == ["report_b"]


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="error-guessing",
)
@pytest.mark.parametrize(
    "path",
    [["report_a", "module"], ["report_a", "module", "id"], ["report_b", "module"]],
    ids=["used_twice", "below_a_text", "report_of_another_page"],
)
def test_wrong_path_is_reported_and_keeps_other_values(
    app: Any, monkeypatch: pytest.MonkeyPatch, path: list[str]
) -> None:
    """A mistake in a template must not silently replace exported values."""
    # Given page ``a`` with a valid export and one with a wrong path
    warnings: list[str] = []
    monkeypatch.setattr(
        report_json.logger,
        "warning",
        lambda message, *args, **_: warnings.append(message % args),
    )
    page = new_document("a")
    page += [
        report_json.ReportData(path=["report_a", "module"], value="valid"),
        report_json.ReportData(path=path, value="wrong"),
    ]

    # When the page is written
    report_json._export_page(app, page, "a")  # pyright: ignore[reportPrivateUsage]

    # Then the build names the wrong path and keeps the valid value
    assert len(warnings) == 1 and "/".join(path) in warnings[0]
    assert {k: r["module"] for k, r in _finish_build(app).items()} == {
        "report_a": "valid"
    }


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="error-guessing",
)
def test_table_is_exported_after_longer_paths_and_with_its_exact_values(
    app: Any,
) -> None:
    """Neither the place on the page nor ``; `` inside a value loses data."""
    # Given a table with two test links, the first containing the separator text
    links = nodes.paragraph()
    links += [
        nodes.Text("test[a; b]"),
        nodes.emphasis("; ", "; "),
        nodes.Text("test_c"),
    ]
    cell = nodes.entry(classes=["needs_testlink"])
    cell += links
    row = NeedtableRow(html_attributes={"data-need-id": "comp__x"})
    row += cell
    table = report_json.ReportData(
        path=["report_a", "components"], value=None, is_table=True, lists=["testlink"]
    )
    table += row
    # And a value inside of the table's path that comes first on the page
    title = report_json.ReportData(
        path=["report_a", "components", "comp__x", "title"], value="X"
    )
    page = new_document("a")
    page += [title, table]

    # When the page is written
    report_json._export_page(app, page, "a")  # pyright: ignore[reportPrivateUsage]

    # Then both are exported, with exactly two links
    assert _finish_build(app)["report_a"]["components"] == {
        "comp__x": {"title": "X", "testlink": ["test[a; b]", "test_c"]}
    }
