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
"""Tests for the ``verification_overview`` post-template and its render helper."""

from pathlib import Path
from typing import Any

import pytest
import score_sphinx_needs_templates as templates
from score_pytest.attribute_plugin import add_test_properties
from score_sphinx_needs_templates import verification_overview as overview
from sphinx.testing.util import SphinxTestApp

_PROPS: dict[str, Any] = {
    "partially_verifies": ["tool_req__docs_verification_overview"],
    "test_type": "interface-test",
}


class FakeLink(str):
    def to_link_string(self) -> str:
        return str(self)


class FakeNeed(dict[str, Any]):
    """Need-shaped test double; links are read from the Need's own fields."""

    def __init__(self, need_id: str, need_type: str, **fields: Any):
        super().__init__(id=need_id, type=need_type, **fields)

    def get_links(self, link_name: str, *, as_str: bool) -> list[FakeLink]:
        del as_str
        links: list[str] = self.get(link_name) or []
        return [FakeLink(link) for link in links]

    def get_backlinks(self, link_name: str, *, as_str: bool) -> list[FakeLink]:
        del link_name, as_str
        return []


def _needs(*needs: FakeNeed) -> dict[str, FakeNeed]:
    return {str(need["id"]): need for need in needs}


@pytest.fixture
def platform(monkeypatch: pytest.MonkeyPatch) -> dict[str, FakeNeed]:
    """One Feature with one component of one module, links version-qualified.

    Like in the reread pass, no ``*_verifies_back`` field is filled yet; only
    the tests carry their outgoing links.
    """
    needs = _needs(
        FakeNeed("feat__a", "feat", title="Feature A"),
        FakeNeed(
            "feat_req__a_1",
            "feat_req",
            satisfied_by=["feat__a[version==1]"],
            valid_from="v1.0.0",
            safety="ASIL_B",
            status="valid_inspected",
        ),
        FakeNeed(
            "feat_req__a_2",
            "feat_req",
            satisfied_by=["feat__a"],
            valid_from="v1.0.0",
            safety="QM",
            status="invalid",
        ),
        FakeNeed(
            "feat_req__a_later",
            "feat_req",
            satisfied_by=["feat__a"],
            valid_from="v2.0.0",
            safety="ASIL_B",
            status="valid",
        ),
        FakeNeed(
            "comp__a",
            "comp",
            title="Comp A",
            belongs_to=["feat__a[version==1]"],
        ),
        FakeNeed(
            "comp_req__a",
            "comp_req",
            satisfied_by=["comp__a[version==1]"],
            derived_from=["feat_req__a_1[version==1]"],
            safety="ASIL_B",
            status="valid",
        ),
        FakeNeed("tc__1", "testcase", fully_verifies=["feat_req__a_1[version==1]"]),
        FakeNeed("tc__2", "testcase", partially_verifies=["feat_req__a_2"]),
        FakeNeed("tc__3", "testcase", fully_verifies=["comp_req__a"]),
        FakeNeed(
            "mod__m",
            "mod",
            title="Module M",
            maturity="preview",
            includes=["comp__a[version==1]"],
        ),
        FakeNeed(
            "mod_vrep__m",
            "mod_ver_report",
            belongs_to=["mod__m"],
            applies_to_module_version="v1.0.0",
            docname="m/report",
        ),
        FakeNeed(
            "doc__platform_report",
            "document",
            post_template="platform_verification_report",
            report_version="v1.0",
            docname="platform_report",
        ),
        FakeNeed(
            "doc__a_req_inspection",
            "document",
            realizes=["wp__requirements_inspect[version==1]"],
            belongs_to=["comp__a"],
        ),
    )
    monkeypatch.setattr(templates, "_get_available_needs", lambda: needs)
    return needs


COVERAGE = {
    "comp__a": {
        "lines": {"total": 200, "percent": 90},
        "branches": {"total": 40, "percent": 50},
    }
}
WORKPRODUCTS = [wp_id for wp_id, _ in templates.COMPONENT_WORKPRODUCTS]


def _scope(version: str | None) -> overview.ReportScope:
    return overview.ReportScope(
        version, templates.req_in_report_version, templates.any_req_in_report_version
    )


