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

Bundle with external Needs
==========================

.. gd_req:: Link to a Need of the producer root
   :id: gd_req__bundle_consumer_root
   :version: 1
   :satisfies: wf__test_producer_root

   The producer's docs() target owns the linked workflow.

.. gd_req:: Link to a Need of a bundle that the producer mounts
   :id: gd_req__bundle_consumer_embedded
   :version: 1
   :satisfies: wf__test_embedded

   A bundle that the producer mounts owns the linked workflow.
