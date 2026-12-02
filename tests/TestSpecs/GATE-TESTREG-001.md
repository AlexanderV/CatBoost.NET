# Test Specification: GATE-TESTREG-001

- **ID:** GATE-TESTREG-001
- **Title:** upstream-tests.json lists every upstream test; check_upstream_tests.py proves completeness
- **Status:** Red
- **Last updated:** 2026-12-02

## 1. Sources

| # | Kind | Reference |
|---|------|-----------|
| S1 | requirement | docs/CatBoost_DotNet_Technical_Specification.md, section 6.2 |
| S2 | requirement | architecture spine, AD-13, AD-20 |
| S3 | requirement | _bmad-output/epic-s0-reference-and-gates/tickets/story-every-upstream-test-is-registered.md, requirements 1-4 |
| S4 | requirement | story-every-upstream-test-is-registered-plan.md, frozen intent and I/O matrix |
| - | C++ source | none: the unit is a repository gate; it reads upstream sources but ports none |
| - | upstream test | none |

## 2. Behaviour under test

| Member | Type | Behaviour | Source |
|--------|------|-----------|--------|
| registry/inventory_upstream_tests.py `--source DIR --out FILE` | script | writes `{"schema_version": 1, "source_sha": <pinned SHA>, "entries": [...]}` for `catboost/`, `library/`, `util/` (never `contrib/`); deterministic; exit 2 with `error:` naming `source` or `tests` | S3, S4 |
| tests/Gates/check_upstream_tests.py `[--root R] --source DIR` | script | exit 0 and `check_upstream_tests: ok`; exit 1 with one `violation: <code>: <upstream_test_id> [<field>]` line per problem; exit 2 with `error:` | S3, S4 |

Entry fields (all required): `id` (`AREA-NAME-NNN`, unique), `upstream_test_id` (`<path>::<Suite>::<Name>`; pytest `<path>::<name>` or `<path>::<Class>::<name>`; Java `<path>::<Class>::<method>`; a parametrised pytest function is one entry), `kind`, `source` (`sha`, `path`), `csharp_counterpart` (`null` until ported), `platform`, `tests` (`[]` until written), `status` (`not-ported`, `ported`, `unfit-proposed`, `unfit`), `acceptance_criterion`, `unfit_rationale` (`null` or text).

Violation codes: `missing-test` (in source, not in registry), `stale-entry` (in registry, not in source), `missing-field` (third token is the field), `duplicate-id`, `bad-status` (unknown value, or `ported` without a counterpart), `rationale-missing` (`unfit-proposed` or `unfit` without a non-blank rationale), `unfit-not-approved` (`unfit` without an `exceptions.json` entry whose `unit` is the entry `id` and which has `approval`).

Exit 2: no source directory, source with no tests, no or unreadable `registry/upstream-tests.json`, empty registry, `source_sha` other than the pinned one.

Corner cases: commented-out tests are not tests; `contrib/` is outside the scope (owner decision 2026-12-02); the check counts tests from the sources itself and does not use the generator.

## 3. Expected values

Not applicable: no model values. Expected IDs follow from the synthetic tree in the test module.

| Fixture or upstream test | Case description | Used by |
|--------------------------|------------------|---------|
| not applicable | | |

## 4. Test cases

