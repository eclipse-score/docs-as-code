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

"""
Bridge extension: consume the mounts manifest authored by Bazel rules and feed it to
``sphinx_mounts``.

All mount roots originate from Bazel; this extension resolves them for the
active execution context and derives structural directory exclusions. It:

* sets ``config.mounts`` so ``sphinx_mounts`` can build the documentation;
``score_sync_toml`` reads the resulting ``config.mounts`` directly to write the
generated ``ubproject.toml``;
* makes the asset table (mounted path to location on disk) from the manifest's
  ``assets``;
* during a build with assets, wraps ``BuildEnvironment.relfn2path``, so that a
  page finds an asset through its mounted path;
* adds the asset locations of a page's own bundle to the sphinx-mounts path
  check of that page.
* copies the assets into the HTML output.

For directory mounts, the source-ownership invariant is that every document is
discovered exactly once: the primary Sphinx source tree owns files outside mounted
roots, and a directory mount owns its root except for nested directory mounts. The
exclusions below encode those boundaries as directory patterns so the ownership
remains correct when files are added later. Explicit ``srcs`` have two
different runtime paths: the root bundle (the manifest entry with
``root_bundle=True``) stays in Sphinx's source tree and is restricted by
positive ``include_patterns``, while a mounted child bundle uses
``sphinx_mounts`` file-list mode at its declared mount location.
"""

from __future__ import annotations

import functools
import os
import posixpath
from collections.abc import Callable, Collection, Mapping, Sequence
from pathlib import Path
from typing import Protocol, cast

from sphinx.application import Sphinx
from sphinx.builders.html import StandaloneHTMLBuilder
from sphinx.config import Config
from sphinx.environment import BuildEnvironment
from sphinx.util import logging
from sphinx_mounts.mounter import DocRoot

from src.extensions.score_mounts._assets import (
    check_asset_conflicts,
    copy_assets,
    plan_asset_copies,
    read_copied_paths,
    remove_stale_assets,
    write_copied_paths,
)
from src.extensions.score_mounts._resolver import (
    AssetSpec,
    BundleMetadata,
    MountsManifest,
    MountSpec,
    find_asset,
    load_mounts_manifest,
    resolve_asset_paths,
    resolve_location,
    resolve_source_files,
)
from src.helper_lib import find_ws_root, get_runfiles_dir

logger = logging.getLogger(__name__)


class _MountAwareProject(Protocol):
    """The sphinx-mounts project fields used by the ownership adapter."""

    _mount_entry_docnames: Mapping[int, Sequence[str]]
    # Only when the site has mounts. Without mounts, sphinx-mounts keeps the
    # Sphinx ``Project``, which does not have this field.
    _doc_roots: dict[str, DocRoot]


def _set_runtime_attribute(target: object, name: str, value: object) -> None:
    """Store extension state on an object without requiring third-party stubs."""
    setattr(target, name, value)


def _read_manifest(config: Config):
    """Locate and load the mounts manifest, or return ``None`` when unset.

    ``mounts_manifest`` is set by the docs CLI via ``--define`` from Bazel's
    ``MOUNTS_MANIFEST`` env var. The CLI resolves the path for the active
    execution context before passing it to Sphinx.
    """
    raw = getattr(config, "mounts_manifest", "")
    if not raw or not raw.strip() or not isinstance(raw, str):
        return None

    return load_mounts_manifest(Path(raw))


# The page files of a mount. _canonical_dir resolves a mount root through one of them.
_DOC_SUFFIXES = frozenset({".md", ".rst"})


