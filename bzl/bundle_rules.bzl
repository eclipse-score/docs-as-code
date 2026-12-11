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
"""Internal Bazel support for composing reusable documentation bundles."""

# `docs_bundle` models documentation structure at the bundle level. In addition to
# source files, it propagates information such as:

# * where a bundle is mounted, * which document it is attached to, * which document acts
# as its entry point, * which repository owns its sources, * whether it is an internal
# or external bundle, * how nested
# bundles are rebased when composed, * and which files are assets (files that
# the pages can use, but that never become pages).

# It also performs bundle-specific validation and conflict detection. The propagated unit
# is therefore not just a set of files with path transformations, but a structured
# documentation component with composition semantics.

# The provider is consumed directly by the repository-owned Needs action, while
# its entries are consumed by the mounts manifest action. Keeping both consumers
# on this provider ensures that source ownership and runtime placement agree.

load("@score_docs_as_code//:bzl/basics.bzl", "get_relative_path", "join_path", "require_bazel_module_name", "visible_through")

# Internal data passed between bundle targets and eventually consumed by an
# adapter such as the Sphinx mounts manifest. Users configure bundles through
# `docs_bundle()` and `docs()`; they do not need to reference this provider.
DocsBundleInfo = provider(
    doc = "A documentation bundle with its source and placement metadata.",
    fields = {
        # Each entry carries the source and placement information needed by
        # the runtime manifest, plus the identity, primary Need, and
        # direct-target metadata of the bundle that declared it.
        "entries": "Ordered entries with sources, placement, primary Need, direct targets, and bounded implementation files.",
        # ``bundle_label`` is the label of the bundle that mounts the asset
        # itself. It does not change when the asset goes to a parent bundle.
        "assets": "Files that go with the docs but never become pages (pictures, code, Doxygen HTML): struct(file, path below this bundle, repository, bundle_label).",
        "own_source_files": "This bundle's direct source files, excluding nested bundles.",
        "source_dir_execroot_path": "Execution-root-relative path of this bundle's direct source root.",
        "sourcelinks": "Source-code-link JSON files together with their owning repository.",
        "external_runfiles": "Documentation source files not read from the workspace at runtime.",
        # Bundle-owned supporting/runtime files. Unlike host-owned docs data,
        # these are resolved at this bundle's mount.
        "data": "Bundle-owned supporting/runtime files resolved at the bundle's mount.",
        # Structured Sphinx configuration for this bundle's standalone Needs
        # export. These are semantic values; the Sphinx ``--define`` list is
        # assembled only at the action boundary.
        "config": "Structured project, URL, ID prefix, and metamodel configuration.",
        # Each bundle with its own pages has its own Needs export
        # (``<name>.__internal__.needs_local/needs.json``). A consumer that
        # names this bundle in ``external_needs`` gets all of them: the export
        # of this bundle and the exports of every bundle mounted below it.
        "needs_inventories": "Own Needs exports (needs.json files) of this bundle and of all bundles mounted below it.",
    },
)

# ``docs()`` exposes its structured project configuration through this
# provider on a separate internal target. Keeping the config target separate
# from the root ``DocsBundleInfo`` target is important: the root bundle may
# compose a child bundle, while that child still needs to read the root
# project's configuration. A separate target avoids creating a dependency
# cycle between the root bundle and its children.
DocsConfigInfo = provider(
    doc = "Structured configuration published by a repository's docs() root.",
    fields = {
        # This is the Starlark struct payload carried by the provider. The
        # target that publishes this provider is referenced through a Bazel
        # label; callers must first obtain the provider from that target.
        "values": "Structured project, URL base, ID prefix, and metamodel configuration.",
    },
)

CodeTargetSourcesInfo = provider(
    doc = "Source files collected from an implementation target and its dependencies.",
    fields = {
        "kind": "Bazel rule kind of the selected code target.",
        "direct_sources": "Resolved source/header files declared by this target.",
        "targets": "Depset of target labels and their direct source/header files.",
    },
)

def _source_files_from_attributes(ctx):
    """Return files explicitly declared through source or header attributes."""

    # DefaultInfo resolves filegroups and generator outputs at the attribute
    # boundary. We inspect the consuming library's declarations, so generator
    # inputs and the library's compiled outputs do not enter the file list.
    source_files = []
    for attribute_name in ["srcs", "hdrs", "textual_hdrs"]:
        if not hasattr(ctx.rule.attr, attribute_name):
            continue
        for source in getattr(ctx.rule.attr, attribute_name):
            if type(source) == "File":
                source_files.append(source)
            else:
                source_files.extend(source[DefaultInfo].files.to_list())
    return source_files

def _collect_code_target_sources_impl(target, ctx):
    """Collect source files from an implementation target and its ``deps`` tree."""
    direct_sources = _source_files_from_attributes(ctx)
    dependencies = getattr(ctx.rule.attr, "deps", [])
    return [CodeTargetSourcesInfo(
        # The aspect follows dependencies to collect source files, but the
        # manifest needs the kind of the target explicitly selected by the
        # bundle rather than the kinds of those transitive dependencies.
        kind = ctx.rule.kind,
        direct_sources = direct_sources,
        # Keep the declaring target's label beside its files: file ownership
        # alone cannot express libraries that explicitly use sibling-package
        # filegroups. A flat depset lets each bundle apply its own boundary.
        targets = depset(
            direct = [struct(label = ctx.label, files = tuple(direct_sources))],
            transitive = [dependency[CodeTargetSourcesInfo].targets for dependency in dependencies],
        ),
    )]

_collect_code_target_sources = aspect(
    implementation = _collect_code_target_sources_impl,
    attr_aspects = ["deps"],
    provides = [CodeTargetSourcesInfo],
    doc = "Collects sources recursively through standard implementation dependencies.",
)

