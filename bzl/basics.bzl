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
def require_bazel_module_name():
    """Read the declaring module name while expanding a documentation macro."""
    module_name = native.module_name()
    if not module_name:
        # Why a separate message: a repository from use_repo_rule or a module
        # extension has no MODULE.bazel, so the user cannot add a name there.
        repo_name = native.repo_name()
        if repo_name:
            fail(("docs() cannot get a Bazel module name in repository %r. " +
                  "Use docs_bundle() there, and mount it from docs() in a named module.") % repo_name)

        # Bundle provenance needs the declaring module even when the root
        # module's canonical labels omit its repository name.
        fail('docs() requires a named Bazel module. Add module(name = "your_module") to MODULE.bazel.')
    return module_name

def bundle_provenance_name():
    """Return the name that identifies the origin of a documentation bundle.

    This is the module name. In a repository from ``use_repo_rule`` or from a
    module extension, it is the canonical repository name, for example
    ``+_repo_rules+external_spec``.
    """

    # Why the canonical repository name: Bazel gives no module name in such a
    # repository. The canonical name is unique, and split_external_path()
    # gives the same name for source links from that repository.
    return native.module_name() or native.repo_name()

def join_path(prefix, rest):
    """
    Compose two docname segments with `/`. No trailing `/` is preserved.

    When a segment is ``None``, it contributes no path text; the remaining
    segment is normalized in the same way.

    Args:
      prefix: Leading docname segment, possibly empty or ``None``.
      rest: Trailing docname segment, possibly empty or ``None``.

    Returns:
      The combined docname.
    """
    if prefix == None and rest == None:
        fail("join_path requires at least one non-None segment")

    rest = "" if rest == None else rest.rstrip("/")
    prefix = "" if prefix == None else prefix.rstrip("/")

    if not prefix or prefix == ".":
        return rest
    if not rest or rest == ".":
        return prefix

    return prefix + "/" + rest

def dirname(path):
    idx = path.rfind("/")
    return "" if idx < 0 else path[:idx]

def visible_through(parent_repo, child_repo, items):
    """Give the items of a child bundle that its parent bundle gets.

    A child from the same repo gives all its items. A child from another repo
    gives only the items of that repo.
    Entries, source links and assets use this same rule.
    """
    if parent_repo == child_repo:
        return items

    # Why: a consumer mounts each external module itself
    # (docs/concepts/mounts/index.rst). So the items that a module mounted from
    # a third module do not go to the parent.
    return [item for item in items if item.repository == child_repo]

def get_relative_path(target_repo, target_package, short_path):
    """Give the path of a file below the package folder of its target.

    Returns ``(path, None)``, or ``(None, reason)`` when the file is not below
    the package folder.
    The check uses folders, not packages. A file of a subpackage is accepted,
    because its path is also unique.
    The function gives the reason and does not fail, so that the caller can
    show the label in the error.
    """

    # Why: an asset goes to ``mount_at`` + this path. So the source tree shows
    # the mounted path of each asset, and the assets of two packages cannot
    # have the same path. A file outside the package folder has no such path:
    # put the target of its own package in ``bundles``.
    target_repo_pre = "../" + target_repo + "/" if target_repo != "" else ""
    target_package_pre = target_package + "/" if target_package != "" else ""
    prefix = target_repo_pre + target_package_pre

    # The short_path of an external file starts with ``../<repo>/``. For a
    # target of the main repo, such a file comes from another repo.
    if target_repo == "":
        if short_path.startswith("../"):
            return (None, "File can not be from another repo")
    if short_path.startswith(prefix):
        return short_path.removeprefix(prefix), None
    else:
        return (None, "file outside the package")

def glob_doc_sources(prefix):
    """Return glob patterns for documentation sources below ``prefix``."""
    extensions = [
        "png",
        "svg",
        "md",
        "rst",
        "html",
        "css",
        "puml",
        "need",
        "yaml",
        "json",
        "csv",
        "inc",
        "pdf",
    ]
    param = [join_path(prefix, "**/*." + ext) for ext in extensions]
    srcs = native.glob(param, allow_empty = True)
    return srcs