def _canonical_dir(walk_dir: Path, suffixes: Collection[str] | None = None) -> Path:
    """Resolve a mount root or a folder asset through Bazel's sandboxed symlinks.

    ``sphinx-mounts`` checks whether assets referenced by a mounted document
    stay below the mount root. It resolves both paths before comparing them.
    That is normally exactly what we want, but Bazel can give the mount root
    and the files below it different physical spellings in a sandbox:

    - for external repositories, the repository directory exists in the action
      sandbox, for example
      ``.../sandbox/.../execroot/_main/external/score_process_description+/process``;
      files inside that directory can be symlinks to Bazel's repository
      cache, for example
      ``~/.cache/bazel/.../external/score_process_description+/process/index.rst``.
    - for generated bundle sources or data, the mount root may be the sandbox copy of a
      ``bazel-out`` directory, for example
      ``.../sandbox/.../execroot/_main/bazel-out/.../docs/generated``;
      generated files below it can resolve to the action execroot spelling,
      for example
      ``~/.cache/bazel/.../execroot/_main/bazel-out/.../docs/generated/index.rst``.
    - for in-tree (same-workspace) source bundles, the mount root directory
      exists in the sandbox but the individual source files are symlinks back
      to the original workspace, for example
      ``.../sandbox/.../execroot/_main/score/socom/docs/index.rst``
      ``→ /home/user/workspace/score/socom/docs/index.rst``.

    This applies to all bundle types: external repositories, generated bundle
    sources or data, and in-tree (same-workspace) source bundles. Resolve one mounted
    source file first and walk back by its bundle-relative suffix to get the
    canonical root.

    Resolving only ``walk_dir`` therefore keeps the sandbox spelling, while
    resolving a referenced image/include from Sphinx follows the file symlink.
    The paths then look unrelated even though they describe the same Bazel
    bundle.

    To make the confinement check compare like with like, resolve one mounted
    source file first and then walk back by its bundle-relative suffix. Example:

    ``walk_dir``:
      ``.../sandbox/.../external/score_process_description+/process``
    ``source_file``:
      ``.../sandbox/.../external/score_process_description+/process/index.rst``
    ``source_file.resolve()``:
      ``~/.cache/bazel/.../external/score_process_description+/process/index.rst``

    Since ``index.rst`` is one path component below ``walk_dir``, its parent is
    the canonical mount root. For ``subdir/page.rst`` we walk back two
    components, yielding the same canonical root.

    A folder asset (for example Doxygen HTML) has the same problem: in the
    sandbox the folder is a real directory, but each file in it is a symlink
    to the action execroot. For a folder asset, ``suffixes`` is ``None``, so
    the first file of any type gives the canonical root.
    """
    for source_file in walk_dir.rglob("*"):
        if not source_file.is_file():
            continue
        if suffixes is not None and source_file.suffix not in suffixes:
            continue
        relative_path = source_file.relative_to(walk_dir)
        return source_file.resolve().parents[len(relative_path.parts) - 1]
    return walk_dir.resolve()


def _make_mount_entry(
    walk_dir: Path,
    spec: MountSpec,
    exclude: tuple[str, ...] = (),
) -> dict[str, object]:
    """Build a ``sphinx_mounts`` directory entry.

    ``exclude`` contains paths relative to ``walk_dir``. ``sphinx_mounts`` applies
    those patterns during its recursive walk, so an empty tuple means this mount
    owns the whole directory and a pattern such as ``components/**`` delegates
    that subtree to a nested mount.
    """
    return {
        "dir": str(_canonical_dir(walk_dir, _DOC_SUFFIXES)),
        "mount_at": spec.mount_at,
        "attach_to": spec.attach_to,
        "toctree_index": spec.toctree_index,
        "entry_doc": spec.entry_doc,
        "exclude": list(exclude),
    }


def _make_file_mount_entry(
    source_files: list[Path], spec: MountSpec
) -> dict[str, object]:
    """Build a file-list mount entry from the original source files."""
    return {
        "files": [str(source_file) for source_file in source_files],
        "mount_at": spec.mount_at,
        "attach_to": spec.attach_to,
        "toctree_index": spec.toctree_index,
        "entry_doc": spec.entry_doc,
    }


def _configured_source_suffixes(config: Config) -> tuple[str, ...]:
    """Return the source suffixes configured for the current Sphinx build."""
    configured = config.source_suffix
    # Sphinx accepts either a sequence of suffixes or a mapping from suffixes
    # to parser names; both forms expose the suffixes during iteration.
    if isinstance(configured, str):
        return (configured,)
    return tuple(configured)


def _nested_mount_pattern(parent_dir: Path, child_dir: Path) -> str | None:
    """Map a strict physical descendant to a recursive relative glob.

    Mount directories have already been resolved before this helper is called, so
    the comparison is about the directories Sphinx will physically walk rather
    than their Bazel or manifest spellings. Equal and unrelated directories do
    not create an ownership boundary and therefore return ``None``.
    """
    try:
        relative_dir = child_dir.relative_to(parent_dir)
    except ValueError:
        return None
    if not relative_dir.parts:
        return None
    return f"{relative_dir.as_posix()}/**"