def _bundle_code_files_impl(ctx):
    """Resolve the implementation artifacts owned by this bundle.

    Explicitly selected targets always contribute their declarations. Transitive
    dependencies are filtered by the bundle's repository and BUILD package,
    including subpackages. Local targets reached through foreign dependencies
    remain eligible; the flat collection does not prune dependency branches.
    Nested documentation bundles keep their own component file lists.
    """
    selected = [target[CodeTargetSourcesInfo] for target in ctx.attr.code_targets]
    files = []

    # Merge dependency records before filtering so shared targets are visited
    # once even when multiple implementation entry points depend on them.
    targets = depset(transitive = [info.targets for info in selected])
    package = ctx.label.package
    for target in targets.to_list():
        label = target.label
        if label.workspace_name == ctx.label.workspace_name and (
            not package or label.package == package or label.package.startswith(package + "/")
        ):
            files.extend(target.files)

    # Explicit selection includes a target's own declarations even when its
    # label is outside the component boundary.
    for info in selected:
        files.extend(info.direct_sources)
    return [DefaultInfo(files = depset(files))]

_bundle_code_files = rule(
    implementation = _bundle_code_files_impl,
    attrs = {
        "code_targets": attr.label_list(aspects = [_collect_code_target_sources]),
    },
    doc = "Collects component implementation artifacts within the bundle package boundary.",
)

def collect_bundle_code_files(name, code_targets):
    """Declare the private file set shared by sourcelinks and internal consumers.

    The target lives in the bundle's BUILD package, so its own label provides
    the component boundary. It is independent of the composed bundle provider
    to avoid a cycle through the source-link cache used by that provider.
    """
    _bundle_code_files(
        name = name,
        code_targets = code_targets,
        visibility = ["//visibility:private"],
    )
    return ":" + name

def _parent_index_docname(mount_at):
    """Choose the page that links to a bundled subtree by default."""
    parent = mount_at.rsplit("/", 1)[0] if "/" in mount_at else ""
    return join_path(parent, "index")

def _package_relative_project_url(base_url, package_path):
    """Append a bundle's workspace-relative Bazel package to its project URL.

    ``project_url`` identifies the documentation root represented by the
    bundle. A bundle declared from a nested Bazel package therefore needs a
    package-specific URL, while an empty root package keeps the configured URL
    unchanged. The base URL is retained separately in ``DocsBundleInfo`` so a
    child of a child does not append all ancestor package paths repeatedly.
    """
    return join_path(base_url, package_path)

def sphinx_config_options(project, project_url = "", required_in_id = ""):
    """Serialize semantic bundle configuration for the Sphinx action boundary."""
    options = [
        "--define=extensions=score_sphinx_bundle",
        "--define=project=" + project,
        "--define=version=0.0.0",
    ]
    if project_url:
        options.append("--define=project_url=" + project_url)
    if required_in_id:
        options.append("--define=required_in_id=" + required_in_id)
    return options

def _docs_config_impl(ctx):
    """Publish the structured configuration for one ``docs()`` root."""
    return [DocsConfigInfo(values = struct(
        project = ctx.attr.project,
        project_url_base = ctx.attr.project_url,
        required_in_id = ctx.attr.required_in_id,
        metamodel = ctx.file.metamodel,
    ))]

_docs_config = rule(
    implementation = _docs_config_impl,
    attrs = {
        "project": attr.string(mandatory = True),
        "project_url": attr.string(mandatory = True),
        "required_in_id": attr.string(mandatory = True),
        "metamodel": attr.label(
            allow_single_file = True,
            mandatory = True,
        ),
    },
    doc = "Internal structured configuration target for a docs() root.",
)

def declare_docs_config_target(
        name,
        project,
        project_url,
        required_in_id,
        metamodel,
        visibility = None):
    """Declare the internal config target addressed through ``root_docs``."""
    _docs_config(
        name = name,
        project = project,
        project_url = project_url,
        required_in_id = required_in_id,
        metamodel = metamodel,
        # The target is internal by naming convention, but bundles in nested
        # packages still need to consume its provider through ``root_docs``.
        visibility = visibility,
        tags = ["manual"],
    )
    return ":" + name

def _first_duplicate(items, key_of):
    """Give the first two items with the same key, or None. The entry check and the asset check use it."""
    seen = {}
    for item in items:
        key = key_of(item)
        if key in seen:
            return struct(first = seen[key], second = item, key = key)
        seen[key] = item
    return None

def _mount_at_problem(mount_at):
    """Give the reason why ``mount_at`` is not a relative path, or None.

    The rules are the rules of sphinx-mounts for the ``mount_at`` of a page:
    no leading ``/``, no empty, ``.`` or ``..`` part, and no blanks around a
    part. ``""`` and ``"."`` are the root of the bundle, and a trailing ``/``
    is allowed, because join_path removes them. So for a page entry, the
    check stops only a value that sphinx-mounts also stops after the join.
    The one exception is a bare ``/``: join_path removes it, but a value with
    a leading ``/`` is never a relative path.
    The check runs one time for each entry, in each build.
    """

    # Why in Bazel: an asset does not go through sphinx-mounts. Without this
    # check, an asset could go out of the site or overwrite a page through a
    # path such as ``x/./index.html``.
    if mount_at.startswith("/"):
        return "starts with '/'"
    if mount_at.rstrip("/") in ("", "."):
        return None
    for part in mount_at.rstrip("/").split("/"):
        if part in ("", ".", ".."):
            return "has an empty, '.' or '..' part"
        if part != part.strip():
            return "has blanks around a part"
    return None

