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
"""Private Bazel action for building the Needs output in place.

The SCORE mount extension exposes bundle inputs directly from the Bazel
execution root. This action therefore provides Sphinx with the project's
primary source directory and the mount manifest. Bundle targets remain
explicit action inputs; a manifest by itself does not make the files named by
that manifest available inside a sandbox.
"""

load("@score_docs_as_code//:bzl/bundle_rules.bzl", "DocsBundleInfo")

def _shell_quote(value):
    """Put *value* in single quotes, so that ``shlex.split`` in the docs CLI
    gets it back as one word, even if it contains spaces or quotes.

    A single quote inside *value* becomes ``'\\''``: end the quoted part, add
    an escaped quote, start a new quoted part.
    """
    return "'" + value.replace("'", "'\\''") + "'"

def _external_needs_outside(bundle, external_needs):
    """Give the external Needs files that are not from a bundle in ``bundle``.

    A bundle can name a bundle that it mounts in its ``external_needs``: its
    own Needs export has only its own pages, so it needs the Needs of the
    mounted bundle from outside. In a build of the full bundle, these pages are
    part of the build. Then the same Needs from outside would be duplicates.
    """
    own_bundles = {entry.bundle_label: True for entry in bundle.entries}
    result = []
    for file in external_needs:
        # ``owner`` is the target that creates the file. For the own Needs
        # export of a bundle, it is ``<bundle>.__internal__.needs_local``. For
        # the Needs of a whole project, it is one of two targets of docs(),
        # and the bundle of that project is always ``docs_bundle``.
        if file.owner.name in ("needs_json", "needs_json_file"):
            bundle_name = "docs_bundle"
        else:
            bundle_name = file.owner.name.removesuffix(".__internal__.needs_local")
        if str(file.owner.same_package_label(bundle_name)) not in own_bundles:
            result.append(file)
    return result

def _sphinx_docs_impl(ctx):
    """Run Sphinx against the Bazel execution-root source tree."""
    output = ctx.actions.declare_directory(ctx.label.name + "/_build/needs")

    bundle = ctx.attr.bundle[DocsBundleInfo]

    # The bundle owns both the direct inputs and their execution-root-relative
    # source root. Nested sources are provided separately for score_mounts, so
    # local exports retain their bundle ownership.
    if not bundle.own_source_files.to_list():
        fail("Sphinx requires a bundle with direct documentation sources")

    config_file = ctx.file.config
    metamodel_file = ctx.file.score_metamodel_yaml
    config_options = ctx.attr.config_options
    if not config_file:
        # Without a checked-in conf.py, the launcher uses Sphinx's ``-C`` mode,
        # and all configuration comes from these options.
        if not config_options:
            fail("Sphinx Needs action requires structured configuration options")
        if not metamodel_file:
            fail("Sphinx Needs action requires a metamodel")

        # The start page of the build. Only the bundle itself knows it: docs()
        # also declares this action for bundles of other packages.
        own_entry = [entry for entry in bundle.entries if entry.root_bundle][0]
        config_options = config_options + ["--define=master_doc=" + own_entry.entry_doc]
    external_needs = ctx.files.external_needs
    if ctx.attr.drop_mounted_external_needs:
        external_needs = _external_needs_outside(bundle, external_needs)

    # File labels provide execroot-relative paths for this action's sandbox.
    # Pass them through the environment variables consumed by the CLI; reserve
    # the JSON option list for non-path Sphinx overrides.
    # Encode option lists as JSON so spaces, quotes and '=' survive the
    # environment boundary.
    env = {
        "ACTION": "build_needs_json",
        "SOURCE_DIRECTORY": bundle.source_dir_execroot_path,
        "OUTPUT_DIRECTORY": output.path,
        "SPHINX_CONFIG_FILE": config_file.path if config_file else "",
        "SPHINX_CONFIG_OPTS": json.encode(config_options),
        # The needs.json files of other documentation, whose Needs the pages
        # of this build can link to. This action runs in the execroot, so
        # these are execroot paths. The format is the same as the one that
        # ``$(rlocationpaths)`` gives ``bazel run`` (see docs()): each path in
        # shell quotes, separated by spaces. The docs CLI reads both the same
        # way. Why quotes: a Bazel package name may contain spaces.
        "EXTERNAL_NEEDS_FILES": " ".join([_shell_quote(f.path) for f in external_needs]),
        "SCORE_SOURCELINKS": (
            ctx.file.score_sourcelinks_json.path if ctx.file.score_sourcelinks_json else ""
        ),
        "MOUNTS_MANIFEST": (
            ctx.file.mounts_manifest.path if ctx.file.mounts_manifest else ""
        ),
        "SCORE_METAMODEL_YAML": metamodel_file.path if metamodel_file else "",
        "SPHINX_EXTRA_OPTS": json.encode(ctx.attr.extra_opts),
    }

    # Why: a page can use an asset (``image``, ``literalinclude``), so the
    # Needs build must have the assets as inputs. ``bundle`` is either the
    # full bundle (``:needs_json``) or the own-only view of a bundle (its own
    # Needs export). Either way, its assets are exactly those that its pages
    # can use.
    assets = [asset.file for asset in bundle.assets]

    # Sphinx reads all these files while it builds, so each one must be an
    # input of the action: only inputs exist in the sandbox, at their
    # execroot paths. This includes the external Needs inventories.
    ctx.actions.run(
        executable = ctx.executable.sphinx,
        env = env,
        inputs = depset(
            [file for file in [
                config_file,
                metamodel_file,
                ctx.file.score_sourcelinks_json,
                ctx.file.mounts_manifest,
            ] if file] + assets +
            ctx.files.data + ctx.files.tools + external_needs,
            transitive = [bundle.own_source_files],
        ),
        outputs = [output],
        mnemonic = "ScoreNeedsBuild",
        progress_message = "Building Needs inventory for %s" % ctx.label,
    )

    return [DefaultInfo(files = depset([output]))]

sphinx_docs = rule(
    implementation = _sphinx_docs_impl,
    attrs = {
        "bundle": attr.label(providers = [DocsBundleInfo], mandatory = True),
        "config": attr.label(allow_single_file = True),
        # The Sphinx options from sphinx_config_options(). Only for a build
        # without ``config``: a checked-in conf.py is the only configuration.
        "config_options": attr.string_list(),
        "data": attr.label_list(allow_files = True),
        "tools": attr.label_list(allow_files = True),
        # Typed labels let the action pass their execroot paths through the
        # environment contract above and still declare sandbox inputs.
        "score_sourcelinks_json": attr.label(allow_single_file = True),
        "mounts_manifest": attr.label(allow_single_file = True),
        "score_metamodel_yaml": attr.label(allow_single_file = True),
        # The Needs inventories of other documentation: needs.json files, or
        # the output directory of the deprecated ``needs_json`` target. The
        # pages of this build can link to their Needs, but this build does not
        # export them in its own needs.json.
        "external_needs": attr.label_list(allow_files = True),
        # True for the published Needs of a mounted bundle. Why: see
        # _external_needs_outside().
        "drop_mounted_external_needs": attr.bool(default = False),
        "extra_opts": attr.string_list(),
        # The launcher runs on the build host and carries extension runfiles.
        "sphinx": attr.label(cfg = "exec", executable = True, mandatory = True),
    },
    doc = "Private action that builds Needs from declared execution-root inputs.",
)
