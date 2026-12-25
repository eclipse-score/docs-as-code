---
name: tool-requirements
description: Use in docs-as-code when a change adds, removes or changes tool behavior, touches docs/internals/requirements/ or src/extensions/score_metamodel/metamodel.yaml, or when ticking the impact analysis of a pull request. Keeps tool requirements, process requirements, code and tests consistent.
---

# Tool requirements

docs-as-code is subject to tool qualification. Its tool requirements are the contract with the S-CORE process
and with every consuming repository, so they must match the code exactly.

## Where things are

- Tool requirements: `tool_req` Needs with IDs `tool_req__*` in `docs/internals/requirements/requirements.rst`.
  Important options:
  - `:satisfies:` the process requirements (`gd_req__*`, with `[version==N]`) the tool requirement derives from.
  - `:implemented:` `YES`, `PARTIAL` or `NO`.
  - `:parent_covered:` whether the tool requirement fully covers its process requirements; `NO: <reason>` otherwise.
  - `:version:` raise it when the meaning of the requirement changes.
- The tool verification report `docs/internals/requirements/tool_verification.rst` lists possible malfunctions.
  Each malfunction names the tool requirements it would break in `:violates:`
  and is assessed with `:safety_affected:` and `:detection_sufficient:`.
  The qualification report is built from these malfunctions and from the test links below;
  it does not read `:implemented:`.
- Process requirements come from the Bazel module `score_process_description`.
  To read them: `bazel build @score_process_description//:needs_json_file`,
  then open the file that `bazel cquery --output=files @score_process_description//:needs_json_file` prints.
- The metamodel `src/extensions/score_metamodel/metamodel.yaml` and the checks in
  `src/extensions/score_metamodel/checks/` implement most tool requirements.
- Code links to a tool requirement with a comment `# req-Id: tool_req__…` directly above the implementing code.
- Python tests link with `@add_test_properties(partially_verifies=[…])` or `fully_verifies=[…]`
  from `score_pytest.attribute_plugin`; `test_type`, `derivation_technique` and a docstring on the test are required too.
  See `docs/how-to/test_to_doc_links.rst`.
- File-based metamodel tests in `src/extensions/score_metamodel/tests/rst/` link with the options
  `:partially_verifies_list:` or `:fully_verifies_list:` of the `test_metadata` Need at the top of the file.
  See `src/extensions/docs/rst_filebased_testing.md`.
- Both kinds of tests may pin the version they verify: `tool_req__…[version==N]`.
- The qualification report shows full and partial links, whatever the test result.
  Its coverage check applies to tool requirements named in `:violates:` of a malfunction with
  `:safety_affected: YES` and `:detection_sufficient: NO`. Such a requirement counts as covered only with a passed
  `fully_verifies` test; `partially_verifies` tests are not enough.

## When behavior changes

1. Find the affected tool requirements: search for the behavior in `requirements.rst`,
   and for `req-Id:` comments and `verifies` lists in the changed files.
2. Decide per tool requirement:
   - The change fulfills it as written: update `:implemented:` if it moves to `YES` or `PARTIAL`.
   - The change alters what it promises: change the text, raise `:version:`, and check `:satisfies:` and `:parent_covered:`
     against the current process requirements.
     Then check every test that pins the old version with `[version==N]`: adapt the test if needed and raise the pin.
   - No tool requirement covers the new behavior, but a process requirement asks for it:
     add a tool requirement with `:satisfies:` to that process requirement.
   - No process requirement asks for the behavior, e.g. for bundles, mounts or the command-line tools:
     it needs no tool requirement. Do not force a `:satisfies:` link to an unrelated process requirement.
     Say in the impact analysis of the pull request that no tool requirement is affected.
   - The behavior is removed, but a process requirement still asks for it: keep the tool requirement
     and set `:implemented:` to `PARTIAL` or `NO`, so the gap stays documented.
     Reassess the malfunctions in `tool_verification.rst` that name it in `:violates:`.
   - The behavior is removed because nothing asks for it any more: set `:status: invalid`.
     This does not remove it from the qualification report:
     reassess every malfunction in `tool_verification.rst` that names it in `:violates:`.
   - In both removal cases, remove the `req-Id:` and `verifies` references to it from code and tests that no longer implement or verify it.
3. Keep the `req-Id:` comments and test links in sync with the code that actually implements and verifies the requirement.
4. Run the unit tests, then build the docs with `bazel run //:docs`.
   Links to unknown Needs, metamodel violations and test links to an outdated version fail the build.
   The build only sees the links of tests that have a result, so without a test run it misses outdated ones.

## Review

The AI review must check every claim in a requirement against the current code, also where the code did not change.
How to run it: skill `docs-as-code-pull-request`, section "AI review".