def _ensure_unique_entries(entries):
    """Reject a source directory reached through more than one bundle path."""
    duplicate = _first_duplicate(entries, lambda entry: entry.runtime_path)
    if duplicate:
        fail(("bundle conflict: source directory %r is included through more " +
              "than one bundle path; include every documentation source directory once") % duplicate.key)

def _source_dir_runtime_path(ctx):
    """Return this bundle source directory's Bazel runtime path.

    Bazel spells a source in an external repository as ``../<repo>/...`` in
    runfiles. Keep that spelling here; ``_convert_runtime_path_to_execroot_path``
    converts it to
    the corresponding ``external/<repo>/...`` form for build actions.

    Local sources use ``<package>/<source_dir>``; sources from an external
    repository use ``../<repository>/<package>/<source_dir>``. If ``source_dir``
    is ``.`` the package path itself is returned.
    """
    source_root = join_path(ctx.label.package, ctx.attr.source_dir)
    if ctx.label.workspace_name:
        return "../" + ctx.label.workspace_name + "/" + source_root
    else:
        return source_root

def _source_target_path(source_file):
    """Return the path spelling used by the source-target staging action."""

    # Bazel marks workspace files with ``is_source``; generated outputs use
    # the execroot path while workspace files use their runfiles short path.
    return source_file.path if not source_file.is_source else source_file.short_path

def _source_targets_runtime_path(files):
    """Return the runtime directory shared by one set of source targets.

    Source targets are either workspace files or generated outputs. Their
    paths use different Bazel spellings, while one manifest entry can carry
    only one runtime root and one generated/source classification. The first
    file therefore establishes the canonical representation and every later
    file is validated against it.
    """
    first_file = files[0]
    first_path = _source_target_path(first_file)
    first_is_source = first_file.is_source
    separator = first_path.rfind("/")

    # A root-package source has no parent component; ``.`` represents the
    # workspace/execroot root so it can still be used as the shared directory.
    runtime_path = first_path[:separator] if separator >= 0 else "."
    for source_file in files[1:]:
        # A single bundle entry cannot combine source roots from the workspace
        # and bazel-out because they have different runtime resolution rules.
        source_path = _source_target_path(source_file)
        if source_file.is_source != first_is_source:
            fail(("explicit bundle sources cannot mix workspace and generated files; " +
                  "found %r and %r") % (first_path, source_path))
        source_separator = source_path.rfind("/")

        # Use the same ``.`` spelling for another root-package source.
        source_root = source_path[:source_separator] if source_separator >= 0 else "."
        if source_root != runtime_path:
            fail(("explicit bundle sources must share one parent directory; " +
                  "found %r and %r") % (runtime_path, source_root))
    return runtime_path

def _source_targets_relative_paths(files, runtime_path):
    """Return each source target's path relative to the shared source root."""
    relative_paths = []
    for source_file in files:
        source_path = _source_target_path(source_file)

        # A root-package source has ``.`` as its shared parent, so its complete
        # path is already relative to the staging tree.
        if runtime_path == ".":
            relative_paths.append(source_path)
            continue
        prefix = runtime_path + "/"
        if not source_path.startswith(prefix):
            fail("explicit bundle source %r is outside %r" % (source_path, runtime_path))
        relative_paths.append(source_path[len(prefix):])
    return relative_paths

def _convert_runtime_path_to_execroot_path(runtime_path):
    """Convert a runtime path to its execroot-relative spelling."""
    if runtime_path.startswith("../"):
        return "external/" + runtime_path[3:]
    return runtime_path

def _pure_data_runtime_path(ctx):
    """Return a stable identity for a bundle that has no source directory.

    Pure-data bundles do not use ``runtime_path`` to resolve a source tree;
    their files are resolved from the manifest's ``data`` entries instead.
    Give them a synthetic, label-derived identity so multiple distinct
    pure-data bundles can be composed into one documentation site.
    """

    # Encode the complete label identity so every target gets a stable,
    # distinct synthetic path. In particular, local and external labels remain
    # distinct when both are composed by one consuming project.
    label = str(ctx.label)
    encoded_label = (
        label.replace("%", "%25")
            .replace("@", "%40")
            .replace("/", "%2F")
            .replace(":", "%3A")
    )
    return "__data__/%s" % encoded_label

def _rebase_bundle_entry(entry, mount_at, attach_to, toctree_index):
    """Place a bundle entry below a requested documentation-tree location.

    A bundle's own root has no ``mount_at`` yet. For that root, an omitted
    ``attach_to`` means the parent directory's ``index`` page, and the
    placement's ``toctree_index`` selects which toctree of that page receives
    the entry. Nested entries retain their existing attachment (including its
    own ``toctree_index``) and are rebased below ``mount_at``.

    ``data`` is deliberately kept with the entry that declares it. A composed
    bundle may expose several source and data-only entries, each resolving its
    generated files at a different mount. Giving every rebased entry the
    bundle's aggregate data would associate the same file with unrelated
    mounts, so the mounts resolver could select the wrong destination.
    """
    if not entry.mount_at:
        # The child bundle's own root has not been placed below the parent yet.
        # Its default attachment is therefore the parent directory's index;
        # an explicit attach_to still overrides that default.
        rebased_attach_to = attach_to or _parent_index_docname(mount_at)
        rebased_toctree_index = toctree_index
    else:
        # This entry is already below another location in the child bundle.
        # Keep its attachment relative to that location and prefix the whole
        # placement with the mount point chosen by the parent.
        rebased_attach_to = join_path(mount_at, entry.attach_to)
        rebased_toctree_index = entry.toctree_index

    return struct(
        runtime_path = entry.runtime_path,
        src_root = entry.src_root,
        mount_at = join_path(mount_at, entry.mount_at),
        attach_to = rebased_attach_to,
        toctree_index = rebased_toctree_index,
        entry_doc = entry.entry_doc,
        external = entry.external,
        repository = entry.repository,
        # Preserve whether the entry's source root comes from bazel-out when
        # the entry is moved below a parent bundle's mount point.
        generated = entry.generated,
        # Preserve the explicit file allowlist when the entry is rebased.
        files = entry.files,
        data = entry.data,
        # Rebasing changes only placement. Keep the declaring bundle identity
        # and direct targets attached to the source entry as it moves through
        # the composition graph.
        bundle_label = entry.bundle_label,
        bundle_name = entry.bundle_name,
        bazel_module = entry.bazel_module,
        primary_need_id = entry.primary_need_id,
        code_targets = entry.code_targets,
        code_files = entry.code_files,
        # This entry is now part of a parent composition. It may have been the
        # root of its own standalone bundle, but it is a child entry here and
        # must be handled as a mounted source rather than as the parent's root.
        root_bundle = False,
    )

