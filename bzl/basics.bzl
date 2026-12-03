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
        # Bundle provenance needs the declaring module even when the root
        # module's canonical labels omit its repository name.
        fail('docs() and docs_bundle() require a named Bazel module. Add module(name = "your_module") to MODULE.bazel.')
    return module_name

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
    """Keep all items for a same-repo child, else only the child repo's own items.

    Why: consumers mount each external module explicitly
    (docs/concepts/mounts/index.rst), so what a module mounted from a third
    module does not travel. Entries, source links and assets share this rule.
    """
    if parent_repo == child_repo:
        return items
    return [item for item in items if item.repository == child_repo]

def get_relative_path(target_repo, target_package, short_path):
    """Return ``(path below the target's package folder, None)`` or ``(None, reason)``.

    An asset lands at ``mount_at`` + this path, so the source tree shows where
    it ends up and two packages cannot collide. A file outside the package has
    no such place: the target of its own package belongs in ``bundles``.
    The check is folder-based: files of a subpackage are allowed (decided
    2026-12-03), their path stays unique.
    Returns the reason instead of failing so the caller can name the label.
    """
    target_repo_pre = "../" + target_repo + "/" if target_repo != "" else ""
    target_package_pre = target_package + "/" if target_package != "" else ""
    prefix = target_repo_pre + target_package_pre

    # External short_paths start with ``../<repo>/``; from a main-repo target
    # that means the file belongs to another repo.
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
    ]
    param = [join_path(prefix, "**/*." + ext) for ext in extensions]
    srcs = native.glob(param, allow_empty = True)
    return srcs
