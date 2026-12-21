---
name: self-review
description: Use before committing in docs-as-code and when reviewing a pull request. A checklist of mistakes that AI-written code, comments, tests and docs typically contain, with what to do instead.
---

# Self-review

Read the full diff against the fetched base branch (`git diff upstream/<base>...HEAD` plus uncommitted changes) as a reviewer would.
In a stack, the base is the branch below, not `main`.
Fix every hit before committing. When reviewing someone else's pull request, report the hits as review comments.

## Scope

- [ ] Every changed line is needed for the task. Revert reformatting, renames and "improvements" next to it.
- [ ] No new file that nobody asked for: no `SUMMARY.md`, `NOTES.md`, `CHANGES.md`, example scripts or scratch files.
- [ ] Dead code is removed, not commented out. Unused parameters, imports, fixtures and helpers are gone.

## Code

- [ ] No `try` / `except` that only logs, re-raises with less information, or returns a default nobody checks.
- [ ] No fallback or default for a case that cannot happen. If it cannot happen, let it fail loudly.
- [ ] No compatibility shim, alias or old/new switch unless a consuming repository needs it now.
- [ ] No abstraction with a single user: no base class, registry, factory or config option "for later".
- [ ] No duplicate of an existing helper. Search `src/helper_lib/` and the extension's own modules first.
- [ ] Names say what a thing is in this domain (Need, bundle, mount, tool requirement), not `data`, `info`, `handler`, `manager`.

## Comments and docstrings

- [ ] No comment narrates the change: "now", "new", "no longer", "previously", "changed to", "updated", "fixed".
- [ ] No comment repeats the code (`# increment counter`, `# return the result`).
- [ ] No `Args:` / `Returns:` / `Raises:` sections that repeat type hints.
- [ ] Every non-obvious decision has a comment that says why.

## Tests

- [ ] The test fails without the change. Check it by reverting the fix locally.
- [ ] It tests behavior through the public entry point, not private helpers or mocks of the code under test.
- [ ] Given / When / Then is visible; one behavior per test; the name says what is expected.
- [ ] Updated expected outputs under `_expected/` are reviewed line by line, not accepted blindly.
- [ ] No test was added only to have one. Each test must increase confidence.

## Docs, commit message and pull request

- [ ] Docs describe the current state for a user, not the history of the change.
- [ ] Every claim about behavior matches the code. Check names, defaults and error messages against the source.
- [ ] No filler: "comprehensive", "robust", "seamless", "leverage", "ensure that", "it is important to note".
- [ ] The commit message and pull request say why, not only what. See skill `docs-as-code-pull-request`.