def _needs_inventories_visible_through(ctx, child):
    """Keep the Needs exports of an external module, but not of its foreign mounts.

    The same rule as for the pages (see visible_through): a consumer mounts
    each external module itself, and gets that module's Needs from there.
    """
    inventories = child[DocsBundleInfo].needs_inventories
    if ctx.label.workspace_name == child.label.workspace_name:
        return inventories
    return depset([
        item.file
        for item in visible_through(
            ctx.label.workspace_name,
            child.label.workspace_name,
            [struct(file = file, repository = file.owner.workspace_name) for file in inventories.to_list()],
        )
    ])

def _entries_visible_through(ctx, child):
    """Keep an external module's own docs, but not its foreign mounts."""
    entries = child[DocsBundleInfo].entries
    return visible_through(ctx.label.workspace_name, child.label.workspace_name, entries)

def _sourcelinks_visible_through(ctx, child):
    """Return source-code links that may cross a module boundary."""
    sourcelinks = child[DocsBundleInfo].sourcelinks
    return visible_through(ctx.label.workspace_name, child.label.workspace_name, sourcelinks)

def _parse_bundle_declaration(bundle):
    """Read one nested-bundle declaration and fill in optional values."""
    if type(bundle) != "dict":
        fail("each bundle declaration must be a dict, got %r" % bundle)

    allowed_keys = ["bundle", "mount_at", "attach_to", "toctree_index"]
    unknown = [key for key in bundle if key not in allowed_keys]
    if unknown:
        fail("unknown key(s) %r in %r; allowed keys: %r" %
             (unknown, bundle, allowed_keys))
    if "bundle" not in bundle or "mount_at" not in bundle:
        fail("each entry needs 'bundle' and 'mount_at'; got %r" % bundle)

    mount_at = bundle["mount_at"]
    attach_to = bundle.get("attach_to", "")
    toctree_index = bundle.get("toctree_index", 0)
    if type(toctree_index) != "int" or toctree_index < 0:
        fail("each entry's 'toctree_index' must be a non-negative int; got %r" %
             toctree_index)

    return struct(
        bundle = bundle["bundle"],
        mount_at = mount_at,
        attach_to = attach_to,
        toctree_index = toctree_index,
    )

