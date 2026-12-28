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

import html as html_lib
import re
from collections.abc import Iterable
from pathlib import Path

import pytest
from score_pytest.attribute_plugin import add_test_properties
from sphinx.testing.util import SphinxTestApp
from sphinx.util._serialise import stable_hash  # pyright: ignore[reportPrivateUsage]

import score_sphinx_needs_templates as templates


def _section_text(page: str, section_id: str) -> str:
    """Return the visible text of a rendered section, whitespace collapsed.

    The text ends where the section closes or the next section starts, so
    nested sections are not included.
    """
    body = page.split(f'<section id="{section_id}">', maxsplit=1)[1]
    body = re.split(r"<section id=|</section>", body, maxsplit=1)[0]
    text = html_lib.unescape(re.sub(r"<[^>]+>", " ", body))
    return re.sub(r"\s+", " ", text).strip()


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
