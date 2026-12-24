# *******************************************************************************
# Copyright (c) 2025 Contributors to the Eclipse Foundation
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

"""Public Bazel macros for building and composing S-CORE documentation.

The ``docs_bundle`` macro describes which documentation files belong to a
reusable bundle and how nested bundles are composed. Source-bearing bundles
also create a ``<name>.__internal__.needs_local`` export containing Needs from
their own sources. The root bundle created by ``docs()`` has none: the
project's Needs are exported as a whole by ``needs_json``.
Both macros accept ``external_needs``: Needs of other targets that their pages
can link to. A ``docs()`` label there gives the Needs of that project as it is
published. ``//:needs/<mount_at>`` gives only the published Needs of one bundle
that the project mounts. A ``docs_bundle`` label gives the Needs of that
bundle's own pages, independent of any project that publishes them.

Dependencies go in one direction, from a project to the bundles that it
mounts. A bundle does not know who mounts it, so several projects can publish
it at different places.
"""

# Multiple approaches are available to build the same documentation output:
#
# 1. **Esbonio via IDE support (`ide_support` target)**:
#    - Listed first as it offers the least flexibility in implementation.
#    - Designed for live previews and quick iterations when editing documentation.
#    - Integrates with IDEs like VS Code but requires the Esbonio extension.
#    - Requires a virtual environment with consistent dependencies (see 2).
#
# 2. **Directly running Sphinx in the virtual environment**:
#    - As mentioned above, a virtual environment is required for running esbonio.
#    - Therefore, the same environment can be used to run Sphinx directly.
#    - Option 1: Run Sphinx manually via `.venv_docs/bin/python -m sphinx docs _build --jobs auto`.
#    - Option 2: Use the `incremental` target, which simplifies this process.
#    - Usable in CI pipelines to validate the virtual environment used by Esbonio.
#    - Ideal for quickly generating documentation during development.
#
# 3. **Bazel-based build (`docs` target)**:
#    - Runs the documentation build in a Bazel sandbox, ensuring clean, isolated builds.
#    - Less convenient for frequent local edits but ensures build reproducibility.
#
# **Consistency**:
# When modifying Sphinx extensions or configuration, ensure all three methods
# (Esbonio, incremental, and Bazel) work as expected to avoid discrepancies.
#
# For user-facing documentation, refer to `/README.md`.

load("@aspect_rules_py//py:defs.bzl", "py_binary", "py_venv")
load("@docs_as_code_dev_hub_env//:requirements.bzl", dev_requirements = "all_requirements")
load("@docs_as_code_hub_env//:requirements.bzl", "all_requirements")
load(
    "@score_docs_as_code//:bzl/basics.bzl",
    "glob_doc_sources",
    "join_path",
    "require_bazel_module_name",
)
load(
    "@score_docs_as_code//:bzl/bundle_rules.bzl",
    "collect_bundle_code_files",
    "create_bundle",
    "external_docs_runfiles",
    "generate_code_target_sourcelinks",
    "merge_bundle_sourcelinks",
    "mount_at_problem",
    "parse_bundle_declaration",
    "published_bundle",
    "sphinx_config_options",
)
load(
    "@score_docs_as_code//:bzl/code_file_lists.bzl",
    "declare_code_file_lists",
)
load(
    "@score_docs_as_code//:bzl/mount_rules.bzl",
    "create_composition_manifest",
)

# Keep the low-level action behind this name so this macro owns the shared
# Sphinx policy while ``needs_rules.bzl`` owns Bazel's input/output plumbing.
load("@score_docs_as_code//:bzl/needs_rules.bzl", "sphinx_docs")

# The published Needs of the bundle that a project mounts at ``features/x`` are
# in the target ``needs/features/x`` of the project (see _declare_mount_needs).
_MOUNT_NEEDS_PREFIX = "needs/"

# Used by all builds that have neither a conf.py nor their own metamodel.
_DEFAULT_METAMODEL = Label("@score_docs_as_code//src/extensions/score_metamodel:metamodel_yaml")

def _sphinx_define(name, value):
    """Return a Sphinx ``--define`` option when ``value`` is configured."""
    if value == None:
        return []
    return ["--define=" + name + "=" + value]

def _needs_sphinx_extra_opts(
        score_bundle_needs_export,
        score_source_code_linker_plain_links):
    """Return Sphinx ``--define`` options that vary between Needs actions.

    These values cross the Bazel action boundary as command-line options. The
    shared warning and traceback flags are supplied by the launcher instead.
    """

    # The launcher supplies diagnostics shared by every builder. Keep only
    # target-specific defines here so the action does not receive duplicate
    # ``-W``, ``--keep-going``, and ``-T`` options after JSON transport.
    return [
        option
        for name, value in [
            ("score_bundle_needs_export", score_bundle_needs_export),
            ("score_source_code_linker_plain_links", score_source_code_linker_plain_links),
        ]
        for option in _sphinx_define(name, value)
    ]

def _declare_sphinx_build_binary(name, data, deps):
    """Declare the private Sphinx executable used by one Needs target."""
    sphinx_build_name = _bundle_internal_target(name, "sphinx_build")
    py_binary(
        name = sphinx_build_name,
        srcs = [Label("//src/docs_cli:cli.py")],
        data = data,
        deps = deps,
        # The Sphinx executable is an implementation detail of the Needs
        # target; only the generated Needs target itself needs the requested
        # visibility.
        visibility = ["//visibility:private"],
        tags = ["manual"],
    )
    return ":" + sphinx_build_name