def _mount_exclusions(
    source_dir: Path,
    source_mounts: list[tuple[MountSpec, Path]],
) -> tuple[tuple[str, ...], tuple[tuple[str, ...], ...]]:
    """Return primary and per-mount exclusions in one pairwise traversal.

    The primary source walk must exclude every directory mount below
    ``source_dir``. Each directory mount must also exclude every nested directory
    mount from its own walk. Computing both sets here avoids rescanning the full
    mount list once for every parent mount. The two directions of each pair are
    checked because either directory may be the descendant.
    """
    primary_patterns: set[str] = set()
    nested_patterns = [set[str]() for _ in source_mounts]

    for parent_index, (_, parent_dir) in enumerate(source_mounts):
        primary_pattern = _nested_mount_pattern(source_dir, parent_dir)
        if primary_pattern is not None:
            primary_patterns.add(primary_pattern)

        for child_index in range(parent_index + 1, len(source_mounts)):
            _, child_dir = source_mounts[child_index]

            child_pattern = _nested_mount_pattern(parent_dir, child_dir)
            if child_pattern is not None:
                nested_patterns[parent_index].add(child_pattern)

            parent_pattern = _nested_mount_pattern(child_dir, parent_dir)
            if parent_pattern is not None:
                nested_patterns[child_index].add(parent_pattern)

    return (
        tuple(sorted(primary_patterns)),
        tuple(tuple(sorted(patterns)) for patterns in nested_patterns),
    )


def _exclude_mounted_primary_sources(
    config: Config,
    exclusions: tuple[str, ...],
) -> None:
    """Hide mounted bundle roots from Sphinx's primary source discovery.

    The exclusion is based on directory ownership rather than the manifest's
    current file list. This keeps newly created files visible to live preview
    while ensuring a source file is discovered by either the host tree or its
    owning bundle mount, never both.
    """
    if exclusions:
        # Preserve project-configured exclusions and append only the bundle roots
        # that are physically inside the primary source tree.
        config.exclude_patterns = [*config.exclude_patterns, *exclusions]


def _resolve_source_mounts(
    manifest: MountsManifest,
    ws_root: Path | None,
    runfiles_dir: Path | None,
) -> list[tuple[MountSpec, Path]]:
    """Resolve and validate the directory mounts used for ownership checks.

    Explicit source bundles are deliberately omitted from directory ownership:
    ``docs_bundle(srcs = [...])`` owns a declared file list, not the directory
    containing those files, so it must not create a directory exclusion. A
    mounted child bundle uses ``sphinx_mounts`` file-list mode, while a primary
    bundle's explicit ``srcs`` are restricted through Sphinx's positive
    ``include_patterns`` selection. An explicitly mounted workspace file below
    a walked root remains a known limitation because exact-file exclusions are
    not derived here.
    """
    source_mounts: list[tuple[MountSpec, Path]] = []
    for spec in manifest.mounts:
        if not spec.src_root or spec.files or spec.root_bundle:
            continue
        walk_dir = resolve_location(spec, ws_root, runfiles_dir)
        if not walk_dir.is_dir():
            raise ValueError(
                "score_mounts: resolved mount dir does not exist: "
                f"{walk_dir} (mount_at={spec.mount_at})"
            )
        source_mounts.append((spec, walk_dir.resolve()))
    return source_mounts


def _configure_root_bundle_srcs_allowlist(
    app: Sphinx,
    config: Config,
    manifest: MountsManifest,
    ws_root: Path | None,
    runfiles_dir: Path | None,
) -> None:
    """Restrict the root bundle's explicit ``srcs`` to its declared documents.

    ``docs_bundle(srcs = [...])`` is a positive source selection. It must not
    be represented as a ``sphinx_mounts`` file-list mount: the root bundle
    already owns Sphinx's source tree, and a second mount would duplicate that
    ownership. ``include_patterns`` is evaluated by Sphinx before the read
    phase and keeps undeclared siblings out without depending on which files
    happen to be present as sandbox symlinks.
    """
    root_bundle_src_specs = [
        spec for spec in manifest.mounts if spec.root_bundle and spec.files
    ]
    if not root_bundle_src_specs:
        return
    if len(root_bundle_src_specs) > 1:
        raise ValueError(
            "score_mounts: composition manifest contains more than one root "
            "bundle with explicit ``srcs``"
        )

    sphinx_source_root = Path(app.srcdir)
    include_patterns: set[str] = set()
    for source_file in resolve_source_files(
        root_bundle_src_specs[0], ws_root, runfiles_dir
    ):
        try:
            relative = source_file.relative_to(sphinx_source_root)
        except ValueError as exc:
            raise ValueError(
                "score_mounts: explicit ``srcs`` source is outside the Sphinx "
                f"source directory: {source_file} "
                f"(source directory={sphinx_source_root})"
            ) from exc
        include_patterns.add(relative.as_posix())
    config.include_patterns = sorted(include_patterns)