def _docs_bundle_impl(ctx):
    """Compose source files, nested bundles and assets into a reusable bundle."""
    entries = []
    own_source_files = []
    source_dir_execroot_path = ""
    own_external_runfiles = []
    own_data = depset(direct = ctx.files.data)
    own_bundle_label = str(ctx.label)
    own_bundle_name = ctx.label.name
    if ctx.attr.own_only:
        # The own-only view is an internal sibling target
        # (``<name>.__internal__.source_bundle``). Its pages and assets carry
        # the label of the public bundle ``<name>``, as in a composed build, so
        # the internal target name never shows up as their owner.
        public_label = ctx.label.same_package_label(ctx.attr.project_name)
        own_bundle_label = str(public_label)
        own_bundle_name = public_label.name
    own_primary_need_id = ctx.attr.primary_need_id

    # Keep implementation ownership with the declaring documentation entry.
    # The metamodel resolves its primary Need from that entry's own documents;
    # rebasing into a parent preserves the same bounded implementation file set.
    own_code_files = ctx.attr.code_files[DefaultInfo].files if ctx.attr.code_files else depset()
    own_code_targets = [
        struct(
            label = str(target.label),
            type = target[CodeTargetSourcesInfo].kind,
        )
        for target in ctx.attr.code_targets
    ]

    # The macro validates this combination before creating the rule; retain
    # the rule-level check for callers of the internal helper as well.
    if ctx.files.source_dir_globbed and ctx.files.source_targets:
        fail(("bundle %s cannot combine source_dir sources with explicit source " +
              "targets") % ctx.label)

    if ctx.files.source_dir_globbed:
        source_dir_runtime_path = _source_dir_runtime_path(ctx)
        source_dir_execroot_path = _convert_runtime_path_to_execroot_path(source_dir_runtime_path)
        external = source_dir_runtime_path.startswith("../")
        entries.append(struct(
            runtime_path = source_dir_runtime_path,
            # The execution root and runfiles tree spell external repositories
            # differently. Keep both locations so every public docs() target can
            # resolve them in its own context.
            src_root = source_dir_execroot_path,
            mount_at = "",
            attach_to = "",
            toctree_index = 0,
            entry_doc = ctx.attr.entry_doc,
            external = external,
            repository = ctx.label.workspace_name,
            # Directory-discovered sources are resolved from the workspace.
            generated = False,
            # Directory mounts discover all supported files below this root.
            files = [],
            data = own_data,
            bundle_label = own_bundle_label,
            bundle_name = own_bundle_name,
            bazel_module = ctx.attr.bazel_module,
            primary_need_id = own_primary_need_id,
            # This direct entry belongs to the current composition's root
            # bundle. _rebase_bundle_entry changes this to false if a parent
            # embeds the bundle as a child.
            root_bundle = True,
            code_targets = own_code_targets,
            code_files = own_code_files,
        ))
        own_source_files.extend(ctx.files.source_dir_globbed)

        # Local sources are read directly from the workspace by ``bazel run``.
        # Only sources from external repositories must be staged in runfiles.
        if external:
            own_external_runfiles.extend(ctx.files.source_dir_globbed)
    elif ctx.files.source_targets:
        # Keep explicit sources at their original paths; the manifest carries
        # the declared relative file list so runtime discovery cannot include
        # undeclared siblings from the shared parent directory.
        runtime_path = _source_targets_runtime_path(ctx.files.source_targets)
        source_dir_execroot_path = _convert_runtime_path_to_execroot_path(runtime_path)
        source_files = _source_targets_relative_paths(
            ctx.files.source_targets,
            runtime_path,
        )
        external = runtime_path.startswith("../")
        entries.append(struct(
            runtime_path = runtime_path,
            src_root = source_dir_execroot_path,
            mount_at = "",
            attach_to = "",
            # The bundle root has no toctree_index of its own; the placement
            # that mounts this bundle supplies it (default 0).
            toctree_index = 0,
            entry_doc = ctx.attr.entry_doc,
            external = external,
            repository = ctx.label.workspace_name,
            # Generated inputs need bazel-out-to-bazel-bin translation; source
            # inputs resolve from their original workspace or runfiles paths.
            generated = not ctx.files.source_targets[0].is_source,
            # Runtime file-list mounting uses these paths relative to the
            # original source root and therefore visits only declared files.
            files = source_files,
            data = own_data,
            bundle_label = own_bundle_label,
            bundle_name = own_bundle_name,
            bazel_module = ctx.attr.bazel_module,
            primary_need_id = own_primary_need_id,
            # This direct entry belongs to the current composition's root
            # bundle. _rebase_bundle_entry changes this to false if a parent
            # embeds the bundle as a child.
            root_bundle = True,
            code_targets = own_code_targets,
            code_files = own_code_files,
        ))
        own_source_files.extend(ctx.files.source_targets)

        # Explicit artifacts outside the workspace source tree need to be
        # staged for ``bazel run`` just like external source bundles.
        if not ctx.files.source_targets[0].is_source or external:
            own_external_runfiles.extend(ctx.files.source_targets)
    elif own_data:
        # Pure data bundle: create an entry so the data files appear in the manifest.
        entries.append(struct(
            runtime_path = _pure_data_runtime_path(ctx),
            src_root = "",
            mount_at = "",
            attach_to = "",
            # The bundle root has no toctree_index of its own; the placement
            # that mounts this bundle supplies it (default 0).
            toctree_index = 0,
            entry_doc = ctx.attr.entry_doc,
            external = False,
            repository = ctx.label.workspace_name,
            # Pure-data entries do not resolve a generated source root.
            generated = False,
            # Pure-data entries have no documentation source allowlist.
            files = [],
            data = own_data,
            bundle_label = own_bundle_label,
            bundle_name = own_bundle_name,
            bazel_module = ctx.attr.bazel_module,
            primary_need_id = own_primary_need_id,
            # This direct entry belongs to the current composition's root
            # bundle. _rebase_bundle_entry changes this to false if a parent
            # embeds the bundle as a child.
            root_bundle = True,
            code_targets = own_code_targets,
            code_files = own_code_files,
        ))

    child_source_files = []
    child_external_runfiles = []
    child_needs_inventories = []
    sourcelinks = []
    assets = []
    if ctx.file.sourcelinks_json:
        sourcelinks.append(struct(
            file = ctx.file.sourcelinks_json,
            repository = ctx.label.workspace_name,
        ))
    for index, child in enumerate(ctx.attr.bundles):
        # An entry in ``bundles`` is a docs_bundle or a plain file target
        # (filegroup, genrule, ...). The files of a file target become assets.
        # Why: users use one attribute for both, and need no new macro.
        problem = _mount_at_problem(ctx.attr.bundle_mount_ats[index])
        if problem:
            fail("%s: mount_at %r %s; use a relative path such as 'api' or 'api/v1'" % (child.label, ctx.attr.bundle_mount_ats[index], problem))
        executable = child[DefaultInfo].files_to_run.executable
        if DocsBundleInfo in child and ctx.attr.own_only:
            # The own-only view skips a child bundle completely: its pages,
            # assets and data belong to the child. A file target is an asset
            # of this bundle, so it goes on below and stays in the view.
            continue
        if DocsBundleInfo in child:
            child_needs_inventories.append(_needs_inventories_visible_through(ctx, child))
            entries.extend([
                _rebase_bundle_entry(
                    entry,
                    ctx.attr.bundle_mount_ats[index],
                    ctx.attr.bundle_attach_tos[index],
                    ctx.attr.bundle_toctree_indices[index],
                )
                for entry in _entries_visible_through(ctx, child)
            ])
            child_source_files.append(child[DefaultInfo].files)
            child_external_runfiles.append(child[DocsBundleInfo].external_runfiles)

            # bundle_label stays the label of the child. Why: only the pages
            # of the child may use the asset (the sphinx-mounts path check).
            for asset in visible_through(ctx.label.workspace_name, child.label.workspace_name, child[DocsBundleInfo].assets):
                assets.append(struct(file = asset.file, path = join_path(ctx.attr.bundle_mount_ats[index], asset.path), repository = asset.repository, bundle_label = asset.bundle_label))
            sourcelinks.extend(_sourcelinks_visible_through(ctx, child))
        elif executable != None and not executable.is_source:
            # Why: a runnable target (for example a py_binary) in ``bundles``
            # is almost always a wrong label, not an asset. A checked-in
            # script is a source file, so it stays a valid asset.
            fail("%s is an executable and can not be mounted. `bundles` takes a docs_bundle or file target." % child.label)
        elif ctx.attr.bundle_attach_tos[index] != "" or ctx.attr.bundle_toctree_indices[index] != 0:
            # Why: an asset is not a page, so no toctree can show it.
            fail("%s: attach_to / toctree_index are not allowed on a file target; assets get no toctree entry, link to them from a page instead" % child.label)
        else:
            # repository = the repo of this bundle, also for a file from
            # another repo. Why: the bundle that mounts the file owns it, so
            # visible_through gives the file to a parent with the pages of this bundle.
            for file in child[DefaultInfo].files.to_list():
                path, reason = get_relative_path(child.label.workspace_name, child.label.package, file.short_path)
                if reason != None:
                    fail(child.label, reason)

                # Why: sphinx-mounts reads each .rst and .md file below
                # source_dir as a page. Such a file can not also be an asset,
                # which must never become a page. A page can use it directly.
                source_dir_prefix = source_dir_execroot_path + "/" if source_dir_execroot_path else ""
                if ctx.files.source_dir_globbed and file.extension in ("rst", "md") and file.path.startswith(source_dir_prefix):
                    fail("%s: %s is below the source_dir of this bundle, so Sphinx makes a page of it; pages can use it without an asset entry" % (child.label, file.short_path))
                assets.append(struct(file = file, path = join_path(ctx.attr.bundle_mount_ats[index], path), repository = ctx.label.workspace_name, bundle_label = own_bundle_label))

                # Why: `bazel run` reads files from the source tree of the
                # workspace. Generated and external files are not there, so
                # they go into the runfiles.
                if not file.is_source or file.short_path.startswith("../"):
                    own_external_runfiles.append(file)

    _ensure_unique_entries(entries)

    # Why: when two assets have the same path, one replaces the other in the
    # output, and the build gives no warning.
    duplicate = _first_duplicate(assets, lambda asset: asset.path)
    if duplicate:
        fail("asset conflict: %s and %s both land at %s; mount them at different places" % (duplicate.first.file.short_path, duplicate.second.file.short_path, duplicate.key))
    all_source_files = depset(
        direct = own_source_files,
        transitive = child_source_files,
    )
    external_runfiles = depset(
        direct = own_external_runfiles,
        transitive = child_external_runfiles,
    )

    # The own-only view keeps only the data of this bundle, like its assets.
    all_data = depset(
        transitive = [own_data] + [
            child[DocsBundleInfo].data
            for child in ctx.attr.bundles
            if DocsBundleInfo in child and not ctx.attr.own_only
        ],
    )

    # A bundle associated with a root docs project inherits that project's
    # structured configuration. The root config target is deliberately
    # separate from the root bundle: the root bundle may compose this bundle,
    # so making the child depend on ``:docs_bundle`` would create a cycle.
    # The provider carries semantic values; Sphinx CLI options are assembled
    # later by the Needs action.
    if ctx.attr.root_docs_config:
        root_config = ctx.attr.root_docs_config[DocsConfigInfo].values
        project_url = root_config.project_url_base
        if not ctx.attr.is_root_bundle:
            # A reusable bundle represents the package in which it is
            # declared, so its local Needs inventory gets a package-relative
            # URL. The root bundle itself represents the configured project;
            # keeping its canonical URL unchanged is required by consumers
            # that import the root inventory as external Needs.
            project_url = _package_relative_project_url(
                root_config.project_url_base,
                ctx.label.package,
            )
        bundle_config = struct(
            project = root_config.project,
            project_url = project_url,
            project_url_base = root_config.project_url_base,
            required_in_id = root_config.required_in_id,
            metamodel = root_config.metamodel,
        )
    else:
        # A standalone bundle has no repository-level configuration to inherit.
        # Use the owner-provided project name when an internal own-only
        # sibling is being constructed; a public bundle defaults to its target
        # name. Its URL and ID namespace stay empty, and its metamodel comes
        # from the internal rule attribute.
        bundle_config = struct(
            project = ctx.attr.project_name or ctx.label.name,
            project_url = "",
            project_url_base = "",
            required_in_id = "",
            metamodel = ctx.file.metamodel,
        )

    return [
        # Why: with the assets in DefaultInfo, each Sphinx action that uses this
        # bundle gets them as inputs. HTML, Needs and check builds all fail
        # when a file of ``image`` or ``literalinclude`` is missing.
        DefaultInfo(files = depset(direct = [asset.file for asset in assets], transitive = [all_source_files, all_data])),
        DocsBundleInfo(
            entries = entries,
            assets = assets,
            own_source_files = depset(direct = own_source_files),
            source_dir_execroot_path = source_dir_execroot_path,
            sourcelinks = sourcelinks,
            external_runfiles = external_runfiles,
            data = all_data,
            config = bundle_config,
            # The bundle of a docs() project (``:docs_bundle``) gives none.
            # Its Needs, also those of the bundles that it mounts, are in the
            # project's published needs.json, which its ``:docs`` gives.
            # Passing them on here as well would give each Need twice.
            needs_inventories = depset() if ctx.attr.is_root_bundle else depset(
                # Without own pages, the own export fails when it is built
                # (see sphinx_docs), so it must not reach a consumer.
                direct = [ctx.file.needs_local] if ctx.file.needs_local and own_source_files else [],
                transitive = child_needs_inventories,
            ),
        ),
    ]

