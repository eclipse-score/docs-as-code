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

.. _howto_mount_external_sources:

Use Documentation Bundles
=========================

This page is the getting-started guide for documentation bundles: define a
bundle, mount it in a project, compose it with other bundles, and consume a
bundle from another module. For focused patterns and test-backed examples,
see :doc:`examples`.

Declare a bundle
----------------

Create a ``docs_bundle`` next to the source directory that it exports:

.. code-block:: starlark

   # src/BUILD
   load("//:docs.bzl", "docs_bundle")

   docs_bundle(
       name = "docs_dir",
       source_dir = "docs",
       visibility = ["//visibility:public"],
   )

``source_dir`` is the root of the mounted tree. Its supported documentation
files are collected like those of ``docs()``; for example,
``src/docs/overview.rst`` becomes ``overview`` within the bundle.
``entry_doc`` names the bundle-relative page used for navigation when the
bundle is mounted.

Mount a bundle in a project
---------------------------

Pass a placement dictionary to ``docs(bundles = [...])``:

.. code-block:: starlark

   load("//:docs.bzl", "docs")

   docs(
       bundles = [
           {
               "bundle": "//src:docs_dir",
               "mount_at": "internals/code_docs",
           },
       ],
       source_dir = "docs",
   )

``bundle`` identifies the ``docs_bundle`` target and ``mount_at`` selects the
docname prefix in this project. In this example, ``overview.rst`` is available
as ``internals/code_docs/overview``.

Every mount adds the bundle's configured entry document to a host toctree. By
default that is the ``index`` beside ``mount_at``; ``attach_to`` overrides the
host document that receives the entry. The host document may contain several
toctrees. ``toctree_index`` selects which one receives the entry, counting from
``0`` (the first toctree). The entry itself belongs to the ``docs_bundle`` and
defaults to ``index``.

The configuration has two separate responsibilities:

.. plantuml::

   @startuml
   left to right direction
   rectangle "docs_bundle\ncontent" as bundle
   rectangle "docs(bundles = [...])\nplacement" as docs
   rectangle "Rendered docs" as output
   bundle --> docs : select bundle
   docs --> output : mount_at / attach_to / toctree_index
   @enduml

For nested composition, generated bundle data, bundles published by
another Bazel module, and assets (pictures, code, generated HTML), see
:doc:`examples`.

.. _howto_bundle_external_needs:

Link to Needs outside the bundle
--------------------------------

Each bundle with its own pages has its own Needs export. It is built from the
bundle alone, so a link to a Need of another bundle or module does not
resolve there, and the build fails. Name the owner in ``external_needs``:

.. code-block:: starlark

   docs_bundle(
       name = "docs",
       source_dir = ".",
       external_needs = [
           "//docs/requirements/stakeholder:docs",
           "@score_process_description//:docs",
       ],
       visibility = ["//visibility:public"],
   )

A ``docs()`` or ``docs_bundle`` target in ``external_needs`` gives its own
Needs and those of all bundles that it mounts. Prefer a ``docs()`` target:
links then go to the pages where the Needs are published. A bundle is not
published by itself, so links to its Needs can not know that page.

A bundle can not name the project that mounts it: the project depends on the
bundle, so Bazel reports a dependency cycle. When mounted bundles link to
Needs of their host, move those Needs into a bundle of their own. The host
mounts it next to the others, and each bundle names it in
``external_needs``:

.. code-block:: starlark

   # BUILD
   docs(
       bundles = [
           {"bundle": "//docs/requirements/stakeholder:docs", "mount_at": "requirements/stakeholder"},
           {"bundle": "//docs/features/time:docs", "mount_at": "features/time"},
       ],
       ...
   )

Two bundles can not name each other either. Links between them must go in
one direction.

Two limits apply for now:

- ``external_needs`` of a bundle apply to the bundle's own Needs export only.
  A project that mounts the bundle must mount those Needs too, or name them
  in its own ``external_needs``.
- Do not name a project's ``:docs`` when you mount only some of its bundles:
  the mounted Needs then come twice, and the strict build fails. Name the
  bundles that you need instead. The Needs of that project's own pages are
  then not available.
- When one project mounts another, name only the outer project's ``:docs``.
  Both give the Needs of the inner project, so naming both gives them twice.

Refresh the generated project configuration
-------------------------------------------

After changing ``bundles``, run either command once:

.. code-block:: console

   $ bazel run //:docs
   $ bazel run //:docs_check

Both commands refresh the repository-root ``ubproject.toml`` used by IDE tools.
``bazel build //:needs_json`` checks the sandboxed needs build without creating
that developer-facing file.

Further Examples
----------------

The :doc:`examples` page shows nested composition, generated bundle data,
assets, and the declaration for a bundle exported by another Bazel module.

.. toctree::
   :maxdepth: 1
   :hidden:

   examples

Further reading
---------------

* :ref:`docs_concept_mounts` — bundle and mount semantics.
* `sphinx-mounts documentation <https://sphinx-mounts.useblocks.com/>`_ — the underlying mechanism.