def _needs_sphinx_docs(
        name,
        config,
        sphinx_build_deps,
        bundle,
        config_options = [],
        external_needs = [],
        drop_mounted_external_needs = False,
        score_bundle_needs_export = None,
        score_sourcelinks_json = None,
        score_source_code_linker_plain_links = None,
        mounts_manifest = None,
        score_metamodel_yaml = None,
        tools = [],
        sphinx_build_data = [],
        visibility = None):
    """Declare one Bazel action that runs Sphinx's Needs builder.

    String settings travel as Sphinx ``--define`` options. Bazel labels stay
    typed until the private rule can declare them as sandbox inputs.
    """

    # These files need both execroot paths and launcher runfiles.
    # ``external_needs`` is not among them: the action reads those
    # inventories at their execroot paths only (see sphinx_docs), so the
    # launcher does not need them in its runfiles.
    tools = tools + [
        label
        for label in [score_sourcelinks_json, mounts_manifest, score_metamodel_yaml]
        if label
    ]
    sphinx_build = _declare_sphinx_build_binary(
        name,
        sphinx_build_data + [tool for tool in tools if tool not in sphinx_build_data],
        sphinx_build_deps,
    )
    sphinx_docs(
        name = name,
        bundle = bundle,
        # A source conf.py is an optional action input. When it is absent,
        # ``config_options`` puts the structured settings on Sphinx's command
        # line and the launcher selects configuration-free mode.
        config = config,
        config_options = config_options,
        data = sphinx_build_data,
        extra_opts = _needs_sphinx_extra_opts(
            score_bundle_needs_export,
            score_source_code_linker_plain_links,
        ),
        # Keep these as labels rather than path strings in ``extra_opts``. The
        # private rule declares them as action inputs and provides execroot
        # paths directly through the environment.
        external_needs = external_needs,
        drop_mounted_external_needs = drop_mounted_external_needs,
        score_sourcelinks_json = score_sourcelinks_json,
        mounts_manifest = mounts_manifest,
        score_metamodel_yaml = score_metamodel_yaml,
        sphinx = sphinx_build,
        tools = tools,
        visibility = visibility,
        tags = ["manual"],
    )

def _bundle_internal_target(name, target):
    """Return the conventional name for a target internal to a bundle."""
    return name + ".__internal__." + target

def _bundle_needs_inventory_label(bundle):
    """Map a public docs or docs_bundle label to its Needs inventory target.

    The public target identifies the bundle that owns the Needs. Its private
    sibling ``<name>.__internal__.needs_inventory`` gives the needs.json
    files, but callers should not have to use that implementation name
    directly.
    """
    label = str(bundle)

    # A package-local label is meaningful inside the BUILD file invoking the
    # macro. Turn it into an absolute workspace label before passing it to the
    # Python extension, which resolves inventory paths from Bazel runfiles.
    if label.startswith(":"):
        label = "//" + native.package_name() + label

    # The public API accepts Bazel targets, not file paths or arbitrary data
    # labels. Check that here so malformed values fail close to the BUILD file
    # declaration instead of much later during Sphinx startup.
    if not (label.startswith("//") or label.startswith("@")) or ":" not in label:
        fail(
            "external_needs entries must be Bazel target labels, got %r" % label,
        )

    package, target = label.rsplit(":", 1)

    # Bundle callers name public targets. Keep generated implementation names
    # private as more internal targets are added over time.
    if "__internal__" in target:
        fail(
            "external_needs entries must name a docs() or docs_bundle target, got %r" %
            label,
        )
    return package + ":" + _bundle_internal_target(target, "needs_inventory")

def _resolve_external_needs_labels(external_needs):
    """Resolve public bundle labels and preserve supported inventory labels.

    Public ``docs()`` and ``docs_bundle`` targets are translated to their
    ``needs_inventory`` targets. For a ``docs_bundle``, that is the bundle's
    own Needs export. For ``docs()``, it is the project's published
    ``needs_json_file``. ``needs/<mount_at>`` has such a target as well.
    ``needs_json_file`` directly identifies an inventory file, so keep this
    supported target unchanged. Also keep ``needs_json`` working as a
    deprecated form without a warning for now.
    """
    inventory_labels = []
    for external_need in external_needs:
        label = str(external_need)
        if label.startswith(":"):
            label = "//" + native.package_name() + label

        if _is_needs_inventory_target(label):
            inventory_labels.append(label)
        else:
            inventory_labels.append(_bundle_needs_inventory_label(label))
    return inventory_labels

def _is_needs_json_target(label):
    """Return whether ``label`` names the directory-valued ``needs_json`` target.

    The target is a Bazel TreeArtifact containing ``needs.json`` and other
    generated outputs, so it is a build/runfile input rather than a file that
    belongs in a portable documentation-bundle mount. Keep this distinction at
    the public macro boundary instead of making generic bundle and mount logic
    handle the special-purpose generated directory.
    """
    return str(label).rsplit(":", 1)[-1] == "needs_json"

def _is_needs_inventory_target(label):
    """Return whether ``label`` directly names a Needs inventory target.

    These inventory targets are accepted only through ``external_needs``.
    Identifying them separately lets ``docs()`` reject them in ``data``
    without rejecting ordinary files and runtime dependencies.
    """
    target = str(label).rsplit(":", 1)[-1]
    return target in ("needs_json", "needs_json_file")

