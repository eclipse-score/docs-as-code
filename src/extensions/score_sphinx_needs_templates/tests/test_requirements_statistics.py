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
"""Tests for the requirements statistics of the module verification report."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import pytest
from score_pytest.attribute_plugin import add_test_properties

from score_sphinx_needs_templates.requirements_statistics import (
    ExtraKind,
    Group,
    Language,
    Need,
    RequirementRow,
    RequirementStatistics,
    TestKind,
    code_counts,
    kind_key,
    kind_of_test,
    kind_title,
)


def _link(path: str, line: int = 1) -> str:
    """A code link in the ``url<>path:line`` form."""
    return f"https://github.com/example/repo/blob/main/{path}#L{line}<>{path}:{line}"


def _requirement(
    need_id: str, need_type: str = "comp_req", code: str = "", **fields: Any
) -> Need:
    """A requirement whose verification backlink fields are still empty."""
    need: dict[str, Any] = {
        "id": need_id,
        "type": need_type,
        "title": f"Title of {need_id}",
        "safety": "QM",
        "status": "valid",
        "source_code_link": code,
        "fully_verifies_back": [],
        "partially_verifies_back": [],
    }
    need.update(fields)
    return need


def _testcase(
    need_id: str,
    file: str,
    result: str = "passed",
    fully: Sequence[str] = (),
    partially: Sequence[str] = (),
) -> Need:
    """Return a ``testcase`` Need."""
    return {
        "id": need_id,
        "type": "testcase",
        "file": file,
        "result": result,
        "fully_verifies": list(fully),
        "partially_verifies": list(partially),
    }


def _ids(needs: Sequence[Need]) -> list[str]:
    """Return the IDs of the Needs."""
    return [str(need["id"]) for need in needs]


def _row(
    statistics: RequirementStatistics, group_key: str, need_id: str
) -> RequirementRow:
    """Return the only row of a requirement in a group."""
    rows = [
        row
        for row in statistics.rows
        if row.group.key == group_key and row.need["id"] == need_id
    ]
    assert len(rows) == 1, f"expected one row of {need_id} in {group_key}"
    return rows[0]


@dataclass
class _Module:
    """The groups of a report and all Needs of the build."""

    groups: list[Group]
    needs: list[Need]


@pytest.fixture
def module() -> _Module:
    """A feature group and four components, one of them without requirements."""
    f_linked = _requirement(
        "feat_req__f_linked", "feat_req", code=_link("src/lib.rs", 4)
    )
    f_plain = _requirement("feat_req__f_plain", "feat_req")
    cpp_b = _requirement(
        "comp_req__cpp_b",
        code=", ".join([_link("src/b.cpp", 1), _link("include/b.h", 2)]),
    )
    cpp_a: Need = {"id": "comp_req__cpp_a", "type": "comp_req", "title": "No backlinks"}
    bare = _requirement("comp_req__bare")
    py = _requirement("comp_req__py", code="tools/x.py:3")
    elsewhere = _requirement("comp_req__elsewhere", code=_link("src/other.cpp"))
    groups = [
        Group("features", "Feature requirements", [f_plain, f_linked], is_feature=True),
        Group("comp__cpp", "Cpp component", [cpp_b, cpp_a]),
        Group("comp__empty", "Empty component", []),
        Group("comp__bare", "Bare component", [bare]),
        Group("comp__py", "Py component", [py]),
    ]
    needs: list[Need] = [
        f_linked,
        f_plain,
        cpp_b,
        cpp_a,
        bare,
        py,
        elsewhere,
        _testcase(
            "testcase__data",
            "tests/data/case.json",
            "passed",
            partially=["comp_req__bare"],
        ),
        _testcase(
            "testcase__integration",
            "tests/integration/test_flow.py",
            "failed",
            partially=["comp_req__cpp_b", "feat_req__f_linked"],
        ),
        _testcase(
            "testcase__py_unit",
            "tools/test_x.py",
            "skipped",
            partially=["comp_req__py"],
        ),
        _testcase(
            "testcase__rust_unit",
            "src/lib_test.rs",
            "disabled",
            fully=["feat_req__f_linked[version==1]"],
        ),
        _testcase(
            "testcase__cpp_unit",
            "src/b_test.cpp",
            "passed",
            fully=["comp_req__cpp_b"],
        ),
        _testcase(
            "testcase__unrelated",
            "src/other_test.cpp",
            "failed",
            fully=["comp_req__elsewhere"],
        ),
    ]
    return _Module(groups, needs)


def _build(module: _Module) -> RequirementStatistics:
    """Return the statistics of the module."""
    return RequirementStatistics.build(module.groups, module.needs)


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
@pytest.mark.parametrize(
    ("path", "language"),
    [
        *(
            (f"src/module/file{suffix}", Language.CPP)
            for suffix in (".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".hxx")
        ),
        ("src/module/file.rs", Language.RUST),
        ("src/module/file.py", Language.PYTHON),
        ("src/File.CPP", Language.CPP),
        ("include/A.H", Language.CPP),
        ("src/Lib.RS", Language.RUST),
        ("tools/Run.Py", Language.PYTHON),
        ("docs/index.rst", None),
        ("BUILD", None),
        ("tests/data/case.json", None),
        ("src/module/file.pyc", None),
        ("src/module.py/notes", None),
        ("", None),
    ],
)
def test_language_of_file_follows_the_extension_in_any_case(
    path: str, language: Language | None
) -> None:
    """C and C++ files are C++, ``.rs`` Rust, ``.py`` Python, other files have none."""
    assert Language.of_file(path) is language


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
@pytest.mark.parametrize(
    ("need", "expected"),
    [
        (
            _requirement(
                "comp_req__a",
                code=", ".join(
                    [
                        _link("src/a.cpp"),
                        "include/a.h:2",
                        _link("tools/run.py", 7),
                        "src/lib.rs:4",
                    ]
                ),
            ),
            {Language.CPP: 2, Language.PYTHON: 1, Language.RUST: 1},
        ),
        (
            _requirement(
                "comp_req__a",
                code=", ".join(
                    [_link("src/a.cpp"), _link("docs/index.rst"), "BUILD:1"]
                ),
            ),
            {Language.CPP: 1},
        ),
        ({"id": "comp_req__a", "type": "comp_req"}, {}),
    ],
    ids=["several_languages", "other_files_skipped", "missing"],
)
def test_code_counts_counts_each_code_link_by_the_language_of_its_path(
    need: Need, expected: dict[Language, int]
) -> None:
    """Each code link counts once for the language of its path, other files not at all."""
    assert code_counts(need) == expected


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
@pytest.mark.parametrize(
    ("testcase", "kind"),
    [
        (_testcase("testcase__a", "src/a_test.cpp"), Language.CPP),
        (_testcase("testcase__a", "src/a_test.rs"), Language.RUST),
        (_testcase("testcase__a", "tests/test_a.py"), Language.PYTHON),
        (
            _testcase("testcase__a", "tests/integration/test_a.py"),
            ExtraKind.INTEGRATION,
        ),
        (
            _testcase("testcase__a", "tests/integration/cpp/a_test.cpp"),
            ExtraKind.INTEGRATION,
        ),
        (
            _testcase("testcase__a", "tests/integration_helpers/test_a.py"),
            Language.PYTHON,
        ),
        (_testcase("testcase__a", "tests/data/case.json"), ExtraKind.OTHER),
        (_testcase("testcase__a", ""), ExtraKind.OTHER),
        ({"id": "testcase__a", "type": "testcase"}, ExtraKind.OTHER),
    ],
    ids=[
        "cpp",
        "rust",
        "python",
        "integration",
        "integration_cpp",
        "integration_prefix_only",
        "other_file",
        "empty_file",
        "no_file",
    ],
)
def test_kind_of_test_is_integration_below_the_directory_else_the_language(
    testcase: Need, kind: TestKind
) -> None:
    """A test below ``tests/integration/`` is an integration test, any other has its file's language."""
    assert kind_of_test(testcase) == kind


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
@pytest.mark.parametrize(
    ("kind", "key", "title"),
    [
        (Language.CPP, "cpp", "C++ tests"),
        (Language.RUST, "rust", "Rust tests"),
        (Language.PYTHON, "python", "Python tests"),
        (ExtraKind.INTEGRATION, "integration", "Integration tests"),
        (ExtraKind.OTHER, "other", "Other tests"),
    ],
)
def test_kind_key_and_title_name_each_test_kind(
    kind: TestKind, key: str, title: str
) -> None:
    """Every test kind has a class identifier and a column title."""
    assert (kind_key(kind), kind_title(kind)) == (key, title)


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_build_sorts_rows_by_id_within_groups_in_group_order(module: _Module) -> None:
    """Rows follow the order of the groups, and within a group the requirement IDs."""
    statistics = _build(module)

    assert [(row.group.key, row.need["id"]) for row in statistics.rows] == [
        ("features", "feat_req__f_linked"),
        ("features", "feat_req__f_plain"),
        ("comp__cpp", "comp_req__cpp_a"),
        ("comp__cpp", "comp_req__cpp_b"),
        ("comp__bare", "comp_req__bare"),
        ("comp__py", "comp_req__py"),
    ]


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="boundary-values",
)
def test_build_leaves_out_groups_without_requirements(module: _Module) -> None:
    """A group without requirements has no row, no bar and no table."""
    statistics = _build(module)

    assert [group.key for group in statistics.groups] == [
        "features",
        "comp__cpp",
        "comp__bare",
        "comp__py",
    ]
    assert [name for name, _ in statistics.coverage_bars] == [
        "Feature requirements",
        "Cpp component",
        "Bare component",
        "Py component",
    ]
    assert [group.key for group, _ in statistics.group_tables] == [
        "features",
        "comp__cpp",
        "comp__bare",
        "comp__py",
    ]
    assert not any(name.startswith("Empty") for name, _ in statistics.code_bars)
    assert "comp__empty" not in statistics.component_languages


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_build_gives_a_requirement_in_two_groups_a_row_under_each() -> None:
    """A requirement of two components has a row in each group."""
    shared = _requirement("comp_req__shared", code="src/shared.cpp:1")
    groups = [
        Group("comp__x", "X", [shared]),
        Group("comp__y", "Y", [shared]),
    ]
    test = _testcase(
        "testcase__shared", "src/shared_test.cpp", fully=["comp_req__shared"]
    )

    statistics = RequirementStatistics.build(groups, [shared, test])

    assert [(row.group.key, row.need["id"]) for row in statistics.rows] == [
        ("comp__x", "comp_req__shared"),
        ("comp__y", "comp_req__shared"),
    ]
    assert [_ids(row.tests) for row in statistics.rows] == [
        ["testcase__shared"],
        ["testcase__shared"],
    ]
    assert _ids(statistics.tests) == ["testcase__shared"]


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_build_counts_the_code_links_of_each_row(module: _Module) -> None:
    """A row holds the code links of its requirement per language."""
    statistics = _build(module)

    assert {str(row.need["id"]): row.code_counts for row in statistics.rows} == {
        "feat_req__f_linked": {Language.RUST: 1},
        "feat_req__f_plain": {},
        "comp_req__cpp_a": {},
        "comp_req__cpp_b": {Language.CPP: 2},
        "comp_req__bare": {},
        "comp_req__py": {Language.PYTHON: 1},
    }


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_build_finds_the_tests_of_a_row_through_their_forward_links(
    module: _Module,
) -> None:
    """A row lists every test that links to its requirement, also with a version."""
    statistics = _build(module)

    assert {
        str(row.need["id"]): sorted(_ids(row.tests)) for row in statistics.rows
    } == {
        "feat_req__f_linked": ["testcase__integration", "testcase__rust_unit"],
        "feat_req__f_plain": [],
        "comp_req__cpp_a": [],
        "comp_req__cpp_b": ["testcase__cpp_unit", "testcase__integration"],
        "comp_req__bare": ["testcase__data"],
        "comp_req__py": ["testcase__py_unit"],
    }


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_build_sets_the_coverage_of_a_row_from_its_tests(module: _Module) -> None:
    """The strongest verifying test sets the coverage state of a row."""
    statistics = _build(module)

    assert {str(row.need["id"]): row.coverage for row in statistics.rows} == {
        "feat_req__f_linked": "fully_covered",
        "feat_req__f_plain": "not_covered",
        "comp_req__cpp_a": "not_covered",
        "comp_req__cpp_b": "fully_covered",
        "comp_req__bare": "partially_covered",
        "comp_req__py": "partially_covered",
    }


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="error-guessing",
)
def test_build_lists_a_test_verifying_a_requirement_fully_and_partially_once() -> None:
    """A test linked twice to one requirement is one test of its row."""
    requirement = _requirement("comp_req__a")
    test = _testcase(
        "testcase__twice",
        "src/a_test.cpp",
        fully=["comp_req__a"],
        partially=["comp_req__a"],
    )

    statistics = RequirementStatistics.build(
        [Group("comp__a", "A", [requirement])], [requirement, test]
    )

    assert _ids(statistics.rows[0].tests) == ["testcase__twice"]
    assert statistics.rows[0].coverage == "fully_covered"


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="error-guessing",
)
def test_build_ignores_the_backlink_fields_of_a_requirement() -> None:
    """A row ignores backlinks without a matching test link."""
    requirement = _requirement(
        "comp_req__a",
        fully_verifies_back=["testcase__gone"],
        partially_verifies_back=["testcase__gone"],
    )

    statistics = RequirementStatistics.build(
        [Group("comp__a", "A", [requirement])], [requirement]
    )

    assert statistics.rows[0].tests == []
    assert statistics.rows[0].coverage == "not_covered"
    assert statistics.tests == []


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_tests_of_selects_the_tests_of_a_row_by_kind(module: _Module) -> None:
    """The tests of a row split into its test kinds."""
    statistics = _build(module)
    row = _row(statistics, "comp__cpp", "comp_req__cpp_b")

    assert {
        kind_key(kind): _ids(row.tests_of(kind)) for kind in (*Language, *ExtraKind)
    } == {
        "cpp": ["testcase__cpp_unit"],
        "rust": [],
        "python": [],
        "integration": ["testcase__integration"],
        "other": [],
    }


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_build_collects_the_module_languages_in_enum_order(module: _Module) -> None:
    """Every code link of a row adds its language to the module languages."""
    statistics = _build(module)

    assert statistics.languages == [Language.CPP, Language.RUST, Language.PYTHON]


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
def test_build_takes_languages_only_from_the_requirements_of_the_groups() -> None:
    """A code link of a requirement outside every group adds no language."""
    inside = _requirement("comp_req__inside", code="src/a.cpp:1")
    outside = _requirement("comp_req__outside", code="src/lib.rs:1")

    statistics = RequirementStatistics.build(
        [Group("comp__a", "A", [inside])], [inside, outside]
    )

    assert statistics.languages == [Language.CPP]
    assert [name for name, _ in statistics.code_bars] == ["A C++"]


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_build_orders_test_kinds_languages_first_then_integration_then_other(
    module: _Module,
) -> None:
    """Test kinds follow the enum order, then integration, then other."""
    statistics = _build(module)

    assert statistics.test_kinds == [
        Language.CPP,
        Language.RUST,
        Language.PYTHON,
        ExtraKind.INTEGRATION,
        ExtraKind.OTHER,
    ]


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="equivalence-classes",
)
def test_build_lists_only_the_test_kinds_of_tests_of_a_row() -> None:
    """A test kind gets a column only if a test of a row has it."""
    requirement = _requirement("comp_req__a")
    needs = [
        requirement,
        _testcase("testcase__py", "tests/test_a.py", partially=["comp_req__a"]),
        _testcase("testcase__data", "tests/data/a.json", fully=["comp_req__a"]),
        _testcase("testcase__rust", "src/b_test.rs", fully=["comp_req__other"]),
    ]

    statistics = RequirementStatistics.build(
        [Group("comp__a", "A", [requirement])], needs
    )

    assert statistics.test_kinds == [Language.PYTHON, ExtraKind.OTHER]


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_build_counts_a_test_of_two_requirements_once(module: _Module) -> None:
    """``tests`` and ``tests_by_result`` hold only verifying tests, each once."""
    statistics = _build(module)

    assert sorted(_ids(statistics.tests)) == [
        "testcase__cpp_unit",
        "testcase__data",
        "testcase__integration",
        "testcase__py_unit",
        "testcase__rust_unit",
    ]
    assert {
        result: sorted(ids) for result, ids in statistics.tests_by_result.items()
    } == {
        "passed": ["testcase__cpp_unit", "testcase__data"],
        "failed": ["testcase__integration"],
        "skipped": ["testcase__py_unit", "testcase__rust_unit"],
    }


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="boundary-values",
)
def test_build_without_groups_is_empty() -> None:
    """A report without any requirement has no row, no test and no bar."""
    test = _testcase("testcase__a", "src/a_test.cpp", fully=["comp_req__a"])

    statistics = RequirementStatistics.build([], [test])

    assert statistics.rows == []
    assert statistics.groups == []
    assert statistics.languages == []
    assert statistics.test_kinds == []
    assert statistics.tests == []
    assert statistics.tests_by_result == {"passed": [], "failed": [], "skipped": []}
    assert statistics.code_bars == []
    assert statistics.coverage_bars == []
    assert statistics.language_tables == []
    assert statistics.group_tables == []


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_code_applies_to_a_component_requirement_in_its_components_languages(
    module: _Module,
) -> None:
    """A C++ component expects code of its requirements only in C++."""
    statistics = _build(module)
    row = _row(statistics, "comp__cpp", "comp_req__cpp_a")

    assert statistics.component_languages["comp__cpp"] == [Language.CPP]
    assert {
        language: statistics.code_applies(row, language) for language in Language
    } == {Language.CPP: True, Language.RUST: False, Language.PYTHON: False}


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_code_applies_in_every_module_language_to_a_component_without_code_links(
    module: _Module,
) -> None:
    """A component without code links expects code in every module language."""
    statistics = _build(module)
    row = _row(statistics, "comp__bare", "comp_req__bare")

    assert statistics.component_languages["comp__bare"] == [
        Language.CPP,
        Language.RUST,
        Language.PYTHON,
    ]
    assert all(statistics.code_applies(row, language) for language in Language)


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
@pytest.mark.parametrize(
    ("need_id", "expected"),
    [
        (
            "feat_req__f_linked",
            {Language.CPP: False, Language.RUST: True, Language.PYTHON: False},
        ),
        (
            "feat_req__f_plain",
            {Language.CPP: False, Language.RUST: False, Language.PYTHON: False},
        ),
    ],
    ids=["own_rust_link", "no_link"],
)
def test_code_applies_to_a_feature_requirement_only_in_the_languages_of_its_own_links(
    module: _Module, need_id: str, expected: dict[Language, bool]
) -> None:
    """A feature requirement expects code only in the languages of its own links."""
    statistics = _build(module)
    row = _row(statistics, "features", need_id)

    assert {
        language: statistics.code_applies(row, language) for language in Language
    } == expected


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="boundary-values",
)
def test_build_without_any_code_link_has_no_language_and_no_code_bar() -> None:
    """A module without code links has no language, code bar or language table."""
    requirement = _requirement("comp_req__a")
    test = _testcase("testcase__a", "src/a_test.cpp", fully=["comp_req__a"])

    statistics = RequirementStatistics.build(
        [Group("comp__a", "A", [requirement])], [requirement, test]
    )

    assert statistics.languages == []
    assert statistics.code_bars == []
    assert statistics.language_tables == []
    assert statistics.component_languages == {"comp__a": []}
    assert not any(
        statistics.code_applies(statistics.rows[0], language) for language in Language
    )


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_code_bars_split_each_component_language_into_linked_and_not_linked(
    module: _Module,
) -> None:
    """Each component gets a code bar per language, named after both."""
    statistics = _build(module)

    assert statistics.code_bars == [
        ("Cpp component C++", [["comp_req__cpp_b"], ["comp_req__cpp_a"]]),
        ("Bare component C++", [[], ["comp_req__bare"]]),
        ("Bare component Rust", [[], ["comp_req__bare"]]),
        ("Bare component Python", [[], ["comp_req__bare"]]),
        ("Py component Python", [["comp_req__py"], []]),
    ]


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_coverage_bars_split_each_group_into_coverage_states(module: _Module) -> None:
    """Each group gets a coverage bar in group order."""
    statistics = _build(module)

    assert statistics.coverage_bars == [
        ("Feature requirements", [["feat_req__f_linked"], [], ["feat_req__f_plain"]]),
        ("Cpp component", [["comp_req__cpp_b"], [], ["comp_req__cpp_a"]]),
        ("Bare component", [[], ["comp_req__bare"], []]),
        ("Py component", [[], ["comp_req__py"], []]),
    ]


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_language_tables_list_the_requirements_a_language_applies_to(
    module: _Module,
) -> None:
    """Each language table lists every requirement that needs code in that language."""
    statistics = _build(module)

    assert [
        (language, sorted(ids)) for language, ids in statistics.language_tables
    ] == [
        (Language.CPP, ["comp_req__bare", "comp_req__cpp_a", "comp_req__cpp_b"]),
        (Language.RUST, ["comp_req__bare", "feat_req__f_linked"]),
        (Language.PYTHON, ["comp_req__bare", "comp_req__py"]),
    ]


@add_test_properties(
    partially_verifies=["tool_req__docs_test_linkage_metrics"],
    test_type="requirements-based",
    derivation_technique="requirements-analysis",
)
def test_group_tables_list_the_requirements_of_each_group(module: _Module) -> None:
    """A table per group lists the requirements of the group."""
    statistics = _build(module)

    assert [(group.key, sorted(ids)) for group, ids in statistics.group_tables] == [
        ("features", ["feat_req__f_linked", "feat_req__f_plain"]),
        ("comp__cpp", ["comp_req__cpp_a", "comp_req__cpp_b"]),
        ("comp__bare", ["comp_req__bare"]),
        ("comp__py", ["comp_req__py"]),
    ]
