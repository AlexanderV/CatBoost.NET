# Test Specification: GATE-CLEAN-001

- **ID:** GATE-CLEAN-001
- **Title:** A clean copy builds and tests without warnings, with pinned inputs
- **Status:** Red (tests committed and failing)
- **Last updated:** 2026-12-01

## 1. Sources

Every test derives from a requirement of the specification or from upstream code or tests.
Literature and documentation are not evidence for expected values.

| # | Kind | Reference |
|---|------|-----------|
| S1 | requirement | _bmad-output/epic-s0-reference-and-gates/tickets/story-a-solution-builds-and-tests-with-strict-gates.md, requirement 1 |
| S2 | requirement | story-a-solution-builds-and-tests-with-strict-gates-plan.md, I/O & Edge-Case Matrix, row 'Clean clone'; Boundaries 'Always' |
| S3 | requirement | architecture spine, Stack; Consistency conventions, build gates |
| - | C++ source | none: the unit is a repository gate, not a port of upstream code |
| - | upstream test | none |

## 2. Behaviour under test

| Member | Type | Behaviour | Source |
|--------|------|-----------|--------|
| `dotnet build CatBoost.sln` | command | exit 0 with 0 warnings and 0 errors on a copy without bin/ and obj/ | S1, S2 |
| `dotnet test CatBoost.sln` | command | exit 0, at least one test, none skipped | S2 |
| global.json, Directory.Packages.props, lock files | configuration | SDK 10.0.404 without roll-forward; central versions of the Stack table; a lock file per project | S1, S3 |

Corner cases and upstream quirks (reproduced as they are):

- Restore of a clean copy must not rewrite the committed lock files.

## 3. Expected values

Not applicable: the unit computes no model values, so there are no reference fixtures. Expected exit
codes, rule IDs and messages come from the sources above.

| Fixture or upstream test | Case description | Used by |
|--------------------------|------------------|---------|
| not applicable | | |

## 4. Test cases

| ID | Test name | Technique | Input | Expected outcome | Source |
|----|-----------|-----------|-------|------------------|--------|
| T1 | `test_clean_copy_builds_and_tests_without_warnings` | gate self-test | unmodified copy | exit 0, 0 warnings, all tests passed, lock files unchanged | S2 |
| T2 | `test_sdk_is_pinned_without_roll_forward` | gate self-test | global.json | 10.0.404, `disable` | S1 |
| T3 | `test_package_versions_are_central_and_follow_the_stack` | gate self-test | props and project files | versions of the Stack packages equal the table; no version on a reference | S1, S3 |
| T4 | `test_every_project_has_a_lock_file` | gate self-test | every project, at least the 15 of the skeleton | packages.lock.json beside each | S2 |

## 5. Invariants

| ID | Invariant | Tested by | Source |
|----|-----------|-----------|--------|
| INV-1 | The strict build properties apply to every project | GATE-BUILD-001 `test_every_project_has_the_strict_build_properties` | S2 |

## 6. Existing tests

Search before writing; do not duplicate.

| Existing test | Covers | Action |
|---------------|--------|--------|
| none | the repository had no tests of this unit (the Python tests under reference/ cover the reference only) | new |

## 7. Red run

Tests were added on top of commit 12dc329 (skeleton and contract, no gates). All four cases are legitimately **green** already (observed 2026-12-01): the skeleton builds, and the
SDK, versions and lock files are in place. They must stay green when the gates are added (clean build under the analyzers).

Command: `python3 -m unittest test_clean_clone` in tests/Gates.

## 8. Assumptions and open questions

Findings about wrong tests or sources go to `registry/findings.json`.

- `Microsoft.NET.ILLink.Tasks`, added implicitly by `IsAotCompatible`, has no Stack row; the version test covers only Directory.Packages.props.
- The clean copy is made from the working tree without bin/, obj/ and node_modules/, not by `git clone`, so uncommitted changes are tested too.
