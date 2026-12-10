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
"""An outdated ``ubproject.toml`` next to ``conf.py`` must not change the mounts.

A local build writes its mounts to ``ubproject.toml``. If that file lies next
to ``conf.py``, sphinx-mounts reads it in the next build. The mounts must still
come from ``BUILD``, including changes that ``conf.py`` makes to them.
"""

import shutil

import pytest
from score_pytest.attribute_plugin import add_test_properties

from src.tests.end_to_end.helpers import SCENARIOS_ROOT, run_scenario

SCENARIO = "stale_ubproject_toml"

# Written by an earlier build that mounted the part at "thermal", in the
# [[mounts]] spelling of older docs-as-code versions. sphinx-mounts 0.4 warns
# about that spelling, which also fails the build.
STALE_UBPROJECT_TOML = """\
[[mounts]]
dir = "../part"
mount_at = "thermal"
"""


@pytest.mark.bazel_slow
@add_test_properties(
    partially_verifies=[],
    test_type="interface-test",
    derivation_technique="explorative-testing",
)
def test_mounts_come_from_build_file():
    """The part is at the place that BUILD gives, not the one in the file."""
    # Pages from an earlier run must not count.
    shutil.rmtree(SCENARIOS_ROOT / SCENARIO / "_build", ignore_errors=True)
    stale_file = SCENARIOS_ROOT / SCENARIO / "docs" / "ubproject.toml"
    saved = stale_file.read_bytes() if stale_file.exists() else None
    stale_file.write_text(STALE_UBPROJECT_TOML, encoding="utf-8")
    try:
        # Fails if the mounts lose the path_check that conf.py turned off.
        result = run_scenario("run", SCENARIO, ":docs")
    finally:
        if saved is None:
            stale_file.unlink()
        else:
            stale_file.write_bytes(saved)

    assert (result.build_dir / "parts" / "index.html").is_file()
    assert not (result.build_dir / "thermal").exists()