def _declare_docs_bundle(
        name,
        source_dir = None,
        srcs = [],
        data = [],
        entry_doc = "index",
        bundles = [],
        code_targets = [],
        primary_need_id = None,
        is_root_bundle = False,
        external_needs_labels = [],
        visibility = None,
        **kwargs):
    """Declare the shared bundle target implementation.

    This helper performs the bundle declaration used by both public entry
    points. For a ``docs_bundle``, it returns the source and sourcelink inputs
    used by the bundle's own Needs export. For the bundle of ``docs()``, it
    returns only ``code_file_lists``.
    Args:
      name: target name.
      source_dir: optional directory holding this bundle's own doc sources. It is
        globbed like `docs()` (same file kinds) and the contents are stored after
        stripping the `source_dir` prefix. Leave it unset for a pure aggregator.
        For a source-bearing bundle this is a package-relative directory name;
        `"."` means the package root. If `srcs` is supplied instead, those
        explicit files determine the Sphinx action's source root. `None` means
        that the bundle has no directory-glob source root.
      srcs: Explicit documentation source files, including generated files.
        Use this for a source-less bundle whose documentation is produced by a
        build action. All files must share one parent directory so they can be
        mounted as one bundle entry.
      data: Files owned by this bundle that are not discovered as documentation
        sources. Use this for runtime/support files that belong at the bundle's
        eventual mount location. ``docs(data = [...])`` is the corresponding
        shorthand for supporting files in the project's root bundle. Both
        forms make their files available to a build; only bundle data travels
        with a mounted bundle.
      entry_doc: bundle-relative docname attached when this bundle is mounted.
        Defaults to `index`.
      bundles: nested bundles to compose, each a dict. An entry can also be a
        plain file target (filegroup, genrule, ...). Its files then become
        assets: files that the pages can use, but that never become pages.
        {
            "bundle": <docs_bundle label>,
            "mount_at": <where it shall me mounted>,
            "attach_to": <optional document to attach the bundle to; for a bundle root it defaults to the mount_at parent's index>
        }.
      code_targets: Implementation targets or filegroups to scan for source-code
                    links. Implementation target source files and their dependencies
                    are collected recursively within this bundle's repository and
                    BUILD package, including subpackages; filegroups expand to
                    their files.
      primary_need_id: Sphinx-Needs ID of the primary Need representing this
                       bundle. Other Needs may remain in the bundle; only this
                       Need receives bundle-level target metadata.
      is_root_bundle: Whether this is the project root bundle. A root bundle
                      has no own Needs export; ``needs_json`` has its Needs.
      external_needs_labels: Resolved ``external_needs`` of this bundle.
      visibility: Target visibility.
      **kwargs: Additional attributes forwarded to the underlying rule.
    """

    if source_dir != None and srcs:
        fail(
            ("docs_bundle(%s): srcs cannot be combined with source_dir; " +
             "put generated sources in a dedicated bundle") % name,
        )

    if "required_in_id" in kwargs:
        fail(
            ("docs_bundle(%s): required_in_id belongs to the docs() that " +
             "mounts the bundle and cannot be set on the bundle") % name,
        )
    if "root_docs" in kwargs:
        fail(
            ("docs_bundle(%s): root_docs does not exist anymore; remove it. The project that " +
             "mounts the bundle now provides its published Needs as //:needs/<mount_at>.") % name,
        )

    # Keep directory-discovered sources separate from explicit Bazel targets so
    # each kind can retain its own runtime path and staging behavior.
    source_dir_globbed = glob_doc_sources(source_dir) if source_dir != None else []

    # The private file set is the single source of implementation artifacts.
    # Sourcelinks scan these same bounded files; consumers can inspect the
    # internal target without adding a field to the public bundle manifest.
    code_files = collect_bundle_code_files(
        name = _bundle_internal_target(name, "files"),
        code_targets = code_targets,
    )
    sourcelinks_json = None
    if code_targets:
        sourcelinks_json = generate_code_target_sourcelinks(
            name = _bundle_internal_target(name, "sourcelinks_json"),
            code_files = code_files,
        )

    # ``needs_json`` is an inventory consumed by score_metamodel, not content
    # owned by this bundle. Do not propagate its TreeArtifact through
    # DocsBundleInfo: a later bundle mount would treat that directory as a
    # regular data file. Filter only this special target here; ordinary
    # supporting files retain the usual behavior.
    bundle_data = [
        data_file
        for data_file in data
        if not _is_needs_json_target(data_file)
    ]

    # The helper validates child declarations and creates the composed target
    # that consumers mount or render. Keep this target's provider complete so
    # documentation builds retain all nested bundle inputs and placements.
    create_bundle(
        name = name,
        source_dir_globbed = source_dir_globbed,
        source_targets = srcs,
        sourcelinks_json = sourcelinks_json,
        source_dir = source_dir,
        entry_doc = entry_doc,
        bundles = bundles,
        data = bundle_data,
        code_targets = code_targets,
        code_files = code_files,
        primary_need_id = primary_need_id,
        visibility = visibility,
        **kwargs
    )

    # The external Needs that the pages of this bundle link to, for the project
    # that mounts the bundle (see _declare_mount_needs). They are a target of
    # their own and not a part of the bundle. Why: to mount the bundle,
    # nobody needs them. They can come from a module that is only a
    # dev_dependency, which another module can not load.
    native.filegroup(
        name = _bundle_internal_target(name, "external_needs"),
        srcs = external_needs_labels,
        visibility = visibility,
        tags = ["manual"],
    )

    # What another target gets with ``external_needs = [<this bundle>]``: the
    # bundle's own Needs export (see _declare_bundle_local_needs), without the
    # bundles mounted below it. Only a bundle with its own pages has one.
    # docs() declares its own, see there.
    if (source_dir_globbed or srcs) and not is_root_bundle:
        native.alias(
            name = _bundle_internal_target(name, "needs_inventory"),
            actual = ":" + _bundle_internal_target(name, "needs_local"),
            visibility = visibility,
            tags = ["manual"],
        )

    # File identities are intrinsic bundle metadata, independent of whether a
    # coverage report is available. Export the composed view under the bundle's
    # own internal name so docs() can consume it without a separate user target.
    code_file_lists = declare_code_file_lists(
        name = _bundle_internal_target(name, "code_file_lists"),
        bundle = ":" + name,
    )

    # The bundle of a docs() project has no own Needs export: its Needs are in
    # the project's ``needs_json``. So it needs no own-only view either.
    if is_root_bundle:
        return struct(code_file_lists = code_file_lists)

    # The bundle above is the full documentation tree, with all child bundles,
    # so that a parent can mount and render it.
    # The bundle's own Needs export must hold only the Needs of this bundle,
    # not those of its children. So create a second, internal bundle: the
    # own-only view. It has the pages, data and assets of this bundle, but no
    # child bundles. A consumer of the export then gets only this bundle's
    # Needs, and no dependency on its children.
    source_bundle_name = _bundle_internal_target(name, "source_bundle")
    source_bundle = create_bundle(
        name = source_bundle_name,
        # Pages and assets carry the label of the public bundle, not the
        # internal name of this view.
        public_name = name,
        # ``bundles`` holds child bundles and file targets (assets). Pass all
        # of them: the own-only view drops the child bundles itself and keeps
        # the assets, because the pages of this bundle can use them.
        bundles = bundles,
        own_only = True,
        source_dir_globbed = source_dir_globbed,
        source_targets = srcs,
        sourcelinks_json = sourcelinks_json,
        source_dir = source_dir,
        entry_doc = entry_doc,
        primary_need_id = primary_need_id,
        data = bundle_data,
        code_targets = code_targets,
        code_files = code_files,
        visibility = visibility,
        tags = ["manual"],
    )

    # The Sphinx action also needs a manifest: it says which bundle owns each
    # page and asset. Build it from the own-only view too. The manifest of the
    # full bundle would also list the pages of the child bundles, and the
    # export would then claim their Needs as its own.
    local_manifest = create_composition_manifest(
        name = _bundle_internal_target(name, "local_manifest"),
        bundle = source_bundle,
        visibility = visibility,
        # Manual, like the bundle that it reads. Why: an invalid bundle of a
        # negative test must not stop `bazel build //...`.
        tags = ["manual"],
    )

    return struct(
        source_dir_globbed = source_dir_globbed,
        sourcelinks_json = sourcelinks_json,
        source_bundle = source_bundle,
        local_manifest = local_manifest,
        code_file_lists = code_file_lists,
    )

