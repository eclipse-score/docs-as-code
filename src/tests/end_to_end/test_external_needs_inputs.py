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
"""Coverage for public bundle labels and direct Needs inventory inputs."""

import pytest

from src.tests.end_to_end.helpers import run_scenario

CONSUMERS = "external_needs_inputs/consumers"


@pytest.mark.bazel_slow
def test_public_docs_bundle_and_needs_json_file_inputs_resolve_needs():
    """The consumer resolves Needs from docs(), docs_bundle(), and a JSON file."""
    result = run_scenario("run", "external_needs_inputs", ":docs")
    html = (result.build_dir / "index.html").read_text(encoding="utf-8")

    assert "#feat_req__platform__feature" in html
    assert "#gd_req__external_bundle" in html
    assert "#gd_req__producer_root" in html


@pytest.mark.bazel_slow
def test_docs_label_gives_the_needs_of_bundles_that_the_project_mounts():
    """A project names a producer's :docs.

    It links to a Need of the producer's own pages and to one of a bundle
    that the producer mounts: :docs gives both. The build is strict, so an
    unresolved link fails it. Each link goes to the page where the producer
    publishes the Need; the mounted bundle's page is below its mount point.
    """
    result = run_scenario("run", f"{CONSUMERS}/names_producer", ":docs")
    html = (result.build_dir / "index.html").read_text(encoding="utf-8")

    producer = "https://example.invalid/subdirectory-bundle-producer/main"
    assert f"{producer}/index.html#wf__test_producer_root" in html
    assert f"{producer}/embedded/index.html#wf__test_embedded" in html