| ID | Test name | Technique | Input | Expected outcome | Source |
|----|-----------|-----------|-------|------------------|--------|
| T1 | `test_registers_every_test_of_the_three_trees_and_no_contrib` | gate self-test (InventoryTests) | synthetic upstream tree | see test | S4 |
| T2 | `test_registry_carries_schema_version_and_source_sha` | gate self-test (InventoryTests) | synthetic upstream tree | see test | S4 |
| T3 | `test_every_entry_has_every_field_with_unported_defaults` | gate self-test (InventoryTests) | synthetic upstream tree | see test | S4 |
| T4 | `test_ids_are_unique` | gate self-test (InventoryTests) | synthetic upstream tree | see test | S4 |
| T5 | `test_kinds_distinguish_cpp_pytest_and_jvm` | gate self-test (InventoryTests) | synthetic upstream tree | see test | S4 |
| T6 | `test_generation_is_deterministic_and_ids_are_stable` | gate self-test (InventoryTests) | synthetic upstream tree | see test | S4 |
| T7 | `test_missing_source_is_an_error` | gate self-test (InventoryTests) | synthetic upstream tree | see test | S4 |
| T8 | `test_source_without_tests_is_an_error` | gate self-test (InventoryTests) | synthetic upstream tree | see test | S4 |
| T9 | `test_complete_registry_passes` | gate self-test (CompletenessTests) | synthetic upstream tree | see test | S4 |
| T10 | `test_check_writes_nothing_into_the_root` | gate self-test (CompletenessTests) | synthetic upstream tree | see test | S4 |
| T11 | `test_removed_entry_is_named` | gate self-test (CompletenessTests) | synthetic upstream tree | see test | S4 |
| T12 | `test_every_removed_entry_is_reported` | gate self-test (CompletenessTests) | synthetic upstream tree | see test | S4 |
| T13 | `test_removed_field_is_named_with_the_test` | gate self-test (CompletenessTests) | synthetic upstream tree | see test | S4 |
| T14 | `test_entry_without_a_test_id_is_not_a_pass` | gate self-test (CompletenessTests) | synthetic upstream tree | see test | S4 |
| T15 | `test_entry_of_a_test_absent_from_the_source_is_stale` | gate self-test (CompletenessTests) | synthetic upstream tree | see test | S4 |
| T16 | `test_duplicate_id_is_reported` | gate self-test (CompletenessTests) | synthetic upstream tree | see test | S4 |
| T17 | `test_unknown_status_is_reported` | gate self-test (CompletenessTests) | synthetic upstream tree | see test | S4 |
| T18 | `test_new_test_in_the_source_is_missing_from_the_registry` | gate self-test (CompletenessTests) | synthetic upstream tree | see test | S4 |
| T19 | `test_commented_out_test_is_not_required` | gate self-test (CompletenessTests) | synthetic upstream tree | see test | S4 |
| T20 | `test_contrib_tests_are_not_required` | gate self-test (CompletenessTests) | synthetic upstream tree | see test | S4 |
| T21 | `test_count_is_taken_independently_of_the_registry` | gate self-test (CompletenessTests) | synthetic upstream tree | see test | S4 |
| T22 | `test_proposed_with_rationale_passes` | gate self-test (UnfitTests) | synthetic upstream tree | see test | S4 |
| T23 | `test_proposed_without_rationale_fails` | gate self-test (UnfitTests) | synthetic upstream tree | see test | S4 |
| T24 | `test_proposed_with_blank_rationale_fails` | gate self-test (UnfitTests) | synthetic upstream tree | see test | S4 |
| T25 | `test_unfit_without_an_approved_exception_fails` | gate self-test (UnfitTests) | synthetic upstream tree | see test | S4 |
| T26 | `test_unfit_with_an_exception_lacking_approval_fails` | gate self-test (UnfitTests) | synthetic upstream tree | see test | S4 |
| T27 | `test_unfit_with_an_approved_exception_passes` | gate self-test (UnfitTests) | synthetic upstream tree | see test | S4 |
| T28 | `test_status_ported_requires_a_counterpart` | gate self-test (UnfitTests) | synthetic upstream tree | see test | S4 |
| T29 | `test_missing_source_is_an_error` | gate self-test (UnusableInputTests) | synthetic upstream tree | see test | S4 |
| T30 | `test_source_without_tests_is_an_error` | gate self-test (UnusableInputTests) | synthetic upstream tree | see test | S4 |
| T31 | `test_missing_registry_is_an_error` | gate self-test (UnusableInputTests) | synthetic upstream tree | see test | S4 |
| T32 | `test_unreadable_registry_is_an_error` | gate self-test (UnusableInputTests) | synthetic upstream tree | see test | S4 |
| T33 | `test_empty_registry_is_not_a_pass` | gate self-test (UnusableInputTests) | synthetic upstream tree | see test | S4 |
| T34 | `test_registry_of_another_sha_is_an_error` | gate self-test (UnusableInputTests) | synthetic upstream tree | see test | S4 |

## 5. Invariants

| ID | Invariant | Tested by | Source |
|----|-----------|-----------|--------|
| INV-1 | Every failing case starts from a registry the check accepts and changes one thing | `CompletenessTests`, `UnfitTests` | S4 |
| INV-2 | The real registry and sources are never touched | all | S4 |

## 6. Existing tests

| Existing test | Covers | Action |
|---------------|--------|--------|
| none | no test of a test registry exists | new |

## 7. Red run

On top of commit `b5762f3` with stubs of both scripts (exit 3): `python3 -m unittest test_check_upstream_tests` in tests/Gates, 34 cases, all fail in `setUp` (the generator stub exits 3).

## 8. Assumptions and open questions

- The tests fix the CLI, entry fields, violation codes and ID formats above; the `AREA`/`NAME` derivation of `id` is left to the implementation (tests check the pattern, uniqueness and determinism).
- The real registry is checked by the Verification command of the plan, not by a unit test, because it needs the reference image.
