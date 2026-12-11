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
import importlib
import pkgutil
from collections.abc import Callable
from pathlib import Path

from score_cross_module_compatibility import get_reporter
from sphinx.application import Sphinx
from sphinx_needs import logging
from sphinx_needs.config import NeedType
from sphinx_needs.data import SphinxNeedsData
from sphinx_needs.need_item import NeedItem
from sphinx_needs.views import NeedsView

from src.extensions.score_metamodel.bundle_metadata import apply_bundle_metadata
from src.extensions.score_metamodel.external_needs import connect_external_needs
from src.extensions.score_metamodel.log import CheckLogger

# Import and re-export some types and functions for easier access
from src.extensions.score_metamodel.metamodel_types import (
    ProhibitedWordCheck as ProhibitedWordCheck,
    ScoreNeedType as ScoreNeedType,
)
from src.extensions.score_metamodel.yaml_parser import (
    default_options as default_options,
    load_metamodel_data as load_metamodel_data,
    validate_mandatory_regexes as validate_mandatory_regexes,
)
from src.helper_lib import Environment, config_setdefault

logger = logging.get_logger(__name__)
env = Environment()
GITHUB_TRACKING_LINK_REGEX = (
    r"(?P<url>https://github\.com/eclipse-score/"
    r"(?P<repo>[^/]+)/(?:issues|pull)/(?P<number>\d+))"
)

local_check_function = Callable[[Sphinx, NeedItem, CheckLogger], None]
graph_check_function = Callable[[Sphinx, NeedsView, CheckLogger], None]

local_checks: list[local_check_function] = []
graph_checks: list[graph_check_function] = []


def parse_checks_filter(filter: str) -> list[str]:
    """
    Parses a comma-separated list of check names.
    Returns all names after trimming spaces and ensures
    each exists in local_checks or graph_checks.
    """
    if not filter:
        return []
    checks = [check.strip() for check in filter.split(",")]

    # Validate all checks exist in either local_checks or graph_checks
    all_check_names = {c.__name__ for c in local_checks} | {
        c.__name__ for c in graph_checks
    }
    for check in checks:
        assert check in all_check_names, (
            f"Check: '{check}' is not one of the defined local or graph checks: "
            + ", ".join(all_check_names)
        )

    return checks


def discover_checks():
    """
    Dynamically import all checks.
    They will self-register with the decorators below.
    """

    package_name = ".checks"  # load ./checks/*.py
    package = importlib.import_module(package_name, __package__)
    for _, module_name, _ in pkgutil.iter_modules(package.__path__):
        logger.debug(f"Importing check module: {module_name}")
        importlib.import_module(f"{package_name}.{module_name}", __package__)


def local_check(func: local_check_function):
    """Use this decorator to mark a function as a local check."""
    logger.debug(f"new local_check: {func}")
    local_checks.append(func)
    return func


def graph_check(func: graph_check_function):
    """Use this decorator to mark a function as a graph check."""
    logger.debug(f"new graph_check: {func}")
    graph_checks.append(func)
    return func


def _location_prefix(srcdir: str | Path) -> str:
    """Path prefix for the file locations reported by checks.

    Inside a Bazel runfiles tree the srcdir is somewhere below bazel-out, so
    locations are reported relative to the srcdir itself (no prefix).
    Otherwise they are relative to the workspace root (or cwd), so editors and
    terminals can resolve them.
    """
    if env.optional_path("RUNFILES_DIR") or env.optional_path("RUNFILES_MANIFEST_FILE"):
        return ""
    ws_root = env.optional_path("BUILD_WORKSPACE_DIRECTORY")
    cwd_or_ws_root = ws_root if ws_root else Path.cwd()
    return str(Path(srcdir).relative_to(cwd_or_ws_root))


