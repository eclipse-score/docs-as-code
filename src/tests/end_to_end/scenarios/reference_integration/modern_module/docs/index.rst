..
   *******************************************************************************
   Copyright (c) 2026 Contributors to the Eclipse Foundation

   See the NOTICE file(s) distributed with this work for additional
   information regarding copyright ownership.

   This program and the accompanying materials are made available under the
   terms of the Apache License Version 2.0 which is available at
   https://www.apache.org/licenses/LICENSE-2.0

   SPDX-License-Identifier: Apache-2.0
   *******************************************************************************

S-CORE Modern Module
====================

This module consumes platform feature requirements through the current
``external_needs`` API and contributes its documentation to the reference
integration.

.. toctree::
   :hidden:

   components

.. mod:: Modern module
   :id: mod__modern_module
   :maturity: preview
   :version: 1
   :includes: comp__modern_component

The following Needs fill the tables of the report. Besides plain links
they use every other way to belong to a component: a link that names the
version of its target, a link added by ``needextend``, and for documents the
component title in the ID.

.. comp_req:: Modern component versioned requirement
   :id: comp_req__scenarios__versioned_link
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: valid
   :version: 1
   :derived_from: feat_req__platform__feature
   :satisfied_by: comp__modern_component[version==1]

   The modern component is linked with its version.

.. comp_req:: Modern component requirement linked by needextend
   :id: comp_req__scenarios__extended
   :reqtype: Functional
   :security: NO
   :safety: QM
   :status: valid
   :version: 1
   :derived_from: feat_req__platform__feature

   The modern component is linked by ``needextend``.

.. needextend:: c.this_doc() and id == "comp_req__scenarios__extended"
   :+satisfied_by: comp__modern_component

.. comp_arc_sta:: Modern component static view
   :id: comp_arc_sta__scenarios__static_view
   :security: NO
   :safety: QM
   :status: valid
   :version: 1

.. comp_arc_dyn:: Modern component dynamic view
   :id: comp_arc_dyn__scenarios__dynamic_view
   :security: NO
   :safety: QM
   :status: valid
   :version: 1

The component has no other architecture elements, so the report shows their
chart only if it knows the links that ``needextend`` adds.

.. needextend:: c.this_doc() and id == "comp_arc_sta__scenarios__static_view"
   :+belongs_to: comp__modern_component

.. needextend:: c.this_doc() and id == "comp_arc_dyn__scenarios__dynamic_view"
   :+belongs_to: comp__modern_component[version==1]

.. document:: Modern component requirements inspection
   :id: doc__modern_component_req_inspection
   :security: NO
   :safety: QM
   :status: valid
   :version: 1
   :realizes: wp__requirements_inspect
   :belongs_to: comp__modern_component[version==1]

.. document:: Requirements inspection found by the component title in its ID
   :id: doc__modern_linked_component_inspection
   :security: NO
   :safety: QM
   :status: draft
   :version: 1
   :realizes: wp__requirements_inspect

.. document:: Requirements inspection linked by needextend
   :id: doc__scenarios_extended_inspection
   :security: NO
   :safety: QM
   :status: valid
   :version: 1
   :realizes: wp__requirements_inspect

.. needextend:: c.this_doc() and id == "doc__scenarios_extended_inspection"
   :+belongs_to: comp__modern_component

.. mod_ver_report:: Modern module verification report
   :id: mod_vrep__scenarios__modern_module
   :version: 1
   :safety: QM
   :security: NO
   :status: valid
   :verification_method: Automated tests
   :belongs_to: mod__modern_module
   :covers: feat__platform_feature
   :post_template: module_verification_report
