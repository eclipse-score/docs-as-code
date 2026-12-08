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
"""Summarize SARIF static-analysis findings per code-file list (proof of concept).

Findings are assigned to components through the same code-file lists that the
LCOV summary uses, and classified into the categories required by
``gd_req__verification_sca_classification`` (critical, high, medium, low).

SARIF files directly in the report directory describe the workspace. Files in a
subdirectory named after a repository (e.g. ``score_baselibs+``) describe that
repository analysed as its own Bazel workspace: their paths are relative to it,
findings outside it are ignored, and any file there is read (e.g. the per-target
reports of rules_lint), so tools need not merge their output first.
"""

import json
import logging
import re
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast
from urllib.parse import unquote, urljoin, urlparse

from src.docs_cli.lcov_summary import (
    CoverageError,
    FileIdentity,
    file_identity,
    load_code_file_lists,
    write_summary,
)

logger = logging.getLogger(__name__)

CLASSES = ("critical", "high", "medium", "low")
TOP_RULES = 10
# A Bazel action's sandbox path, e.g. linters report /.../sandbox/7/execroot/_main/score/a.cc.
_EXECROOT = re.compile(r"^/.*?/execroot/[^/]+/")
_BAZEL_BIN = re.compile(r"^bazel-out/[^/]+/bin/")

_LEVELS = {"error": "high", "warning": "medium", "note": "low", "none": "low"}
_MISRA_OBLIGATIONS = {"mandatory": "high", "required": "medium", "advisory": "low"}
# Preliminary mappings; rules_lint reports every clang-tidy check as warning and every
# ruff rule as error, so the level alone says nothing for these tools.
_CLANG_TIDY_FAMILIES = {
    "bugprone": "high",
    "cert": "high",
    "clang-analyzer": "high",
    "concurrency": "high",
    "clang-diagnostic": "medium",
    "cppcoreguidelines": "medium",
    "hicpp": "medium",
    "misc": "medium",
    "performance": "medium",
    "google": "low",
    "modernize": "low",
    "portability": "low",
    "readability": "low",
}
_RUFF_PREFIXES = {
    "S": "high",
    "B": "high",
    "F": "medium",
    "PL": "medium",
    "E": "low",
    "W": "low",
    "I": "low",
    "N": "low",
    "D": "low",
    "UP": "low",
    "SIM": "low",
    "RUF": "low",
}
# rules_lint's SARIF has no ruleId for these tools, only the linter's message line.
_CLANG_TIDY_CHECK = re.compile(r"\[([\w.-]+)(?:,[\w.,-]*)?\]\s*$")
_RUFF_CODE = re.compile(r"^([A-Z]+\d+)\b")


def _security_class(value: object) -> str | None:
    """Class of a ``security-severity``: a CVSS-like score or a class name, else None."""
    try:
        score = float(str(value))
    except ValueError:
        name = str(value).strip().lower()
        return name if name in CLASSES else None
    if score >= 9.0:
        return "critical"
    if score >= 7.0:
        return "high"
    if score >= 4.0:
        return "medium"
    return "low"


def _tool_kind(tool_name: str) -> str:
    """Normalize tool names: rules_lint's "ClangTidy" is "clang-tidy" elsewhere."""
    return re.sub(r"[^a-z]", "", tool_name.lower())


def _longest_prefix(value: str, mapping: dict[str, str], separator: str) -> str | None:
    for prefix in sorted(mapping, key=len, reverse=True):
        if value.startswith(prefix + separator):
            return mapping[prefix]
    return None


