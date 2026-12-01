# Test Specification: GATE-FORBIDDEN-001

- **ID:** GATE-FORBIDDEN-001
- **Title:** Forbidden constructs and references under src/
- **Status:** Red (tests committed and failing)
- **Last updated:** 2026-12-01

## 1. Sources

Every test derives from a requirement of the specification or from upstream code or tests.
Literature and documentation are not evidence for expected values.

| # | Kind | Reference |
|---|------|-----------|
| S1 | requirement | _bmad-output/epic-s0-reference-and-gates/tickets/story-a-solution-builds-and-tests-with-strict-gates.md, requirement 3 |
| S2 | requirement | story-a-solution-builds-and-tests-with-strict-gates-plan.md, I/O & Edge-Case Matrix, row 'Forbidden in src/' |
| S3 | requirement | architecture spine, AD-6, AD-10, AD-11 |
| S4 | requirement | tests/Gates/README.md, build gates |
| - | C++ source | none: the unit is a repository gate, not a port of upstream code |
| - | upstream test | none |

## 2. Behaviour under test

| Member | Type | Behaviour | Source |
|--------|------|-----------|--------|
| `System.Random`, `DllImport`, `LibraryImport`, `NativeLibrary` | banned API | RS0030 naming the symbol, in projects under src/ | S3, S4 |
| items pointing into <root>/reference/ | MSBuild check | CBN0001 with `reference/`, for ProjectReference, Reference/HintPath, Compile, EmbeddedResource, Content, None, Analyzer | S3, S4 |
| trim or AOT unsafe call | analyzer | IL2xxx or IL3xxx in src/ except CatBoost.ML | S3, S4 |

Corner cases and upstream quirks (reproduced as they are):

- Only <root>/reference/ is forbidden: a directory called reference inside a project is not.
- Projects outside src/ may use `System.Random` and files of reference/.
- `LibraryImport` needs unsafe code, so its test also enables `AllowUnsafeBlocks` to keep one reason for failure.
- Layer direction is ARCH-LAYERS-001.
- SonarAnalyzer's hotspot S2245 reports `new System.Random(seed)` too; only that one case tolerates it. The other cases use a member of an existing instance or `Random.Shared`.

## 3. Expected values

Not applicable: the unit computes no model values, so there are no reference fixtures. Expected exit
codes, rule IDs and messages come from the sources above.

| Fixture or upstream test | Case description | Used by |
|--------------------------|------------------|---------|
| not applicable | | |

## 4. Test cases

| ID | Test name | Technique | Input | Expected outcome | Source |
|----|-----------|-----------|-------|------------------|--------|
| T1 | `test_system_random_instance_fails_the_build` | gate self-test | `new System.Random(seed)` | RS0030, Random (S2245 may accompany it) | S4 |
| T2 | `test_system_random_shared_fails_the_build` | gate self-test | `Random.Shared` | RS0030, Random | S4 |
| T3 | `test_system_random_is_banned_in_every_source_project` | gate self-test | call on a `System.Random` in all 12 projects | RS0030, Random | S4 |
| T4 | `test_dll_import_fails_the_build` | gate self-test | `[DllImport]` | RS0030, DllImport | S4 |
| T5 | `test_library_import_fails_the_build` | gate self-test | `[LibraryImport]` | RS0030, LibraryImport | S4 |
| T6 | `test_native_library_fails_the_build` | gate self-test | `NativeLibrary.Load` | RS0030, NativeLibrary | S4 |
| T7 | `test_system_random_is_allowed_outside_src` | gate self-test | benchmarks project | clean build | S4 |
| T8 | `test_project_reference_to_reference_fails_the_build` | gate self-test | ProjectReference | CBN0001 | S4 |
| T9 | `test_assembly_hint_path_into_reference_fails_the_build` | gate self-test | Reference with HintPath | CBN0001 | S4 |
| T10 | `test_compile_item_from_reference_fails_the_build` | gate self-test | Compile | CBN0001 | S4 |
| T11 | `test_data_items_from_reference_fail_the_build` | gate self-test | EmbeddedResource, Content, None | CBN0001 | S4 |
| T12 | `test_analyzer_from_reference_fails_the_build` | gate self-test | Analyzer | CBN0001 | S4 |
| T13 | `test_indirect_path_into_reference_fails_the_build` | gate self-test | path through `src/..` | CBN0001 | S4 |
| T14 | `test_directory_named_reference_inside_a_project_builds` | gate self-test | src/CatBoost.Core/reference/ | clean build | S4 |
| T15 | `test_project_outside_src_may_use_reference` | gate self-test | Conformance | clean build | S4 |
| T16 | `test_trim_unsafe_call_fails_every_core_source_project` | gate self-test | `Type.GetType(string)` in 11 projects | IL2057 | S3, S4 |
| T17 | `test_aot_unsafe_call_fails_the_build` | gate self-test | `Enum.GetValues(Type)` | IL3050 | S3, S4 |
| T18 | `test_integration_project_may_use_reflection` | gate self-test | CatBoost.ML | clean build | S3 |
| T19 | `test_additional_file_from_reference_fails_the_build` | gate self-test | AdditionalFiles | CBN0001 | S1, S3 |

## 5. Invariants

| ID | Invariant | Tested by | Source |
|----|-----------|-----------|--------|
| INV-1 | The only diagnostic of a violation build is the expected error code | `assert_rejected` | S2 |

## 6. Existing tests

Search before writing; do not duplicate.

| Existing test | Covers | Action |
|---------------|--------|--------|
| none | the repository had no tests of this unit (the Python tests under reference/ cover the reference only) | new |

## 7. Red run

Tests were added on top of commit 12dc329 (skeleton and contract, no gates). Command: `python3 -m unittest test_build_gates` in tests/Gates.

- T1-T6, T8-T13, T16, T17: the build succeeds (exit 0, expected 1) because there is no banned API list,
  no CBN0001 target and no `IsAotCompatible`. Subtest cases fail once per subtest for the same reason.
- T7, T14, T15, T18 are legitimately **green**: they assert what must stay allowed.

Post-implementation review (AD-18 step 6), 2026-12-01, T19 added on top of commit ca96cba: **red**,
the build succeeds (exit 0, expected 1) with an `AdditionalFiles` item from reference/. The other cases
of `ReferenceDirectoryGateTests` are green.

## 8. Assumptions and open questions

Findings about wrong tests or sources go to `registry/findings.json`.

- `NativeLibrary` is required by the contract and the plan task list, not by a row of the matrix.
- The contract lists the item types checked for reference/ without `AdditionalFiles`. T19 follows the requirement that src/ takes nothing from reference/ (S1 story requirement 3, S3 AD-10); the contract should name the item.
