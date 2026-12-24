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
.. _docs_bazel-macros:

Bazel macro: ``docs``
=====================

The ``docs`` macro defined in ``docs.bzl`` is a convenience wrapper
that creates a small set of Bazel targets
to build, verify and preview the project's Sphinx documentation,
and to create a Python virtual environment for IDE support (Esbonio).

See :doc:`commands <commands>` for the targets/commands it creates.

The macro must be called from the repository root package.

Bundle content and supporting files
-----------------------------------

There are three ways to add files to a bundle. The ``data`` argument of ``docs()``
is shorthand for supporting files in the root ``:docs_bundle``:

* ``docs_bundle(srcs = [...])`` puts documentation source files in a bundle.
  The files may be generated outputs from another build action; they are
  processed as documentation sources and resolved below the bundle's eventual
  ``mount_at`` path.
* ``docs_bundle(data = [...])`` puts supporting or runtime files in a bundle
  payload. Use this for files that belong at the mount but are not themselves
  documentation sources.
* ``docs(data = [...])`` puts supporting files in the root ``:docs_bundle``
  exposed by ``docs()``. A mounted module puts its files in its own bundle;
  these files travel with that bundle and are resolved below its eventual
  ``mount_at`` path.
* An asset entry in ``bundles`` (a plain file target instead of a
  ``docs_bundle``) adds files that the pages use or link to, but that never
  become pages: pictures, code, PDF files, generated HTML. See
  :ref:`bundle_asset_entries`.

If a file is mounted documentation, use ``docs_bundle(srcs = [...])``. Both
bundle attributes make files available to a build; they differ in whether the
files are processed as documentation sources or carried as supporting data.
If a page uses a file (``image``, ``literalinclude``, a link), use an asset
entry. Use ``data`` for files that a tool or an extension reads during the
build.

Minimal example (root ``BUILD``)
--------------------------------

.. code-block:: python

   load("//:docs.bzl", "docs")

   docs(
       source_dir = "docs",
       project = "My Project",
       project_url = "https://github.com/eclipse-score/my-project",
       data = [
           # labels to any extra tools or data you want included
           # e.g. "//:some_tool" or other supporting files
       ],
       external_needs = [
           # public docs() or docs_bundle targets whose Needs are referenced
           # by this project's documentation
           "@score_process_description//:docs_bundle",
       ],
       bundles = [
           # dicts describing bundles to mount into this project
           # e.g. {"bundle": "@score_process_description//:docs_bundle", "mount_at": "process"}
       ],
       deps = [
           # additional bazel labels providing Python deps or other runfiles
       ],
   )

- ``source_dir`` (string, default: ``"docs"``)
  Path (relative to repository root) to your Sphinx source directory. This is the folder
  that contains the top-level ReST/markdown sources. A ``conf.py`` is optional.

- ``project`` and ``project_url`` (strings, optional)
  Project name and canonical project URL. They are required when ``source_dir``
  has no ``conf.py``; in that case ``docs()`` runs Sphinx in configuration-free
  mode and supplies these values, the Docs-as-Code baseline extensions and
  version, and a ``required_in_id`` entry derived from the Bazel module name.
  The first underscore-separated prefix is removed (for example,
  ``score_docs_as_code`` becomes ``docs_as_code``). If a ``conf.py`` exists,
  it remains authoritative for the root Sphinx build; these macro arguments
  are not used to override it.

  ``project_url`` is also required for the ``:needs/<mount_at>`` targets (see
  :ref:`published_bundle_needs`). Bazel can not read it from a ``conf.py``, so
  supply it here even when a ``conf.py`` exists.

- ``data`` (list of bazel labels)
  Supporting files for this project's root ``:docs_bundle``. The files are
  available to the documentation targets and travel when another project
  mounts this project's public bundle. Put files belonging to a mounted child
  in that child's ``docs_bundle(data = [...])`` instead.

  A Needs inventory target (``:needs_json``, ``:needs_json_file``) in
  ``data`` is rejected and fails the build. Put Needs inventory targets in
  ``external_needs`` instead.

  .. note::

     To reference Needs owned by another documentation project, use
     ``external_needs``; see below.

- ``bundles`` (list of placement dicts)
  Documentation bundles to overlay into this project's documentation tree,
  each with its placement (``mount_at``, optional ``attach_to`` and
  ``toctree_index``). See :ref:`howto_mount_external_sources` for the full reference.
  An entry can also name a plain file target. Its files then become assets;
  see :ref:`bundle_asset_entries`.

