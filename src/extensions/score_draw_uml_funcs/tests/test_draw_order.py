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

"""Tests for the order of the elements and links in the PlantUML text."""

from score_pytest.attribute_plugin import add_test_properties

from src.extensions.score_draw_uml_funcs import draw_impl_interface, draw_module

# Why many interfaces with names out of alphabetical order: the order of a
# set of strings changes with each Python process. With six interfaces, a
# set gives the declaration order only by chance (about 1 in 720).
_INTERFACES = ["if_f", "if_b", "if_e", "if_a", "if_d", "if_c"]


def _need(need_id: str, need_type: str, **fields: object) -> dict[str, object]:
    """Make one Need with the fields that the PlantUML helpers read."""
    return {
        "id": need_id,
        "title": f"Title {need_id}",
        "type": need_type,
        "is_external": False,
        "docname": "index",
        "id_parent": need_id,
        "safety": "QM",
        "language": "cpp",
        "included_by_back": [],
        **fields,
    }


def _all_needs() -> dict[str, dict[str, object]]:
    """Make a module with two components.

    ``comp_1`` implements the first three interfaces and ``comp_2`` the
    other three. ``comp_2`` also uses two interfaces of ``comp_1``.
    """
    needs = [
        _need("mod_1", "mod", includes=["comp_1", "comp_2"]),
        _need(
            "comp_1",
            "comp",
            includes_back=["mod_1"],
            implements=_INTERFACES[:3],
        ),
        _need(
            "comp_2",
            "comp",
            includes_back=["mod_1"],
            implements=_INTERFACES[3:],
            uses=["if_e", "if_f"],
        ),
        *(_need(iface, "logic_arc_int") for iface in _INTERFACES),
    ]
    return {str(need["id"]): need for need in needs}


def _positions(text: str, markers: list[str]) -> list[int]:
    """Give the position of each marker in ``text``."""
    return [text.index(marker) for marker in markers]


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_draw_impl_interface_keeps_declaration_order() -> None:
    """The implemented interfaces come in the order of includes and implements."""
    all_needs = _all_needs()

    interfaces = draw_impl_interface(all_needs["mod_1"], all_needs, {})  # pyright: ignore[reportArgumentType] - test Needs mix value types

    assert list(interfaces) == _INTERFACES


@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_draw_module_keeps_declaration_order() -> None:
    """The interface elements and the links come in declaration order.

    Then the PlantUML text is the same on each build, and PlantUML does not
    render the diagram again.
    """
    all_needs = _all_needs()

    structure_text, linkage_text, _, _ = draw_module(
        all_needs["mod_1"],  # pyright: ignore[reportArgumentType] - test Needs mix value types
        all_needs,  # pyright: ignore[reportArgumentType] - test Needs mix value types
        {},
        {},
    )

    elements = _positions(structure_text, [f"as {iface} " for iface in _INTERFACES])
    assert elements == sorted(elements)
    links = _positions(linkage_text, [f"-u-> {iface}:" for iface in _INTERFACES])
    assert links == sorted(links)
    uses = _positions(linkage_text, ["-> if_e: uses", "-> if_f: uses"])
    assert uses == sorted(uses)