_docs_bundle = rule(
    implementation = _docs_bundle_impl,
    attrs = {
        "source_dir_globbed": attr.label_list(allow_files = True),
        "source_targets": attr.label_list(allow_files = True),
        "sourcelinks_json": attr.label(allow_single_file = True),
        # An empty value is used for explicit-source and data-only bundles;
        # those cases do not call _source_dir_runtime_path().
        "source_dir": attr.string(default = ""),
        "entry_doc": attr.string(default = "index"),
        # The canonical label uses an empty repository for the root module.
        # Carry the module name explicitly so mounting a bundle elsewhere
        # does not change the name attached to its documentation.
        "bazel_module": attr.string(mandatory = True),
        # Optional explicit association with the Need representing this
        # bundle. The value is a Sphinx-Needs ID, not a Bazel label.
        "primary_need_id": attr.string(default = ""),
        # The semantic Sphinx project name can differ from this rule's target
        # name when an internal sibling provider represents a public bundle.
        "project_name": attr.string(default = ""),
        # No provider is required, because a plain file target is an asset
        # entry. _docs_bundle_impl finds the type of each entry.
        "bundles": attr.label_list(allow_files = True),
        "bundle_mount_ats": attr.string_list(),
        "bundle_attach_tos": attr.string_list(),
        "bundle_toctree_indices": attr.int_list(),
        "data": attr.label_list(allow_files = True),
        # The aspect preserves the selected target's rule kind while
        # recursively collecting its source files for source-link generation.
        "code_targets": attr.label_list(aspects = [_collect_code_target_sources]),
        # Reuse the exact file set used by source links. This sibling target
        # has no dependency on bundle composition, so it cannot form a cycle.
        "code_files": attr.label(allow_files = True),
        "metamodel": attr.label(
            allow_single_file = True,
            default = Label("@score_docs_as_code//src/extensions/score_metamodel:metamodel_yaml"),
        ),
        "root_docs_config": attr.label(providers = [DocsConfigInfo]),
        # ``docs()`` marks its own bundle so its exported project URL stays at
        # the configured canonical root. Standalone docs_bundle targets use
        # their Bazel package as the relative URL suffix.
        "is_root_bundle": attr.bool(default = False),
        # True for the own-only view of a bundle: its own pages, data and
        # assets, without child bundles and their files. The bundle's own
        # Needs build reads this view, so it exports only the bundle's own
        # Needs.
        "own_only": attr.bool(default = False),
        # The own Needs export of this bundle (needs.json), if the bundle has
        # its own pages. Depending on it creates no cycle: the export reads
        # the own-only view, and that view does not read this target.
        "needs_local": attr.label(allow_single_file = True),
    },
    doc = "Internal rule that carries bundle files and their documentation-tree locations.",
)

