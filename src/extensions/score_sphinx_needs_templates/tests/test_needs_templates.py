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
"""Tests for graph traversal helpers used by Sphinx-Needs templates."""

import ast
import html as html_lib
import re
from collections.abc import Iterable
from pathlib import Path

import pytest
from score_pytest.attribute_plugin import add_test_properties
from sphinx.testing.util import SphinxTestApp
from sphinx.util._serialise import stable_hash  # pyright: ignore[reportPrivateUsage]

import score_sphinx_needs_templates as templates


def _section_html(page: str, section_id: str) -> str:
    """Return the HTML of a section, without nested sections."""
    body = page.split(f'<section id="{section_id}">', maxsplit=1)[1]
    return re.split(r"<section id=|</section>", body, maxsplit=1)[0]


def _section_text(page: str, section_id: str) -> str:
    """Return the visible text of a rendered section, whitespace collapsed.

    The text ends where the section closes or the next section starts, so
    nested sections are not included.
    """
    text = html_lib.unescape(re.sub(r"<[^>]+>", " ", _section_html(page, section_id)))
    return re.sub(r"\s+", " ", text).strip()


def _need_rows(page: str, section_id: str) -> dict[str, dict[str, str]]:
    """Return the needtable rows of a section by Need ID, each cell's text by column."""
    return {
        need_id: {
            column: re.sub(r"<[^>]+>", "", cell).strip()
            for column, cell in re.findall(
                r'<td class="needs_(\w+)">(.*?)</td>', row, flags=re.DOTALL
            )
        }
        for need_id, row in re.findall(
            r'<tr class="need[^"]*" data-need-id="([^"]+)">(.*?)</tr>',
            _section_html(page, section_id),
            flags=re.DOTALL,
        )
    }


class FakeLink:
    """Small test double for the Sphinx-Needs link objects."""

    def __init__(self, target: str):
        self.target = target

    def to_link_string(self) -> str:
        return self.target