@add_test_properties(**_PROPS, derivation_technique="requirements-analysis")
def test_feature_row_sums_feature_and_component_figures(
    platform: dict[str, FakeNeed],
) -> None:
    """Version-qualified links count; requirements after ``report_version`` do not."""
    overview_ = overview.collect_feature_rows(
        platform, COVERAGE, WORKPRODUCTS, _scope("v1.0")
    )

    assert overview_.report is platform["doc__platform_report"]
    assert overview_.warnings == []
    [row] = overview_.rows
    assert row.title == "Feature A"
    assert (row.feat_status.valid, row.feat_status.invalid) == (1, 1)
    assert (row.feat_coverage.fully, row.feat_coverage.partially) == (1, 1)
    assert row.components == 1
    assert row.modules == {"mod__m": ("Module M", "preview", platform["mod_vrep__m"])}
    assert (row.comp_status.valid, row.comp_coverage.fully) == (1, 1)
    assert (row.lines.covered, row.lines.total) == (180, 200)
    assert (row.branches.covered, row.branches.total) == (20, 40)
    assert (row.workproducts_found, row.workproducts_expected) == (1, 5)


@add_test_properties(**_PROPS, derivation_technique="boundary-values")
def test_feature_without_requirement_in_scope_is_left_out(
    platform: dict[str, FakeNeed],
) -> None:
    """Only Features with a requirement in the ``report_version`` scope get a row."""
    for req_id in ("feat_req__a_1", "feat_req__a_2"):
        platform[req_id]["valid_from"] = "v2.0.0"

    rows = overview.collect_feature_rows(
        platform, COVERAGE, WORKPRODUCTS, _scope("v1.0")
    ).rows

    assert rows == []


@add_test_properties(**_PROPS, derivation_technique="boundary-values")
def test_without_report_version_every_requirement_counts(
    platform: dict[str, FakeNeed],
) -> None:
    """Unscoped, later requirements count and a scoped report is not linked."""
    overview_ = overview.collect_feature_rows(
        platform, COVERAGE, WORKPRODUCTS, _scope(None)
    )

    [row] = overview_.rows
    assert (row.feat_status.valid, row.feat_status.invalid) == (2, 1)
    # Its Feature anchors may be missing, as it lists only v1.0 Features.
    assert overview_.report is None


@add_test_properties(**_PROPS, derivation_technique="boundary-values")
def test_reports_are_linked_only_for_exactly_one_match(
    platform: dict[str, FakeNeed],
) -> None:
    """No or several reports for the version leave the name unlinked, with a note."""
    platform["mod_vrep__m"]["applies_to_module_version"] = "v2.0"
    platform["doc__platform_report_2"] = FakeNeed(
        "doc__platform_report_2",
        "document",
        post_template="platform_verification_report",
        report_version="v1.0.0",
        docname="platform_report_2",
    )

    overview_ = overview.collect_feature_rows(
        platform, COVERAGE, WORKPRODUCTS, _scope("v1.0")
    )

    assert overview_.report is None
    assert overview_.rows[0].modules == {"mod__m": ("Module M", "preview", None)}
    assert overview_.warnings == [
        "platform verification report: several reports for report_version v1.0 "
        "(doc__platform_report, doc__platform_report_2), not linked",
        "mod__m: no report for applies_to_module_version v1.0 (mod_vrep__m), "
        "not linked",
    ]


@add_test_properties(**_PROPS, derivation_technique="boundary-values")
def test_modules_with_the_same_title_are_both_listed(
    platform: dict[str, FakeNeed],
) -> None:
    """Modules are told apart by ID, so a shared title does not hide one."""
    platform["mod__m2"] = FakeNeed(
        "mod__m2",
        "mod",
        title="Module M",
        maturity="released",
        includes=["comp__a"],
    )

    [row] = overview.collect_feature_rows(
        platform, COVERAGE, WORKPRODUCTS, _scope("v1.0")
    ).rows

    assert row.modules == {
        "mod__m": ("Module M", "preview", platform["mod_vrep__m"]),
        "mod__m2": ("Module M", "released", None),
    }


