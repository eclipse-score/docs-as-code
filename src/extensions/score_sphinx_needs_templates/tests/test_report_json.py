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
"""Tests for the JSON export of report pages."""

import json
from pathlib import Path
from typing import Any

import pytest
from score_pytest.attribute_plugin import add_test_properties
from sphinx.testing.util import SphinxTestApp

_MODULE_REPORT_PAGE = """
Module
======

.. mod:: Module
   :id: mod__module
   :maturity: preview
   :includes: comp__kvs

.. comp:: KVS
   :id: comp__kvs
   :security: NO
   :safety: ASIL_B
   :status: valid

.. comp_req:: Inspected requirement
   :id: comp_req__kvs__inspected
   :reqtype: Functional
   :security: NO
   :safety: ASIL_B
   :status: valid_inspected
   :satisfied_by: comp__kvs

   The component shall store values.

.. comp_req:: Agreed requirement
   :id: comp_req__kvs__agreed
   :reqtype: Functional
   :security: NO
   :safety: ASIL_B
   :status: valid
   :satisfied_by: comp__kvs

   The component shall load values.

.. comp_arc_sta:: Static view
   :id: comp_arc_sta__kvs__static
   :security: NO
   :safety: QM
   :status: valid
   :belongs_to: comp__kvs

.. workproduct:: Requirements inspection
   :id: wp__requirements_inspect
   :status: valid

.. document:: KVS requirements inspection
   :id: doc__kvs_requirements_inspection
   :status: valid
   :safety: ASIL_B
   :security: NO
   :realizes: wp__requirements_inspect
   :belongs_to: comp__kvs

.. mod_ver_report:: Module verification report
   :id: mod_vrep__module
   :safety: ASIL_B
   :security: NO
   :status: valid
   :verification_method: Automated tests
   :belongs_to: mod__module
   :post_template: module_verification_report
"""

_KVS_COVERAGE: dict[str, Any] = {
    "primary_need_id": "comp__kvs",
    "files": {"total": 2, "measured": 2},
    "lines": {"total": 10, "percent": 80},
    "branches": {"total": None, "percent": None},
}