- ``published_needs`` (list of dicts, optional)
  Bundles below a mounted bundle that other projects can import on their own.
  See :ref:`published_nested_bundle_needs`.

- ``deps`` (list of bazel labels)
  Additional Bazel dependencies to add to the Python binaries and the virtual environment
  target. Use this to add project-specific Python modules.

  If you don't provide the necessary Sphinx packages,
  this function adds its own (but checks for conflicts).

- ``code_targets`` (list of Bazel labels)
  Implementation targets or filegroups to scan for traceability tags
  (``req-Id:`` annotations). Implementation target ``srcs``, ``hdrs``, and
  ``textual_hdrs`` are collected through their ``deps`` recursively; filegroups
  expand to their files. Each documentation bundle produces one cache for its
  declared targets; Bazel reuses that cache while its inputs are unchanged. The
  generated JSON is supplied to ``live_preview`` just like a normal documentation
  build.

- ``primary_need_id`` (string, optional)
  ID of the Sphinx-Needs item that represents the primary subject of this
  documentation project. A project may contain many other Needs; when this
  value is set, bundle-level target metadata is written only to this Need.

.. _external_needs_attribute:

- ``external_needs`` (list of bazel labels)
  Needs that this project's pages can link to, but that other targets own.
  Each entry is one of:

  - A public ``docs()`` target (``:docs``, or its ``:docs_bundle``). It gives
    the Needs of the whole project as it is published, including the bundles
    that it mounts. Links to them go to the pages where they are published.
  - ``:needs/<mount_at>`` of a ``docs()`` project: the Needs of one bundle that
    the project mounts. Links to them go to the pages of that project. Use it
    to import a part of another project; see :ref:`published_bundle_needs`.
  - A public ``docs_bundle`` target. It gives the Needs of that bundle's own
    pages, not those of the bundles mounted below it. A bundle does not know
    where it is published, so links to its Needs do not go to a real page.
    Use it between bundles of the same repository. To link to another
    project, use one of the entries above.
  - ``:needs_json_file`` of a ``docs()`` project: the same Needs as its
    ``:docs``. Still accepted; prefer ``:docs``. ``:needs_json`` remains
    accepted as a deprecated form without a warning for now.

  The referenced Needs can then be used by this project's documentation and
  its ``needs_json`` output. ``docs_bundle(external_needs = ...)`` takes the
  same values.

  The same Need from two entries, or from an entry and a bundle in
  ``bundles``, fails the build as a duplicate ID. So:

  - When you mount only some bundles of a project, do not name its ``:docs``:
    name the bundles that you need instead.
  - When one project mounts another, name only the outer one.

- ``metamodel`` (bazel label, optional)
  Path to a custom ``metamodel.yaml`` file.
  When set, the ``score_metamodel`` extension loads **this file instead of** the default metamodel.
  The label is automatically added to the ``data`` and ``tools`` of every generated target
  so the file is available in the Bazel sandbox at build time.

  Example:

  .. code-block:: python

     docs(
         source_dir = "docs",
         metamodel = "//:my_metamodel.yaml",
     )

  The custom ``metamodel.yaml`` must follow the same schema as the default one
  (see :ref:`score_metamodel <metamodel>`).
  You may use ``@score_docs_as_code//src/extensions/score_metamodel:metamodel_yaml``
  for extension processing.
  When ``metamodel`` is omitted the default metamodel is used unchanged.

Coverage input
~~~~~~~~~~~~~~

The CLI used by ``bazel run :docs`` and ``:live_preview``
reads ``coverage-report/coverage_report.dat`` relative to the workspace root.
The documentation workflow can download this artifact with its optional
``coverage-report-artifact`` input. The CLI calculates coverage per primary Need
from the bundles' code-file lists and writes
``<build-output>/coverage_summary.json``.
This generated input participates in the local documentation cache check and
remains available when stale output is removed.

When the report is absent, selected files have missing coverage. Measurements
are raw, without applied justifications. A compact display-only attribute is
added to the matching primary Need's metadata area, for example
``coverage: lines 67% · branches 100% · files 2/6``. ``needs_json``,
``docs_check`` and ``docs_link_check`` retain their existing inputs.

Static analysis input
~~~~~~~~~~~~~~~~~~~~~