def _docnames_by_mount_index(
    project: object,
    runtime_specs: Sequence[MountSpec | None],
) -> dict[int, tuple[str, ...]]:
    """Return the docnames produced by each configured runtime mount.

    The returned dictionary uses the mount's index in ``config.mounts`` as its
    key and contains the docnames that ``sphinx-mounts`` actually discovered
    for that mount. ``_set_document_bundles`` combines those indexes with the
    corresponding ``MountSpec`` objects to associate each mounted document
    with a bundle.

    ``score_mounts`` and ``sphinx_mounts`` are version-bound together, so the
    adapter's shape is part of their shared contract. Casting documents that
    contract for the type checker without re-validating every value keeps this
    bridge focused on translating bundle associations, rather than duplicating
    manifest validation in Python.
    """
    if not runtime_specs:
        return {}

    # The mapping is produced by the matching sphinx-mounts version and uses
    # the same indexes as the runtime mount list assembled below.
    mount_aware_project = cast(_MountAwareProject, project)
    raw_docnames = mount_aware_project._mount_entry_docnames  # pyright: ignore[reportPrivateUsage] - sphinx-mounts exposes this mapping on its project object
    return {index: tuple(docnames) for index, docnames in raw_docnames.items()}


def _set_document_bundles(app: Sphinx, env: object) -> None:
    """Record the bundle associated with each document in the current build."""
    # ``config-inited`` stores the manifest on the application because the
    # later ``env-updated`` event receives the environment, not the config.
    manifest: MountsManifest | None = getattr(app, "_score_mounts_manifest", None)
    if manifest is None:
        _set_runtime_attribute(env, "_score_document_bundles", {})
        return

    # Keep the manifest order next to the mount indexes reported by
    # sphinx-mounts. Data mounts have no associated bundle and are represented
    # by ``None`` in this parallel list.
    runtime_specs: tuple[MountSpec | None, ...] = getattr(
        app, "_score_mount_runtime_specs", ()
    )
    project = getattr(env, "project", None)
    docnames_by_mount = _docnames_by_mount_index(project, runtime_specs)
    document_bundles: dict[str, BundleMetadata] = {}
    mounted_docnames: set[str] = set()
    for index, docnames in docnames_by_mount.items():
        spec = runtime_specs[index]
        mounted_docnames.update(docnames)
        if spec is None or not spec.bundle.label:
            continue
        # A mounted document is associated with the bundle that supplied its
        # mount, not with the primary source tree where its file is staged.
        for docname in docnames:
            document_bundles[docname] = spec.bundle

    # Bazel emits one root source entry for a composition. Taking that entry
    # directly keeps this consumer aligned with the producer-owned contract.
    primary_bundle = next(
        (
            spec.bundle
            for spec in manifest.mounts
            if spec.root_bundle and spec.bundle.label and spec.src_root
        ),
        None,
    )
    if primary_bundle is not None:
        found_docs = cast("set[str]", getattr(env, "found_docs", set()))
        for docname in found_docs:
            # Sphinx's discovery set is the authoritative list for the primary
            # tree. Do not overwrite a bundle association already assigned to a
            # mounted bundle, including entries skipped during its walk.
            if docname not in mounted_docnames:
                document_bundles.setdefault(docname, primary_bundle)

    # Store only the final docname-to-bundle mapping on the environment so the
    # later matcher can consume it without re-reading paths or mounts.
    _set_runtime_attribute(env, "_score_document_bundles", document_bundles)


def get_document_bundles(app: Sphinx) -> dict[str, BundleMetadata]:
    """Return the bundle associated with each document in the active build."""
    # Return a copy because consumers should not be able to mutate Sphinx's
    # environment state while they inspect the document-to-bundle mapping.
    return dict(getattr(app.env, "_score_document_bundles", {}))


