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
import json
from pathlib import Path
from typing import Any

from score_pytest.attribute_plugin import add_test_properties

from src.docs_cli.sarif_summary import classify, generate_summary


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="equivalence-classes",
)
def test_findings_are_assigned_and_classified(tmp_path: Path) -> None:
    """Findings are assigned through the code-file lists and classified per source."""
    lists = tmp_path / "lists.json"
    lists.write_text(
        json.dumps(
            {
                "version": 1,
                "code_file_lists": [
                    {
                        "primary_need_id": "comp__a",
                        "files": [
                            {"repository": "_main", "path": "src/a.cc"},
                            {"repository": "_main", "path": "src/b.cc"},
                        ],
                    }
                ],
            }
        )
    )
    reports = tmp_path / "static-analysis-report"
    reports.mkdir()

    def result(path: str, rule: str, **extra: object) -> dict[str, object]:
        location = {"physicalLocation": {"artifactLocation": {"uri": path}}}
        return {"ruleId": rule, "locations": [location], **extra}

    (reports / "lint.sarif").write_text(
        json.dumps(
            {
                "version": "2.1.0",
                "runs": [
                    {
                        "tool": {"driver": {"name": "ClangTidy"}},
                        "results": [
                            result("src/a.cc", "bugprone-branch-clone"),
                            result("src/a.cc", "modernize-use-nodiscard"),
                            result("src/a.cc", "readability-x", suppressions=[{}]),
                            result("other/c.cc", "bugprone-branch-clone"),
                        ],
                    },
                    {
                        "tool": {
                            "driver": {
                                "name": "CodeQL",
                                "semanticVersion": "2.21.4",
                                "rules": [
                                    {
                                        "id": "cpp/misra/x",
                                        "properties": {
                                            "tags": [
                                                "external/misra/obligation/required"
                                            ]
                                        },
                                    }
                                ],
                            }
                        },
                        "results": [result("src/b.cc", "cpp/misra/x", level="error")],
                    },
                ],
            }
        )
    )

    output = generate_summary(lists, reports, tmp_path / "summary.json")

    data = json.loads(output.read_text())
    assert data["unassigned"] == 1
    assert data["tools"][1] == {"name": "CodeQL", "version": "2.21.4", "results": 1}
    (summary,) = data["static_analysis_summaries"]
    assert summary["findings"] == {"critical": 0, "high": 1, "medium": 1, "low": 1}
    assert summary["suppressed"] == 1
    assert summary["files"] == {"total": 2, "with_findings": 2}


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="boundary-values",
)
def test_security_severity_scores_and_class_names() -> None:
    """Numeric and named security-severity values classify, other values fall through."""

    def rule(value: object) -> dict[str, Any]:
        return {"properties": {"security-severity": value}}

    assert classify({}, rule("9.0")) == "critical"
    assert classify({}, rule(8.9)) == "high"
    assert classify({}, rule("4.0")) == "medium"
    assert classify({}, rule("3.9")) == "low"
    assert classify({}, rule("High")) == "high"
    assert classify({"level": "note"}, rule("severe")) == "low"


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="equivalence-classes",
)
def test_indexed_artifacts_rules_and_result_kinds(tmp_path: Path) -> None:
    """Indexed artifacts and rules resolve; pending suppressions and passes are handled."""
    lists = tmp_path / "lists.json"
    lists.write_text(
        json.dumps(
            {
                "version": 1,
                "code_file_lists": [
                    {
                        "primary_need_id": "comp__a",
                        "files": [{"repository": "_main", "path": "src/a.cc"}],
                    }
                ],
            }
        )
    )
    reports = tmp_path / "static-analysis-report"
    reports.mkdir()
    location = {"physicalLocation": {"artifactLocation": {"index": 0}}}
    second = {
        "physicalLocation": {
            "artifactLocation": {"index": 0},
            "region": {"startLine": 2},
        }
    }
    (reports / "lint.sarif").write_text(
        json.dumps(
            {
                "version": "2.1.0",
                "runs": [
                    {
                        "tool": {
                            "driver": {
                                "name": "ClangTidy",
                                "rules": [{"id": "modernize-use-nodiscard"}],
                            }
                        },
                        "artifacts": [{"location": {"uri": "src/a.cc"}}],
                        "results": [
                            {"ruleIndex": 0, "locations": [location]},
                            {
                                "ruleIndex": 0,
                                "locations": [second],
                                "suppressions": [{"status": "underReview"}],
                            },
                            {"ruleIndex": 0, "kind": "pass", "locations": [location]},
                        ],
                    }
                ],
            }
        )
    )

    output = generate_summary(lists, reports, tmp_path / "summary.json")

    data = json.loads(output.read_text())
    assert data["unassigned"] == 0
    (summary,) = data["static_analysis_summaries"]
    assert summary["findings"] == {"critical": 0, "high": 0, "medium": 0, "low": 2}
    assert summary["suppressed"] == 0
    assert summary["top_rules"] == [
        {
            "tool": "ClangTidy",
            "rule": "modernize-use-nodiscard",
            "classification": "low",
            "count": 2,
        }
    ]


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="equivalence-classes",
)
def test_rules_lint_reports(tmp_path: Path) -> None:
    """rules_lint writes one SARIF run per target, without rule ids for clang-tidy and ruff."""
    lists = tmp_path / "lists.json"
    lists.write_text(
        json.dumps(
            {
                "version": 1,
                "code_file_lists": [
                    {
                        "primary_need_id": "comp__a",
                        "files": [
                            {"repository": "_main", "path": "src/a.h"},
                            {"repository": "_main", "path": "tools/x.py"},
                        ],
                    }
                ],
            }
        )
    )
    reports = tmp_path / "static-analysis-report"
    reports.mkdir()

    def finding(path: str, line: int, text: str, level: str) -> dict[str, object]:
        region = {"startLine": line, "startColumn": 1}
        location: dict[str, object] = {
            "physicalLocation": {"artifactLocation": {"uri": path}, "region": region}
        }
        return {"level": level, "message": {"text": text}, "locations": [location]}

    header = finding("src/a.h", 3, "bad [bugprone-macro-parentheses]", "warning")
    style = finding(
        "src/a.h", 4, "x [readability-braces,-warnings-as-errors]", "warning"
    )
    runs: list[dict[str, object]] = [
        {"tool": {"driver": {"name": "ClangTidy"}}, "results": [header, style]},
        {"tool": {"driver": {"name": "ClangTidy"}}, "results": [header]},
        {"tool": {"driver": {"name": "ClangTidy"}}, "results": []},
        {
            "tool": {"driver": {"name": "Ruff"}},
            "results": [
                finding("tools/x.py", 1, "F401 [*] `os` imported but unused", "error"),
                finding("tools/x.py", 9, "E501 Line too long (130 > 120)", "error"),
            ],
        },
    ]
    (reports / "lint.sarif").write_text(json.dumps({"version": "2.1.0", "runs": runs}))

    output = generate_summary(lists, reports, tmp_path / "summary.json")

    data = json.loads(output.read_text())
    assert data["tools"] == [
        {"name": "ClangTidy", "version": None, "results": 2},
        {"name": "Ruff", "version": None, "results": 2},
    ]
    (summary,) = data["static_analysis_summaries"]
    assert summary["findings"] == {"critical": 0, "high": 1, "medium": 1, "low": 2}
    assert {(r["rule"], r["classification"]) for r in summary["top_rules"]} == {
        ("bugprone-macro-parentheses", "high"),
        ("readability-braces", "low"),
        ("F401", "medium"),
        ("E501", "low"),
    }


