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

project = "Score Metrics Tests"
project_url = "https://github.com/eclipse-score/docs-as-code"
extensions = ["score_sphinx_bundle"]

# The curated needs live in one index.rst, so their ID feature parts do not
# match a directory segment of the file path. Allow them explicitly, the way
# real repositories grant their abbreviations.
required_in_id = ["score_metrics", "feature", "component", "platform"]
