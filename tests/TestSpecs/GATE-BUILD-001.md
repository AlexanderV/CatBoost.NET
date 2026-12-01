# Test Specification: GATE-BUILD-001

- **ID:** GATE-BUILD-001
- **Title:** Build gates: warnings, nullable, code style and SonarAnalyzer
- **Status:** Red (tests committed and failing)
- **Last updated:** 2026-12-01

## 1. Sources

Every test derives from a requirement of the specification or from upstream code or tests.
Literature and documentation are not evidence for expected values.

| # | Kind | Reference |
|---|------|-----------|
| S1 | requirement | _bmad-output/epic-s0-reference-and-gates/tickets/story-a-solution-builds-and-tests-with-strict-gates.md, requirement 2 |
| S2 | requirement | story-a-solution-builds-and-tests-with-strict-gates-plan.md, I/O & Edge-Case Matrix, row 'Build gate'; Boundaries 'Always' |
| S3 | requirement | architecture spine, AD-3 (S4144), AD-11, Consistency conventions |
| S4 | requirement | tests/Gates/README.md, build gates |
| - | C++ source | none: the unit is a repository gate, not a port of upstream code |
| - | upstream test | none |

## 2. Behaviour under test

| Member | Type | Behaviour | Source |
|--------|------|-----------|--------|
| `dotnet build` | command | any warning is an error; the output names the rule; applies to all projects | S1, S4 |
| MSBuild properties | configuration | net10.0, nullable, warnings as errors, deterministic, code style in build, lock files; `IsAotCompatible` under src/ except CatBoost.ML | S2, S3 |

Corner cases and upstream quirks (reproduced as they are):

- Each injected file builds cleanly apart from the one violation; a control without violation builds with no diagnostics.
- Each violation test asserts exit code 1 and that the set of diagnostics is exactly one error code.

## 3. Expected values

Not applicable: the unit computes no model values, so there are no reference fixtures. Expected exit
codes, rule IDs and messages come from the sources above.

| Fixture or upstream test | Case description | Used by |
|--------------------------|------------------|---------|
| not applicable | | |

## 4. Test cases

| ID | Test name | Technique | Input | Expected outcome | Source |
|----|-----------|-----------|-------|------------------|--------|
| T1 | `test_type_without_violation_builds` | gate self-test | harmless type in Core | exit 0, no diagnostics | S4 |
| T2 | `test_compiler_warning_fails_the_build` | gate self-test | `#warning` | CS1030 error | S4 |
| T3 | `test_nullable_violation_fails_the_build` | gate self-test | dereference of `string?` | CS8602 | S1, S4 |
| T4 | `test_block_scoped_namespace_fails_the_build` | gate self-test | block namespace | IDE0161 | S4 |
| T5 | `test_empty_nested_block_fails_the_build` | gate self-test | empty `if` | S108 | S4 |
| T6 | `test_identical_methods_fail_the_build` | gate self-test | two identical methods | S4144 | S3 |
| T7 | `test_rules_apply_to_test_and_benchmark_projects` | gate self-test | CS8602 and S108 in 3 projects | same codes | S4 |
| T8 | `test_every_project_has_the_strict_build_properties` | gate self-test | 15 projects | property values above | S2 |

## 5. Invariants

| ID | Invariant | Tested by | Source |
|----|-----------|-----------|--------|
| INV-1 | The build is verified to pass before any violation is injected | `BuildGateTestCase.setUp` | S2 |

## 6. Existing tests

Search before writing; do not duplicate.

| Existing test | Covers | Action |
|---------------|--------|--------|
| none | the repository had no tests of this unit (the Python tests under reference/ cover the reference only) | new |

## 7. Red run

Tests were added on top of commit 12dc329 (skeleton and contract, no gates). Command: `python3 -m unittest test_build_gates` in tests/Gates.

- T2-T7: the build of the violation succeeds (exit 0, expected 1) because warnings are not errors and
  no style or Sonar analyzer is configured. T7 fails in every subtest for the same reason.
- T8: `TreatWarningsAsErrors` and `EnforceCodeStyleInBuild` are not set.
- T1 is legitimately **green** (control).

Observed 2026-12-01 in the whole of tests/Gates: 92 tests, 120 failures counting subtests, 0 errors;
63 of them in `test_build_gates` (this unit and GATE-FORBIDDEN-001).

## 8. Assumptions and open questions

Findings about wrong tests or sources go to `registry/findings.json`.

- The contract guarantees S108 only; S4144 is required by the spine (duplication gate) and is on by default in SonarAnalyzer.
- The skeleton `src/CatBoost.Cli/Program.cs` (`private static int Main() => 0;`) raises S3400 once SonarAnalyzer is on; the implementation has to change it.
- Test names follow `Method_Scenario_ExpectedResult` (AGENTS.md); CA1707 must stay off for test projects if recommended CA rules are enabled.