def classify(result: dict[str, Any], rule: dict[str, Any], tool_name: str = "") -> str:
    """Map a SARIF result to critical/high/medium/low, most specific source first."""
    properties = rule.get("properties", {})
    security = _security_class(properties.get("security-severity"))
    if security:
        return security
    for tag in properties.get("tags", []):
        if tag.startswith("external/misra/obligation/"):
            obligation = tag.rsplit("/", 1)[-1]
            if obligation in _MISRA_OBLIGATIONS:
                return _MISRA_OBLIGATIONS[obligation]
    kind = _tool_kind(tool_name)
    rule_id = _rule_id(result, rule, tool_name)
    if kind == "clangtidy":
        family = _longest_prefix(rule_id, _CLANG_TIDY_FAMILIES, "-")
        if family:
            return family
    elif kind == "ruff":
        match = re.match(r"[A-Z]*", rule_id)
        letters = match.group() if match else ""
        # Only the pylint codes (PLC, PLE, PLR, PLW) share a prefix; SLF is not S.
        return _RUFF_PREFIXES.get(
            "PL" if letters.startswith("PL") else letters, "medium"
        )
    level = result.get("level") or rule.get("defaultConfiguration", {}).get("level")
    if level in _LEVELS:
        return _LEVELS[level]
    # SARIF's default level is "warning".
    return "medium"