def _declare_bundle_local_needs(
        name,
        source_bundle,
        source_dir_globbed,
        srcs,
        sourcelinks_json,
        mounts_manifest,
        data = [],
        visibility = None,
        resolved_external_needs_labels = []):
    """Create the own Needs export of a ``docs_bundle``.

    The export uses Sphinx's configuration-free mode with structured baseline
    overrides.

    The action reads the own-only view of the bundle, not the full bundle.
    So this inventory holds only the Needs from the bundle's own pages; each
    child bundle has its own export. The export also loads the resolved
    ``external_needs`` inventories, so links in the bundle's pages to those
    Needs resolve. These Needs are not part of the export.
    """
    if not source_dir_globbed and not srcs:
        return

    sphinx_build_deps = _sphinx_runtime_deps([])

    needs_local = _bundle_internal_target(name, "needs_local")
    needs_local_builder = _bundle_internal_target(name, "needs_local_builder")

    # The source provider and local manifest describe the same owner-only
    # document set. Pass both to Sphinx so mounted descendants are neither
    # loaded as local sources nor assigned to this bundle's Needs export.
    _needs_sphinx_docs(
        name = needs_local_builder,
        bundle = source_bundle,
        config = None,
        # No project_url: the bundle does not know where it is published.
        config_options = sphinx_config_options(project = name),
        score_metamodel_yaml = _DEFAULT_METAMODEL,
        sphinx_build_deps = sphinx_build_deps,
        sphinx_build_data = data,
        external_needs = resolved_external_needs_labels,
        score_bundle_needs_export = "1",
        score_sourcelinks_json = sourcelinks_json,
        score_source_code_linker_plain_links = "1",
        mounts_manifest = mounts_manifest,
        # Sphinx writes a directory containing several builder outputs. Keep
        # that implementation output private; external consumers need only
        # the extracted needs.json file below.
        visibility = ["//visibility:private"],
    )

    _declare_needs_json_file(
        name = needs_local,
        builder = needs_local_builder,
        visibility = visibility,
    )

def _declare_needs_json_file(name, builder, visibility):
    """Give the ``needs.json`` of a Sphinx Needs build as a file target.

    A Bazel directory artifact cannot also expose one of its children as a
    separate output of the same action. So Sphinx's output directory stays an
    internal target, and this target copies ``needs.json`` out of it. Targets
    that load the Needs then depend on a file and do not have to know the
    layout of the directory.
    """
    native.genrule(
        name = name,
        srcs = [":" + builder],
        outs = [name + "/needs.json"],
        cmd = "cp $(execpath :" + builder + ")/needs.json $@",
        visibility = visibility,
        tags = ["manual"],
    )

def _is_usable_in_target_name(mount_at):
    """Tell whether a mount path can be a part of a Bazel target name.

    A mount path can have characters that Bazel does not allow in a target
    name, such as ":". One such target name stops Bazel from loading the whole
    BUILD file. The other excluded characters, such as a space, are special
    characters in the shell command that copies the needs.json file.
    """
    return all([char.isalnum() or char in "-_./+=,@~#%" for char in mount_at.elems()])

def _mount_needs_problem(mount_at, subpackages):
    """Tell why a mount path can not have a ``needs/<mount_at>`` target.

    Returns None when it can have one. ``subpackages`` are the folders below
    ``needs`` that have a BUILD file of their own.
    """
    problem = mount_at_problem(mount_at)
    if problem:
        return problem
    path = join_path(mount_at, "")
    if path in ("", "."):
        return "is the root of the project, so there is no path for the target name"
    if not _is_usable_in_target_name(path):
        return "has characters that can not be a part of the target name"

    # Bazel does not allow a target name that goes into a folder with a BUILD
    # file of its own, and does not load the BUILD file of the project then.
    for folder in subpackages:
        if (_MOUNT_NEEDS_PREFIX + path + "/").startswith(folder + "/"):
            return "needs a target in the folder %r, which is a Bazel package of its own" % folder
    return None