def get_document_bundle(app: Sphinx, docname: str) -> BundleMetadata | None:
    """Return the bundle that supplied *docname*, or ``None`` if unknown.

    Unlike :func:`get_document_bundles`, this does not copy the mapping, so it
    is cheap enough to call once per Need.
    """
    return getattr(app.env, "_score_document_bundles", {}).get(docname)


def get_root_bazel_module(app: Sphinx) -> str:
    """Return the declaring module of the composition's root bundle.

    Return an empty string when the manifest, root mount, or module field is
    absent.
    """
    manifest: MountsManifest | None = getattr(app, "_score_mounts_manifest", None)
    if not manifest:
        return ""
    return next(
        (spec.bundle.bazel_module for spec in manifest.mounts if spec.root_bundle),
        "",
    )


def _on_config_inited(app: Sphinx, config: Config) -> None:
    """Translate the Bazel manifest into ``sphinx_mounts`` runtime config.

    Runs on Sphinx's ``config-inited`` event (before ``sphinx_mounts``, see the
    priority in ``setup``). For each mount it resolves the directory
    ``sphinx_mounts`` should walk, excludes nested mount roots from containing
    walks, and writes the assembled list to ``config.mounts``. It also keeps
    the asset table on the app. A missing manifest, or a manifest without
    mounts, gives no ``config.mounts``.
    """
    manifest = _read_manifest(config)
    # Keep the input and the runtime index mapping on the app for
    # ``env-updated``, which is where Sphinx exposes the documents it actually
    # discovered.
    _set_runtime_attribute(app, "_score_mounts_manifest", manifest)
    _set_runtime_attribute(app, "_score_mount_runtime_specs", ())
    _set_runtime_attribute(app, "_score_asset_paths", {})
    if manifest is not None:
        # The manifest decides the mounts. Keep sphinx_mounts from reading a
        # ubproject.toml next to conf.py, which may be left over from an
        # earlier build. This also turns off variant rules
        # ([[source.variant_sources]]) in that file. sphinx_mounts 0.4 reads
        # both option names, so set both. Without a manifest, as in Esbonio and
        # direct Sphinx runs, that file is where the mounts come from.
        config.sources_from_toml = None
        config.mounts_from_toml = None
    # Find the runfiles only when the manifest has mounts or assets.
    # Why: get_runfiles_dir stops Sphinx when it finds no runfiles folder.
    if manifest is None or not (manifest.mounts or manifest.assets):
        return

    ws_root = find_ws_root()
    runfiles_dir = get_runfiles_dir() if ws_root is not None else None
    # Make the asset table before the return for a site without mounts.
    # Why: a site can have assets and no mounts, and its pages must also
    # find the assets.
    _set_runtime_attribute(
        app,
        "_score_asset_paths",
        resolve_asset_paths(manifest.assets, ws_root, runfiles_dir),
    )
    if not manifest.mounts:
        return

    # In every context sphinx_mounts reads the bundle's original files (no copy
    # is made); directory mounts are walked while explicit source mounts use
    # their declared file list. Only where those files are staged differs:
    #   * external bundle: use its runfiles-relative location under ``bazel run``
    #     and its execroot-relative location in a sandboxed Bazel build.
    #   * in-tree bundle under `bazel run`: use the live workspace source
    #     (ws_root/src_root) -- editable, best for live preview / jump-to-def.
    #   * in-tree bundle in a sandbox build: the bundle's source files are staged
    #     as inputs at their exec-root-relative path. The manifest lives under
    #     bazel-out/ and is NOT colocated with them, so src_root is resolved
    #     against the exec root (the sphinx action's cwd), not the manifest.

    # Directory mounts need to be resolved as a group before runtime entries are
    # assembled. Only then can their physical roots be compared for nesting and
    # can both Sphinx's primary walk and each parent mount be given exclusions.
    source_mounts = _resolve_source_mounts(manifest, ws_root, runfiles_dir)
    primary_exclusions, nested_exclusions = _mount_exclusions(
        Path(app.srcdir).resolve(), source_mounts
    )
    _exclude_mounted_primary_sources(config, primary_exclusions)
    _configure_root_bundle_srcs_allowlist(
        app,
        config,
        manifest,
        ws_root,
        runfiles_dir,
    )

    # ``source_mounts`` omits pure-data and explicit file-list entries. Explicit
    # ``srcs`` entries mounted below a primary source tree retain
    # file-list behavior; the root bundle's ``srcs`` are restricted through
    # ``include_patterns`` above.
    # Map the remaining specs back to their prevalidated paths by object identity
    # so the following loop can preserve manifest declaration order. ``MountSpec``
    # contains lists and is therefore not usable as a dictionary key, despite its
    # frozen dataclass declaration.
    source_mounts_by_id = {
        id(spec): (index, walk_dir)
        for index, (spec, walk_dir) in enumerate(source_mounts)
    }

    # Pure-data bundles have empty src_root; skip directory walk.
    runtime_mounts: list[dict[str, object]] = []
    # This list mirrors ``config.mounts`` so an index from sphinx-mounts can be
    # translated back to the bundle that owns the resulting docnames.
    runtime_specs: list[MountSpec | None] = []
    for spec in manifest.mounts:
        if not spec.src_root or spec.root_bundle:
            continue
        if spec.files:
            # Explicit source bundles use sphinx-mounts' file-list mode so the
            # original files are read directly without discovering siblings.
            source_files = resolve_source_files(spec, ws_root, runfiles_dir)
            source_suffixes = _configured_source_suffixes(config)
            document_files = [
                source_file
                for source_file in source_files
                if any(source_file.name.endswith(suffix) for suffix in source_suffixes)
            ]
            if not document_files:
                # An explicit bundle may contain only companion assets. Such
                # assets remain available at their original paths, but there
                # is no Sphinx document to register for this mount.
                continue
            # Companion assets stay in the original source directory and are
            # resolved relative to the explicitly mounted document.
            runtime_mounts.append(_make_file_mount_entry(document_files, spec))
            runtime_specs.append(spec)
            continue

        # This directory was validated during the ownership pass above. Reuse its
        # resolved spelling so the exclusion patterns and the runtime mount refer
        # to exactly the same physical root.
        index, walk_dir = source_mounts_by_id[id(spec)]
        runtime_mounts.append(
            _make_mount_entry(
                walk_dir,
                spec,
                nested_exclusions[index],
            )
        )
        runtime_specs.append(spec)

    config.mounts = runtime_mounts

    logger.info("score_mounts: registered %d mount(s)", len(runtime_mounts))
    _set_runtime_attribute(app, "_score_mount_runtime_specs", tuple(runtime_specs))