The same CLI reads SARIF files below ``static-analysis-report/`` relative to the
workspace root and writes ``<build-output>/static_analysis_summary.json``. See
:ref:`docs_static_analysis_report` for the input layout and how findings are
classified.

.. _docs_bundle_macro:

Bazel macro: ``docs_bundle``
----------------------------

``docs_bundle`` (also from ``docs.bzl``) declares a **mountable documentation
bundle**: a chunk of RST/Markdown content that can be overlaid into a host
documentation project. A bundle carries only *content* — it has **no placement of its
own**. Where it appears is decided by whoever mounts it (a composing
``docs_bundle`` or the :ref:`docs(bundles=[...]) <howto_mount_external_sources>` call
site).

.. code-block:: python

   load("//:docs.bzl", "docs_bundle")

   docs_bundle(
       name = "docs_dir",
       source_dir = "docs",
       entry_doc = "index",
       bundles = [],
       visibility = ["//visibility:public"],
   )

Signature: ``docs_bundle(name, source_dir = None, srcs = [], data = [], entry_doc = "index", bundles = [], code_targets = [], primary_need_id = None, visibility = None, external_needs = [])``.

- ``source_dir`` (string, optional)
  Directory holding the bundle's own doc sources. It is globbed the same way as
  ``docs()`` (RST, Markdown, images, and the other doc file kinds). The
  ``source_dir`` itself is the mount root, so the files mount relative to it (so
  ``concept/index.rst`` with ``source_dir = "concept"`` becomes ``index.rst``).
  Standalone bundle-local Needs exports use Sphinx's configuration-free mode
  with a self-contained set of baseline overrides. A root bundle created by
  ``docs()`` uses the project's ``conf.py`` when one exists, so its local export
  remains compatible while that legacy path is phased out.
  The bundle exposes those files as a Bazel depset (via the ``DocsBundleInfo``
  provider) and records the ``source_dir`` path; sphinx-mounts walks that original
  directory directly — no copy is made. Leave it unset for a bundle whose
  sources are supplied explicitly or for an aggregator that only composes
  other ``bundles``.

- ``srcs`` (list of bazel labels, optional)
  Explicit documentation source files, including generated outputs from a
  build action. Use this for a source-less bundle whose documentation is
  generated. All files must share one parent directory. It cannot be combined
  with ``source_dir``.

- ``data`` (list of bazel labels, optional)
  Supporting or runtime files owned by this bundle. These files are part of the
  bundle payload and are available at the bundle's eventual mount path, but are
  not processed as the bundle's documentation sources. Use ``docs(data = [...])``
  for supporting files in the root bundle and this attribute for child bundles.

- ``entry_doc`` (string, optional)
  Bundle-relative docname used as the canonical navigation entry. It defaults to
  ``index``. Every mount attaches this entry to the parent ``index`` toctree by
  default; a placement's ``attach_to`` may override that host document, and its
  ``toctree_index`` selects which toctree of that document receives the entry.

- ``bundles`` (list of composition dicts, optional)
  Nested bundles to compose into this one, so a bundle can aggregate other
  bundles transitively. Each entry is a dict:

  - ``bundle`` — label of another ``docs_bundle`` target, or of a plain file
    target (an asset entry, see :ref:`bundle_asset_entries`).
  - ``mount_at`` — the docname prefix at which the child bundle appears *inside*
    this bundle.
  - ``attach_to`` (optional) — a docname (relative to this bundle) whose toctree
    receives the child's bundle-defined entry document. When omitted, the parent
    ``index`` document receives it.
  - ``toctree_index`` (optional) — the 0-based index of the toctree inside the
    ``attach_to`` document that receives the entry. It defaults to ``0`` (the
    first toctree).

  A child's ``mount_at``/``attach_to`` **prefix-stack** with the placement this
  bundle later receives, so composition is fully transitive. The same underlying
  bundle resolving to two different final ``mount_at`` values is a hard build
  error. See :ref:`howto_mount_external_sources` for a worked example and
  :ref:`docs_concept_mounts` for the composition and transitivity semantics.

- ``needs_local`` (internal target)
  A source-bearing bundle creates ``<name>.__internal__.needs_local`` with the
  ``needs.json`` file for Needs declared by its own sources. Links to Needs
  outside the bundle resolve only through ``external_needs``; other links fail
  strict builds. Data-only bundles do not create a Needs target.

