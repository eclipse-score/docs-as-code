<!-- ----------------------------------------------------------------------------
  Copyright (c) 2026 Contributors to the Eclipse Foundation

  See the NOTICE file(s) distributed with this work for additional
  information regarding copyright ownership.

  This program and the accompanying materials are made available under the
  terms of the Apache License Version 2.0 which is available at
  https://www.apache.org/licenses/LICENSE-2.0

  SPDX-License-Identifier: Apache-2.0
----------------------------------------------------------------------------- -->

# Instructions for coding agents

Rules for every change in this repository, written with or without AI.
Claude Code reads this file through the `CLAUDE.md` symlink.
GitHub Copilot, including Copilot code review, and Codex read it directly.

## Repository

docs-as-code is the Sphinx and sphinx-needs tooling of Eclipse S-CORE.
Other S-CORE repositories consume it as a Bazel module,
so a change here can break their documentation builds.

- `docs.bzl`: the public Bazel macros `docs()` and `docs_bundle()`.
- `src/extensions/`: the Sphinx extensions. `score_metamodel/metamodel.yaml` defines the Need types and their checks.
- `src/helper_lib/`, `src/docs_cli/`: shared Python helpers and the command-line tools.
- `src/tests/end_to_end/`: pytest suite that runs real Bazel builds against the separate Bazel module in `src/tests/end_to_end/scenarios/`.
- `docs/`: the documentation of this repository, split into `concepts/`, `how-to/`, `reference/` and `internals/`.
  `internals/requirements/` holds the tool requirements, `internals/decisions/` the decision records.

| Task | Command |
|---|---|
| Python environment for IDE and tests | `bazel run //:ide_support` |
| Unit tests | `bazel test --lockfile_mode=error //... --build_tests_only` |
| End-to-end tests | `.venv_docs/bin/python -m pytest -vv src/tests/end_to_end` |
| Lint, format, type check, copyright headers | `uvx pre-commit run --all-files` |
| Build this repository's docs | `bazel run //:docs` |

Which test layer fits which change: `docs/internals/testing.rst`.

## Engineering

- Fix the root cause, not the symptom.
- Replace completely: no compatibility layer without a consumer that needs it,
  no old and new implementation side by side, no code kept "for reference".
  Breaking a consumer follows `docs/internals/breaking_changes.rst`.
  A new or stricter metamodel check is a breaking change too.
- Stay in scope. Do not reformat, rename or restructure code the task does not touch.
- Before calling a change done, update the affected docs, tool requirements and tests,
  and delete what became dead: code, comments, docs, test fixtures.

## Code

These rules and the ones for comments and tests apply to new and changed code.
Existing code that differs is not a reason to touch it.

- Python: every function and class gets a short docstring that says what it is for.
  No `Args:` / `Returns:` / `Raises:` sections that repeat the type hints.
- Use `Enum` / `StrEnum` instead of magic strings and numbers.
- When a function selects between several results, write an `if` / `elif` / `else` chain with a final `else`.
  Guard clauses at the start are fine.
- No module-level mutable state; pass dependencies explicitly. Constants are fine.
- Do not catch exceptions you cannot handle, and do not add fallbacks for cases that cannot happen.
- Bazel: comment macros and rules extensively, for a reader who knows Python but not Starlark.

## Comments and docs

- Comments explain why, docstrings explain what, both for a reader who does not know the design.
- Write top-down: first what the thing is and how it relates to its surroundings,
  then what follows from that, and only then the reason for a specific line.
  Start with the subject by name, not with a detail the reader cannot place yet.
  - ❌ "Its published path has two parts, and only `component` knows the second one, so …"
  - ✅ "`nested_component` is mounted by `component`, and `component` is mounted by the project.
    So its pages are published at …"
- Do not repeat in English what the code already says. Explain why it is there and what breaks without it.
- Explain values that are odd on purpose, e.g. a mount path that differs from the folder name so that a test can fail.
- Comments and docs describe the code as it is now.
  Never describe the change: no "now", "new", "no longer", "previously", "changed to".
  That belongs in the commit message and the pull request.
- Write short, concrete sentences. No filler, no marketing words, no summaries of what was just said.
- Do not create summary, notes or report files that nobody asked for.

## Tests

- A test says why its case matters: who would notice the error, and how.
- Comment an assertion only if its reason is not obvious,
  e.g. when it only proves that the scenario is set up correctly.
- Test data explains itself: a Need, link or fixture says in its own text what it is there for.

## Terminology

| Write | Meaning |
|---|---|
| Need, Needs | an item managed by sphinx-needs, e.g. a requirement or an architecture element |
| tool requirement | a `tool_req__*` Need in `docs/internals/requirements/` |
| bundle | documentation pages that a project or another bundle can mount. Declared with `docs_bundle()`; every `docs()` project also provides itself as the bundle `:docs_bundle` |
| mount | a bundle placed at a path (`mount_at`) in the documentation tree of a project or of another bundle |

## Commits and pull requests

- Commit titles follow Conventional Commits, e.g. `fix: …` or `fix(templates): …`.
  The scope is optional. Use one that already occurs in `git log`, do not invent one.
  Breaking changes are marked with `!`, e.g. `feat!: …`.
  The title describes the effect, not the mechanism.
- One concern per pull request.

## Skills

Task-specific instructions live in `.claude/skills/<name>/SKILL.md`.
Claude Code and GitHub Copilot load them from there.
Codex does not search this folder. If your tool does not offer these skills,
read the matching file yourself before you start such a task.

- `docs-as-code-pull-request`: before opening a pull request or marking it ready for review.
- `self-review`: before committing, review the own diff for typical AI mistakes.
- `tool-requirements`: when a change adds, removes or changes behavior covered by a tool requirement.