def _parse_published_needs(published_needs, direct_mounts, used_paths, subpackages):
    """Read the entries of ``published_needs`` and find the mounts around each.

    ``direct_mounts`` are all entries in ``bundles`` of the project. Each entry
    of ``published_needs`` must be below one of them. Whether the bundle really
    is at the given path is checked later in the published_bundle rule: a macro
    can not see what another bundle mounts. ``used_paths`` are the mount paths
    that already have a target.
    """
    result = []
    paths = {path: True for path in used_paths}
    for entry in published_needs:
        if type(entry) != "dict" or sorted(entry.keys()) != ["bundle", "mount_at"]:
            fail("docs(): each entry of published_needs must be a dict with 'bundle' and 'mount_at'; got %r" % entry)
        problem = _mount_needs_problem(entry["mount_at"], subpackages)
        if problem:
            fail("docs(): published_needs: mount_at %r %s" % (entry["mount_at"], problem))
        mount_at = join_path(entry["mount_at"], "")
        if mount_at in paths:
            fail("docs(): published_needs: %r already has the target %r; remove the entry" % (mount_at, _MOUNT_NEEDS_PREFIX + mount_at))
        paths[mount_at] = True

        # More than one direct mount can contain the path, for example ``api``
        # and ``api/v1``, and some can be plain files.
        parents = {
            native.package_relative_label(mount.bundle): mount.mount_at
            for mount in direct_mounts
            if mount_at.startswith(mount.mount_at + "/")
        }
        if not parents:
            fail("docs(): published_needs: %r is not below a bundle in bundles" % mount_at)
        result.append(struct(bundle = entry["bundle"], mount_at = mount_at, possible_parents = parents))
    return result

def _declare_mount_needs(bundles, published_needs, project, project_url, required_in_id, metamodel, known_good, deps):
    """Declare ``needs/<mount_at>`` for each bundle that a project mounts.

    The target gives the Needs of one mounted bundle, including the bundles
    mounted below it, as this project publishes them. Another project can
    import them with ``external_needs = ["@this_project//:needs/<mount_at>"]``.
    Its links then go to the pages of this project. Sphinx builds only the
    pages of the bundle for this, not the whole project.

    ``bundles`` has only the bundles that the project mounts itself. A macro
    can not see which bundles these mount in turn, so the project lists those
    that need a target of their own in ``published_needs``.

    The project declares these targets, not the bundle. Why: only the project
    knows its URL, its metamodel and where it mounts the bundle, and another
    project can mount the same bundle at a different place.

    The bundle itself does not depend on these targets. So a project can also
    mount a page that is generated from them.
    """
    declarations = [parse_bundle_declaration(bundle) for bundle in bundles]
    direct_mounts = [
        struct(bundle = declaration.bundle, mount_at = join_path(declaration.mount_at, ""), possible_parents = {})
        for declaration in declarations
        # The bundle rule reports an invalid mount_at.
        if not mount_at_problem(declaration.mount_at)
    ]
    mount_ats = [mount.mount_at for mount in direct_mounts]

    # The folders below ``needs`` that have a BUILD file of their own.
    needs_folder = _MOUNT_NEEDS_PREFIX.removesuffix("/")
    subpackages = native.subpackages(
        include = [needs_folder, _MOUNT_NEEDS_PREFIX + "**"],
        allow_empty = True,
    )

    # No target for a path that can not have one. The project did not ask for
    # the target, so that is no error.
    # Also none for a path with more than one entry, for example a bundle and
    # its pictures. A macro can not see which of them is the bundle.
    # An entry can also be a file target. It gets a target here as well, for
    # the same reason. Building this target fails, but only then.
    mounts = [
        mount
        for mount in direct_mounts
        if not _mount_needs_problem(mount.mount_at, subpackages) and
           len([other for other in mount_ats if other == mount.mount_at]) == 1
    ]
    mounts += _parse_published_needs(
        published_needs,
        direct_mounts = direct_mounts,
        used_paths = [mount.mount_at for mount in mounts],
        subpackages = subpackages,
    )
    for mount in mounts:
        mount_at = mount.mount_at
        name = _MOUNT_NEEDS_PREFIX + mount_at
        original_bundle = native.package_relative_label(mount.bundle)
        bundle = ":" + _bundle_internal_target(name, "bundle")
        published_bundle(
            name = _bundle_internal_target(name, "bundle"),
            bundle = original_bundle,
            published_name = name,
            mount_at = mount_at,
            possible_parents = mount.possible_parents,
            tags = ["manual"],
        )
        builder = _bundle_internal_target(name, "builder")
        sourcelinks = _bundle_internal_target(name, "sourcelinks_json")
        merge_bundle_sourcelinks(
            name = sourcelinks,
            bundle = bundle,
            known_good = known_good,
            tags = ["manual"],
        )
        _needs_sphinx_docs(
            name = builder,
            bundle = bundle,
            config = None,
            config_options = sphinx_config_options(
                project = project,
                project_url = project_url,
                required_in_id = required_in_id,
                published_mount = mount_at,
            ),
            score_metamodel_yaml = metamodel,
            sphinx_build_deps = deps,
            # The bundle's default output is all files below it: the pages of
            # nested bundles, data and assets.
            sphinx_build_data = [bundle],
            external_needs = [original_bundle.same_package_label(_bundle_internal_target(original_bundle.name, "external_needs"))],
            drop_mounted_external_needs = True,
            score_bundle_needs_export = "1",
            score_sourcelinks_json = ":" + sourcelinks,
            score_source_code_linker_plain_links = "1",
            mounts_manifest = create_composition_manifest(
                name = _bundle_internal_target(name, "manifest"),
                bundle = bundle,
                tags = ["manual"],
            ),
            visibility = ["//visibility:private"],
        )
        _declare_needs_json_file(
            name = name,
            builder = builder,
            visibility = ["//visibility:public"],
        )

        # ``external_needs`` looks up this name for every target. So it does
        # not have to guess from a name such as ``needs/api`` what the target
        # is: a docs_bundle can have the same kind of name.
        native.alias(
            name = _bundle_internal_target(name, "needs_inventory"),
            actual = ":" + name,
            visibility = ["//visibility:public"],
            tags = ["manual"],
        )