.. note::

   A bundle is **placement-free**: its ``mount_at``, ``attach_to``, and
   ``toctree_index`` are assigned by the mounter, while its ``entry_doc`` belongs to
   the bundle. This lets the
   same bundle be mounted at different locations by different consumers without
   changing its canonical entry page.

- ``code_targets`` (list of Bazel labels, optional)
   Implementation targets or filegroups to scan for requirement tags.
   Implementation target ``srcs``, ``hdrs``, and ``textual_hdrs`` are collected
   recursively from their ``deps``; filegroups expand to their files. The bundle
   owns one cached scan result; Bazel only regenerates it when its collected source
   inputs change.

- ``primary_need_id`` (string, optional)
   ID of the local Sphinx-Needs item representing the primary subject of this
   bundle. The bundle may contain many additional Needs; only this explicitly
   selected Need receives bundle-level target metadata. The ID is independent
   of the Bazel bundle target name.

- ``external_needs`` (list of bazel labels, optional)
  Needs that this bundle's pages can link to, but that other targets own;
  the same values as :ref:`docs(external_needs) <external_needs_attribute>`.
  The bundle's own Needs export (``needs_local``) loads them, and so does
  ``:needs/<mount_at>`` of a project that mounts the bundle. They are not part
  of these exports, and their pages are not mounted. The full build of a
  project that mounts the bundle does not get them: it must mount them too, or
  name them in its own ``external_needs``.

  For ``:needs/<mount_at>``, this list must also cover the links in the pages
  of the bundles mounted below this one.

  Do not name the project that mounts the bundle: its published Needs already
  contain the bundle's own Needs, so the build fails on duplicate IDs. See
  :ref:`howto_bundle_external_needs`.

.. _published_bundle_needs:

Published Needs of one bundle
-----------------------------

``docs()`` creates a public target ``:needs/<mount_at>`` for each bundle that
the project mounts directly. It gives the Needs of this bundle, including the
bundles mounted below it. Another project can import them without the rest of
the project:

.. code-block:: starlark

   # Module "score_platform" publishes the feature at "features/thermal".
   docs(
       bundles = [{"bundle": "//thermal:docs", "mount_at": "features/thermal"}],
       project = "Platform",
       project_url = "https://example.org/platform",
   )

   # Another module. Links go to
   # https://example.org/platform/main/features/thermal/...
   docs(
       external_needs = ["@score_platform//:needs/features/thermal"],
       # ...
   )

- Sphinx builds only the pages of the bundle, not the whole project.
- The build uses the ``project``, ``project_url`` and ``metamodel`` of the
  project. It does not use a ``conf.py``.
- The bundle does not name the project. When two projects mount the same
  bundle, each has its own target with its own links. Import only one of them:
  they contain the same Need IDs.
- The path of the target is the ``mount_at`` path. When the project moves the
  bundle, the label changes too.
- There is no target when ``project_url`` is not set in ``docs()``, when the
  bundle is mounted at the root of the project, when several entries in
  ``bundles`` have the same ``mount_at``, or when ``mount_at`` has characters
  other than letters, digits and ``-_./+=,@~#%``. There is also none when the
  repository has a Bazel package at that path, for example
  ``needs/features/BUILD``.
- The bundle needs pages of its own. The target of a bundle that only mounts
  other bundles does not build.
- As in the full build, bundles that another module mounts from a third module
  are not included.

.. _published_nested_bundle_needs:

Nested bundles
~~~~~~~~~~~~~~

The Needs of a nested bundle are part of the target of the bundle that mounts
it. To let other projects import the nested bundle on its own, list it in
``published_needs`` with its full path in the project:

.. code-block:: starlark

   # "//thermal:docs" mounts "//thermal/sensors:docs" at "sensors".
   docs(
       bundles = [{"bundle": "//thermal:docs", "mount_at": "features/thermal"}],
       published_needs = [{
           "bundle": "//thermal/sensors:docs",
           "mount_at": "features/thermal/sensors",
       }],
       # ...
   )

This creates ``:needs/features/thermal/sensors``. ``docs()`` can not do this
without the entry, because Bazel does not show it what another bundle mounts.
The build of the target fails when the bundle is not at this path.

The project must be able to see the nested bundle (``visibility``). Import
either the nested bundle or the bundle around it, not both: they contain the
same Need IDs.

.. _bundle_asset_entries:

