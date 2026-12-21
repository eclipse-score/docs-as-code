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
"""Render ``modern_module:docs`` once per report state and keep the outputs.

Each render replaces the ``_build`` folder, so this module copies the outputs
that the tests read before it starts the next render.
"""

import json
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Any

from src.tests.end_to_end.helpers import (
    TEST_ROOT,
    run_scenario,
    scenario_package,
    staged_coverage_report,
    staged_static_analysis_report,
)

SCENARIO = "reference_integration/modern_module"
_PACKAGE_DIR = TEST_ROOT / scenario_package(SCENARIO)

# The order of the states. Each state changes the staged reports of the state
# before it, so the tests also see how a render reacts to a changed report.
STATES = (
    "sarif_only",
    "before_coverage",
    "baseline",
    "equivalent",
    "changed",
    "no_reports",
)


class _CoverageCharts(HTMLParser):
    """Find the coverage chart images in a rendered page."""

    def __init__(self, html: str):
        super().__init__()
        # Chart title (the alt text) -> chart URL relative to the page.
        self.charts: dict[str, str] = {}
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        source, title = attributes.get("src"), attributes.get("alt")
        if tag == "img" and source and title and "score_coverage_bars_" in source:
            assert title not in self.charts, f"Coverage chart rendered twice: {title}"
            self.charts[title] = source


@dataclass(frozen=True)
class Render:
    """The outputs of one ``modern_module:docs`` render."""

    index_html: str
    component_html: str
    unlinked_component_html: str
    generated_metamodel_html: str
    coverage_summary: bytes
    static_analysis_summary: dict[str, object]
    # Chart title -> chart URL, and chart title -> SVG bytes.
    coverage_charts: dict[str, str]
    coverage_chart_svgs: dict[str, bytes]

    def first_coverage_summary(self) -> dict[str, Any]:
        """Return the first entry of ``coverage_summary.json``."""
        return json.loads(self.coverage_summary)["coverage_summaries"][0]


@dataclass(frozen=True)
class Renders:
    """All renders of the sequence, plus the docs cache results between them."""

    states: dict[str, Render]
    # A witness file in ``_build`` stays when the docs cache stays valid.
    cache_kept_for_equivalent_coverage: bool
    cache_cleared_for_changed_coverage: bool

    def __getitem__(self, state: str) -> Render:
        return self.states[state]


def _render() -> Render:
    """Run ``modern_module:docs`` and copy the outputs that the tests read."""
    build_dir = run_scenario("run", SCENARIO, ":docs").build_dir
    index_html = (build_dir / "index.html").read_text()
    charts = _CoverageCharts(index_html).charts
    components = build_dir / "components"
    return Render(
        index_html=index_html,
        component_html=(components / "component/index.html").read_text(),
        unlinked_component_html=(
            components / "unlinked_component/index.html"
        ).read_text(),
        generated_metamodel_html=(
            components / "unlinked_component/generated_metamodel/index.html"
        ).read_text(encoding="utf-8"),
        coverage_summary=(build_dir / "coverage_summary.json").read_bytes(),
        static_analysis_summary=json.loads(
            (build_dir / "static_analysis_summary.json").read_text()
        ),
        coverage_charts=charts,
        coverage_chart_svgs={
            title: (build_dir / source).read_bytes() for title, source in charts.items()
        },
    )


def render_all_states() -> Renders:
    """Render each state of ``STATES`` once, in order, and restore the reports."""
    states: dict[str, Render] = {}
    witness = _PACKAGE_DIR / "_build" / "coverage-cache-witness"

    # Why all renders are in this block: on exit, the helper writes back a
    # local coverage report of the workspace. The renders without coverage
    # must not see that file, so they remove the staged report.
    with staged_coverage_report(_PACKAGE_DIR / "coverage.info") as report:
        original = report.read_bytes()
        report.unlink()
        with staged_static_analysis_report(_PACKAGE_DIR / "static_analysis.sarif"):
            states["sarif_only"] = _render()

        # Why this render has no reports: from here to "baseline" only the
        # coverage report changes, so a test can show that this change alone
        # updates the summary.
        states["before_coverage"] = _render()

        report.write_bytes(original)
        states["baseline"] = _render()
        witness.touch()

        # A different positive execution counter keeps every summary value.
        report.write_bytes(original.replace(b"DA:1,2", b"DA:1,900", 1))
        states["equivalent"] = _render()
        kept = witness.exists()

        # Removing the only hit for this line changes 2/3 covered lines to 1/3.
        report.write_bytes(original.replace(b"DA:1,2", b"DA:1,0", 1))
        states["changed"] = _render()
        cleared = not witness.exists()

        report.unlink()
        states["no_reports"] = _render()

    assert tuple(states) == STATES
    return Renders(
        states=states,
        cache_kept_for_equivalent_coverage=kept,
        cache_cleared_for_changed_coverage=cleared,
    )