def docs_bundle(
        name,
        source_dir = None,
        srcs = [],
        data = [],
        entry_doc = "index",
        bundles = [],
        code_targets = [],
        primary_need_id = None,
        visibility = None,
        external_needs = [],
        **kwargs):
    """Declare a reusable documentation bundle.

    The declaration itself is delegated to the shared helper. Keeping this
    public entry point separate gives bundle-specific consumer targets a
    distinct home while allowing ``docs()`` to use the shared declaration for
    the project root. The bundle does not name the project that mounts it, so
    several projects can mount it at different places.

    ``external_needs`` takes the same values as in ``docs()``: the pages of
    this bundle can link to these Needs. The bundle's own Needs export loads
    them, and so does ``needs/<mount_at>`` of a project that mounts the bundle.
    They are not part of these exports, and the bundle does not mount their
    pages.
    """
    external_needs_labels = _resolve_external_needs_labels(external_needs)
    bundle = _declare_docs_bundle(
        name = name,
        source_dir = source_dir,
        srcs = srcs,
        data = data,
        entry_doc = entry_doc,
        bundles = bundles,
        code_targets = code_targets,
        primary_need_id = primary_need_id,
        external_needs_labels = external_needs_labels,
        visibility = visibility,
        **kwargs
    )

    # The bundle above may contain child bundles. Its own Needs export reads
    # the own-only view instead, so it holds only the Needs of this bundle.
    _declare_bundle_local_needs(
        name = name,
        source_bundle = bundle.source_bundle,
        source_dir_globbed = bundle.source_dir_globbed,
        srcs = srcs,
        sourcelinks_json = bundle.sourcelinks_json,
        mounts_manifest = bundle.local_manifest,
        data = data,
        visibility = visibility,
        resolved_external_needs_labels = external_needs_labels,
    )

def _missing_requirements(deps):
    """Add Python hub dependencies if they are missing."""
    found = []
    missing = []

    def _target_to_packagename(target):
        return str(target).split("/")[-1].split(":")[0]

    all_packages = [_target_to_packagename(pkg) for pkg in all_requirements]

    def _find(pkg):
        for dep in deps:
            dep_pkg = _target_to_packagename(dep)
            if dep_pkg == pkg:
                return True
        return False

    for pkg in all_packages:
        if _find(pkg):
            found.append(pkg)
        else:
            missing.append(pkg)
    if len(missing) == len(all_requirements):
        #print("All docs-as-code dependencies are missing, adding all of them.")
        return all_requirements
    if len(missing) == 0:
        #print("All docs-as-code dependencies are already included, no need to add any.")
        return []
    if len(found) > 0:
        msg = "Some docs-as-code dependencies are in deps: " + ", ".join(found) + \
              "\n   ... but others are missing: " + ", ".join(missing) + \
              "\nInconsistent deps for docs(): either include all dependencies or none of them."
        fail(msg)
    fail("This case should be unreachable?!")

def _sphinx_deps(deps):
    """Return the dependency set supplied by the documentation caller."""
    return deps + _missing_requirements(deps)

def _sphinx_runtime_deps(deps):
    """Add the shared Sphinx dependencies and the CLI's summary library."""
    result = _sphinx_deps(deps)
    for fixed_dep in [
        Label("//src:plantuml_for_python"),
        Label("//src/extensions/score_sphinx_bundle:score_sphinx_bundle"),
        Label("//src/docs_cli:lcov_summary_lib"),
    ]:
        if fixed_dep not in result:
            result.append(fixed_dep)
    return result

def _declare_docs_binary(name, data, deps, env, action):
    """Declare one of the interactive documentation command targets."""
    docs_cli_src = Label("//src/docs_cli:cli.py")
    command_env = env | {"ACTION": action}
    py_binary(
        name = name,
        srcs = [docs_cli_src],
        data = data,
        deps = deps,
        env = command_env,
        tags = ["manual"],
    )

