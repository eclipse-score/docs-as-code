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
"""Requirements statistics of a module verification report.

The template uses them for the bars and tables of the requirements chapter.
The traceability matrix uses them again at ``doctree-resolved``.
They read only forward links, because the template runs before Sphinx-Needs
creates backlinks.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum, StrEnum
from typing import Any

from src.helper_lib.needlinks import code_link_paths
from src.helper_lib.verification_metrics import (
    CoverageState,
    TestResult,
    coverage_state,
    result_of,
    verifiers_by_target,
)

# A NeedItem also works: the code only uses ``[]`` and ``get``.
Need = Mapping[str, Any]


class Language(Enum):
    """A language and the file extensions of its source files."""

    CPP = ("C++", (".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".hxx"))
    RUST = ("Rust", (".rs",))
    PYTHON = ("Python", (".py",))

    def __init__(self, label: str, suffixes: tuple[str, ...]) -> None:
        self.label = label
        self.suffixes = suffixes

    @property
    def key(self) -> str:
        """The name used in CSS classes, for example ``cpp``."""
        return self.name.lower()

    @classmethod
    def of_file(cls, path: str) -> Language | None:
        """Return the language of a file, or None."""
        lowered = path.lower()
        return next(
            (language for language in cls if lowered.endswith(language.suffixes)),
            None,
        )


class ExtraKind(StrEnum):
    """A kind of test that is not a language."""

    INTEGRATION = "integration"
    OTHER = "other"


TestKind = Language | ExtraKind


def code_counts(need: Need) -> dict[Language, int]:
    """Count the code links of a Need per language. Other files are not counted."""
    paths = code_link_paths(str(need.get("source_code_link") or ""))
    languages = (Language.of_file(path) for path in paths)
    return Counter(language for language in languages if language is not None)


def kind_of_test(testcase: Need) -> TestKind:
    """Return the kind of a test from its ``file``."""
    path = str(testcase.get("file") or "")
    language = Language.of_file(path)
    if path.startswith("tests/integration/"):
        return ExtraKind.INTEGRATION
    elif language is not None:
        return language
    else:
        return ExtraKind.OTHER


def kind_key(kind: TestKind) -> str:
    """Return the name used in CSS classes, for example ``cpp`` or ``integration``."""
    if isinstance(kind, Language):
        return kind.key
    else:
        return kind.value


def kind_title(kind: TestKind) -> str:
    """Return the column title, for example ``C++ tests``."""
    if isinstance(kind, Language):
        return f"{kind.label} tests"
    else:
        return f"{kind.value.capitalize()} tests"


@dataclass
class Group:
    """The feature requirements or the requirements of one component."""

    key: str
    title: str
    requirements: list[Need]
    is_feature: bool = False


@dataclass
class RequirementRow:
    """A requirement with its code links, tests and coverage state.

    ``tests`` holds each test that verifies the requirement once.
    """

    need: Need
    group: Group
    code_counts: dict[Language, int]
    tests: list[Need]
    coverage: CoverageState

    def tests_of(self, kind: TestKind) -> list[Need]:
        """Return the tests of one kind."""
        return [test for test in self.tests if kind_of_test(test) == kind]


#: The name of a bar and the IDs in each of its segments.
Bar = tuple[str, list[list[str]]]


def _ids(rows: Iterable[RequirementRow]) -> list[str]:
    """Return the requirement IDs of the rows."""
    return [str(row.need["id"]) for row in rows]


def _code_applies(
    row: RequirementRow,
    language: Language,
    component_languages: Mapping[str, list[Language]],
) -> bool:
    """Return whether ``row`` should have code in ``language``."""
    if row.group.is_feature:
        return bool(row.code_counts.get(language))
    else:
        return language in component_languages.get(row.group.key, [])


# req-Id: tool_req__docs_test_linkage_metrics
@dataclass
class RequirementStatistics:
    """The data of the requirements chapter of one report. Create it with :meth:`build`."""

    groups: list[Group]
    rows: list[RequirementRow]
    #: Languages with at least one code link, in enum order.
    languages: list[Language]
    #: Languages, then integration, then other. Only kinds that occur.
    test_kinds: list[TestKind]
    #: Each test once, in order of first appearance.
    tests: list[Need]
    tests_by_result: dict[TestResult, list[str]]
    #: The languages of each component, by group key.
    component_languages: dict[str, list[Language]]
    #: For each component and language: requirements with and without code.
    code_bars: list[Bar]
    #: For each group: requirements in each coverage state.
    coverage_bars: list[Bar]
    language_tables: list[tuple[Language, list[str]]]
    group_tables: list[tuple[Group, list[str]]]

    @classmethod
    def build(
        cls, groups: Sequence[Group], needs: Iterable[Need]
    ) -> RequirementStatistics:
        """Create the statistics of ``groups`` from all Needs of the build.

        Empty groups are left out. Rows are sorted by ID within each group.
        """
        needs = list(needs)
        verifiers = verifiers_by_target(needs)
        testcases = {str(n["id"]): n for n in needs if n.get("type") == "testcase"}

        def row_of(group: Group, need: Need) -> RequirementRow:
            """Return the row of a requirement."""
            backlinks = verifiers[str(need["id"])]
            test_ids = dict.fromkeys(
                backlinks["fully_verifies_back"] + backlinks["partially_verifies_back"]
            )
            return RequirementRow(
                need,
                group,
                code_counts(need),
                [testcases[i] for i in test_ids if i in testcases],
                coverage_state(backlinks),
            )

        grouped = [
            (
                group,
                [
                    row_of(group, need)
                    for need in sorted(group.requirements, key=lambda n: str(n["id"]))
                ],
            )
            for group in groups
            if group.requirements
        ]
        rows = [row for _, group_rows in grouped for row in group_rows]

        languages = [
            language
            for language in Language
            if any(row.code_counts.get(language) for row in rows)
        ]
        tests = list({str(t["id"]): t for row in rows for t in row.tests}.values())
        kinds = {kind_of_test(test) for test in tests}
        tests_by_result: dict[TestResult, list[str]] = {
            result: [] for result in TestResult
        }
        for test in tests:
            tests_by_result[result_of(test)].append(str(test["id"]))

        component_languages: dict[str, list[Language]] = {}
        for group, group_rows in grouped:
            if group.is_feature:
                continue
            with_code = [
                language
                for language in languages
                if any(row.code_counts.get(language) for row in group_rows)
            ]
            # A component without code links gets every language, so it shows 0.
            component_languages[group.key] = with_code or languages

        language_tables: list[tuple[Language, list[str]]] = []
        for language in languages:
            ids = _ids(
                r for r in rows if _code_applies(r, language, component_languages)
            )
            language_tables.append((language, ids))

        return cls(
            groups=[group for group, _ in grouped],
            rows=rows,
            languages=languages,
            test_kinds=[kind for kind in (*Language, *ExtraKind) if kind in kinds],
            tests=tests,
            tests_by_result=tests_by_result,
            component_languages=component_languages,
            code_bars=[
                (
                    f"{group.title} {language.label}",
                    [
                        _ids(r for r in group_rows if r.code_counts.get(language)),
                        _ids(r for r in group_rows if not r.code_counts.get(language)),
                    ],
                )
                for group, group_rows in grouped
                for language in component_languages.get(group.key, [])
            ],
            coverage_bars=[
                (
                    group.title,
                    [
                        _ids(r for r in group_rows if r.coverage == state)
                        for state in CoverageState
                    ],
                )
                for group, group_rows in grouped
            ],
            language_tables=language_tables,
            group_tables=[(group, _ids(group_rows)) for group, group_rows in grouped],
        )

    def code_applies(self, row: RequirementRow, language: Language) -> bool:
        """Return whether ``row`` should have code in ``language``.

        A component requirement should have code in every language of its
        component. A feature requirement only in the languages of its own links.
        """
        return _code_applies(row, language, self.component_languages)