def create_bundle(
        name,
        bundles,
        source_dir_globbed = [],
        source_targets = [],
        sourcelinks_json = None,
        source_dir = None,
        entry_doc = "index",
        primary_need_id = None,
        data = [],
        code_targets = [],
        code_files = None,
        root_docs_config = None,
        is_root_bundle = False,
        project_name = None,
        own_only = False,
        needs_local = None,
        visibility = None,
        **kwargs):
    """Create a bundle from directory-discovered files and source targets.

    ``source_dir_globbed`` and ``source_targets`` are separate internal inputs
    because they use different runtime path and staging rules.

    ``project_name`` preserves the Sphinx identity of a public bundle when an
    internal sibling target carries only that bundle's direct source files.
    A root docs configuration, when present, remains authoritative.
    """
    parsed_bundles = [_parse_bundle_declaration(declaration) for declaration in bundles]

    # The public macros use ``None`` to represent an omitted optional ID, but
    # the underlying Bazel rule has a string attribute and the manifest schema
    # keeps this field string-valued. Normalize at that boundary so callers do
    # not need to know about the rule's empty-string sentinel.
    normalized_primary_need_id = (
        primary_need_id if primary_need_id != None else ""
    )
    _docs_bundle(
        name = name,
        source_dir_globbed = source_dir_globbed,
        source_targets = source_targets,
        sourcelinks_json = sourcelinks_json,
        source_dir = source_dir if source_dir != None else "",
        entry_doc = entry_doc,
        bazel_module = require_bazel_module_name(),
        primary_need_id = normalized_primary_need_id,
        bundles = [bundle.bundle for bundle in parsed_bundles],
        bundle_mount_ats = [bundle.mount_at for bundle in parsed_bundles],
        bundle_attach_tos = [bundle.attach_to for bundle in parsed_bundles],
        bundle_toctree_indices = [bundle.toctree_index for bundle in parsed_bundles],
        # The rule target normally defines the project name. An explicit
        # semantic name lets an internal provider keep the identity of the
        # public bundle whose direct sources it exposes.
        project_name = project_name if project_name != None else name,
        data = data,
        code_targets = code_targets,
        code_files = code_files,
        root_docs_config = root_docs_config,
        is_root_bundle = is_root_bundle,
        own_only = own_only,
        needs_local = needs_local,
        visibility = visibility,
        **kwargs
    )
    return ":" + name

def _bundle_source_files_impl(ctx):
    """Expose only a bundle's direct sources as a Sphinx source tree."""
    return [DefaultInfo(files = ctx.attr.bundle[DocsBundleInfo].own_source_files)]

_bundle_source_files = rule(
    implementation = _bundle_source_files_impl,
    attrs = {
        "bundle": attr.label(providers = [DocsBundleInfo]),
    },
    doc = "Exposes direct bundle sources without nested bundle sources.",
)

def bundle_source_files(name, bundle, visibility = None, tags = None):
    """Create a target containing only the direct sources of a bundle."""
    _bundle_source_files(
        name = name,
        bundle = bundle,
        visibility = visibility,
        tags = tags,
    )
    return ":" + name