def _lists(tmp_path: Path, *paths: str, repository: str = "_main") -> Path:
    lists = tmp_path / "lists.json"
    files = [{"repository": repository, "path": path} for path in paths]
    lists.write_text(
        json.dumps(
            {
                "version": 1,
                "code_file_lists": [{"primary_need_id": "comp__a", "files": files}],
            }
        )
    )
    return lists


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="equivalence-classes",
)
def test_uri_base_ids_and_absolute_paths_resolve_to_the_workspace(
    tmp_path: Path,
) -> None:
    """uriBaseId chains and absolute paths below the source root become workspace paths."""
    lists = _lists(tmp_path, "src/a.cc", "src/b.cc")
    reports = tmp_path / "static-analysis-report"
    reports.mkdir()

    def result(line: int, **location: str) -> dict[str, object]:
        physical: dict[str, Any] = {
            "artifactLocation": location,
            "region": {"startLine": line},
        }
        return {"ruleId": "r", "locations": [{"physicalLocation": physical}]}

    run: dict[str, Any] = {
        "tool": {"driver": {"name": "CodeQL"}},
        "originalUriBaseIds": {
            "%SRCROOT%": {"uri": "file:///work/project/"},
            "SRC": {"uri": "src/", "uriBaseId": "%SRCROOT%"},
        },
        "results": [
            result(1, uri="a.cc", uriBaseId="SRC"),
            result(2, uri="src/b.cc", uriBaseId="%SRCROOT%"),
            result(3, uri="file:///work/project/src/a.cc"),
            result(4, uri="file:///elsewhere/src/a.cc"),
            result(5, uri="src/b.cc", uriBaseId="UNKNOWN"),
        ],
    }
    (reports / "codeql.sarif").write_text(json.dumps({"runs": [run]}))

    output = generate_summary(
        lists, reports, tmp_path / "summary.json", source_root=Path("/work/project")
    )

    data = json.loads(output.read_text())
    assert data["unassigned"] == 1
    (summary,) = data["static_analysis_summaries"]
    assert summary["files"] == {"total": 2, "with_findings": 2}
    assert sum(summary["findings"].values()) == 4


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="error-guessing",
)
def test_duplicate_stays_open_if_any_copy_is_open(tmp_path: Path) -> None:
    """A duplicated finding counts once and stays open unless every copy is suppressed."""
    lists = _lists(tmp_path, "src/a.h")
    location = {"physicalLocation": {"artifactLocation": {"uri": "src/a.h"}}}
    open_copy: dict[str, Any] = {"ruleId": "r", "locations": [location]}
    suppressed_copy: dict[str, Any] = {
        **open_copy,
        "suppressions": [{"status": "accepted"}],
    }

    orders: list[list[dict[str, Any]]] = [
        [suppressed_copy, open_copy],
        [open_copy, suppressed_copy],
    ]
    for order in orders:
        reports = tmp_path / f"reports_{len(list(tmp_path.iterdir()))}"
        reports.mkdir()
        runs: list[dict[str, Any]] = [
            {"tool": {"driver": {"name": "ClangTidy"}}, "results": [r]} for r in order
        ]
        (reports / "lint.sarif").write_text(json.dumps({"runs": runs}))

        data = json.loads(
            generate_summary(lists, reports, tmp_path / "summary.json").read_text()
        )
        (summary,) = data["static_analysis_summaries"]
        assert sum(summary["findings"].values()) == 1
        assert summary["suppressed"] == 0

    both_suppressed: dict[str, Any] = {
        "runs": [
            {
                "tool": {"driver": {"name": "ClangTidy"}},
                "results": [suppressed_copy, suppressed_copy],
            }
        ]
    }
    reports = tmp_path / "reports_suppressed"
    reports.mkdir()
    (reports / "lint.sarif").write_text(json.dumps(both_suppressed))
    data = json.loads(
        generate_summary(lists, reports, tmp_path / "summary.json").read_text()
    )
    (summary,) = data["static_analysis_summaries"]
    assert sum(summary["findings"].values()) == 0
    assert summary["suppressed"] == 1


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="equivalence-classes",
)
def test_repository_directories_hold_bazel_paths_of_that_repository(
    tmp_path: Path,
) -> None:
    """Reports in a repository directory map Bazel paths into that repository."""
    lists = _lists(
        tmp_path, "score/a.cc", "score/b.h", "score/lib/c.h", repository="score_mod+"
    )
    reports = tmp_path / "static-analysis-report"
    lint = reports / "score_mod+" / "lint" / "score"
    lint.mkdir(parents=True)

    def run(tool: str, *uris: str, **extra: Any) -> dict[str, Any]:
        results: list[dict[str, Any]] = [
            {
                "ruleId": "r",
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": uri, **extra},
                            "region": {"startLine": line},
                        }
                    }
                ],
            }
            for line, uri in enumerate(uris, 1)
        ]
        return {"tool": {"driver": {"name": tool}}, "results": results}

    per_target = run(
        "ClangTidy",
        "/ob/sandbox/linux-sandbox/7/execroot/_main/score/a.cc",
        "./score/b.h",
        "bazel-out/k8-fastbuild/bin/score/lib/_virtual_includes/lib/score/mw/lib/c.h",
        "../score_dep+/score/x.h",
        "external/toolchains_llvm++llvm+llvm/include/vector",
        "/usr/include/stdio.h",
    )
    (lint / "a.AspectRulesLintClangTidy.report").write_text(
        json.dumps({"runs": [per_target]})
    )
    (lint / "b.AspectRulesLintClangTidy.report").write_text("")
    (lint / "c.AspectRulesLintRuff.report").write_text("score/x.py:1:1: F401 unused\n")
    codeql = run("CodeQL", "score/a.cc", uriBaseId="%SRCROOT%")
    codeql["originalUriBaseIds"] = {
        "%SRCROOT%": {"uri": "file:///home/runner/work/_module_codeql/score_mod/"}
    }
    (reports / "score_mod+" / "codeql.sarif").write_text(json.dumps({"runs": [codeql]}))

    output = generate_summary(
        lists, reports, tmp_path / "summary.json", source_root=Path("/work")
    )

    data = json.loads(output.read_text())
    assert data["unassigned"] == 0
    assert data["tools"] == [
        {"name": "ClangTidy", "version": None, "results": 3},
        {"name": "CodeQL", "version": None, "results": 1},
    ]
    (summary,) = data["static_analysis_summaries"]
    assert summary["files"] == {"total": 3, "with_findings": 3}


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="equivalence-classes",
)
def test_ruff_codes_match_their_whole_letter_group() -> None:
    """SLF is not S and ERA is not E; only the pylint codes share the PL prefix."""

    def ruff(code: str) -> str:
        return classify({"ruleId": code}, {}, "Ruff")

    assert [ruff(code) for code in ("S603", "B006", "E501", "UP006")] == [
        "high",
        "high",
        "low",
        "low",
    ]
    assert {ruff(code) for code in ("SLF001", "BLE001", "ERA001", "DTZ005")} == {
        "medium"
    }
    assert ruff("PLR0913") == ruff("PLW0603") == "medium"


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="error-guessing",
)
def test_malformed_reports_and_non_failure_kinds_are_skipped(tmp_path: Path) -> None:
    """A broken report does not stop the summary; only kind fail is a finding."""
    lists = _lists(tmp_path, "src/a.cc")
    reports = tmp_path / "static-analysis-report"
    reports.mkdir()
    location = {"physicalLocation": {"artifactLocation": {"uri": "src/a.cc"}}}
    results: list[dict[str, Any]] = [
        {"ruleId": f"r{line}", "kind": kind, "locations": [location]}
        for line, kind in enumerate(
            ("fail", "informational", "review", "open", "pass", "notApplicable")
        )
    ]
    good: dict[str, Any] = {"tool": {"driver": {"name": "CodeQL"}}, "results": results}
    (reports / "a_good.sarif").write_text(json.dumps({"runs": [good]}))
    (reports / "b_null_runs.sarif").write_text(json.dumps({"runs": None}))
    missing_extension: dict[str, Any] = {
        "tool": {"driver": {"name": "Other"}},
        "results": [{"rule": {"toolComponent": {"index": 0}}, "locations": [location]}],
    }
    (reports / "c_bad_index.sarif").write_text(
        json.dumps({"runs": [missing_extension]})
    )

    data = json.loads(
        generate_summary(lists, reports, tmp_path / "summary.json").read_text()
    )

    assert data["tools"] == [{"name": "CodeQL", "version": None, "results": 1}]
    (summary,) = data["static_analysis_summaries"]
    assert sum(summary["findings"].values()) == 1


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="equivalence-classes",
)
def test_nested_base_of_another_machine_keeps_its_relative_prefix(
    tmp_path: Path,
) -> None:
    """``a.cc`` in ``src/`` below a foreign absolute root is ``src/a.cc``."""
    lists = _lists(tmp_path, "src/a.cc")
    reports = tmp_path / "static-analysis-report"
    reports.mkdir()
    run: dict[str, Any] = {
        "tool": {"driver": {"name": "CodeQL"}},
        "originalUriBaseIds": {
            "%SRCROOT%": {"uri": "file:///home/runner/work/project/"},
            "SRC": {"uri": "src/", "uriBaseId": "%SRCROOT%"},
        },
        "results": [
            {
                "ruleId": "r",
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": "a.cc", "uriBaseId": "SRC"}
                        }
                    }
                ],
            }
        ],
    }
    (reports / "codeql.sarif").write_text(json.dumps({"runs": [run]}))

    data = json.loads(
        generate_summary(
            lists, reports, tmp_path / "summary.json", source_root=Path("/work")
        ).read_text()
    )

    assert data["unassigned"] == 0
    (summary,) = data["static_analysis_summaries"]
    assert summary["files"] == {"total": 1, "with_findings": 1}
