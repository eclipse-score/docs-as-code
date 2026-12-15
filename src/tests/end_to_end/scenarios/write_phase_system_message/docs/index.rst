..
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

Write-phase system message
==========================

.. feat_req:: A requirement whose template renders an unknown directive
   :id: feat_req__index__broken_chart
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: valid
   :valid_from: v1.0.0
   :version: 1
   :satisfied_by: feat__scratch_feature
   :post_template: broken_chart

   The template below renders an unknown directive. Sphinx-Needs parses the
   rendered content with its own docutils reporter, so the resulting
   ``system_message`` node is appended to the doctree without being logged.
   Any build must fail on it (docs-as-code#1112).

.. feat:: Scratch feature
   :id: feat__scratch_feature
   :security: NO
   :safety: QM
   :status: valid
   :version: 1
