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


.. test_metadata::
   :id: test_metadata__process_types
   :fully_verifies_list: tool_req__docs_role_types[version==1], tool_req__docs_process_doc_types[version==1], tool_req__docs_guidance_types[version==1]
   :test_type: requirements_based
   :derivation_technique: requirements_based

   Tests that the role, process description and guidance directives are supported by the metamodel.


.. role:: Role
   :id: rl__test_001
   :expect_not: unknown directive


.. doc_getstrt:: Getting started
   :id: doc_getstrt__test_001
   :status: valid
   :expect_not: unknown directive


.. doc_concept:: Concept
   :id: doc_concept__test_001
   :status: valid
   :expect_not: unknown directive


.. gd_guidl:: Guideline
   :id: gd_guidl__test_001
   :status: valid
   :expect_not: unknown directive


.. gd_temp:: Template
   :id: gd_temp__test_001
   :status: valid
   :expect_not: unknown directive


.. gd_chklst:: Checklist
   :id: gd_chklst__test_001
   :status: valid
   :expect_not: unknown directive


.. gd_method:: Method
   :id: gd_meth__test_001
   :status: valid
   :expect_not: unknown directive