def _rule(run: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    tool = run.get("tool", {})
    reference = result.get("rule", {})
    component = reference.get("toolComponent", {})
    rules: list[dict[str, Any]] = tool.get("driver", {}).get("rules", [])
    if "index" in component:
        rules = tool.get("extensions", [])[component["index"]].get("rules", [])
    index = reference.get("index", result.get("ruleIndex"))
    if isinstance(index, int) and 0 <= index < len(rules):
        return rules[index]
    rule_id = result.get("ruleId", reference.get("id"))
    return next((rule for rule in rules if rule.get("id") == rule_id), {})


def _rule_id(result: dict[str, Any], rule: dict[str, Any], tool_name: str = "") -> str:
    explicit = (
        result.get("ruleId") or result.get("rule", {}).get("id") or rule.get("id")
    )
    if explicit:
        return str(explicit)
    text = str(result.get("message", {}).get("text", ""))
    pattern = {"clangtidy": _CLANG_TIDY_CHECK, "ruff": _RUFF_CODE}.get(
        _tool_kind(tool_name)
    )
    match = pattern.search(text) if pattern else None
    return match.group(1) if match else "unknown"


def _resolve_uri(
    uri: str,
    base_id: str | None,
    bases: dict[str, Any],
    depth: int = 0,
    *,
    relative_only: bool = False,
) -> str:
    """Apply the `uriBaseId` chain of `run.originalUriBaseIds`; unknown bases keep the URI.

    With `relative_only`, the chain stops at the first absolute base.
    """
    if not base_id or base_id not in bases or depth > len(bases):
        return uri
    base: dict[str, Any] = bases[base_id]
    base_uri = str(base.get("uri", ""))
    if relative_only and base_uri.startswith(("file:", "/")):
        return uri
    prefix = _resolve_uri(
        base_uri, base.get("uriBaseId"), bases, depth + 1, relative_only=relative_only
    )
    if not prefix:
        return uri
    return urljoin(prefix if prefix.endswith("/") else prefix + "/", uri)


def _source_path(uri: str, source_root: Path | None) -> str:
    """File path of a URI, relative to `source_root` when it lies below it."""
    path = unquote(urlparse(uri).path if uri.startswith("file:") else uri)
    if source_root is not None and Path(path).is_absolute():
        try:
            return Path(path).relative_to(source_root).as_posix()
        except ValueError:
            return path
    return path


def _location(
    run: dict[str, Any], result: dict[str, Any], source_root: Path | None = None
) -> tuple[str, int | None, int | None]:
    """Return the file path, start line and start column of the primary location."""
    locations: list[dict[str, Any]] = result.get("locations") or []
    if not locations:
        return "", None, None
    physical: dict[str, Any] = locations[0].get("physicalLocation", {})
    artifact: dict[str, Any] = physical.get("artifactLocation", {})
    artifacts: list[dict[str, Any]] = run.get("artifacts", [])
    index = artifact.get("index")
    if "uri" not in artifact and isinstance(index, int) and 0 <= index < len(artifacts):
        artifact = artifacts[index].get("location", {})
    bases: dict[str, Any] = run.get("originalUriBaseIds", {})
    raw = str(artifact.get("uri", ""))
    uri = _resolve_uri(raw, artifact.get("uriBaseId"), bases)
    path = _source_path(uri, source_root) if uri else ""
    if Path(path).is_absolute() and raw and not raw.startswith(("file:", "/")):
        # The base points to another machine, e.g. the workspace of the job that wrote the SARIF.
        path = unquote(
            _resolve_uri(raw, artifact.get("uriBaseId"), bases, relative_only=True)
        )
    region: dict[str, Any] = physical.get("region", {})
    return path, region.get("startLine"), region.get("startColumn")


def _virtual_include_source(path: str, known: set[FileIdentity]) -> str:
    """The known source file of a ``<package>/_virtual_includes/<library>/<include>`` copy."""
    package, virtual, include = path.partition("/_virtual_includes/")
    parts = include.split("/")[1:]  # the first part is the library name
    for start in range(len(parts) if virtual else 0):
        candidate = "/".join([package, *parts[start:]])
        try:
            if file_identity(candidate) in known:
                return candidate
        except CoverageError:
            continue
    return path


def _file(
    path: str, repository: str | None, known: set[FileIdentity]
) -> tuple[FileIdentity | None, bool]:
    """The file of a location path and whether it lies outside the analysed repository."""
    if not path:
        return None, False
    path = _BAZEL_BIN.sub("", _EXECROOT.sub("", path).removeprefix("./"))
    if repository not in (None, "_main") and not path.startswith(
        ("external/", "../", "/")
    ):
        path = f"external/{repository}/{path}"
    try:
        file = file_identity(_virtual_include_source(path, known))
    except CoverageError:
        # E.g. a system header: not part of an analysed repository.
        return None, repository is not None
    return file, repository is not None and file.repository != repository


def _suppressed(result: dict[str, Any]) -> bool:
    # Pending (underReview) and rejected suppressions keep the finding open.
    return any(
        suppression.get("status", "accepted") == "accepted"
        for suppression in result.get("suppressions", [])
    )


def _load(report: Path) -> dict[str, Any] | None:
    """The SARIF document of a report, or None for an empty or non-SARIF file."""
    text = report.read_text(encoding="utf-8", errors="replace").strip()
    try:
        document: object = json.loads(text) if text else None
    except json.JSONDecodeError:
        return None
    return cast(dict[str, Any], document) if isinstance(document, dict) else None


_Tool = tuple[str, str | None]
# (tool, result, rule, rule id, file, suppressed)
_Entry = tuple[str, dict[str, Any], dict[str, Any], str, FileIdentity | None, bool]
_Finding = tuple[tuple[object, ...], _Tool, _Entry]


def _report_findings(
    report: Path,
    repository: str | None,
    known: set[FileIdentity],
    source_root: Path | None,
) -> tuple[list[_Tool], list[_Finding]]:
    """The tools and the (key, tool, finding) entries of one report."""
    tools: list[_Tool] = []
    findings: list[_Finding] = []
    sarif = _load(report)
    runs: list[dict[str, Any]] = (sarif or {}).get("runs") or []
    for run in runs:
        driver = run.get("tool", {}).get("driver", {})
        tool_name = str(driver.get("name", "unknown"))
        tool = (tool_name, driver.get("semanticVersion") or driver.get("version"))
        tools.append(tool)
        results: list[dict[str, Any]] = run.get("results") or []
        for result in results:
            # pass, notApplicable, informational, review and open are no defects.
            if result.get("kind", "fail") != "fail":
                continue
            path, line, column = _location(run, result, source_root)
            file, outside = _file(path, repository, known)
            if outside:
                continue
            rule = _rule(run, result)
            rule_id = _rule_id(result, rule, tool_name)
            message = result.get("message", {}).get("text")
            key = (tool_name, rule_id, file or path, line, column, message)
            entry = (tool_name, result, rule, rule_id, file, _suppressed(result))
            findings.append((key, tool, entry))
    return tools, findings


def _unique_results(
    reports: list[tuple[Path, str | None]],
    tools: Counter[tuple[str, str | None]],
    known: set[FileIdentity],
    source_root: Path | None = None,
) -> Iterator[_Entry]:
    """Yield (tool, result, rule, rule id, file, suppressed) once per distinct finding."""
    findings: dict[tuple[object, ...], _Entry] = {}
    for report, repository in reports:
        try:
            report_tools, report_findings = _report_findings(
                report, repository, known, source_root
            )
        except (AttributeError, IndexError, KeyError, TypeError, ValueError) as error:
            logger.warning("Skipping malformed SARIF report %s: %r", report, error)
            continue
        for tool in report_tools:
            tools.setdefault(tool, 0)
        for key, tool, entry in report_findings:
            # Linters run per target, e.g. report a header once per including target;
            # such a finding stays open if any of its copies is open.
            if key in findings:
                known_entry = findings[key]
                findings[key] = (*known_entry[:5], known_entry[5] and entry[5])
                continue
            tools[tool] += 1
            findings[key] = entry
    yield from findings.values()


def summarize(
    code_file_lists_path: Path,
    reports: list[tuple[Path, str | None]],
    source_root: Path | None = None,
) -> dict[str, Any]:
    code_file_lists = load_code_file_lists(code_file_lists_path)
    owners: dict[FileIdentity, list[str]] = {}
    for code_file_list in code_file_lists:
        for file in code_file_list.files:
            owners.setdefault(file, []).append(code_file_list.primary_need_id)

    findings = {c.primary_need_id: Counter[str]() for c in code_file_lists}
    suppressed = Counter[str]()
    files_with_findings = {
        c.primary_need_id: set[FileIdentity]() for c in code_file_lists
    }
    rules = {
        c.primary_need_id: Counter[tuple[str, str, str]]() for c in code_file_lists
    }
    tools = Counter[tuple[str, str | None]]()
    unassigned = 0

    for tool_name, result, rule, rule_id, file, is_suppressed in _unique_results(
        reports, tools, set(owners), source_root
    ):
        if file is None or not owners.get(file):
            unassigned += 1
            continue
        classification = classify(result, rule, tool_name)
        for need_id in owners[file]:
            if is_suppressed:
                suppressed[need_id] += 1
                continue
            findings[need_id][classification] += 1
            files_with_findings[need_id].add(file)
            rules[need_id][(tool_name, rule_id, classification)] += 1

    summaries: list[dict[str, Any]] = [
        {
            "primary_need_id": c.primary_need_id,
            "files": {
                "total": len(c.files),
                "with_findings": len(files_with_findings[c.primary_need_id]),
            },
            "findings": {cls: findings[c.primary_need_id][cls] for cls in CLASSES},
            "suppressed": suppressed[c.primary_need_id],
            "top_rules": [
                {"tool": tool, "rule": rule, "classification": cls, "count": count}
                for (tool, rule, cls), count in sorted(
                    rules[c.primary_need_id].items(),
                    key=lambda item: (CLASSES.index(item[0][2]), -item[1], item[0]),
                )[:TOP_RULES]
            ],
        }
        for c in sorted(code_file_lists, key=lambda c: c.primary_need_id)
    ]
    return {
        "version": 1,
        "tools": [
            {"name": name, "version": version, "results": count}
            for (name, version), count in sorted(
                tools.items(), key=lambda item: (item[0][0], str(item[0][1]))
            )
        ],
        "unassigned": unassigned,
        "static_analysis_summaries": summaries,
    }


def _reports(report_dir: Path) -> list[tuple[Path, str | None]]:
    """Workspace ``*.sarif`` files and every file of the repository subdirectories."""
    if not report_dir.is_dir():
        return []
    reports: list[tuple[Path, str | None]] = []
    for path in sorted(report_dir.rglob("*")):
        parts = path.relative_to(report_dir).parts
        if not path.is_file():
            continue
        if len(parts) > 1:
            reports.append((path, parts[0]))
        elif path.suffix == ".sarif":
            reports.append((path, None))
    return reports


def generate_summary(
    code_file_lists: Path,
    report_dir: Path,
    output: Path,
    source_root: Path | None = None,
) -> Path:
    """Write the summary for the SARIF reports in ``report_dir`` (see module docstring).

    Absolute file locations below ``source_root`` count as workspace-relative.
    """
    summary = summarize(code_file_lists, _reports(report_dir), source_root)
    content = (json.dumps(summary, sort_keys=True, indent=2) + "\n").encode()
    write_summary(output, content)
    return output
