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
"""Coverage for bundles in nested Bazel packages and source directories."""

from typing import cast

import pytest
from score_pytest.attribute_plugin import add_test_properties

from src.tests.end_to_end.helpers import (
    SCENARIOS_ROOT,
    load_needs,
    load_needs_json,
    run_bazel,
    run_package,
)

PRODUCER = "//subdirectory_bundle/producer"
CONSUMER = "//subdirectory_bundle/consumer"
# Every file of the bundle the producer embeds, as an aquery input pattern.
EMBEDDED_FILES = ".*subdirectory_bundle/producer/docs/embedded/.*"

# The producer's own Needs and the ones of the bundle it embeds at "embedded".
PRODUCER_ROOT_NEEDS = [
    "gd_req__producer_root",
    "rl__test_producer_root",
    "wf__test_producer_root",
    "wp__test_producer_root",
]
EMBEDDED_NEEDS = [
    "gd_req__embedded",
    "rl__test_embedded",
    "wf__test_embedded",
    "wp__test_embedded",
]
CONSUMER_NEEDS = [
    "gd_req__consumer",
    "rl__test_workflow",
    "wf__test_workflow",
    "wp__test_workproduct",
]


# One linked chain per layer (consumer, producer root, embedded):
# (gd_req, workflow, workproduct, role). The gd_req satisfies the workflow;
# the workflow uses the workproduct as input/output and the role as
# approver/responsible. Sphinx-Needs adds the matching *_back links.
LINKED_NEEDS = [
    (
        "gd_req__consumer",
        "wf__test_workflow",
        "wp__test_workproduct",
        "rl__test_workflow",
    ),
    (
        "gd_req__producer_root",
        "wf__test_producer_root",
        "wp__test_producer_root",
        "rl__test_producer_root",
    ),
    ("gd_req__embedded", "wf__test_embedded", "wp__test_embedded", "rl__test_embedded"),
]
LINK_FIELDS = {
    "gd_req": ["satisfies"],
    "workflow": ["approved_by", "input", "output", "responsible", "satisfies_back"],
    "workproduct": ["input_back", "output_back"],
    "role": ["approved_by_back", "responsible_back"],
}


def _needs_export(
    package: str,
) -> tuple[dict[str, object], dict[str, dict[str, object]]]:
    """Build a package's needs_json and return its metadata and Needs."""
    result = run_package("build", package, ":needs_json")
    assert result.artifacts is not None
    needs_json = result.artifacts["needs.json"]
    needs = cast("dict[str, dict[str, object]]", load_needs(needs_json))
    return load_needs_json(needs_json), needs


def _docnames(needs: dict[str, dict[str, object]]) -> dict[str, object]:
    return {need_id: need["docname"] for need_id, need in needs.items()}


@pytest.mark.bazel_cached
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_docs_targets_build_with_a_bundle_in_a_subdirectory():
    """All docs() targets build for the producer and the consumer."""
    targets = [
        "docs",
        "docs_check",
        "docs_link_check",
        "live_preview",
        "ide_support",
        "docs_bundle",
        "sourcelinks_json",
        "needs_json",
        "metrics_json",
        "needs_json_file",
        "traceability_gate",
    ]
    run_bazel(
        [
            "build",
            *[
                f"{package}:{target}"
                for package in (PRODUCER, CONSUMER)
                for target in targets
            ],
        ],
        cwd=SCENARIOS_ROOT,
    )


@pytest.mark.bazel_cached
@pytest.mark.parametrize(
    ("target", "reads_child"),
    [
        # The root's own export: only the root's pages.
        ("docs.__internal__.needs_local_builder", False),
        # The full export reads the child, so the pattern does match.
        ("needs_json", True),
    ],
)
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_parent_needs_export_reads_no_file_of_the_mounted_child(
    target: str, reads_child: bool
):
    """The root's local Needs export must not pull in the embedded child.

    The export depends on the full ``docs_bundle`` in the label graph: it takes
    the root's own assets from there. So this checks the Sphinx action's
    inputs, where the ownership boundary matters, not the graph.
    """
    result = run_bazel(
        [
            "aquery",
            f"inputs('{EMBEDDED_FILES}', {PRODUCER}:{target})",
            "--output=text",
        ],
        cwd=SCENARIOS_ROOT,
    )

    assert ("Mnemonic:" in result.stdout) == reads_child


@pytest.mark.bazel_cached
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_producer_exports_its_own_and_embedded_needs():
    """Needs of the embedded bundle are exported below its mount point."""
    data, needs = _needs_export("scenarios/subdirectory_bundle/producer")

    assert data["project"] == "Subdirectory Bundle Producer"
    assert _docnames(needs) == {
        **dict.fromkeys(PRODUCER_ROOT_NEEDS, "index"),
        **dict.fromkeys(EMBEDDED_NEEDS, "embedded/index"),
    }


@pytest.mark.bazel_cached
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_consumer_exports_the_mounted_producer_needs_below_its_mount():
    """Mounting the producer moves all its Needs, embedded ones included,
    below "producer/" in the consumer's export, each exactly once."""
    data, needs = _needs_export("scenarios/subdirectory_bundle/consumer")

    assert data["project"] == "Subdirectory Bundle Consumer"
    assert _docnames(needs) == {
        **dict.fromkeys(CONSUMER_NEEDS, "index"),
        **dict.fromkeys(PRODUCER_ROOT_NEEDS, "producer/index"),
        **dict.fromkeys(EMBEDDED_NEEDS, "producer/embedded/index"),
    }


@pytest.mark.bazel_cached
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_consumer_resolves_links_of_mounted_needs():
    """After both mounts, every layer's links and back links still resolve."""
    _, needs = _needs_export("scenarios/subdirectory_bundle/consumer")

    expected: dict[str, dict[str, list[str]]] = {}
    for gd_req, workflow, workproduct, role in LINKED_NEEDS:
        expected[gd_req] = {"satisfies": [workflow]}
        expected[workflow] = {
            "approved_by": [role],
            "input": [workproduct],
            "output": [workproduct],
            "responsible": [role],
            "satisfies_back": [gd_req],
        }
        expected[workproduct] = dict.fromkeys(LINK_FIELDS["workproduct"], [workflow])
        expected[role] = dict.fromkeys(LINK_FIELDS["role"], [workflow])

    assert {
        need_id: {
            # needs.json drops empty link fields, so a broken link is a missing key.
            field: need.get(field, [])
            for field in LINK_FIELDS[cast("str", need["type"])]
        }
        for need_id, need in needs.items()
    } == expected


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_consumer_can_render_and_run_documentation_checks():
    """Runtime rendering and documentation checks work across package boundaries."""
    producer_result = run_package(
        "run", "scenarios/subdirectory_bundle/producer", ":docs"
    )
    assert (producer_result.build_dir / "embedded" / "index.html").is_file()

    consumer_result = run_package(
        "run", "scenarios/subdirectory_bundle/consumer", ":docs"
    )
    assert (consumer_result.build_dir / "producer" / "index.html").is_file()
    assert (
        consumer_result.build_dir / "producer" / "embedded" / "index.html"
    ).is_file()

    run_package("run", "scenarios/subdirectory_bundle/consumer", ":docs_check")
    run_package("run", "scenarios/subdirectory_bundle/consumer", ":docs_link_check")