class FakeNeed(dict[str, str]):
    """Need-shaped test double with independently controlled link indexes.

    Note: This is a simplified test double that doesn't fully implement NeedItem.
    Tests using this class with typed APIs may need type: ignore comments.
    """

    def __init__(
        self,
        need_id: str,
        *,
        backlinks: Iterable[FakeLink] = (),
        links: Iterable[FakeLink] = (),
    ):
        super().__init__(id=need_id, type="test")
        self._backlinks = list(backlinks)
        self._links = list(links)

    def get_backlinks(self, link_name: str, *, as_str: bool) -> list[FakeLink]:
        del link_name, as_str
        return self._backlinks

    def get_links(self, link_name: str, *, as_str: bool) -> list[FakeLink]:
        del link_name, as_str
        return self._links


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_backlinks_merge_indexed_and_new_outgoing_links(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A stale non-empty backlink index must not hide links added later."""
    requirement = FakeNeed(
        "REQ",
        backlinks=[FakeLink("TC-old")],
    )
    old_testcase = FakeNeed("TC-old", links=[FakeLink("REQ")])
    new_testcase = FakeNeed("TC-new", links=[FakeLink("REQ")])
    needs = {need["id"]: need for need in (requirement, old_testcase, new_testcase)}
    monkeypatch.setattr(templates, "_get_available_needs", lambda: needs)

    linked_needs_class = vars(templates)["_LinkedNeeds"]
    linked = linked_needs_class()("REQ", "fully_verifies_back")

    assert [need["id"] for need in linked] == ["TC-old", "TC-new"]


class FakeNeedsData:
    """``SphinxNeedsData`` double that rejects mutable access once frozen."""

    def __init__(self, _env: object, *, frozen: bool, needs: dict[str, FakeNeed]):
        self.needs_is_post_processed = frozen
        self._needs = needs

    def get_needs_mutable(self) -> dict[str, FakeNeed]:
        if self.needs_is_post_processed:
            raise RuntimeError("Needs have already been post-processed and frozen.")
        return self._needs

    def get_needs_view(self) -> dict[str, FakeNeed]:
        return self._needs


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
@pytest.mark.parametrize("frozen", [False, True])
def test_get_available_needs_works_before_and_after_freeze(
    monkeypatch: pytest.MonkeyPatch, frozen: bool
) -> None:
    """Write-phase handlers (``doctree-resolved``) resolve links after the freeze."""
    needs = {"REQ": FakeNeed("REQ")}
    monkeypatch.setattr(templates, "_build_environment", object())
    monkeypatch.setattr(
        templates,
        "SphinxNeedsData",
        lambda env: FakeNeedsData(env, frozen=frozen, needs=needs),
    )

    assert list(templates._get_available_needs()) == ["REQ"]  # type: ignore[reportPrivateUsage]


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_parse_version_pads_missing_patch() -> None:
    """A two-component milestone implies patch ``0`` for comparison purposes."""
    assert templates.parse_version("v0.8") == (0, 8, 0)
    assert templates.parse_version("v1.0.1") == (1, 0, 1)
    assert templates.parse_version("V2.3") == (2, 3, 0)


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_req_in_report_version_unscoped_report_version_always_true() -> None:
    """No ``report_version`` means the report is unscoped ("latest")."""
    need = FakeNeed("feat_req__x")

    assert templates.req_in_report_version(need, None) is True  # type: ignore[reportArgumentType]
    assert templates.req_in_report_version(need, "") is True  # type: ignore[reportArgumentType]


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_req_in_report_version_direct_valid_from_boundary() -> None:
    """``valid_from`` is inclusive: equal or later report_version is in scope."""
    need = FakeNeed("feat_req__x")
    need["valid_from"] = "v0.8"

    assert templates.req_in_report_version(need, "v0.7") is False  # type: ignore[reportArgumentType]
    assert templates.req_in_report_version(need, "v0.8") is True  # type: ignore[reportArgumentType]
    assert templates.req_in_report_version(need, "v0.9") is True  # type: ignore[reportArgumentType]


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_req_in_report_version_malformed_valid_from_is_excluded() -> None:
    """An unparsable ``valid_from`` must not raise; it just excludes the need."""
    need = FakeNeed("feat_req__x")
    need["valid_from"] = "not-a-version"

    assert templates.req_in_report_version(need, "v1.0") is False  # type: ignore[reportArgumentType]


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_req_in_report_version_missing_valid_from_without_derived_from_is_excluded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A requirement with no ``valid_from`` and nothing to inherit from is out."""
    comp_req = FakeNeed("comp_req__x")
    monkeypatch.setattr(
        templates, "_get_available_needs", lambda: {"comp_req__x": comp_req}
    )

    assert templates.req_in_report_version(comp_req, "v1.0") is False  # type: ignore[reportArgumentType]


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_req_in_report_version_comp_req_inherits_via_derived_from(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``comp_req`` has no ``valid_from`` of its own; it inherits its scope from
    the ``feat_req`` it is ``derived_from``."""
    feat_req = FakeNeed("feat_req__x")
    feat_req["valid_from"] = "v0.8"
    comp_req = FakeNeed("comp_req__x", links=[FakeLink("feat_req__x")])
    needs = {"feat_req__x": feat_req, "comp_req__x": comp_req}
    monkeypatch.setattr(templates, "_get_available_needs", lambda: needs)

    assert templates.req_in_report_version(comp_req, "v0.7") is False  # type: ignore[reportArgumentType]
    assert templates.req_in_report_version(comp_req, "v0.8") is True  # type: ignore[reportArgumentType]


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_any_req_in_report_version_unscoped_true_even_for_empty_list() -> None:
    """Unscoped ("latest") reports keep Features/Components with no requirement."""
    assert templates.any_req_in_report_version([], None) is True


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_any_req_in_report_version_scoped_empty_list_is_excluded() -> None:
    """A scoped report has nothing to show for a Feature/Component with no reqs."""
    assert templates.any_req_in_report_version([], "v1.0") is False


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_any_req_in_report_version_true_if_at_least_one_requirement_matches() -> None:
    """Test any req in report version true if at least one requirement matches."""
    out_of_scope = FakeNeed("feat_req__a")
    out_of_scope["valid_from"] = "v2.0"
    in_scope = FakeNeed("feat_req__b")
    in_scope["valid_from"] = "v0.8"

    assert templates.any_req_in_report_version([out_of_scope, in_scope], "v1.0") is True  # type: ignore[reportArgumentType]


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_any_req_in_report_version_false_if_no_requirement_matches() -> None:
    """Test any req in report version false if no requirement matches."""
    a = FakeNeed("feat_req__a")
    a["valid_from"] = "v2.0"
    b = FakeNeed("feat_req__b")
    b["valid_from"] = "v3.0"

    assert templates.any_req_in_report_version([a, b], "v1.0") is False  # type: ignore[reportArgumentType]


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_safety_chart_row_qm_counts_inspected_as_valid() -> None:
    """QM has no inspected segment; ``valid_inspected`` QM Needs count as valid."""
    safety_chart_row = vars(templates)["_SafetyChartRow"]()

    qm = safety_chart_row("Comp", "Requirements", "BASE", "QM", "QM", 1)
    asil = safety_chart_row("Comp", "Requirements", "BASE", "ASIL_B", "ASIL B", 1)

    assert ":labels: valid, invalid" in qm
    assert (
        'BASE and safety == "QM" and (status == "valid" or status == "valid_inspected")'
    ) in qm
    assert 'BASE and safety == "QM" and status == "invalid"' in qm
    assert ":labels: valid_inspected, valid, invalid" in asil
    assert ":colors: #37a12d, #f5c518, #ca2828" in asil
    assert 'BASE and safety == "ASIL_B" and status == "valid_inspected"' in asil
    assert ":class: safety-class-heading safety-asil-b" in asil


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_safety_chart_row_empty_class_renders_one_slim_placeholder() -> None:
    """A class without requirements renders exactly one slim placeholder."""
    safety_chart_row = vars(templates)["_SafetyChartRow"]()

    row = safety_chart_row("Comp", "Requirements", "BASE", "QM", "QM", 0, True)

    assert "score-report-bar" not in row
    assert row.count('<div class="empty-chart">no QM requirements</div>') == 1


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_safety_chart_row_reference_bar_only_on_request() -> None:
    """Reference coverage bars appear only when the option is requested."""
    safety_chart_row = vars(templates)["_SafetyChartRow"]()

    without = safety_chart_row("", "Stakeholder Requirements", "B", "QM", "QM", 2)
    with_ref = safety_chart_row(
        "", "Stakeholder Requirements", "B", "QM", "QM", 2, True, ["a", "b"], ["c"]
    )

    assert "Reference Coverage" not in without
    assert without.count(".. score-report-bar::") == 2
    assert with_ref.count(".. score-report-bar::") == 3
    # All bars of one safety class form a single figure.
    assert with_ref.count(".. score-report-bars::") == 1
    assert 'id in ["a", "b"]' in with_ref
    assert 'id in ["c"]' in with_ref
    # An empty title must not leave a leading blank in the chart title.
    assert ".. score-report-bars:: Stakeholder Requirements (QM)\n" in with_ref


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_chart_legend_is_one_raw_line_with_reference_on_request() -> None:
    """The legend repeats per section, so it is one line with tooltips."""
    chart_legend = vars(templates)["_ChartLegend"]()

    plain = chart_legend()
    with_ref = chart_legend(True)

    assert plain.startswith("\n.. raw:: html\n\n   <div")
    assert plain.count("\n") == 4
    assert "Reference coverage" not in plain
    assert "Reference coverage" in with_ref
    assert 'title="agreed and formally inspected"' in plain
    assert plain.count('class="chart-legend-dot"') == 16


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_chart_legend_explains_every_colour_without_a_tooltip() -> None:
    """Keyboard users cannot open ``title`` tooltips, so a ``<details>`` repeats them."""
    legend = vars(templates)["_ChartLegend"]()(True)
    details = legend.split('<details class="chart-legend-details">', 1)[1]

    for explanation in (
        "agreed and formally inspected",
        "(valid_inspected counts here too)",
        "no verifying test at all",
        "nothing on the level below derives from it",
    ):
        assert f"{explanation}<" in details
    assert details.startswith("<summary>")


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_safety_chart_row_indent_nests_every_line() -> None:
    """``indent`` nests the chart into a grid item without touching blank lines."""
    safety_chart_row = vars(templates)["_SafetyChartRow"]()

    flat = safety_chart_row("", "Requirements", "B", "QM", "QM", 2)
    nested = safety_chart_row("", "Requirements", "B", "QM", "QM", 2, indent=6)

    assert nested == "".join(
        f"      {line}\n" if line else "\n" for line in flat.splitlines()
    )


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_render_context_helpers_hash_the_same_in_every_build(tmp_path: Path) -> None:
    """Every value that the extension adds to the render context has no address."""
    (tmp_path / "conf.py").write_text(
        'extensions = ["sphinx_needs", "score_sphinx_needs_templates"]\n',
        encoding="utf-8",
    )
    (tmp_path / "index.rst").write_text("Index\n=====\n", encoding="utf-8")
    app = SphinxTestApp(srcdir=tmp_path, outdir=tmp_path / "_build")
    try:
        render_context = dict(app.config.needs_render_context)
    finally:
        app.cleanup()

    assert "module_report" in render_context
    for key, value in render_context.items():
        # Why str(): Sphinx hashes a config value with ``str(value)``. A
        # memory address in it changes the hash on each run.
        assert " at 0x" not in str(value), key
    for value in render_context.values():
        if isinstance(value, templates._StableReprHelper):  # pyright: ignore[reportPrivateUsage]
            # Why a second instance: it has a different memory address, as the
            # same helper has in a separate build process.
            assert stable_hash(value) == stable_hash(type(value)())


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_id_filter_list_renders_quoted_literal() -> None:
    """The id filter list is rendered as a quoted JSON-like literal."""
    id_filter_list = vars(templates)["_IdFilterList"]()

    assert id_filter_list(["a", "b"]) == '["a", "b"]'
    assert id_filter_list([]) == "[]"


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="boundary-values",
)
def test_id_filter_list_escapes_quotes_and_backslashes() -> None:
    """An ID with quotes, backslashes or line breaks renders as one exact literal."""
    id_filter_list = vars(templates)["_IdFilterList"]()
    ids = [
        'testcase__a["x"]_1',
        "testcase__b[\\xe9]_2",
        "testcase__\u00e9_3",
        "testcase__c[\u2028\x85\u2029\n]_4",
        "testcase__d[\U0001f600]_5",
    ]

    rendered = id_filter_list(ids)

    assert len(rendered.splitlines()) == 1
    assert ast.literal_eval(rendered) == ids


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_workproduct_rows_filter_by_owner_then_slug() -> None:
    """Workproduct rows filter by owner before falling back to the id slug."""
    workproduct_rows = vars(templates)["_WorkproductRows"]()

    rows = workproduct_rows(
        "comp__my_comp", "My_Comp", [["wp__dfa", "DFA"], ["wp__fmea", "FMEA"]]
    )

    assert rows.count("      * - :need:`") == 2
    assert "        - DFA\n" in rows
    assert (
        rows.count(
            '("comp__my_comp" in [b.split("[")[0] for b in belongs_to]'
            ' or (not belongs_to and "mycomp" in id.replace("_", "").lower()))'
        )
        == 4
    )
    assert rows.count('and "wp__fmea" in [r.split("[")[0] for r in realizes]') == 2


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_workproduct_rows_filter_prefers_belongs_to_over_id() -> None:
    """A matching belongs_to value wins over the id-slug fallback."""
    rows = vars(templates)["_WorkproductRows"]()(
        "comp__engine_core", "Engine Core", [["wp__dfa", "DFA"]]
    )
    doc_filter = rows.split(":filter: ", 1)[1].split("\n", 1)[0]

    def matches(
        doc_id: str, belongs_to: list[str], realizes: tuple[str, ...] = ("wp__dfa",)
    ) -> bool:
        # sphinx-needs evaluates non-trivial filters with eval() on the Need fields.
        need: dict[str, object] = {
            "type": "document",
            "id": doc_id,
            "realizes": list(realizes),
            "belongs_to": belongs_to,
        }
        return eval(doc_filter, need)

    assert matches("doc__owned_dfa", ["comp__engine_core"])
    assert not matches("doc__enginecore_dfa", ["comp__other"])
    assert matches(
        "doc__owned_dfa", ["comp__engine_core[version==1]"], ("wp__dfa[version==1]",)
    )


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_tool_qualification_matrix_groups_shared_requirements(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Render shared tool requirements in the qualification matrix.

    A tool requirement is reusable across project use cases. This fixture models
    two use cases, each with a different LOW-confidence malfunction, while both
    malfunctions violate the same tool requirement. The matrix must expose the
    three verification categories and place the unlinked requirement in the
    corresponding column for each malfunction.

    This is an integration test because the category assignment and table
    structure are produced by the Jinja post-template.
    """
    monkeypatch.setenv("BUILD_WORKSPACE_DIRECTORY", str(tmp_path))
    (tmp_path / "conf.py").write_text(
        """
extensions = ["sphinx_needs", "score_sphinx_needs_templates", "score_metamodel"]
master_doc = "index"
needs_id_regex = r"^[a-zA-Z0-9_]+$"
""",
        encoding="utf-8",
    )
    (tmp_path / "index.rst").write_text(
        """
.. doc_tool:: Shared requirement report
   :id: doc_tool__shared_requirement_report
   :status: evaluated
   :security_affected: NO
   :tool_version: v1
   :post_template: tool_qualification_report

.. gd_req:: Shared process requirement
   :id: gd_req__shared_requirement

   The process shall preserve shared qualification evidence.

.. tool_req:: Shared tool requirement
   :id: tool_req__shared_requirement
   :satisfies: gd_req__shared_requirement

   The tool shall satisfy the shared capability.

.. tool_usecase:: First use case
   :id: tool_usecase__shared_requirement_first
   :belongs_to: doc_tool__shared_requirement_report

   The tool is used to prepare the first project artifact.

   .. potential_tool_malfunction:: First malfunction
      :id: potential_tool_malfunction__shared_requirement_first
      :violates: tool_req__shared_requirement
      :safety_affected: YES
      :detection_sufficient: NO
      :safety_measures: Independent review

.. tool_usecase:: Second use case
   :id: tool_usecase__shared_requirement_second
   :belongs_to: doc_tool__shared_requirement_report

   The tool is used to prepare the second project artifact.

   .. potential_tool_malfunction:: Second malfunction
      :id: potential_tool_malfunction__shared_requirement_second
      :violates: tool_req__shared_requirement
      :safety_affected: YES
      :detection_sufficient: NO
      :safety_measures: Independent review
""",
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
        html = (app.outdir / "index.html").read_text(encoding="utf-8")
    finally:
        app.cleanup()

    purpose_section = html.split('<section id="purpose-and-intended-use">', maxsplit=1)[
        1
    ].split('<section id="conclusion">', maxsplit=1)[0]
    assert "<table" not in purpose_section
    assert "First use case" in purpose_section
    assert "The tool is used to prepare the first project artifact." in purpose_section
    assert 'href="#tool_usecase__shared_requirement_first"' in purpose_section
    assert "First malfunction" not in purpose_section
    assert "safety_affected" not in purpose_section

    evaluation_section = html.split('<section id="evaluation-overview">', maxsplit=1)[
        1
    ].split('<section id="tool-qualification-matrix">', maxsplit=1)[0]
    assert "Violates" not in evaluation_section
    assert "Safety affected" in evaluation_section
    assert "SCORE TCL" in evaluation_section
    assert "<em>Capability being evaluated.</em>" in evaluation_section
    assert "table.tool-qualification-report tbody a" in evaluation_section
    assert "LOW" in evaluation_section
    assert "First use case (" not in evaluation_section
    assert "First malfunction (" not in evaluation_section
    assert '<div class="line">First use case</div>' in evaluation_section
    assert (
        '<div class="line"><a class="reference internal" '
        'href="#tool_usecase__shared_requirement_first" '
        'title="tool_usecase__shared_requirement_first">'
        '<em class="xref need">tool_usecase__shared_requirement_first</em></a></div>'
        in evaluation_section
    )
    assert 'href="#tool_usecase__shared_requirement_first"' in evaluation_section
    assert (
        'href="#potential_tool_malfunction__shared_requirement_first"'
        in evaluation_section
    )

    matrix_section = html.split('<section id="tool-qualification-matrix">', maxsplit=1)[
        1
    ]
    assert "Fully verified tool requirements" in matrix_section
    assert "Partially verified tool requirements" in matrix_section
    assert "Unverified tool requirements" in matrix_section
    assert "Tool requirements (with testlinks)" not in matrix_section
    assert "Tool requirements (without testlinks)" not in matrix_section
    assert matrix_section.index("First use case") < matrix_section.index(
        "First malfunction"
    )
    assert (
        matrix_section.count(
            '<a class="reference internal" '
            'href="#tool_req__shared_requirement" '
            'title="tool_req__shared_requirement">'
            '<em class="xref need">tool_req__shared_requirement</em></a>'
        )
        == 2
    )
    conclusion = _section_text(html, "conclusion")
    derivation = _section_text(html, "how-the-conclusion-is-derived")
    assert (
        "The tool must be qualified ( tcl: LOW ): "
        "2 of its 2 potential malfunctions can affect safety" in conclusion
    )
    assert "Qualification scope: 1 tool requirement to be verified" in conclusion
    assert (
        "Verification: 0 are linked to a fully verifying testcase, "
        "0 only to partially verifying ones, 1 to none. "
        "No testcase verifies them yet." in conclusion
    )
    assert "Coverage: 0 of 2 malfunctions are fully covered" in conclusion
    assert "2 of 2 potential malfunctions can affect safety; for 2 of these" in (
        derivation
    )
    # This project is not built through Bazel, so the report has no Bazel
    # module whose other tool requirements and testcases it could count.
    assert "Outside this report" not in conclusion
    assert "Outside this report" not in derivation
    assert '<section id="verifying-testcases">' not in html
    assert '<section id="not-covered-by-this-report">' not in html
    assert '<section id="qualification-evidence">' not in html
    assert '<section id="traceability-evidence">' not in html


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_platform_report_gap_table_is_report_version_scoped(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The gap table lists requirements lacking an *in-scope* reference.

    A stakeholder requirement that is only referenced by a feature requirement
    outside the report's ``report_version`` counts as a gap, because the
    reference coverage bar classifies it as "not referenced" too. Both are
    rendered from the same pre-scoped ID list, so they cannot disagree.
    """
    monkeypatch.setenv("BUILD_WORKSPACE_DIRECTORY", str(tmp_path))
    (tmp_path / "conf.py").write_text(
        """
extensions = [
    "sphinx_needs",
    "score_sphinx_needs_templates",
    "score_metamodel",
    "sphinx_design",
]
master_doc = "index"
needs_id_regex = r"^[a-zA-Z0-9_]+$"
""",
        encoding="utf-8",
    )
    (tmp_path / "index.rst").write_text(
        """
.. workproduct:: Platform report work product
   :id: wp__platform_report
   :status: valid

.. document:: Platform verification report
   :id: doc__platform_report
   :status: valid
   :safety: ASIL_B
   :security: NO
   :realizes: wp__platform_report
   :report_version: v1.0
   :post_template: platform_verification_report

.. stkh_req:: Referenced stakeholder requirement
   :id: stkh_req__referenced
   :reqtype: Functional
   :safety: ASIL_B
   :security: NO
   :status: valid
   :rationale: Referenced by an in-scope feature requirement.
   :valid_from: v0.8

   The platform shall satisfy the referenced stakeholder need.

.. stkh_req:: Stakeholder requirement referenced out of scope only
   :id: stkh_req__only_out_of_scope
   :reqtype: Functional
   :safety: ASIL_B
   :security: NO
   :status: valid
   :rationale: Referenced only by an out-of-scope feature requirement.
   :valid_from: v0.8

   The platform shall satisfy the out-of-scope referenced stakeholder need.

.. feat:: Scoped feature
   :id: feat__scoped
   :security: NO
   :safety: ASIL_B
   :status: valid

.. feat_req:: In-scope feature requirement
   :id: feat_req__in_scope
   :reqtype: Functional
   :security: NO
   :safety: ASIL_B
   :status: valid
   :satisfied_by: feat__scoped
   :derived_from: stkh_req__referenced
   :valid_from: v0.8

   This requirement is inside the report version scope.

.. feat_req:: Out-of-scope feature requirement
   :id: feat_req__out_of_scope
   :reqtype: Functional
   :security: NO
   :safety: ASIL_B
   :status: valid
   :satisfied_by: feat__scoped
   :derived_from: stkh_req__only_out_of_scope
   :valid_from: v2.0

   This requirement is outside the report version scope.
""",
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
        html = (app.outdir / "index.html").read_text(encoding="utf-8")
    finally:
        app.cleanup()

    assert "Not referenced by feature requirements" in html
    gap_table = html.split("Not referenced by feature requirements", 1)[1].split(
        '<section id="features"', 1
    )[0]
    # Referenced only outside the report scope, so it still counts as a gap.
    assert 'href="#stkh_req__only_out_of_scope"' in gap_table
    assert 'href="#stkh_req__referenced"' not in gap_table


def _render_tool_report(tmp_path: Path, needs_rst: str) -> str:
    """Render a ``doc_tool`` report followed by *needs_rst* and return the HTML."""
    (tmp_path / "conf.py").write_text(
        """
extensions = ["sphinx_needs", "score_sphinx_needs_templates", "score_metamodel"]
master_doc = "index"
needs_id_regex = r"^[a-zA-Z0-9_]+$"
""",
        encoding="utf-8",
    )
    (tmp_path / "index.rst").write_text(
        """
.. doc_tool:: Report
   :id: doc_tool__report
   :status: evaluated
   :security_affected: NO
   :tool_version: v1
   :post_template: tool_qualification_report

"""
        + needs_rst,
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
        return (app.outdir / "index.html").read_text(encoding="utf-8")
    finally:
        app.cleanup()


_UNASSESSED_MALFUNCTION = """
.. tool_req:: Open tool requirement
   :id: tool_req__open

   The tool shall satisfy a capability whose malfunction is not assessed.

.. tool_usecase:: Use case
   :id: tool_usecase__report
   :belongs_to: doc_tool__report

   The tool is used to prepare a project artifact.

   .. potential_tool_malfunction:: Malfunction without detection assessment
      :id: potential_tool_malfunction__unassessed
      :violates: tool_req__open
      :safety_affected: YES
      :safety_measures: Independent review
"""


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_tool_qualification_report_without_detection_assessment_is_open(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A safety-relevant malfunction without a detection assessment.

    The report must not conclude that qualification is unnecessary, because
    the missing assessment could still turn out to be insufficient detection.
    The metamodel rejects this input in a real build, so it cannot be an
    end-to-end scenario; the report is still rendered while authors work on it.
    """
    monkeypatch.setenv("BUILD_WORKSPACE_DIRECTORY", str(tmp_path))
    html = _render_tool_report(tmp_path, _UNASSESSED_MALFUNCTION)

    conclusion = _section_text(html, "conclusion")
    derivation = _section_text(html, "how-the-conclusion-is-derived")
    assert "The tool cannot be classified yet" in conclusion
    assert "tcl: HIGH" not in conclusion
    assert "does not need to be qualified" not in conclusion
    assert "the tool confidence level cannot be determined" in derivation
    # A single malfunction is not counted as "1 of 1".
    assert "The potential malfunction can affect safety." in derivation
    # The violated requirement is neither in nor out of scope yet.
    assert (
        "Qualification scope. No malfunction is known to need qualification yet. "
        "Whether 1 tool requirement belongs to the scope is still open" in derivation
    )
    # The per-malfunction classification agrees with the conclusion.
    overview = html.split('<section id="evaluation-overview">', 1)[1]
    assert "<td><p>open</p></td>" in overview
    assert "<td><p>HIGH</p></td>" not in overview


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_tool_qualification_report_keeps_unassessed_requirements_open(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Requirements of an unassessed malfunction are not out of scope.

    Another malfunction already forces qualification. The requirement violated
    only by the unassessed malfunction may still belong to the qualification
    scope, so it must not be explained as needing no qualification.
    """
    monkeypatch.setenv("BUILD_WORKSPACE_DIRECTORY", str(tmp_path))
    html = _render_tool_report(
        tmp_path,
        _UNASSESSED_MALFUNCTION
        + """
   .. potential_tool_malfunction:: Malfunction needing qualification
      :id: potential_tool_malfunction__low
      :violates: tool_req__checked
      :safety_affected: YES
      :detection_sufficient: NO
      :safety_measures: None

.. tool_req:: Checked tool requirement
   :id: tool_req__checked

   The tool shall satisfy the evaluated capability.
""",
    )

    conclusion = _section_text(html, "conclusion")
    derivation = _section_text(html, "how-the-conclusion-is-derived")
    assert "The tool must be qualified" in conclusion
    assert "Qualification scope: 1 tool requirement to be verified" in conclusion
    assert (
        "Whether 1 other tool requirement belongs to the scope is still open: "
        "only malfunctions without a detection assessment violate it." in derivation
    )
    assert "further tool requirement" not in derivation


_CODE_URL = "https://github.com/example/repo/blob/main"


def _build_module_report_page(root: Path, index: str) -> str:
    """Return the HTML page of ``index``, with entities decoded."""
    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setenv("BUILD_WORKSPACE_DIRECTORY", str(root))
        # Without sphinx_design the template's dropdowns and grids drop their content.
        (root / "conf.py").write_text(
            """
extensions = [
    "sphinx_design",
    "sphinx_needs",
    "score_sphinx_needs_templates",
    "score_metamodel",
]
master_doc = "index"
needs_id_regex = r"^[a-zA-Z0-9_]+$"
""",
            encoding="utf-8",
        )
        (root / "index.rst").write_text(index, encoding="utf-8")
        app = SphinxTestApp(
            srcdir=root,
            outdir=root / "_build",
            buildername="html",
            freshenv=True,
        )
        try:
            app.build(force_all=True)
            page = (app.outdir / "index.html").read_text(encoding="utf-8")
        finally:
            app.cleanup()
    return html_lib.unescape(page)


@pytest.fixture(scope="module")
def module_report_page(tmp_path_factory: pytest.TempPathFactory) -> str:
    """A module verification report without a version."""
    return _build_module_report_page(
        # ``comp__report_quiet`` has no code link, so it counts as implemented in C++.
        # ``testcase__other_fails`` verifies a requirement outside the module.
        tmp_path_factory.mktemp("module_report"),
        f"""
Report
======

.. mod:: Report module
   :id: mod__report_module
   :maturity: preview
   :version: 1
   :includes: comp__report_component, comp__report_quiet

.. feat:: Report feature
   :id: feat__report_feature
   :security: NO
   :safety: QM
   :status: valid
   :version: 1

.. mod_ver_report:: Report module verification report
   :id: mod_vrep__report_module
   :version: 1
   :safety: QM
   :security: NO
   :status: valid
   :verification_method: Automated tests
   :belongs_to: mod__report_module
   :covers: feat__report_feature
   :post_template: module_verification_report

.. comp:: Report component
   :id: comp__report_component
   :security: NO
   :safety: QM
   :status: valid
   :version: 1

.. comp:: Quiet component
   :id: comp__report_quiet
   :security: NO
   :safety: QM
   :status: valid
   :version: 1

.. comp:: Other component
   :id: comp__report_other
   :security: NO
   :safety: QM
   :status: valid
   :version: 1

.. feat_req:: Verified feature requirement
   :id: feat_req__report__verified
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: valid
   :version: 1
   :satisfied_by: feat__report_feature
   :valid_from: v1.0

   The feature shall be verified.

.. feat_req:: Untested feature requirement
   :id: feat_req__report__untested
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: valid
   :version: 1
   :satisfied_by: feat__report_feature
   :valid_from: v1.0

   The feature shall be verified later.

.. comp_req:: Linked requirement
   :id: comp_req__report__linked
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: valid
   :version: 1
   :satisfied_by: comp__report_component
   :source_code_link: {_CODE_URL}/src/linked.cpp#L3<>src/linked.cpp:3

   The component shall be implemented.

.. comp_req:: Unlinked requirement
   :id: comp_req__report__unlinked
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: valid
   :version: 1
   :satisfied_by: comp__report_component

   The component shall be implemented later.

.. comp_req:: Safety requirement
   :id: comp_req__report__asil
   :reqtype: Functional
   :security: NO
   :safety: ASIL_B
   :status: valid
   :version: 1
   :satisfied_by: comp__report_component

   The component shall be safe.

.. comp_req:: Quiet requirement
   :id: comp_req__report__quiet
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: valid
   :version: 1
   :satisfied_by: comp__report_quiet

   The quiet component shall be implemented.

.. comp_req:: Other requirement
   :id: comp_req__report__other
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: valid
   :version: 1
   :satisfied_by: comp__report_other

   The other component shall be implemented.

.. testcase:: test_report_passes
   :id: testcase__report_passes
   :file: tests/test_report.py
   :result: passed
   :fully_verifies: comp_req__report__linked

.. testcase:: test_report_fails
   :id: testcase__report_fails
   :file: tests/test_report.py
   :result: failed
   :partially_verifies: comp_req__report__unlinked, comp_req__report__asil

.. testcase:: test_report_disabled
   :id: testcase__report_disabled
   :file: tests/test_report.py
   :result: disabled
   :partially_verifies: comp_req__report__linked

.. testcase:: test_report_quiet_passes
   :id: testcase__report_quiet_passes
   :file: tests/test_report.py
   :result: passed
   :fully_verifies: comp_req__report__quiet

.. testcase:: test_report_feature_passes
   :id: testcase__report_feature_passes
   :file: tests/integration/test_feature.py
   :result: passed
   :fully_verifies: feat_req__report__verified

.. testcase:: test_other_fails
   :id: testcase__other_fails
   :file: tests/test_other.py
   :result: failed
   :fully_verifies: comp_req__report__other
""",
    )


def _headings(page: str) -> list[tuple[int, str]]:
    """The level and the text of every section heading of ``page``, in order."""
    return [
        (int(level), text.strip())
        for level, text in re.findall(r'<h([1-6])>([^<]*)<a class="headerlink"', page)
    ]


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_module_report_has_a_requirements_statistics_chapter_before_the_components(
    module_report_page: str,
) -> None:
    """The statistics chapter comes before the components and has fixed sections."""
    headings = _headings(module_report_page)
    chapter = headings[
        headings.index((2, "Requirements Statistics")) : headings.index(
            (2, "Components")
        )
        + 1
    ]

    assert chapter == [
        (2, "Requirements Statistics"),
        (3, "Traceability Matrix"),
        (3, "Implementation"),
        (4, "C++ Code Links"),
        (3, "Verification"),
        (4, "Verification of Feature requirements"),
        (4, "Verification of Report component"),
        (4, "Verification of Quiet component"),
        (3, "Test Results"),
        (4, "Failed Tests"),
        (4, "Skipped and Disabled Tests"),
        (2, "Components"),
    ]


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
@pytest.mark.parametrize(
    ("section", "expected"),
    [
        (
            "c-code-links",
            [
                "comp_req__report__asil",
                "comp_req__report__linked",
                "comp_req__report__quiet",
                "comp_req__report__unlinked",
            ],
        ),
        (
            "verification-of-feature-requirements",
            ["feat_req__report__untested", "feat_req__report__verified"],
        ),
        (
            "verification-of-report-component",
            [
                "comp_req__report__asil",
                "comp_req__report__linked",
                "comp_req__report__unlinked",
            ],
        ),
        ("verification-of-quiet-component", ["comp_req__report__quiet"]),
    ],
)
def test_module_report_requirement_tables_list_the_requirements_of_their_section(
    module_report_page: str, section: str, expected: list[str]
) -> None:
    """The table of a language or a group lists the requirements of its section and no other."""
    assert sorted(_need_rows(module_report_page, section)) == expected


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="error-guessing",
)
def test_module_report_component_section_keeps_the_anchor_of_its_title(
    module_report_page: str,
) -> None:
    """A component section keeps its title slug next to its ``comp-`` label."""
    for slug, title in (
        ("report-component", "Report component"),
        ("quiet-component", "Quiet component"),
    ):
        assert re.search(
            rf'<section id="{slug}">\s*<span id="comp-{slug}"></span>\s*<h3>{title}<',
            module_report_page,
        ), f"expected the section {slug} with the label comp-{slug}"


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_module_report_traceability_section_holds_the_matrix(
    module_report_page: str,
) -> None:
    """The traceability section holds the matrix of the report."""
    section = module_report_page.split('<section id="traceability-matrix">', 1)[1]
    section = section.split('<section id="implementation">', 1)[0]

    assert "score-traceability-matrix" in section
    assert 'href="#comp_req__report__quiet"' in section


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_module_report_code_links_bar_per_component_and_language(
    module_report_page: str,
) -> None:
    """A component without code links counts as not linked in the module language."""
    assert (
        'alt="Code links — '
        "Report component C++: linked 1, not linked 2; "
        'Quiet component C++: linked 0, not linked 1"'
    ) in module_report_page
    assert (
        "No component requirement in the scope of this report has a code link."
        not in module_report_page
    )


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
@pytest.mark.parametrize(
    "description",
    [
        "Verification — "
        "Feature requirements: fully covered 1, partially covered 0, not covered 1; "
        "Report component: fully covered 1, partially covered 2, not covered 0; "
        "Quiet component: fully covered 1, partially covered 0, not covered 0",
        "Test results — Linked tests: passed 3, failed 1, skipped 1",
    ],
    ids=["verification", "test_results"],
)
def test_module_report_bar_chart_shows_the_statistics_of_the_report(
    module_report_page: str, description: str
) -> None:
    """The verification bars and the test results bar describe the requirements and tests of the report."""
    assert f'alt="{description}"' in module_report_page


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_module_report_lists_the_failed_linked_tests(module_report_page: str) -> None:
    """The failed tests section lists only failed tests of the module."""
    section = _section_text(module_report_page, "failed-tests")

    assert "test_report_fails" in section
    assert "test_other_fails" not in section
    assert "test_report_passes" not in section
    assert "No linked test failed." not in section


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_module_report_lists_skipped_and_disabled_tests_with_their_count(
    module_report_page: str,
) -> None:
    """The dropdown names the number of skipped tests and shows the result of each."""
    section = _section_text(module_report_page, "skipped-and-disabled-tests")
    rows = _need_rows(module_report_page, "skipped-and-disabled-tests")

    assert "Show skipped and disabled tests (1)" in section
    assert "test_report_disabled" in section
    assert list(rows) == ["testcase__report_disabled"]
    assert rows["testcase__report_disabled"]["result"] == "disabled"
    assert "test_report_fails" not in section


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_module_report_component_sections_have_no_link_statistics(
    module_report_page: str,
) -> None:
    """Only the statistics chapter shows code link and test result statistics."""
    headings = _headings(module_report_page)
    components = headings[headings.index((2, "Components")) :]

    assert "Test Results" not in [text for _, text in components]
    # A bar is described as "<bar name>: <segment> <count>, ...".
    assert "Code Links:" not in module_report_page
    assert "Test Results:" not in module_report_page
    assert module_report_page.count("Show skipped and disabled tests") == 1


@pytest.fixture(scope="module")
def versioned_module_report_page(tmp_path_factory: pytest.TempPathFactory) -> str:
    """A module verification report for v1.0."""
    return _build_module_report_page(
        tmp_path_factory.mktemp("versioned_module_report"),
        # Only the v2.0 requirements have a failed test and a skipped test.
        """
Report
======

.. mod:: Versioned module
   :id: mod__versioned_module
   :maturity: preview
   :version: 1
   :includes: comp__versioned_component

.. feat:: Versioned feature
   :id: feat__versioned_feature
   :security: NO
   :safety: QM
   :status: valid
   :version: 1

.. mod_ver_report:: Versioned module verification report
   :id: mod_vrep__versioned_module
   :version: 1
   :safety: QM
   :security: NO
   :status: valid
   :verification_method: Automated tests
   :belongs_to: mod__versioned_module
   :covers: feat__versioned_feature
   :applies_to_module_version: v1.0
   :post_template: module_verification_report

.. comp:: Versioned component
   :id: comp__versioned_component
   :security: NO
   :safety: QM
   :status: valid
   :version: 1

.. feat_req:: Old feature requirement
   :id: feat_req__versioned__old
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: valid
   :version: 1
   :satisfied_by: feat__versioned_feature
   :valid_from: v1.0

   The feature shall work.

.. feat_req:: New feature requirement
   :id: feat_req__versioned__new
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: valid
   :version: 1
   :satisfied_by: feat__versioned_feature
   :valid_from: v2.0

   The feature shall work better.

.. comp_req:: Old requirement
   :id: comp_req__versioned__old
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: valid
   :version: 1
   :satisfied_by: comp__versioned_component
   :derived_from: feat_req__versioned__old

   The component shall work.

.. comp_req:: New requirement
   :id: comp_req__versioned__new
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: valid
   :version: 1
   :satisfied_by: comp__versioned_component
   :derived_from: feat_req__versioned__new

   The component shall work better.

.. testcase:: test_versioned_old_passes
   :id: testcase__versioned_old_passes
   :file: tests/test_versioned.py
   :result: passed
   :fully_verifies: comp_req__versioned__old

.. testcase:: test_versioned_new_fails
   :id: testcase__versioned_new_fails
   :file: tests/test_versioned.py
   :result: failed
   :fully_verifies: comp_req__versioned__new

.. testcase:: test_versioned_feature_new_skipped
   :id: testcase__versioned_feature_new_skipped
   :file: tests/test_versioned.py
   :result: skipped
   :fully_verifies: feat_req__versioned__new
""",
    )


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
def test_versioned_module_report_counts_only_tests_of_requirements_in_scope(
    versioned_module_report_page: str,
) -> None:
    """Tests of requirements outside the version count in no result."""
    assert (
        'alt="Test results — Linked tests: passed 1, failed 0, skipped 0"'
        in versioned_module_report_page
    )
    assert "No linked test failed." in _section_text(
        versioned_module_report_page, "failed-tests"
    )
    assert "Show skipped and disabled tests" not in versioned_module_report_page
    chapter = versioned_module_report_page.split(
        '<section id="requirements-statistics">', 1
    )[1].split('<section id="components">', 1)[0]
    assert "test_versioned_new_fails" not in chapter


@pytest.fixture(scope="module")
def untested_module_report_page(tmp_path_factory: pytest.TempPathFactory) -> str:
    """A module verification report without tests or covered features."""
    return _build_module_report_page(
        tmp_path_factory.mktemp("untested_module_report"),
        f"""
Report
======

.. mod:: Untested module
   :id: mod__untested_module
   :maturity: preview
   :version: 1
   :includes: comp__untested_component

.. mod_ver_report:: Untested module verification report
   :id: mod_vrep__untested_module
   :version: 1
   :safety: QM
   :security: NO
   :status: valid
   :verification_method: Automated tests
   :belongs_to: mod__untested_module
   :post_template: module_verification_report

.. comp:: Untested component
   :id: comp__untested_component
   :security: NO
   :safety: QM
   :status: valid
   :version: 1

.. comp_req:: Untested requirement
   :id: comp_req__untested__linked
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: valid
   :version: 1
   :satisfied_by: comp__untested_component
   :source_code_link: {_CODE_URL}/src/untested.cpp#L1<>src/untested.cpp:1

   The component shall be tested.
""",
    )


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="boundary-values",
)
def test_module_report_without_tests_says_so(
    untested_module_report_page: str,
) -> None:
    """A report without tests shows a sentence instead of a test results bar."""
    section = _section_text(untested_module_report_page, "test-results")

    assert "No test verifies a requirement of this report." in section
    assert 'alt="Test results' not in untested_module_report_page
    assert (4, "Failed Tests") not in _headings(untested_module_report_page)


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
def test_module_report_intro_names_feature_requirements_only_for_covered_features(
    module_report_page: str, untested_module_report_page: str
) -> None:
    """The intro names feature requirements only if the report covers a feature."""
    covering = _section_text(module_report_page, "requirements-statistics")
    plain = _section_text(untested_module_report_page, "requirements-statistics")

    assert (
        "verified: the requirements of the features the report covers and the "
        "requirements of its components." in covering
    )
    assert "verified: the requirements of its components." in plain
    assert "the requirements of the features" not in plain


@pytest.fixture(scope="module")
def feature_code_module_report_page(tmp_path_factory: pytest.TempPathFactory) -> str:
    """A module verification report with a code link only in a feature requirement."""
    return _build_module_report_page(
        tmp_path_factory.mktemp("feature_code_module_report"),
        f"""
Report
======

.. mod:: Feature code module
   :id: mod__feature_code_module
   :maturity: preview
   :version: 1
   :includes: comp__feature_code_component

.. feat:: Feature with code
   :id: feat__feature_code
   :security: NO
   :safety: QM
   :status: valid
   :version: 1

.. mod_ver_report:: Feature code module verification report
   :id: mod_vrep__feature_code_module
   :version: 1
   :safety: QM
   :security: NO
   :status: valid
   :verification_method: Automated tests
   :belongs_to: mod__feature_code_module
   :covers: feat__feature_code
   :post_template: module_verification_report

.. comp:: Feature code component
   :id: comp__feature_code_component
   :security: NO
   :safety: QM
   :status: valid
   :version: 1

.. feat_req:: Linked feature requirement
   :id: feat_req__feature_code__linked
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: valid
   :version: 1
   :satisfied_by: feat__feature_code
   :valid_from: v1.0
   :source_code_link: {_CODE_URL}/src/feature.rs#L1<>src/feature.rs:1

   The feature shall be implemented.
""",
    )


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
def test_module_report_lists_the_code_links_of_a_feature_requirement_without_bars(
    feature_code_module_report_page: str,
) -> None:
    """A code link of a feature requirement adds a language table but no bar."""
    page = feature_code_module_report_page

    assert (
        "No component requirement in the scope of this report has a code link."
        in _section_text(page, "implementation")
    )
    assert 'alt="Code links' not in page
    assert (4, "Rust Code Links") in _headings(page)
    assert list(_need_rows(page, "rust-code-links")) == [
        "feat_req__feature_code__linked"
    ]


@pytest.fixture(scope="module")
def out_of_scope_module_report_page(tmp_path_factory: pytest.TempPathFactory) -> str:
    """A module verification report without requirements in its scope."""
    return _build_module_report_page(
        tmp_path_factory.mktemp("out_of_scope_module_report"),
        # The only requirement has no version, so it is not in the scope of v0.1.
        """
Report
======

.. mod:: Future module
   :id: mod__future_module
   :maturity: preview
   :version: 1
   :includes: comp__future_component

.. mod_ver_report:: Future module verification report
   :id: mod_vrep__future_module
   :version: 1
   :safety: QM
   :security: NO
   :status: valid
   :verification_method: Automated tests
   :belongs_to: mod__future_module
   :applies_to_module_version: v0.1
   :post_template: module_verification_report

.. comp:: Future component
   :id: comp__future_component
   :security: NO
   :safety: QM
   :status: valid
   :version: 1

.. comp_req:: Future requirement
   :id: comp_req__future__new
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: valid
   :version: 1
   :satisfied_by: comp__future_component

   The component shall exist in a later version.
""",
    )


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="boundary-values",
)
def test_module_report_without_requirements_in_scope_says_so(
    out_of_scope_module_report_page: str,
) -> None:
    """Without requirements in scope, the chapter is one sentence."""
    page = out_of_scope_module_report_page
    section = _section_text(page, "requirements-statistics")

    assert "No requirement is in the scope of this report." in section
    assert (3, "Traceability Matrix") not in _headings(page)
    assert 'alt="Verification' not in page
    assert 'class="score-traceability-matrix' not in page
