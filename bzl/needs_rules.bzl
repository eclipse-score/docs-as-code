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

load(
    "@score_docs_as_code//:bzl/bundle_rules.bzl",
    "DocsBundleInfo",
    "sphinx_config_options",
)

# How an own Needs export finds the page path of its bundle
# ---------------------------------------------------------
# Only the project that mounts a bundle (its publisher) knows where the pages
# of the bundle end up. So the Needs action reads the mount from the
# publisher's ``:docs_bundle`` (attribute ``publishing_bundle``).
#
# The publisher may also mount a page that is generated from this same Needs
# export. A plain dependency would then be a cycle, which Bazel rejects:
#
#   Needs export -> publisher -> generated page -> Needs export
#
# Bazel can analyze one target several times, with different build settings
# (a "configuration"), and treats each result as a separate node of the
# dependency graph. The mount lookup uses this. It analyzes the publisher with
# the flag ``//src:published_mount_lookup`` turned on, and with this flag on, a
# Needs export has no ``publishing_bundle`` (see docs_bundle() in docs.bzl):
#
#   Needs export -> publisher (lookup) -> generated page (lookup)
#                -> Needs export (lookup), which does not look up a mount
#
# The lookup reads only a path from the result of the analysis. Bazel builds
# no files of the publisher for it.

def _published_mount_lookup_flag_impl(_ctx):
    """Do nothing: only the value of the flag matters, and select() reads it."""
    return []

published_mount_lookup_flag = rule(
    implementation = _published_mount_lookup_flag_impl,
    # Not a command-line flag. Only the transition below turns it on.
    build_setting = config.bool(flag = False),
    doc = "Build setting that is on while a Needs export looks up its published mount.",
)

def _published_mount_lookup_transition_impl(_settings, _attr):
    """Turn the lookup flag on for the dependency that uses this transition."""
    return {"//src:published_mount_lookup": True}

# A transition changes build settings for one dependency and everything below.
_published_mount_lookup_transition = transition(
    implementation = _published_mount_lookup_transition_impl,
    inputs = [],
    outputs = ["//src:published_mount_lookup"],
)

def _shell_quote(value):
    """Put *value* in single quotes, so that ``shlex.split`` in the docs CLI
    gets it back as one word, even if it contains spaces or quotes.

    A single quote inside *value* becomes ``'\\''``: end the quoted part, add
    an escaped quote, start a new quoted part.
    """
    return "'" + value.replace("'", "'\\''") + "'"

def _sphinx_docs_impl(ctx):
    """Run Sphinx against the Bazel execution-root source tree."""
    output = ctx.actions.declare_directory(ctx.label.name + "/_build/needs")

    bundle = ctx.attr.bundle[DocsBundleInfo]

    # The bundle owns both the direct inputs and their execution-root-relative
    # source root. Nested sources are provided separately for score_mounts, so
    # local exports retain their bundle ownership.
    if not bundle.own_source_files.to_list():
        fail("Sphinx requires a bundle with direct documentation sources")

    bundle_config = bundle.config
    config_file = ctx.file.config
    if config_file:
        # A checked-in conf.py owns Sphinx configuration. In particular, do
        # not inject the bundle's fallback metamodel because that would
        # override ``score_metamodel_yaml`` configured by conf.py.
        config_options = []
        metamodel_file = ctx.file.score_metamodel_yaml
    else:
        # Serialize the semantic provider values only at the action boundary.
        # ``required_in_id`` is the effective value from the bundle provider;
        # the bundle's root-docs association has already supplied it when this
        # is a child bundle.
        project_url = bundle_config.project_url
        published_mount = ""
        if ctx.attr.publishing_bundle:
            # The own-only bundle entry has the public bundle's label. The
            # publisher's entries already contain fully rebased mount paths,
            # including all intermediate mounts. Read only the scalar path
            # here, without adding the publisher's source files to the action.
            bundle_label = bundle.entries[0].bundle_label

            # Bazel gives a list for an attribute with a transition, even
            # though this one always holds a single target.
            publisher = ctx.attr.publishing_bundle[0][DocsBundleInfo]
            matches = [
                entry.mount_at
                for entry in publisher.entries
                if entry.bundle_label == bundle_label
            ]
            if matches:
                published_mount = matches[0]
            else:
                # A bundle can inherit project configuration without being
                # mounted by that project. It has no published URL in that case.
                project_url = ""

        config_options = sphinx_config_options(
            project = bundle_config.project,
            project_url = project_url,
            required_in_id = bundle_config.required_in_id,
        )
        if project_url and published_mount:
            config_options.append("--define=published_mount=" + published_mount)

        # Configuration-free actions need a concrete metamodel input. Use an
        # explicitly supplied label first, then the bundle's inherited default.
        metamodel_file = ctx.file.score_metamodel_yaml or bundle_config.metamodel
    if not config_file and not config_options:
        fail("Sphinx Needs action requires structured configuration options")
    if not config_file and not metamodel_file:
        fail("Sphinx Needs action requires a metamodel")

    # File labels provide execroot-relative paths for this action's sandbox.
    # Pass them through the environment variables consumed by the CLI; reserve
    # the JSON option list for non-path Sphinx overrides.
    # Encode option lists as JSON so spaces, quotes and '=' survive the
    # environment boundary. A missing config file tells the launcher to use
    # Sphinx's ``-C`` mode; structured configuration then arrives as CLI
    # overrides instead of a generated ``conf.py``.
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
        "EXTERNAL_NEEDS_FILES": " ".join([_shell_quote(f.path) for f in ctx.files.external_needs]),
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
            ctx.files.data + ctx.files.tools + ctx.files.external_needs,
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
        # The ``:docs_bundle`` of the project that publishes ``bundle``. Used
        # only to look up the mount; its files are not inputs of the action.
        # The transition prevents a dependency cycle, see the top of this file.
        "publishing_bundle": attr.label(
            providers = [DocsBundleInfo],
            cfg = _published_mount_lookup_transition,
        ),
        "config": attr.label(allow_single_file = True),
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
        "extra_opts": attr.string_list(),
        # The launcher runs on the build host and carries extension runfiles.
        "sphinx": attr.label(cfg = "exec", executable = True, mandatory = True),
    },
    doc = "Private action that builds Needs from declared execution-root inputs.",
)