Asset entries in ``bundles``
----------------------------

An entry in ``bundles`` of ``docs()`` or ``docs_bundle()`` can name a plain file
target (``filegroup``, ``genrule``, a Doxygen rule, ...) instead of a
``docs_bundle``. This is an *asset entry*. All files of the target are
*assets*: files that the pages use or link to, but that never become pages.
No other macro or attribute is necessary.

.. code-block:: starlark

   filegroup(
       name = "api_files",
       srcs = ["assets/logo.svg", "src/example.cpp"],
   )

   docs_bundle(
       name = "comp_docs",
       source_dir = "docs",
       bundles = [{"bundle": ":api_files", "mount_at": "api"}],
   )

The rules for assets:

Mounted path
   Each asset gets the mounted path ``<mount_at>/<path below the package
   folder of the target>``. In the example, ``assets/logo.svg`` gets the
   mounted path ``api/assets/logo.svg``. A folder output (for example Doxygen
   HTML) keeps its files below its mounted path. Files of a subpackage are
   accepted.

Never pages
   Sphinx never makes a page of an ``.rst`` or ``.md`` asset. A page can still
   use it with ``include``.

How a page finds an asset
   A page uses the mounted path, relative to its own mounted folder. In
   ``docs/index.rst`` of the example: ``.. image:: api/assets/logo.svg``. A path
   that starts with ``/`` never finds an asset, because this path is correct
   at only one mount location. A file next to the
   page file has priority; when no such file exists, the asset with this
   mounted path is used. ``image``, ``literalinclude``, ``include`` and ``uml``
   find assets this way.

Which pages can use an asset
   A mounted page can use only the assets of its own bundle. When a parent
   bundle mounts ``comp_docs``, only the pages of ``comp_docs`` can use
   ``api/assets/logo.svg``. The sphinx-mounts path check refuses an asset of
   another bundle for a mounted page, also an asset of a child bundle.

Output
   The HTML builds (``:docs``, ``:live_preview``) copy each asset to its
   mounted path in the site, so a plain link to an asset works, for example a
   link to ``api/html/index.html``. A file that did not change is
   not copied again. The Needs and check builds (``:needs_json``,
   ``:docs_check``) read the assets, but do not copy them. ``:live_preview``
   builds again when an asset changes.

Mounted in another bundle
   Assets go with their bundle. When a parent mounts the bundle, the parent's
   ``mount_at`` goes in front of each mounted path: a project that mounts
   ``comp_docs`` at ``component`` gets ``component/api/assets/logo.svg``. For
   other Bazel modules the rule is the same as for bundles: the assets of a
   module go with it, but assets that it mounted from a third module do not.
   The consumer mounts those itself.

Errors
   The build fails when:

   * two assets get the same mounted path. HTML builds also stop when a file
     in a folder asset gets the same path as another asset;
   * an asset would overwrite a file that the HTML build writes (HTML builds
     only): a page, a file in ``_static/``, ``_images/``, ``_sources/``,
     ``_downloads/``, ``_modules/`` or ``.doctrees/``, or a root file such as
     ``genindex.html``, ``search.html``, ``py-modindex.html`` or a report of
     the docs-as-code extensions (``metrics.json``,
     ``compatibility-findings.html``, ...);
   * an asset path is also the folder of another output file, or a folder
     above an asset is an output file, for example the asset ``guide`` and
     the page ``guide/index.html`` (HTML builds only);
   * a ``mount_at`` is not a relative path: it starts with ``/``, or has an
     empty, ``.`` or ``..`` part, for example ``../x``, ``x/./y`` or ``x//y``.
     This rule applies to each entry in ``bundles``;
   * an ``.rst`` or ``.md`` asset is below the ``source_dir`` of the bundle that
     mounts it. Sphinx would make a page of it; a page can use the file
     without an asset entry;
   * an asset entry sets ``attach_to`` or ``toctree_index``: an asset is not a
     page, so no toctree shows it;
   * a file is not below the package folder of its target. Put the target of
     the file's own package in ``bundles``;
   * the target is a runnable target, for example a ``py_binary``. This is
     almost always a wrong label. A checked-in script is a source file and is
     accepted.

.. note::

   ``csv-table`` with ``:file:`` and ``raw`` with ``:file:`` do not find
   assets: docutils reads these files directly, not through Sphinx. Use
   ``literalinclude`` or ``include`` instead.
