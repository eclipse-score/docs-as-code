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

Score Metrics Tests
===================

Curated needs that pin the traceability metrics in metrics.json.
The scenario asserts the values exactly, so every requirement and
testcase below is intentional.

Architecture elements
---------------------

.. feat:: Platform feature
   :id: feat__score_metrics
   :security: NO
   :safety: QM
   :status: valid
   :version: 1

.. comp:: Platform component
   :id: comp__score_metrics
   :security: NO
   :safety: QM
   :status: valid
   :version: 1
   :belongs_to: feat__score_metrics

Stakeholder requirements
------------------------

.. stkh_req:: Platform safety
   :id: stkh_req__platform__safety
   :reqtype: Non-Functional
   :safety: ASIL_B
   :security: NO
   :status: valid
   :valid_from: v1.0.0
   :version: 1
   :rationale: The platform must be safe, as required by the safety goal.

.. stkh_req:: Platform research feature
   :id: stkh_req__platform__abandoned
   :reqtype: Non-Functional
   :safety: QM
   :security: NO
   :status: invalid
   :valid_from: v1.0.0
   :version: 1
   :rationale: A research idea that was never released.

Feature requirements
--------------------

.. feat_req:: Base feature
   :id: feat_req__feature__base
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: valid
   :valid_from: v1.0.0
   :version: 1
   :satisfied_by: feat__score_metrics

   The base feature delivers the agreed capability.

.. feat_req:: Shared feature
   :id: feat_req__feature__mixed
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: valid_inspected
   :valid_from: v1.0.0
   :version: 1
   :satisfied_by: feat__score_metrics

   A feature also covered by a test that verifies a component requirement.

.. feat_req:: Open feature
   :id: feat_req__feature__open
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: valid
   :valid_from: v1.0.0
   :version: 1
   :satisfied_by: feat__score_metrics

   A feature without any testcase yet.

Component requirements
----------------------

.. comp_req:: Component base
   :id: comp_req__component__base
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: valid
   :valid_from: v1.0.0
   :version: 1
   :satisfied_by: comp__score_metrics

   The component implements the base capability.

.. comp_req:: Component rejected variant
   :id: comp_req__component__rejected
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: invalid
   :valid_from: v1.0.0
   :version: 1
   :satisfied_by: comp__score_metrics

   A rejected variant of the component capability.

Testcases
---------

.. testcase:: Verifies nothing
   :id: testcase__score_metrics__unit
   :version: 1

   Not linked to any need, so it is a unit-level test.

.. testcase:: Verifies a component requirement
   :id: testcase__score_metrics__component
   :version: 1
   :fully_verifies: comp_req__component__base

.. testcase:: Verifies a feature requirement
   :id: testcase__score_metrics__feature
   :version: 1
   :fully_verifies: feat_req__feature__base

.. testcase:: Verifies a stakeholder requirement
   :id: testcase__score_metrics__platform
   :version: 1
   :fully_verifies: stkh_req__platform__safety

.. testcase:: Verifies a component and a feature requirement
   :id: testcase__score_metrics__mixed
   :version: 1
   :partially_verifies: comp_req__component__base, feat_req__feature__mixed
