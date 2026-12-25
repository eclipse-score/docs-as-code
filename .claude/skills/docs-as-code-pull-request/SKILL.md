---
name: docs-as-code-pull-request
description: Use before opening a pull request in docs-as-code, before marking it ready for review, and when writing or editing its title or description. Covers the mandatory AI review, the description format inside the PR template and the impact analysis.
---

# Pull requests

## 1. AI review

Run at least one AI review of the whole branch diff before the pull request is marked ready for review.
If your tool can review a local branch, do it before opening the pull request.
Review again after later changes.
The diff is against the branch the pull request targets: `main`, or the branch below in a stack.
Fetch it and compare against the remote branch `<remote>/<base>`, not a local copy that may be stale.
`<remote>` is the git remote that points to `eclipse-score/docs-as-code`; `git remote -v` shows its name.
Any tool is fine; use its own review feature instead of a hand-written review prompt:

- Claude Code: `/code-review` with the effort level that fits your model.
  Check in its output which commits it reviewed; once the pull request exists, pass its number as target.
  For requirements or docs that make claims about the code, add `--include-pre-existing`:
  such claims fail exactly where the existing code already differs, and the default filter drops those findings.
- Codex: `codex review --base <remote>/<base>`.
- GitHub Copilot: request Copilot as reviewer once the draft pull request exists.

Fix findings that are in scope and real, then review again.
For findings you do not fix, answer in the review thread or under `Notes for reviewers` why not.

## 2. Title

Same format as commit titles, see `AGENTS.md`.
Describe the effect for the user of docs-as-code, not the mechanism.

## 3. Description

Keep the sections of `.github/pull_request_template.md`. The text goes under `📌 Description`.

Write for a reviewer who has not followed the work. The description must still make sense in a year.
At most 15 lines. Length follows how hard the change is to explain, not the size of the diff.

- If one sentence says what changes and why, write that sentence and stop.
- Otherwise use `**Why:**` and `**What:**`.

**Why**: the problem and its consequence in 2–4 sentences, plus `Closes #123` / `Refs #123`.
Write it from the side of someone who uses docs-as-code: what they see, get wrong or cannot do.
No mechanism; someone who never read the code must understand every sentence.
If the problem is abstract, lead with a minimal example: input → expected → actual.

**What**: the behavior change as a few bullets. The approach only if it is not obvious. Name trade-offs.

**Behavior with several cases** (options, input handling, CI triggers):
one sentence on the effect, then a table `Case | Before | After`, one row per case a reviewer would ask about.
Include unchanged cases that mark the boundary, and cases that get worse.

**Breaking changes** for consuming repositories: say so in the first line and name the migration.
See `docs/internals/breaking_changes.rst`.

**Notes for reviewers** (optional): only what the diff does not show, e.g. release order or settings.

**Visible changes** in generated documentation: add a screenshot or a before/after.

**Leave out**: file lists, helper names, call order, the path to the solution, discarded approaches, "tests pass".

## 4. Impact analysis and checklist

Tick a box only after checking it:

- "covered by existing tool requirements": you looked up the affected tool requirements
  (skill `tool-requirements`) and the change matches them as they are on the base branch.
- "created a ticket for new tool qualification": tick it instead of the first box when the pull request
  adds or changes tool requirements, and link the ticket.
- "does not violate any design decisions": you checked `docs/internals/decisions/`.
- Leave a box unticked when it does not apply, and say why in one line.