def _run_checks(app: Sphinx) -> None:
    # Link checks use the target type's SCORE rules, so resolve the names in
    # mandatory_links_str and optional_links_str to the corresponding type objects.
    # Do this at write-started, after Sphinx has compared the build configuration
    # for incremental rebuilds. Types can reference each other, so resolving them
    # during configuration would put cycles in the values Sphinx compares.
    postprocess_need_links(app.config.score_need_types)

    # Filter out external needs, as checks are only intended to be run
    # on internal needs.
    # Needs with status `invalid` are not filtered here: graph checks must still
    # see them as link targets. CheckLogger drops all findings for them.
    needs_all_needs = SphinxNeedsData(app.env).get_needs_view()

    logger.debug(f"Running checks for {len(needs_all_needs)} needs")

    log = CheckLogger(logger, _location_prefix(app.srcdir), get_reporter(app))

    checks_filter = parse_checks_filter(app.config.score_metamodel_checks)

    for directive, option, pattern in validate_mandatory_regexes(
        app.config.score_need_types
    ):
        log.warning(
            f"metamodel: `{directive}` mandatory option `{option}` "
            f"has regex `{pattern}` that matches the empty string; "
            f"mandatory options must not accept empty values.",
            location="metamodel.yaml",
        )

    def is_check_enabled(check: local_check_function | graph_check_function):
        return not checks_filter or check.__name__ in checks_filter

    enabled_local_checks = [c for c in local_checks if is_check_enabled(c)]

    needs_local_needs = needs_all_needs.filter_is_external(False)
    # Need-Local checks: checks which can be checked file-local, without a
    # graph of other needs.
    for need in needs_local_needs.values():
        for check in enabled_local_checks:
            logger.debug(f"Running local check {check} for need {need['id']}")
            check(app, need, log)

    # External needs: run a focused, info-only check on optional_links patterns
    # so that optional link issues from imported needs are visible but do not
    # fail builds with -W.
    # _check_external_optional_link_patterns(app, log)

    # Graph-Based checks: These warnings require a graph of all other needs to
    # be checked.

    for check in [c for c in graph_checks if is_check_enabled(c)]:
        logger.debug(f"Running graph check {check} for all needs")
        check(app, needs_all_needs, log)

    if log.warnings:
        logger.warning(
            f"{log.warnings} needs have issues. See the log for more information."
        )

    if log.infos:
        log.flush_new_checks()
        logger.info(
            f"\nThe {log.infos} warnings above are non fatal for now. "
            "They will become fatal in the future. "
            "Please fix them as soon as possible.\n"
        )

    if log.errors:
        logger.error(f"{log.errors} needs have issues reported as errors.")
        # `logger.error` alone does not fail the build in Sphinx,
        # so mark the build as failed explicitly.
        app.statuscode = 1


def _resolve_linkable_types(
    link_name: str,
    link_value: str,
    current_need_type: ScoreNeedType,
    needs_types: dict[str, ScoreNeedType],
) -> list[ScoreNeedType]:
    # Anything is allowed if the value is "ANY". This allows to bypass the link type validation for specific links.
    if link_value == "ANY":
        return list(needs_types.values())

    link_values = [v.strip() for v in link_value.split(",")]
    linkable_types: list[ScoreNeedType] = []
    for v in link_values:
        target_need_type = needs_types.get(v)
        if target_need_type is None:
            logger.error(
                f"In metamodel.yaml: {current_need_type['directive']}, "
                f"link '{link_name}' references unknown type '{v}'."
            )
        else:
            linkable_types.append(target_need_type)
    return linkable_types


def postprocess_need_links(needs_types_list: list[ScoreNeedType]):
    """Convert link option strings into lists of target need types.

    Parses comma-separated list of type names which are resolved to the corresponding
    ScoreNeedTypes.
    """
    # "mandatory_links_str" is used to keep only metamodel sourced types. That key is so
    # specific, that noone but our metamodel should be using it.
    all_need_types = {
        nt["directive"]: nt for nt in needs_types_list if "mandatory_links_str" in nt
    }

    for need_type in all_need_types.values():
        need_type["mandatory_links"] = {
            link_name: _resolve_linkable_types(
                link_name, link_value, need_type, all_need_types
            )
            for link_name, link_value in need_type["mandatory_links_str"].items()
        }

        need_type["optional_links"] = {
            link_name: _resolve_linkable_types(
                link_name, link_value, need_type, all_need_types
            )
            for link_name, link_value in need_type["optional_links_str"].items()
        }


def _clear_needs_defaults(app: Sphinx):
    """Clear default need types, links and fields provided by sphinx-needs.

    This ensures that only the need types defined in our metamodel are used,
    and prevents issues where the defaults get merged with our types and cause
    unexpected behavior.
    """
    default_directives = {"need", "req", "spec", "impl", "test"}
    existing_directives = {nt["directive"] for nt in app.config.needs_types}
    if existing_directives == default_directives:
        app.config.needs_types.clear()
        logger.info("Cleared default Sphinx-Needs types: %s", default_directives)
    else:
        logger.info(
            f"Expected default need types {default_directives} not found. "
            "Not clearing needs_types to avoid accidentally removing custom types. "
            f"Existing directives: {existing_directives}"
        )


