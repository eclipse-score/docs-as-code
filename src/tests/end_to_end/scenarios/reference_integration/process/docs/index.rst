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

S-CORE Process (fixture)
========================

This local inventory stands in for the S-CORE process documentation. The
scenarios reference its Needs through the external_needs API, so the cross
project inventory feature stays exercised without depending on the real
score_process_description module.

.. role:: Process role
   :id: rl__process
   :version: 1

.. workproduct:: Requirements inspection result
   :id: wp__requirements_inspect
   :status: valid
   :version: 1

.. workproduct:: Software architecture verification result
   :id: wp__sw_arch_verification
   :status: valid
   :version: 1

.. workproduct:: Software implementation inspection result
   :id: wp__sw_implementation_inspection
   :status: valid
   :version: 1

.. workproduct:: Software component DFA result
   :id: wp__sw_component_dfa
   :status: valid
   :version: 1

.. workproduct:: Software component FMEA result
   :id: wp__sw_component_fmea
   :status: valid
   :version: 1

.. workproduct:: Process input
   :id: wp__process_input
   :status: valid
   :version: 1

.. workproduct:: Process output
   :id: wp__process_output
   :status: valid
   :version: 1

.. workproduct:: Platform verification report
   :id: wp__verification_platform_ver_report
   :status: valid
   :version: 1

.. workflow:: Create a tool verification report
   :id: wf__process_tool_report
   :status: valid
   :version: 1
   :input: wp__process_input
   :output: wp__process_output
   :approved_by: rl__process
   :responsible: rl__process

.. gd_req:: Tool attribute: UID
   :id: gd_req__tool_attr_uid
   :version: 1
   :satisfies: wf__process_tool_report

   Each Tool Verification Report shall have a unique ID.
