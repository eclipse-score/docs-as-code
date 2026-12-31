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

Consumer
========

.. test_req:: Consumer requirement
   :id: test_req__scenarios__consumer
   :status: valid

   Both links must open a page on the website of the other project:

   - :need:`test_req__scenarios__temperature` is in a bundle that the project
     mounts itself. The link needs one mount path.
   - :need:`test_req__scenarios__nested` is in a bundle inside that bundle. The
     link needs the mount paths of both, one after the other.
