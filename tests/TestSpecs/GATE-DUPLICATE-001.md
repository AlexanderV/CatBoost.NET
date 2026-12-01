# Test Specification: GATE-DUPLICATE-001

- **ID:** GATE-DUPLICATE-001
- **Title:** check_duplicates.py: no copy-pasted block under src/
- **Status:** Red (tests committed and failing)
- **Last updated:** 2026-12-01

## 1. Sources

Every test derives from a requirement of the specification or from upstream code or tests.
Literature and documentation are not evidence for expected values.

| # | Kind | Reference |
|---|------|-----------|
| S1 | requirement | _bmad-output/epic-s0-reference-and-gates/tickets/story-a-solution-builds-and-tests-with-strict-gates.md, requirement 4 |
| S2 | requirement | story-a-solution-builds-and-tests-with-strict-gates-plan.md, I/O & Edge-Case Matrix, rows 'Duplicate', 'Generics', 'No data'; owner decision on jscpd 5.4.3, 50 tokens and 5 lines (2026-12-01) |
| S3 | requirement | architecture spine, AD-3 |
| S4 | requirement | tests/Gates/README.md, check_duplicates.py |
| - | C++ source | none: the unit is a repository gate, not a port of upstream code |
| - | upstream test | none |

## 2. Behaviour under test

| Member | Type | Behaviour | Source |
|--------|------|-----------|--------|
| check_duplicates.py | script | exit 0 and `check_duplicates: ok` without clones | S4 |
| check_duplicates.py | script | exit 1, one `duplicate:` line per clone with both places | S2, S4 |
| check_duplicates.py | script | exit 2 and `error:` when there is nothing to check or no tool | S2, S4 |

Corner cases and upstream quirks (reproduced as they are):

- Line ranges are those jscpd 5.4.3 reports for these fixtures: the block with the signature tail and closing braces.
- bin/ and obj/ are excluded; other directories are checked even if git ignores them.
- jscpd comes only from node_modules beside the script.
- Fixtures keep a margin from the threshold.
- Comments are not compared, and no text inside a source file (including the tool's own ignore comments) or configuration file of the repository switches the check off (S2: any clone in src/ fails).

## 3. Expected values

Not applicable: the unit computes no model values, so there are no reference fixtures. Expected exit
codes, rule IDs and messages come from the sources above.

| Fixture or upstream test | Case description | Used by |
|--------------------------|------------------|---------|
| not applicable | | |

## 4. Test cases

| ID | Test name | Technique | Input | Expected outcome | Source |
|----|-----------|-----------|-------|------------------|--------|
| T1 | `test_unmodified_copy_passes` | gate self-test | unmodified copy | exit 0, ok | S2 |
| T2 | `test_default_root_is_the_repository_of_the_script` | gate self-test | no `--root` | exit 0, ok | S4 |
| T3 | `test_block_in_two_files_fails_with_both_places` | gate self-test | block in 2 files | exit 1, both places | S2 |
| T4 | `test_block_repeated_in_one_file_fails_with_both_places` | gate self-test | block twice in a file | exit 1, both places | S4 |
| T5 | `test_every_clone_is_reported` | gate self-test | 2 independent clones | 2 lines | S4 |
| T6 | `test_directory_ignored_by_git_is_still_checked` | gate self-test | Release/ and .gitignore | exit 1 | S4 |
| T7 | `test_bin_and_obj_are_not_checked` | gate self-test | copies in bin/, obj/ | exit 0 | S4 |
| T8 | `test_code_outside_src_is_not_checked` | gate self-test | copies in tests/ | exit 0 | S4 |
| T9 | `test_renamed_copy_is_not_searched` | gate self-test | renamed copy | exit 0 | S2 |
| T10 | `test_short_block_is_below_the_token_threshold` | gate self-test | short method | exit 0 | S2 |
| T11 | `test_long_block_of_few_tokens_is_below_the_token_threshold` | gate self-test | 14 lines, about 26 tokens | exit 0 | S2 |
| T12 | `test_dense_block_of_two_lines_is_below_the_line_threshold` | gate self-test | about 100 tokens, 2 lines | exit 0 | S2 |
| T13 | `test_generic_method_with_several_instantiations_passes` | gate self-test | generic method, 3 instantiations | exit 0 | S2, S3 |
| T14 | `test_check_writes_nothing_into_the_root` | gate self-test | clone present | exit 1, tree unchanged | S4 |
| T15 | `test_missing_src_fails` | gate self-test | no src/ | exit 2, `src` | S2 |
| T16 | `test_src_without_sources_fails` | gate self-test | only obj/ sources | exit 2, `src` | S4 |
| T17 | `test_missing_tool_fails` | gate self-test | script without node_modules | exit 2, `jscpd` | S2 |
| T18 | `test_tool_from_the_path_is_not_used` | gate self-test | fake jscpd on PATH | exit 2 | S4 |
| T19 | `test_tool_from_the_checked_root_is_not_used` | gate self-test | node_modules only in --root | exit 2 | S4 |
| T20 | `test_failing_tool_fails_the_check` | gate self-test | jscpd exits 70 | exit 2, `jscpd` | S4 |
| T21 | `test_ignore_markers_of_the_tool_do_not_hide_a_copy` | gate self-test | copies wrapped in `// jscpd:ignore-start` and `ignore-end` | exit 1, both places | S2, S4 |
| T22 | `test_differing_comments_do_not_hide_a_copy` | gate self-test | own comment on every statement | exit 1, both places | S4 |
| T23 | `test_shared_comment_header_is_not_a_clone` | gate self-test | 15 identical comment lines, different code | exit 0 | S4 |
| T24 | `test_clone_in_a_file_larger_than_one_megabyte_is_found` | gate self-test | one file above 1 MB | exit 1, both places | S4 |
| T25 | `test_configuration_cannot_hide_a_copy` | gate self-test | hiding `.jscpd.json` in root, src/, tests/Gates/ | exit 1, both places | S4 |
| T26 | `test_configuration_cannot_tighten_the_threshold` | gate self-test | `minTokens` 1 in `.jscpd.json` | exit 0 | S2, S4 |

## 5. Invariants

| ID | Invariant | Tested by | Source |
|----|-----------|-----------|--------|
| INV-1 | A violation line is the only content of stderr | `assert_clones` | S4 |

## 6. Existing tests

Search before writing; do not duplicate.

| Existing test | Covers | Action |
|---------------|--------|--------|
| none | the repository had no tests of this unit (the Python tests under reference/ cover the reference only) | new |

## 7. Red run

Tests were added on top of commit 12dc329 (skeleton and contract, no gates). After `npm ci --prefix tests/Gates`: `python3 -m unittest test_check_duplicates` in tests/Gates.

All 20 cases fail because the stub returns exit code 3 with `error: check_duplicates is not implemented`
(expected 0, 1 or 2).

Post-implementation review (AD-18 step 6), 2026-12-01, T21-T26 added on top of commit ca96cba and run
against the implementation, which the test session did not read:

- T21 **red**: exit 0 and `check_duplicates: ok` (expected 1); the ignore comments of jscpd hide the
  copy. Raw jscpd reports the same fixtures at lines 8-23 once the markers are renamed.
- T22-T26 **green**, as expected from the contract. Raw jscpd skips the file of T24 by default and obeys
  both configurations of T25 and T26, so the cases can detect a regression.
- T1-T20 are green.

## 8. Assumptions and open questions

Findings about wrong tests or sources go to `registry/findings.json`.

- The contract does not fix the order of the two places in a `duplicate:` line, so the tests accept either.
- T19 and T20 need node_modules from `npm ci`; without it they fail, they are not skipped.