def _external_docs_runfiles_impl(ctx):
    """Expose external documentation sources needed under ``bazel run``."""
    bundle = ctx.attr.bundle[DocsBundleInfo]
    return [DefaultInfo(files = depset(
        transitive = [bundle.external_runfiles, bundle.data],
    ))]

_external_docs_runfiles = rule(
    implementation = _external_docs_runfiles_impl,
    attrs = {
        "bundle": attr.label(providers = [DocsBundleInfo]),
    },
    doc = "Internal adapter from a docs bundle to its runtime runfiles.",
)

def external_docs_runfiles(name, bundle, visibility = None):
    """Create a target containing only external bundle sources for ``bazel run``."""
    _external_docs_runfiles(
        name = name,
        bundle = bundle,
        visibility = visibility,
    )
    return ":" + name

def _merge_bundle_sourcelinks_impl(ctx):
    """Merge source-code links propagated by a documentation bundle."""
    sourcelinks = [link.file for link in ctx.attr.bundle[DocsBundleInfo].sourcelinks]
    out = ctx.actions.declare_file(ctx.label.name + ".json")
    args = ctx.actions.args()
    args.add("--output", out.path)

    # Repo names identify modules. The merge needs the root module name to
    # leave its links on the current checkout when a known-good file is used.
    args.add("--local-module", ctx.attr.bazel_module)
    if ctx.file.known_good:
        args.add("--known_good", ctx.file.known_good.path)
    args.add_all(sourcelinks)
    inputs = [depset(sourcelinks)]
    if ctx.file.known_good:
        inputs.append(depset([ctx.file.known_good]))
    ctx.actions.run(
        executable = ctx.executable._merge_sourcelinks,
        arguments = [args],
        inputs = depset(transitive = inputs),
        outputs = [out],
        mnemonic = "MergeBundleSourcelinks",
    )
    return [DefaultInfo(files = depset([out]))]

_merge_bundle_sourcelinks = rule(
    implementation = _merge_bundle_sourcelinks_impl,
    attrs = {
        "bundle": attr.label(providers = [DocsBundleInfo]),
        "bazel_module": attr.string(mandatory = True),
        "known_good": attr.label(allow_single_file = True),
        "_merge_sourcelinks": attr.label(
            default = Label("//scripts_bazel:merge_sourcelinks"),
            cfg = "exec",
            executable = True,
        ),
    },
)

def merge_bundle_sourcelinks(name, bundle, known_good = None, visibility = None):
    """Create one source-code-link JSON file for a complete docs bundle."""
    _merge_bundle_sourcelinks(
        name = name,
        bundle = bundle,
        bazel_module = require_bazel_module_name(),
        known_good = known_good,
        visibility = visibility,
    )

def _code_targets_sourcelinks_impl(ctx):
    """Generate one source-link cache for the implementation targets of a bundle."""
    source_files = ctx.attr.code_files[DefaultInfo].files
    if not source_files.to_list():
        fail("code_targets must declare source files through filegroups, srcs, hdrs, or textual_hdrs")

    output = ctx.actions.declare_file(ctx.label.name + ".json")
    arguments = ctx.actions.args()
    arguments.add("--output", output.path)

    # Paths in the root repository have no external/ prefix to identify them.
    # The scanner can still identify those files from the declaring module.
    arguments.add("--local-module", ctx.attr.bazel_module)
    arguments.add_all(source_files)
    ctx.actions.run(
        executable = ctx.executable._generate_sourcelinks,
        arguments = [arguments],
        inputs = source_files,
        outputs = [output],
        mnemonic = "GenerateCodeTargetSourcelinks",
    )
    return [DefaultInfo(files = depset([output]))]

_code_targets_sourcelinks = rule(
    implementation = _code_targets_sourcelinks_impl,
    attrs = {
        "code_files": attr.label(mandatory = True),
        "bazel_module": attr.string(mandatory = True),
        "_generate_sourcelinks": attr.label(
            default = Label("//scripts_bazel:generate_sourcelinks"),
            cfg = "exec",
            executable = True,
        ),
    },
    doc = "Generates source-code links from implementation target source files.",
)

def generate_code_target_sourcelinks(name, code_files, visibility = None):
    """Create a cached source-link JSON file for one documentation bundle."""
    _code_targets_sourcelinks(
        name = name,
        code_files = code_files,
        bazel_module = require_bazel_module_name(),
        visibility = visibility,
    )
    return ":" + name

def _needs_inventory_impl(ctx):
    """Give the Needs exports of a bundle and of all bundles below it."""
    inventories = ctx.attr.bundle[DocsBundleInfo].needs_inventories

    # Why fail: with no file, the Needs build would silently load nothing,
    # and ``bazel run`` would fail on ``$(rlocationpaths)`` with an unclear
    # message.
    if not inventories.to_list():
        fail(
            "%s has no Needs: neither it nor a bundle below it has pages. " % ctx.attr.bundle.label +
            "A docs() project that it mounts gives its Needs through its :docs target; name that instead.",
        )
    return [DefaultInfo(files = inventories)]

_needs_inventory = rule(
    implementation = _needs_inventory_impl,
    attrs = {
        "bundle": attr.label(providers = [DocsBundleInfo], mandatory = True),
    },
    doc = "The Needs exports that ``external_needs`` gets for a docs_bundle.",
)

def needs_inventory(name, bundle, visibility = None, testonly = False):
    """Declare the Needs exports of a bundle, for use in ``external_needs``."""
    _needs_inventory(
        name = name,
        bundle = bundle,
        visibility = visibility,
        tags = ["manual"],
        testonly = testonly,
    )