def register_score_need_types(app: Sphinx, need_types: list[ScoreNeedType]) -> None:
    """Register metamodel types during extension setup."""
    # SCORE checks use the full definitions, including option patterns and valid
    # link targets. Keep them in a config value so Sphinx can track rule changes.
    app.config.score_need_types = [*app.config.score_need_types, *need_types]

    # Sphinx-Needs registers directives and validates the keys in needs_types.
    # Give it a separate dict with the directive and presentation fields from
    # the SCORE metamodel. The checks can enrich their own definitions later.
    for need_type in need_types:
        sphinx_type: NeedType = {
            "directive": need_type["directive"],
            "title": need_type["title"],
            "prefix": need_type["prefix"],
        }
        if "color" in need_type:
            sphinx_type["color"] = need_type["color"]
        if "style" in need_type:
            sphinx_type["style"] = need_type["style"]
        app.config.needs_types.append(sphinx_type)


def setup(app: Sphinx) -> dict[str, str | bool]:
    # SCORE rules affect validation of existing Needs, so changes to the rules
    # must invalidate the Sphinx environment on incremental builds.
    app.add_config_value("score_need_types", [], rebuild="env", types=list)
    app.add_config_value("external_needs_source", "", rebuild="env")
    app.add_config_value(
        "runfiles_dir",
        "",
        rebuild="env",
        types=str,
        description="Bazel runfiles root supplied by the documentation CLI.",
    )
    app.add_config_value("score_metamodel_yaml", "", rebuild="env")
    app.add_config_value("required_in_id", [], rebuild="env")
    app.add_config_value("score_bundle_needs_export", False, rebuild="env")
    config_setdefault(app.config, "needs_id_required", True)
    config_setdefault(app.config, "needs_id_regex", "^[A-Za-z0-9_-]{6,}")

    # load metamodel.yaml via ruamel.yaml
    raw_metamodel_path = app.config.score_metamodel_yaml
    override_path = Path(raw_metamodel_path) if raw_metamodel_path else None
    metamodel = load_metamodel_data(override_path)

    _clear_needs_defaults(app)
    register_score_need_types(app, metamodel.needs_types)
    app.config.needs_links.update(metamodel.needs_links)
    app.config.needs_fields.update(metamodel.needs_fields)
    # Sphinx-Needs validates every string-link option against the active
    # metamodel. A consumer may intentionally provide a smaller metamodel than
    # SCORE's default one, so only configure the linker for fields that exist
    # in this build.
    configured_fields = set(app.config.needs_fields)
    configured_fields.update(app.config.needs_extra_options)
    github_issue_options = [
        field
        for field in ("mitigation_issue", "tracking")
        if field in configured_fields
    ]
    if github_issue_options:
        app.config.needs_string_links.setdefault(
            "github_issue_linker",
            {
                "regex": GITHUB_TRACKING_LINK_REGEX,
                "link_url": "{{url}}",
                "link_name": "{{repo}}#{{number}}",
                "options": github_issue_options,
            },
        )
    app.config.graph_checks = metamodel.needs_graph_check
    app.config.prohibited_words_checks = metamodel.prohibited_words_checks

    # app.config.stop_words = metamodel["stop_words"]
    # app.config.weak_words = metamodel["weak_words"]
    # Ensure that 'needs.json' is always build.
    config_setdefault(app.config, "needs_build_json", True)
    config_setdefault(app.config, "needs_reproducible_json", True)
    config_setdefault(app.config, "needs_json_remove_defaults", True)

    # Populate external Needs before Sphinx-Needs locks its configuration.
    _ = app.connect("config-inited", connect_external_needs, priority=425)

    discover_checks()

    app.add_config_value(
        "score_metamodel_checks",
        "",
        rebuild="env",
        description=(
            "Comma separated list of enabled checks. When empty, all checks are enabled"
        ),
    )

    _ = app.connect("write-started", lambda app, _builder: _run_checks(app))
    # The template extension may purge and reread report pages at priority 600.
    # Matching after that pass makes the final Need collection authoritative.
    _ = app.connect("env-updated", apply_bundle_metadata, priority=650)

    return {
        "version": "0.1",
        "parallel_read_safe": True,
        "parallel_write_safe": True,
    }
