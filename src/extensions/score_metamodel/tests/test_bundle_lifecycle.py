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

from types import SimpleNamespace
from typing import cast

import pytest
from score_pytest.attribute_plugin import add_test_properties
from sphinx.application import Sphinx
from sphinx_needs.data import NeedsInfoType
from sphinx_needs.need_item import NeedItem, NeedItemSourceUnknown, NeedsContent

import src.extensions.score_metamodel.bundle_metadata as bundle_metadata
from src.extensions.score_mounts._resolver import BazelTarget, BundleMetadata

from . import need as make_need


def _need(
    *,
    bazel_target: str = "",
    bazel_type: str = "",
) -> NeedItem:
    """Create a local component Need named ``memory`` for the test bundle."""
    core = cast(
        NeedsInfoType,
        {
            "id": "comp__memory",
            "type": "comp",
            "title": "Memory",
            "status": "open",
            "tags": [],
            "collapse": False,
            "hide": False,
            "layout": None,
            "style": None,
            "external_css": "",
            "type_name": "Component",
            "type_prefix": "comp__",
            "type_color": "",
            "type_style": "",
            "constraints": [],
            "arch": {},
            "sections": (),
            "signature": None,
            "has_dead_links": False,
            "has_forbidden_dead_links": False,
        },
    )
    return NeedItem(
        source=NeedItemSourceUnknown(docname="index"),
        content=NeedsContent(doctype="rst", content="The original content."),
        core=core,
        extras={
            "bazel_target": bazel_target,
            "bazel_type": bazel_type,
        },
        links={},
        _validate=False,
    )


