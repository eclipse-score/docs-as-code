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

Breaking Changes
================

Generally, this module strives to avoid breaking changes,
but we cannot always avoid it.

.. list-table::
   :header-rows: 1
   :widths: 1 1

   * - Breaking Change
     - Mitigation
   * - The task is to enforce certain process constraints and adding new ones is a breaking change by definition.
     - We introduce new constraints as "info" level, so a documentation build prints the hint but does not fail.
   * - Bazel API changes sometimes remove something.
     - We add a deprecation warning in advance.

Our versioning is based on `SemVer <https://semver.org/>`_.
The mitigations aboves are to be released as minor/patch version bumps.

However, thanks to our compatibility checks, we sometimes release changes which are technically breaking as minor version bumps,
because we know that they are not breaking anything *within S-CORE*.
They might breaking something downstream though.

Ideally, it happens like this:

1. Add an info-only warning to enable users to adapt their code.
2. Release a minor version bump with the info-only warning.
3. Turn the warning into a real warning.
4. Observe that everybody already adapted their code according to our compatiblity checks.
5. Release a major version bump but it does not break for anybody.