def docs(
        source_dir = "docs",
        project = None,
        project_url = None,
        data = [],
        deps = [],
        external_needs = [],
        code_targets = [],
        primary_need_id = None,
        test_sources = [],
        known_good = None,
        metamodel = None,
        bundles = [],
        published_needs = []):
    """Creates all targets related to documentation.

    By using this function, you'll get any and all updates for documentation targets in one place.

    Args:
      source_dir: The source directory containing documentation files. Defaults to "docs".
      project: Optional project name. Required with ``project_url`` when no
                root ``conf.py`` exists; passed to Sphinx as a structured
                configuration override.
      project_url: Optional project URL. Required with ``project`` when no
                   root ``conf.py`` exists; passed to Sphinx as a structured
                   configuration override. Also required for the
                   ``needs/<mount_at>`` targets.
      data: Additional files owned by this project's root ``:docs_bundle``.
        This is shorthand for declaring supporting/runtime files in that root
        bundle; mounted child content belongs in the child
        ``docs_bundle(data = [...])``. For generated documentation, use that
        bundle's explicit ``srcs`` instead. A Needs inventory target
        (``needs_json``, ``needs_json_file``) in ``data`` is rejected; put
        it in ``external_needs``.
      deps: Additional dependencies for the documentation build.
      external_needs: Labels of public ``docs()`` or ``docs_bundle`` targets
                      whose Needs can be referenced by this project. A
                      ``docs()`` label (``:docs`` or its ``:docs_bundle``)
                      gives the Needs of that project as it is published. A
                      ``docs_bundle`` label gives the Needs of that bundle's
                      own pages. ``needs_json_file``
                      gives the same Needs as ``:docs`` and is still
                      accepted. The ``needs_json`` label remains accepted as a
                      deprecated form, without a warning for now.
      code_targets: Implementation targets or filegroups to scan for source code
                    links. Dependencies are scanned within this bundle's repository
                    and BUILD package, including subpackages; filegroups expand
                    to their files.
      primary_need_id: Sphinx-Needs ID of the primary Need representing this
                       documentation project and its root bundle. Other Needs
                       remain unchanged.
      test_sources: Optional list of repo-relative directory paths which will be used to filter testcases for documentation generation.
                    When empty (default), all testcases found in `bazel-testlogs` will be used.
      known_good: Optional label to a "known good" JSON file for source links.
      metamodel: Optional label to a metamodel.yaml file. When set, the extension loads this
                 file instead of the default metamodel shipped with score_metamodel.
      bundles: List of placement dicts describing documentation bundles to overlay
              into this documentation's source tree. An entry can also be a plain
              file target (filegroup, genrule, ...). Its files then become assets:
              files that the pages can use, but that never become pages.
              Each entry is a dict
                {
                    "bundle": <docs_bundle label>,
                    "mount_at": <where it shall me mounted>,
                    "attach_to": <optional, file where the bundle shall be attached, defaults to the parent section's index>,
                }.
              Note: a bundle label may also point at another module's auto-exposed
              bundle, e.g. "@score_process_description//:docs_bundle".
      published_needs: Bundles that another bundle in ``bundles`` mounts, and that
              other projects can import on their own as ``needs/<mount_at>``.
              Each entry is a dict
                {
                    "bundle": <docs_bundle label>,
                    "mount_at": <full path of the bundle in this project>,
                }.
              The bundles in ``bundles`` have such a target without an entry.

    ``docs(data = [...])`` owns files in the root ``:docs_bundle``. A child
    bundle uses the same ``data`` attribute and may omit ``source_dir`` when it
    contains only supporting files. Use explicit ``srcs`` in a source-less
    child bundle when its documentation is generated by a build action.
    """
    # HINT: keep documentation sync docs/reference/bazel_macros.rst

    # The project-name fallback and Need ID convention use the part after
    # the first underscore. Bundle provenance uses the full module name.
    module_name_without_prefix = require_bazel_module_name().split("_", 1)[-1]

    # Needs inventories are imported only through ``external_needs``. Reject them
    # in ``data`` so a project cannot import the same Needs through two routes.
    inventories_in_data = [str(label) for label in data if _is_needs_inventory_target(label)]
    if inventories_in_data:
        fail(
            "docs(): Needs inventories are not accepted in data: %s. " % inventories_in_data +
            "Move them to external_needs = [...] instead.",
        )

    # Resolve public bundle names once, then pass the generated inventory labels
    # to both the interactive build and the Needs export action. The deprecated
    # ``needs_json`` form remains accepted through explicit ``external_needs``.
    external_needs_labels = _resolve_external_needs_labels(external_needs)

    config_file_path = join_path(source_dir, "conf.py")
    config_is_missing = len(native.glob([config_file_path], allow_empty = True)) == 0
    sphinx_config = None if config_is_missing else ":" + config_file_path
    interactive_config_options = []

    if config_is_missing:
        if not project or not project_url:
            fail("docs(): no " + config_file_path + " found; provide both project and project_url to docs().")

        # Sphinx can run without a configuration file when ``-C`` is used.
        # Keep the macro's structured values as command-line overrides instead
        # of materializing a generated ``conf.py`` in the output tree.
        interactive_config_options = sphinx_config_options(
            project = project,
            project_url = project_url,
            required_in_id = module_name_without_prefix,
        )

    # A build without a conf.py needs a metamodel. A conf.py names its own one.
    needs_metamodel = metamodel
    if config_is_missing:
        needs_metamodel = metamodel or _DEFAULT_METAMODEL

    # Convention in this macro: an optional Bazel label is named ``*_label``
    # but represented as a 0/1 list. This lets it be appended directly to
    # list-valued attributes such as ``data`` and ``tools``.
    metamodel_label = [metamodel] if metamodel else []

    deps = _sphinx_runtime_deps(deps)

    known_good_label = [known_good] if known_good else []

    # The public bundle carries both the complete source tree and the
    # transitive source-code links of every nested bundle.
    root_bundle = _declare_docs_bundle(
        name = "docs_bundle",
        source_dir = source_dir,
        data = data,
        entry_doc = "index",
        bundles = bundles,
        code_targets = code_targets,
        primary_need_id = primary_need_id,
        is_root_bundle = True,
        external_needs_labels = external_needs_labels,
        visibility = ["//visibility:public"],
        tags = ["manual"],
    )

    # What another target gets with ``external_needs = ["@x//:docs"]``: the
    # Needs of the whole project as it is published, including the bundles
    # that it mounts. Unlike the own Needs exports of the bundles, they carry
    # the pages where the mounted bundles end up, so links to them go to the
    # right page. Consumers mount this project as ``:docs_bundle``, so
    # ``external_needs`` accepts that label as well.
    for inventory_name in ("docs", "docs_bundle"):
        native.alias(
            name = _bundle_internal_target(inventory_name, "needs_inventory"),
            actual = ":needs_json_file",
            visibility = ["//visibility:public"],
            tags = ["manual"],
        )

    # The runtime manifest must be generated from the actual root bundle. The
    # root entry carries the project's direct code_targets and gives Python a
    # complete composition snapshot alongside the nested mounts.
    mounts_manifest = create_composition_manifest(
        name = "_mounts_manifest",
        bundle = ":docs_bundle",
    )

    merge_bundle_sourcelinks(
        name = "sourcelinks_json",
        bundle = ":docs_bundle",
        known_good = known_good,
    )

    external_docs_runfiles(
        name = "_external_docs_runfiles",
        bundle = ":docs_bundle",
        visibility = ["//visibility:private"],
    )

    # ``bazel run`` reads local documentation from the workspace, so including
    # the complete bundle in runfiles would duplicate those sources. External
    # bundles do need runfiles, so keep only those sources.
    docs_data = (
        data + external_needs_labels + metamodel_label +
        [":sourcelinks_json", ":_external_docs_runfiles"] +
        [mounts_manifest]
    )

    docs_env = {
        "SOURCE_DIRECTORY": source_dir,
        "PACKAGE_DIR": native.package_name(),
        "TEST_SOURCES": str(test_sources),
        # For ``bazel run``: where the external Needs inventories are in the
        # runfiles. ``$(rlocationpaths <label>)`` gives the runfiles path of
        # each file of the label, each in shell quotes, separated by spaces.
        # The labels are in ``docs_data`` above, so the files are in the
        # runfiles. The docs CLI splits the list and makes each path absolute.
        # The Needs action (needs_rules.bzl) passes execroot paths in the same
        # format.
        "EXTERNAL_NEEDS_FILES": " ".join([
            "$(rlocationpaths %s)" % label
            for label in external_needs_labels
        ]),
        # `bazel run` starts from a runfiles tree, so this logical path is
        # resolved by score_mounts through ``RUNFILES_DIR``.
        "MOUNTS_MANIFEST": "$(rlocationpath :_mounts_manifest)" if mounts_manifest else "",
        "SCORE_SOURCELINKS": "$(rlocationpath :sourcelinks_json)",
        "SPHINX_CONFIG_OPTS": json.encode(interactive_config_options),
    }
    if metamodel:
        # The interactive ``py_binary`` targets run from a runfiles tree.
        # docs_cli resolves this logical path through ``RUNFILES_DIR``.
        docs_env["SCORE_METAMODEL_YAML"] = "$(rlocationpath " + str(metamodel) + ")"
    if known_good_label:
        known_good_str = str(known_good_label[0])
        docs_env["KNOWN_GOOD_JSON"] = "$(rlocationpath " + known_good_str + ")"
        docs_data += known_good_label

    # The CLI combines these declared file identities with the optional report
    # in the workspace when bazel run starts. Coverage collection and summary
    # generation therefore leave sandboxed Needs inventories independent of
    # downloaded artifacts. Fast validation uses the base data/environment.
    coverage_data = docs_data + [root_bundle.code_file_lists]
    coverage_env = docs_env | {
        "SCORE_CODE_FILE_LISTS": "$(rlocationpath " + root_bundle.code_file_lists + ")",
    }

    # Generated documentation artifacts may live below ``docs/``.  A
    # py_binary named ``docs`` would own the conflicting Bazel output path
    # ``docs``; expose this binary via the alias below instead.
    _declare_docs_binary(
        name = "_score_docs_cli",
        data = coverage_data,
        deps = deps,
        env = coverage_env,
        action = "incremental",
    )

    native.alias(
        name = "docs",
        actual = ":_score_docs_cli",
        tags = ["manual"],
    )

    _declare_docs_binary(
        name = "docs_link_check",
        data = docs_data,
        deps = deps,
        env = docs_env,
        action = "linkcheck",
    )
    _declare_docs_binary(
        name = "docs_check",
        data = docs_data,
        deps = deps,
        env = docs_env,
        action = "check",
    )
    _declare_docs_binary(
        name = "live_preview",
        data = coverage_data,
        deps = deps,
        env = coverage_env,
        action = "live_preview",
    )

    py_venv(
        name = "ide_support",
        tags = ["manual"],
        venv_name = ".venv_docs",
        # Tests import score_pytest (e.g. add_test_properties), so the IDE
        # venv needs it for type checking and for running tests from the IDE.
        # Why dev_requirements: CI and developers run pytest and basedpyright
        # from this venv, but the docs targets do not get these packages.
        deps = deps + dev_requirements + [Label("@score_tools//score_pytest:attribute_plugin")],
        data = data,
        package_collisions = "warning",
    )

    _needs_sphinx_docs(
        name = "needs_json",
        bundle = ":docs_bundle",
        config = sphinx_config,
        config_options = interactive_config_options,
        sphinx_build_deps = deps,
        sphinx_build_data = data + metamodel_label + [":docs_bundle"],
        external_needs = external_needs_labels,
        score_sourcelinks_json = ":sourcelinks_json",
        score_source_code_linker_plain_links = "1",
        mounts_manifest = mounts_manifest,
        score_metamodel_yaml = needs_metamodel,
        tools = [":docs_bundle"],
        visibility = ["//visibility:public"],
    )

    # Links to the published pages need the URL of the project. A conf.py can
    # set it too, but Bazel can not read it from there.
    if published_needs and not project_url:
        fail("docs(): published_needs needs a project_url, because links to these Needs go to the pages of the project.")
    if project_url:
        _declare_mount_needs(
            bundles = bundles,
            published_needs = published_needs,
            project = project or module_name_without_prefix,
            project_url = project_url,
            required_in_id = module_name_without_prefix,
            metamodel = metamodel or _DEFAULT_METAMODEL,
            known_good = known_good,
            deps = deps,
        )

    native.genrule(
        name = "metrics_json",
        srcs = [":needs_json"],
        outs = ["metrics.json"],
        # Copy metrics.json out of the directory produced by :needs_json.
        # $(execpath ...) expands to that input directory's path for this build
        # action, and $@ is the path of the metrics.json output created here.
        cmd = "cp $(execpath :needs_json)/metrics.json $@",
        visibility = ["//visibility:public"],
        tags = ["manual"],
    )

    native.genrule(
        # In contrast to the "needs_json" target represents *only* the needs.json file,
        # not the whole needs build output.
        name = "needs_json_file",
        srcs = [":needs_json"],
        outs = ["needs.json"],
        # Copy needs.json out of the directory produced by :needs_json.
        # $(execpath ...) gives this build action the input directory's path;
        # $@ is the path of the needs.json output created here.
        cmd = "cp $(execpath :needs_json)/needs.json $@",
        visibility = ["//visibility:public"],
        tags = ["manual"],
    )

    native.alias(
        name = "traceability_gate",
        actual = Label("//scripts_bazel:traceability_gate"),
        tags = ["manual"],
    )