def _bundle() -> BundleMetadata:
    """Create a bundle with an explicitly selected primary Need."""
    return BundleMetadata(
        label="//:memory",
        name="unrelated_bundle_name",
        primary_need_id="comp__memory",
        code_targets=(BazelTarget(label="//:memory_core", type="cc_library"),),
    )


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_multiple_bundle_targets_keep_declaration_order_in_json() -> None:
    """Multiple targets use matching compact JSON arrays in source order."""
    bundle = BundleMetadata(
        label="//:memory",
        name="memory",
        code_targets=(
            BazelTarget(label="//:memory_core", type="cc_library"),
            BazelTarget(label="//:memory_test", type="cc_test"),
        ),
    )

    values = bundle_metadata._encode_target_values(  # pyright: ignore[reportPrivateUsage]
        bundle
    )

    assert values == {
        "bazel_target": '["//:memory_core","//:memory_test"]',
        "bazel_type": '["cc_library","cc_test"]',
    }


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_explicit_primary_need_is_updated_in_place_and_returns_affected_document(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The configured primary Need receives the bundle's direct target."""
    need = _need()
    original_content = need.content

    class FakeNeedsData:
        def __init__(self, _env: object) -> None:
            self.needs = {"comp__memory": need}

        def get_needs_mutable(self):
            return self.needs

        def remove_need(self, _need_id: str) -> None:
            raise AssertionError("matching must not remove the Need")

        def add_need(self, _need: NeedItem) -> None:
            raise AssertionError("matching must not replace the Need")

    monkeypatch.setattr(bundle_metadata, "SphinxNeedsData", FakeNeedsData)
    monkeypatch.setattr(
        bundle_metadata,
        "get_document_bundles",
        lambda _app: {"index": _bundle()},
    )
    app = SimpleNamespace(env=SimpleNamespace(), srcdir=".")

    changed = bundle_metadata.apply_bundle_metadata(cast(Sphinx, app), None)

    assert changed == ["index"]
    assert need.content is original_content
    assert need["bazel_target"] == "//:memory_core"
    assert need["bazel_type"] == "cc_library"


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_external_bundle_updates_local_need_like_internal_bundle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A mounted external bundle receives metadata through the same path."""
    need = _need()

    class FakeNeedsData:
        def __init__(self, _env: object) -> None:
            self.needs = {"comp__memory": need}

        def get_needs_mutable(self):
            return self.needs

    external_bundle = BundleMetadata(
        label="@@external_repo//:memory",
        name="another_unrelated_name",
        primary_need_id="comp__memory",
        code_targets=_bundle().code_targets,
    )
    monkeypatch.setattr(bundle_metadata, "SphinxNeedsData", FakeNeedsData)
    monkeypatch.setattr(
        bundle_metadata,
        "get_document_bundles",
        lambda _app: {"index": external_bundle},
    )
    app = SimpleNamespace(env=SimpleNamespace(), srcdir=".")

    changed = bundle_metadata.apply_bundle_metadata(cast(Sphinx, app), None)

    assert changed == ["index"]
    assert need["bazel_target"] == "//:memory_core"
    assert need["bazel_type"] == "cc_library"


# TODO: Check root and mounted Need ownership in the needs.json produced
# by the planned end_to_end scenario with two Bazel modules.
# Check stale module values in an incremental scenario when one is available.
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_needs_follow_their_document_bundle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Document Needs use their bundle's module and imports keep their own."""
    local = make_need(id="LOCAL", type="comp", docname="index", bazel_module="")
    mounted = make_need(
        id="MOUNTED", type="comp_req", docname="mount/reqs", bazel_module=""
    )
    testcase = make_need(
        id="TEST", type="testcase", is_external=True, bazel_module="test_owner"
    )
    imported = make_need(
        id="IMPORTED",
        type="tool_req",
        docname="index",
        is_import=True,
        bazel_module="import_owner",
    )
    owners = {
        "index": BundleMetadata(label="@@//:docs", bazel_module="host"),
        "mount/reqs": BundleMetadata(label="@@tool+//:docs", bazel_module="tool"),
    }

    class FakeNeedsData:
        def __init__(self, _env: object) -> None:
            self.needs = {
                need["id"]: need for need in (local, mounted, testcase, imported)
            }

        def get_needs_mutable(self):
            return self.needs

    monkeypatch.setattr(bundle_metadata, "SphinxNeedsData", FakeNeedsData)
    monkeypatch.setattr(bundle_metadata, "get_document_bundles", lambda _app: owners)
    app = cast(Sphinx, SimpleNamespace(env=SimpleNamespace()))

    assert bundle_metadata.apply_bundle_metadata(app, None) == ["index", "mount/reqs"]
    assert local["bazel_module"] == "host"
    assert mounted["bazel_module"] == "tool"
    assert testcase["bazel_module"] == "test_owner"
    assert imported["bazel_module"] == "import_owner"
    assert bundle_metadata.apply_bundle_metadata(app, None) == []

    del owners["mount/reqs"]
    assert bundle_metadata.apply_bundle_metadata(app, None) == ["mount/reqs"]
    assert mounted["bazel_module"] == ""


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_unchanged_bundle_metadata_does_not_rewrite_the_document(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reapplying unchanged bundle metadata does not rewrite the document."""
    need = _need(
        bazel_target="//:memory_core",
        bazel_type="cc_library",
    )

    class FakeNeedsData:
        def __init__(self, _env: object) -> None:
            self.needs = {"comp__memory": need}

        def get_needs_mutable(self):
            return self.needs

    monkeypatch.setattr(bundle_metadata, "SphinxNeedsData", FakeNeedsData)
    monkeypatch.setattr(
        bundle_metadata,
        "get_document_bundles",
        lambda _app: {"index": _bundle()},
    )
    app = SimpleNamespace(env=SimpleNamespace(), srcdir=".")

    changed = bundle_metadata.apply_bundle_metadata(cast(Sphinx, app), None)

    assert changed == []
    assert need["bazel_target"] == "//:memory_core"
    assert need["bazel_type"] == "cc_library"


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_bundle_metadata_is_cleared_when_primary_need_is_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A missing primary Need association loses stale bundle metadata."""
    need = _need(
        bazel_target="//:memory_core",
        bazel_type="cc_library",
    )

    class FakeNeedsData:
        def __init__(self, _env: object) -> None:
            self.needs = {"comp__memory": need}

        def get_needs_mutable(self):
            return self.needs

    unmatched_bundle = BundleMetadata(
        label="//:memory",
        name="other",
        primary_need_id="comp__other",
        code_targets=_bundle().code_targets,
    )
    monkeypatch.setattr(bundle_metadata, "SphinxNeedsData", FakeNeedsData)
    monkeypatch.setattr(
        bundle_metadata,
        "get_document_bundles",
        lambda _app: {"index": unmatched_bundle},
    )
    app = SimpleNamespace(env=SimpleNamespace(), srcdir=".")

    changed = bundle_metadata.apply_bundle_metadata(cast(Sphinx, app), None)

    assert changed == ["index"]
    assert need["bazel_target"] == ""
    assert need["bazel_type"] == ""


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_current_bundle_metadata_replaces_old_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The current bundle metadata is authoritative for the matching Need."""
    need = _need(bazel_target="//:old", bazel_type="old_type")

    class FakeNeedsData:
        def __init__(self, _env: object) -> None:
            self.needs = {"comp__memory": need}

        def get_needs_mutable(self):
            return self.needs

    monkeypatch.setattr(bundle_metadata, "SphinxNeedsData", FakeNeedsData)
    monkeypatch.setattr(
        bundle_metadata,
        "get_document_bundles",
        lambda _app: {"index": _bundle()},
    )
    app = SimpleNamespace(env=SimpleNamespace(), srcdir=".")

    changed = bundle_metadata.apply_bundle_metadata(cast(Sphinx, app), None)

    assert changed == ["index"]
    assert need["bazel_target"] == "//:memory_core"
    assert need["bazel_type"] == "cc_library"
