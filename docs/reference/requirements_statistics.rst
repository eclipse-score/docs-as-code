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
.. _docs_requirements_statistics:

Requirements statistics
=======================

A module verification report (``:post_template: module_verification_report``)
has a ``Requirements Statistics`` chapter. It shows a traceability matrix and
charts of the code links, coverage and test results of the requirements. The
chapter explains how it counts. This page describes what a module must
configure.

Requirements
------------

The chapter counts the component requirements of each component that the
module ``includes``, in the ``applies_to_module_version`` of the report.

Feature requirements are counted only for the features in the optional
``covers`` link of the report:

.. code-block:: rst

   .. mod_ver_report:: Lifecycle Verification Report
      :id: mod_vrep__lifecycle__report
      :belongs_to: mod__lifecycle
      :covers: feat__lifecycle
      :post_template: module_verification_report

These are the ``feat_req`` Needs that a covered feature satisfies, in the same
version. They usually come from ``external_needs``. Each report that covers a
feature counts all its requirements, also those that other modules implement.

Code links and tests
--------------------

Code links are the ``req-Id:`` and ``req-traceability:`` tags in the sources of
``code_targets`` in ``docs()``. Tests are the ``testcase`` Needs from the
``test.xml`` files in ``tests-report/`` or ``bazel-testlogs/``. Run the tests
before you build the documentation. A test in ``tests/integration/`` is an
integration test, in any language.
