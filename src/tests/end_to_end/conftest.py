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

import pytest

from src.tests.end_to_end.modern_module_renders import Renders, render_all_states

# Writes @add_test_properties metadata into the JUnit XML, which the docs build
# reads to link tests to the requirements they verify.
pytest_plugins = ["score_pytest.attribute_plugin"]


@pytest.fixture(scope="session")
def modern_module_renders() -> Renders:
    """Render each report state of ``modern_module:docs`` once for all tests."""
    return render_all_states()