def _build_report(tmp_path: Path, page: str, report_id: str) -> dict[str, Any]:
    (tmp_path / "conf.py").write_text(
        """
extensions = [
    "sphinx_needs",
    "score_sphinx_needs_templates",
    "score_metamodel",
    "score_coverage",
    "sphinx_design",
]
master_doc = "index"
needs_id_regex = r"^[a-zA-Z0-9_]+$"
""",
        encoding="utf-8",
    )
    (tmp_path / "index.rst").write_text(page, encoding="utf-8")
    # The coverage extension picks its summaries up from the output directory.
    (tmp_path / "_build" / "html").mkdir(parents=True)
    (tmp_path / "_build" / "html" / "coverage_summary.json").write_text(
        json.dumps({"version": 1, "coverage_summaries": [_KVS_COVERAGE]}),
        encoding="utf-8",
    )
    app = SphinxTestApp(
        srcdir=tmp_path,
        outdir=tmp_path / "_build",
        buildername="html",
        freshenv=True,
    )
    try:
        app.build(force_all=True)
        assert "score-report-data" not in app.warning.getvalue()
        path = app.outdir / "_reports" / f"{report_id}.json"
        return json.loads(path.read_text(encoding="utf-8"))
    finally:
        app.cleanup()


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_module_report_json_is_keyed_by_need_ids(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Chart numbers and table rows arrive under the paths the template names."""
    monkeypatch.setenv("BUILD_WORKSPACE_DIRECTORY", str(tmp_path))

    report = _build_report(tmp_path, _MODULE_REPORT_PAGE, "mod_vrep__module")

    assert {key: report[key] for key in ("id", "type", "template", "docname")} == {
        "id": "mod_vrep__module",
        "type": "mod_ver_report",
        "template": "module_verification_report",
        "docname": "index",
    }
    assert report["module"] == "mod__module"
    assert list(report["components"]) == ["comp__kvs"]
    kvs = report["components"]["comp__kvs"]
    # The overview row and the component section extend the same object.
    assert {key: kvs[key] for key in ("title", "safety", "security", "status")} == {
        "title": "KVS",
        "safety": "ASIL_B",
        "security": "NO",
        "status": "valid",
    }

    requirements = kvs["requirements"]
    assert requirements["statistics"] == {
        "ASIL_B": {
            "status": {"valid_inspected": 1, "valid": 1, "invalid": 0},
            "test_coverage": {
                "fully_covered": 0,
                "partially_covered": 0,
                "not_covered": 2,
            },
        },
        # A safety class without Needs has no chart.
        "QM": None,
    }
    assert requirements["items"]["comp_req__kvs__inspected"] == {
        "title": "Inspected requirement",
        "safety": "ASIL_B",
        "status": "valid_inspected",
        # ``:lists:`` columns are lists, also without any value.
        "testlink": [],
    }
    assert set(requirements["items"]) == {
        "comp_req__kvs__inspected",
        "comp_req__kvs__agreed",
    }

    architecture = kvs["architecture"]
    assert architecture["statistics"]["ASIL_B"] is None
    assert architecture["statistics"]["QM"]["status"] == {"valid": 1, "invalid": 0}
    assert list(architecture["items"]) == ["comp_arc_sta__kvs__static"]

    assert kvs["code_coverage"] == _KVS_COVERAGE

    workproducts = kvs["work_products"]
    assert list(workproducts) == [
        "wp__requirements_inspect",
        "wp__sw_arch_verification",
        "wp__sw_implementation_inspection",
        "wp__sw_component_dfa",
        "wp__sw_component_fmea",
    ]
    # Single-column needtables nested in a cell arrive as lists of values.
    assert workproducts["wp__requirements_inspect"] == {
        "kind": "Requirements Inspection",
        "realized_by": ["doc__kvs_requirements_inspection"],
        "status": ["valid"],
    }
    assert workproducts["wp__sw_component_fmea"]["realized_by"] == []


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_report_without_exported_data_gets_no_json(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A report whose template has no ``score-report-data`` gets no JSON file."""
    monkeypatch.setenv("BUILD_WORKSPACE_DIRECTORY", str(tmp_path))
    page = """
.. workproduct:: Platform report work product
   :id: wp__platform_report
   :status: valid

.. document:: Platform verification report
   :id: doc__platform_report
   :status: valid
   :safety: ASIL_B
   :security: NO
   :realizes: wp__platform_report
   :post_template: platform_verification_report
"""

    with pytest.raises(FileNotFoundError):
        _build_report(tmp_path, page, "doc__platform_report")


_MINI_REPORT_TEMPLATE = """
.. score-report-json:: {{ id }}

.. score-report-data:: name
   :value: {{ title }}

.. score-report-data:: rows
   :key: Display Name
   :lists: Tags

   .. list-table::
      :header-rows: 1

      * - Display Name
        - Count
        - Tags
      * - {{ id }}
        - 1
        - alpha; beta
"""

_REPORTS_PAGE = """
Report pages
============

.. toctree::

   extract

.. req:: Report A
   :id: REPORT_A
   :post_template: mini_report

Nested
------

.. req:: Report B
   :id: REPORT_B
   :post_template: mini_report
"""


def _build_pages(tmp_path: Path, index: str) -> Path:
    """Build the pages incrementally and return the report directory."""
    (tmp_path / "index.rst").write_text(index, encoding="utf-8")
    app = SphinxTestApp(srcdir=tmp_path, outdir=tmp_path / "_build", buildername="html")
    try:
        app.build()
        assert "score-report" not in app.warning.getvalue()
        return Path(app.outdir) / "_reports"
    finally:
        app.cleanup()


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_each_report_exports_only_its_own_data(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A report nested below another one or extracted elsewhere keeps its data."""
    monkeypatch.setenv("BUILD_WORKSPACE_DIRECTORY", str(tmp_path))
    (tmp_path / "templates").mkdir()
    (tmp_path / "templates" / "mini_report.need").write_text(
        _MINI_REPORT_TEMPLATE, encoding="utf-8"
    )
    (tmp_path / "conf.py").write_text(
        f"""
extensions = ["sphinx_needs", "score_sphinx_needs_templates"]
master_doc = "index"
needs_template_folder = {str(tmp_path / "templates")!r}
""",
        encoding="utf-8",
    )
    (tmp_path / "extract.rst").write_text(
        """
Extracted report
================

.. needextract::
   :filter: id == "REPORT_A"
""",
        encoding="utf-8",
    )

    reports = _build_pages(tmp_path, _REPORTS_PAGE)

    for report_id, title in (("REPORT_A", "Report A"), ("REPORT_B", "Report B")):
        report = json.loads((reports / f"{report_id}.json").read_text("utf-8"))
        assert report == {
            "id": report_id,
            "type": "req",
            "title": title,
            "template": "mini_report",
            "docname": "index",
            "name": title,
            # ``:key:`` and ``:lists:`` name the columns as they are displayed.
            "rows": {report_id: {"count": "1", "tags": ["alpha", "beta"]}},
        }

    # A report that is no longer exported loses its file, other files stay.
    (reports / "foreign.json").write_text("{}", encoding="utf-8")
    without_b = _REPORTS_PAGE[: _REPORTS_PAGE.index("Nested")]
    reports = _build_pages(tmp_path, without_b)
    assert sorted(path.name for path in reports.iterdir()) == [
        "REPORT_A.json",
        "foreign.json",
    ]
