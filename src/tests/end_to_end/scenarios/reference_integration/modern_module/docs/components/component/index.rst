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

S-CORE Modern Component
=======================

This component is mounted by the modern module and derives one of its
component requirements from the platform feature requirement. The platform
requirement is imported by the module, not by this standalone component.

.. feat:: Modern component feature
   :id: feat__modern_component
   :security: NO
   :safety: QM
   :status: valid
   :version: 1

.. comp:: Modern linked component
   :id: comp__modern_component
   :security: NO
   :safety: QM
   :status: valid
   :version: 1
   :belongs_to: feat__modern_component

.. comp_req:: Modern component platform requirement
   :id: comp_req__modern_component__platform_feature
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: valid
   :version: 1
   :derived_from: feat_req__platform__feature
   :satisfied_by: comp__modern_component

   The modern component requires the platform feature made available by its
   parent module.

.. comp_req:: Modern component invalid requirement
   :id: comp_req__modern_qm_invalid
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: invalid
   :version: 1
   :satisfied_by: comp__modern_component

   Synthetic invalid QM requirement for verification overview testing.

.. comp:: Modern safety component
   :id: comp__modern_safety
   :security: NO
   :safety: ASIL_B
   :status: valid
   :version: 1
   :belongs_to: feat__modern_component

   Synthetic ASIL B architecture element for verification overview testing.

.. comp_req:: Modern component safety requirement
   :id: comp_req__modern_component__safety
   :reqtype: Functional
   :security: NO
   :safety: ASIL_B
   :status: valid
   :version: 1
   :satisfied_by: comp__modern_safety

   Synthetic safety requirement used to verify ASIL B status
   visualization in the Verification Overview.

.. comp_req:: Modern safety inspected requirement
   :id: comp_req__component__safety_inspected
   :reqtype: Functional
   :security: NO
   :safety: ASIL_B
   :status: valid_inspected
   :version: 1
   :satisfied_by: comp__modern_safety

   Synthetic inspected safety requirement for verification overview testing.

.. comp_req:: Modern safety invalid requirement
   :id: comp_req__modern_safety__invalid
   :reqtype: Functional
   :security: NO
   :safety: ASIL_B
   :status: invalid
   :version: 1
   :satisfied_by: comp__modern_safety

   Synthetic invalid safety requirement for verification overview testing.

.. tool_req:: Modern component implementation is traceable
   :id: tool_req__modern_component
   :version: 1
   :satisfies: comp_req__modern_component__platform_feature

   The modern component implementation is covered by the component source
   code-link scan. The linked component requirement above depends on the
   platform feature requirement. The integration test checks that the
   component can be built through its module, where that requirement is
   available, but not as a standalone bundle.

.. document:: Requirements inspection report
   :id: doc__modern_req_inspection
   :status: valid
   :safety: QM
   :security: NO
   :version: 1
   :realizes: wp__requirements_inspect
   :belongs_to: comp__modern_component

   Synthetic valid work-product document for verification overview testing.

.. document:: Architecture inspection report
   :id: doc__modern_arch_inspection
   :status: draft
   :safety: QM
   :security: NO
   :version: 1
   :realizes: wp__sw_arch_verification
   :belongs_to: comp__modern_component

   Synthetic draft work-product document for verification overview testing.

.. document:: Implementation inspection report
   :id: doc__modern_impl_inspection
   :status: invalid
   :safety: QM
   :security: NO
   :version: 1
   :realizes: wp__sw_implementation_inspection
   :belongs_to: comp__modern_component

   Synthetic invalid work-product document for verification overview testing.

Test Coverage Examples
----------------------

.. testcase:: Fully verifies safety requirement
   :id: testcase__component__safety_full
   :version: 1
   :result: passed
   :test_type: interface-test
   :derivation_technique: requirements-analysis
   :fully_verifies: comp_req__modern_component__safety

   Synthetic testcase for ASIL B full verification.

.. testcase:: Partially verifies inspected safety requirement
   :id: testcase__component__safety_partial
   :version: 1
   :result: passed
   :test_type: interface-test
   :derivation_technique: requirements-analysis
   :partially_verifies: comp_req__component__safety_inspected

   Synthetic testcase for ASIL B partial verification.

.. testcase:: Fully verifies QM requirement
   :id: testcase__component__qm_full
   :version: 1
   :result: passed
   :test_type: interface-test
   :derivation_technique: requirements-analysis
   :fully_verifies: comp_req__modern_component__platform_feature

   Synthetic testcase for QM full verification.