# The attribute on our relfn2path wrapper that keeps the function it wraps.
# _remove_asset_lookup uses it to find the wrapper on the class and to put
# the wrapped function back.
_WRAPPED_RELFN2PATH = "_score_wrapped_relfn2path"

_Relfn2path = Callable[[BuildEnvironment, str, "str | None"], tuple[str, str]]


def _make_asset_lookup(original: _Relfn2path, table: Mapping[str, Path]) -> _Relfn2path:
    """Make a ``relfn2path`` that also finds a file when the file is an asset.

    Sphinx directives call ``relfn2path`` to find the file they use
    (``image``, ``literalinclude``, ``include`` and ``uml``, checked in the
    nested_bundles scenario). The wrapper first calls ``original``.
    If that file exists, the wrapper gives it: a file next to the page wins.
    Else the wrapper looks for the mounted path in ``table``.

    The wrapper gives the same two values as Sphinx: the path relative to
    ``srcdir`` and the absolute path. The attribute ``_WRAPPED_RELFN2PATH``
    keeps ``original``, so that _remove_asset_lookup can put it back.
    """

    @functools.wraps(original)
    def relfn2path(
        self: BuildEnvironment, filename: str, docname: str | None = None
    ) -> tuple[str, str]:
        rel_path, abs_path = original(self, filename, docname)
        if Path(abs_path).exists():
            return rel_path, abs_path
        # Why the mounted path: an asset is not next to the page on disk. Only
        # its mounted path is next to the mounted path of the page.
        mounted_path = posixpath.join(
            posixpath.dirname(docname or self.docname), filename
        )
        asset_path = find_asset(table, mounted_path)
        if asset_path is None or not asset_path.exists():
            return rel_path, abs_path
        return os.path.relpath(asset_path, self.srcdir), str(asset_path)

    setattr(relfn2path, _WRAPPED_RELFN2PATH, original)
    return relfn2path


