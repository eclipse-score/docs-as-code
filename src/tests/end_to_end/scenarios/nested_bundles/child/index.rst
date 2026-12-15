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

Child bundle
============

Assets
------

The child mounts its asset files at ``api``. These directives read them.

.. image:: api/child_assets/diagram.svg

.. image:: api/logo.png

.. literalinclude:: api/child_assets/example_api.cpp
   :lines: 15-

.. literalinclude:: api/doxygen_html/doxygen.css

.. include:: api/child_assets/snippet.rst

.. uml:: api/child_assets/sequence.puml

Plain links reach the asset files that the HTML build copies:

* `Fake API reference <api/doxygen_html/index.html>`_
* `Manual <api/manual.pdf>`_