@add_test_properties(**_PROPS, derivation_technique="equivalence-classes")
def test_coverage_is_weighted_by_size_and_keeps_its_colour_band() -> None:
    """Totals weight components by size; only the shown percentage is rounded."""
    lines = overview.Measured()
    lines.add({"total": 100, "percent": 100})
    lines.add({"total": 300, "percent": 50})
    lines.add({"total": None, "percent": None})
    small = overview.Measured()
    small.add({"total": 16, "percent": 44})

    assert (lines.covered, lines.total) == (250, 400)
    # 7.04 of 16 lines is 44 %, so yellow; rounding to 7 lines first made it red.
    assert overview._measured_dot(small) == overview._dot("44%", overview.YELLOW)  # type: ignore[reportPrivateUsage]


@add_test_properties(**_PROPS, derivation_technique="equivalence-classes")
def test_reports_are_linked_by_role_or_external_url() -> None:
    """Local reports use ``:ref:``/``:doc:``; imported ones their URL."""
    local = FakeNeed("doc__report", "document", docname="platform/report")
    external = FakeNeed(
        "doc__report",
        "document",
        is_external=True,
        external_url="https://example.org/report.html#doc__report",
    )
    link = overview._report_link  # type: ignore[reportPrivateUsage]

    assert link("A_1", None) == "A\\_1"
    assert link("Mod", local) == ":doc:`Mod </platform/report>`"
    assert link("Feat", local, "feat-feat") == ":ref:`Feat <feat-feat>`"
    assert link("Feat", external, "feat-feat") == (
        "`Feat <https://example.org/report.html#feat-feat>`__"
    )


@add_test_properties(**_PROPS, derivation_technique="explorative-testing")
def test_rendered_table_has_one_cell_per_header(
    platform: dict[str, FakeNeed],
) -> None:
    """Every row of the list-table has a cell per header, the total row last."""
    rst = overview.render_overview(
        overview.collect_feature_rows(platform, COVERAGE, WORKPRODUCTS, _scope("v1.0"))
    )

    rows = rst.split("\n   * - ")[1:]
    assert len(rows) == 3
    assert all(
        sum(line.startswith("     -") for line in row.splitlines())
        == len(overview.HEADERS) - 1
        for row in rows
    )
    assert rows[1].startswith(":ref:`Feature A <feat-feature-a>`")
    assert ":doc:`Module M </m/report>` (preview)" in rows[1]
    assert rows[2].startswith("**All features**\n     -\n     - 1")


@add_test_properties(**_PROPS, derivation_technique="explorative-testing")
def test_overview_page_follows_needs_of_other_documents(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The post-template is reread, so an unchanged page shows a new Feature."""
    monkeypatch.setenv("BUILD_WORKSPACE_DIRECTORY", str(tmp_path))
    (tmp_path / "conf.py").write_text(
        "extensions = ['sphinx_needs', 'score_sphinx_needs_templates']\n"
        "master_doc = 'index'\n"
        "needs_id_regex = '^[a-z0-9_]+'\n"
        "needs_extra_options = ['report_version']\n"
        "needs_types = [\n"
        "    dict(directive='feat', title='Feature', prefix='feat__'),\n"
        "    dict(directive='document', title='Document', prefix='doc__'),\n"
        "]\n",
        encoding="utf-8",
    )
    (tmp_path / "index.rst").write_text(
        "Overview\n========\n\n"
        ".. document:: Verification overview\n"
        "   :id: doc__overview\n"
        "   :post_template: verification_overview\n",
        encoding="utf-8",
    )
    # An orphan, not a toctree entry: a toctree would rewrite index.html anyway.
    features = tmp_path / "features.rst"
    features.write_text(
        ":orphan:\n\nFeatures\n========\n\n.. feat:: Alpha\n   :id: feat__alpha\n",
        encoding="utf-8",
    )

    def build() -> str:
        app = SphinxTestApp(
            srcdir=tmp_path, outdir=tmp_path / "_build", buildername="html"
        )
        try:
            app.build()
            return (app.outdir / "index.html").read_text(encoding="utf-8")
        finally:
            app.cleanup()

    first = build()
    assert "score-verification-overview" in first
    assert "Alpha" in first
    assert "Beta" not in first
    features.write_text(
        features.read_text(encoding="utf-8") + "\n.. feat:: Beta\n   :id: feat__beta\n",
        encoding="utf-8",
    )
    assert "Beta" in build()