def _remove_asset_lookup(app: Sphinx, exception: Exception | None) -> None:
    """Put the original ``relfn2path`` back on ``BuildEnvironment``.

    Runs on ``build-finished``. Sphinx sends this event after a good build
    and after a build that fails, so the wrapper never stays after a build.
    If the class does not have our wrapper, the handler does nothing.
    """
    wrapped = getattr(BuildEnvironment.relfn2path, _WRAPPED_RELFN2PATH, None)
    if wrapped is not None:
        _set_runtime_attribute(BuildEnvironment, "relfn2path", wrapped)


def _install_asset_lookup(
    app: Sphinx, env: BuildEnvironment, docnames: list[str]
) -> None:
    """Put the asset lookup on ``BuildEnvironment.relfn2path`` for this build.

    Runs on ``env-before-read-docs``. Sphinx sends this event one time for
    each build, before it reads a page. A build without assets does not get
    the wrapper. The handler first removes a wrapper that is still on the
    class, so the class never has two wrappers and never an old table.
    """
    _remove_asset_lookup(app, None)
    table: Mapping[str, Path] = getattr(app, "_score_asset_paths", {})
    if not table:
        return
    # Why on the class and not on ``env``: with parallel read, Sphinx pickles
    # the env in each worker. A function on the env object breaks this pickle.
    # The workers are forks, so they get the class with the wrapper.
    # sphinx-mounts uses the same pattern for its log filter: on at
    # ``env-before-read-docs``, off at ``build-finished``.
    _set_runtime_attribute(
        BuildEnvironment,
        "relfn2path",
        _make_asset_lookup(BuildEnvironment.relfn2path, table),
    )


def _asset_roots_by_bundle(
    assets: Sequence[AssetSpec], table: Mapping[str, Path]
) -> dict[str, tuple[Path, ...]]:
    """Give the resolved location of each asset, grouped by the owning bundle.

    A key is a bundle label, for example ``@@//nested_bundles:child``.
    A value has the locations of the assets that this bundle mounts itself.
    """
    roots: dict[str, list[Path]] = {}
    for asset in assets:
        location = table[asset.mount_at]
        # Why resolve: in the sandbox, an asset is a symlink into the workspace,
        # and the path check resolves each file before it compares.
        # A folder asset is a real folder in the sandbox, and only its files are
        # symlinks. So resolve it through one of its files (see _canonical_dir).
        root = _canonical_dir(location) if asset.is_directory else location.resolve()
        roots.setdefault(asset.bundle_label, []).append(root)
    return {label: tuple(locations) for label, locations in roots.items()}


# The file in the doctree folder with the output paths of the copied assets.
# Why the doctree folder: it is not part of the published site, and it stays
# between two interactive builds, like the output folder.
_COPIED_ASSETS_RECORD = "score_mounts_copied_assets.json"


def _prepare_asset_copies(app: Sphinx, env: BuildEnvironment) -> None:
    """Plan the copy of each asset into the HTML output and check it.

    Runs on ``env-updated``. Then Sphinx knows all pages, but has not written
    them. So a conflict stops the build before the long write phase.
    Builders that make no HTML site (for example the Needs build) get no plan.
    An HTML build without assets gets an empty plan.
    """
    _set_runtime_attribute(app, "_score_asset_copies", None)
    builder = app.builder
    if not isinstance(builder, StandaloneHTMLBuilder):
        return
    asset_paths: dict[str, Path] = getattr(app, "_score_asset_paths", {})
    copies = plan_asset_copies(asset_paths)
    outdir = Path(app.outdir)
    sphinx_pages = [
        Path(builder.get_outfilename(docname)).relative_to(outdir).as_posix()
        for docname in env.found_docs
    ]
    check_asset_conflicts(copies, sphinx_pages)
    _set_runtime_attribute(app, "_score_asset_copies", copies)
    _set_runtime_attribute(app, "_score_sphinx_pages", sphinx_pages)


def _copy_assets_to_html_output(app: Sphinx, exception: Exception | None) -> None:
    """Copy each planned asset to its mounted path in the HTML output.

    Runs on ``build-finished``, after Sphinx wrote the pages. The plan comes
    from _prepare_asset_copies. First the handler removes the copies of assets
    that the previous build had and this build does not have. A failed build
    gets no copy and no removal.
    """
    # Why: Sphinx copies only the files that ``image`` or ``download`` use. A
    # plain link to an asset (for example a Doxygen folder or a PDF) needs the
    # file at its mounted path in the site.
    copies: dict[str, Path] | None = getattr(app, "_score_asset_copies", None)
    if exception is not None or copies is None:
        return
    outdir = Path(app.outdir)
    record = Path(app.doctreedir) / _COPIED_ASSETS_RECORD
    removed = remove_stale_assets(
        read_copied_paths(record),
        copies,
        getattr(app, "_score_sphinx_pages", ()),
        outdir,
    )
    if removed:
        logger.info("score_mounts: removed %d old asset file(s)", removed)
    if copies:
        copied = copy_assets(copies, outdir)
        logger.info("score_mounts: copied %d of %d asset file(s)", copied, len(copies))
    write_copied_paths(record, copies)


def _allow_asset_roots(app: Sphinx, env: BuildEnvironment) -> None:
    """Let the sphinx-mounts path check accept the assets of a page's own bundle.

    sphinx-mounts checks each file that a mounted page uses. The file must be
    below one of the roots in ``env.project._doc_roots[docname]``. An asset
    is in a different folder, so the check would stop the build. This handler
    adds the assets of the page's own bundle to the roots of the page.
    The assets of other bundles stay outside, also the assets of a child
    bundle. Only the asset is added, not its folder, so a page still cannot
    use other files next to the asset.

    The bundle of each page comes from ``_set_document_bundles``. It runs on
    ``env-updated``, and Sphinx sends ``env-updated`` before
    ``env-check-consistency``.

    The handler uses private names of sphinx-mounts 0.2.0 (``_doc_roots``,
    ``DocRoot``). ``test_sphinx_mounts_still_checks_paths_with_doc_roots``
    fails when sphinx-mounts changes them.
    """
    manifest: MountsManifest | None = getattr(app, "_score_mounts_manifest", None)
    if manifest is None or not manifest.assets:
        return
    # Without mounts, sphinx-mounts keeps the Sphinx ``Project``. It has no
    # ``_doc_roots`` and no path check, so there is nothing to allow.
    doc_roots: dict[str, DocRoot] = getattr(env.project, "_doc_roots", {})
    if not doc_roots:
        return
    roots_by_bundle = _asset_roots_by_bundle(
        manifest.assets, getattr(app, "_score_asset_paths", {})
    )
    document_bundles = get_document_bundles(app)
    new_doc_roots: dict[str, DocRoot] = {}
    for docname, doc_root in doc_roots.items():
        bundle = document_bundles.get(docname)
        asset_roots = roots_by_bundle.get(bundle.label, ()) if bundle else ()
        # ``DocRoot`` is a NamedTuple, so make a new one with ``_replace``.
        new_doc_roots[docname] = doc_root._replace(roots=doc_root.roots + asset_roots)
    project = cast(_MountAwareProject, env.project)
    project._doc_roots = new_doc_roots  # pyright: ignore[reportPrivateUsage]


def setup(app: Sphinx) -> dict[str, object]:
    """Sphinx extension entry point: register the config value and the event
    handlers.

    ``mounts_manifest`` carries the Bazel-resolved manifest path. The
    ``config-inited`` handler is connected at priority 300 (< 400) so it runs
    before ``sphinx_mounts._on_load_toml`` and can turn off reading the mounts
    from ``ubproject.toml``.
    """
    app.add_config_value("mounts_manifest", default="", rebuild="env", types=(str,))
    app.connect("config-inited", _on_config_inited, priority=300)
    # Priority 400: run before the sphinx-mounts path check (default 500).
    app.connect("env-check-consistency", _allow_asset_roots, priority=400)
    # The asset lookup is on the class only during a build with assets.
    app.connect("env-before-read-docs", _install_asset_lookup)
    app.connect("build-finished", _remove_asset_lookup)
    # The document-to-bundle mapping is calculated after Sphinx has completed
    # discovery so it contains only documents that really entered the environment.
    app.connect("env-updated", _set_document_bundles, priority=500)
    app.connect("env-updated", _prepare_asset_copies)
    app.connect("build-finished", _copy_assets_to_html_output)
    return {
        "version": "0.1",
        "parallel_read_safe": True,
        "parallel_write_safe": True,
    }
