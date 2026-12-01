# Test Specification: GATE-LICENSE-001

- **ID:** GATE-LICENSE-001
- **Title:** check_licenses.py: every package and pinned tool has an allowed, recorded license
- **Status:** Red (tests committed and failing)
- **Last updated:** 2026-12-01

## 1. Sources

Every test derives from a requirement of the specification or from upstream code or tests.
Literature and documentation are not evidence for expected values.

| # | Kind | Reference |
|---|------|-----------|
| S1 | requirement | docs/CatBoost_DotNet_Technical_Specification.md, section 4 (verify dependency licenses) |
| S2 | requirement | _bmad-output/epic-s0-reference-and-gates/tickets/story-a-solution-builds-and-tests-with-strict-gates.md, requirement 5 and notes |
| S3 | requirement | story-a-solution-builds-and-tests-with-strict-gates-plan.md, I/O & Edge-Case Matrix, rows 'License', 'Sonar', 'No data' |
| S4 | requirement | architecture spine, AD-21 |
| S5 | requirement | tests/Gates/README.md, check_licenses.py |
| - | C++ source | none: the unit is a repository gate, not a port of upstream code |
| - | upstream test | none |

## 2. Behaviour under test

| Member | Type | Behaviour | Source |
|--------|------|-----------|--------|
| check_licenses.py | script | exit 0 and `check_licenses: ok` when every use is recorded and allowed | S5 |
| check_licenses.py | script | exit 1 and one `violation:` line per package with use and code (`no-record`, `license-not-allowed`, `license-mismatch`) | S3, S5 |
| check_licenses.py | script | exit 2 and `error:` naming what is missing or malformed | S3, S5 |

Corner cases and upstream quirks (reproduced as they are):

- Allowed without approval by exact match: MIT, Apache-2.0, BSD-2-Clause, BSD-3-Clause; a compound expression is not one of them.
- Shipped: direct dependency of a src/ project without PrivateAssets=all, any package with runtime assets there, and their transitive dependencies.
- SonarAnalyzer.CSharp is an ordinary record with approval scope `tool`.
- Package metadata is read from a copy of the nuspec files passed with `--packages`; the real package cache is never changed.

## 3. Expected values

Not applicable: the unit computes no model values, so there are no reference fixtures. Expected exit
codes, rule IDs and messages come from the sources above.

| Fixture or upstream test | Case description | Used by |
|--------------------------|------------------|---------|
| not applicable | | |

## 4. Test cases

| ID | Test name | Technique | Input | Expected outcome | Source |
|----|-----------|-----------|-------|------------------|--------|
| T1 | `test_unmodified_copy_passes` | gate self-test | restored copy | exit 0, ok | S3 |
| T2 | `test_default_root_and_packages_folder_pass` | gate self-test | script of the copy, no options | exit 0, ok | S5 |
| T3 | `test_check_writes_nothing_into_the_root` | gate self-test | restored copy | tree unchanged | S5 |
| T4 | `test_direct_package_without_record_fails` | gate self-test | no NUnit record | tool, no-record | S2, S3 |
| T5 | `test_transitive_package_without_record_fails` | gate self-test | no Mono.Cecil record | tool, no-record | S5 |
| T6 | `test_npm_package_of_another_platform_without_record_fails` | gate self-test | no jscpd-darwin-arm64 record | tool, no-record | S5 |
| T7 | `test_sdk_without_record_fails` | gate self-test | no dotnet-sdk record | tool, no-record | S5 |
| T8 | `test_record_of_another_version_does_not_count` | gate self-test | other version | no-record | S5 |
| T9 | `test_nuget_names_are_compared_without_case` | gate self-test | lower-case name | exit 0 | S5 |
| T10 | `test_local_tool_needs_a_record` | gate self-test | .config/dotnet-tools.json | no-record, then ok with a record | S5 |
| T11 | `test_every_violation_is_reported` | gate self-test | 2 records removed | 2 lines | S5 |
| T12 | `test_unused_record_is_allowed` | gate self-test | extra record | exit 0 | S5 |
| T13 | `test_each_allowed_license_passes_without_approval` | gate self-test | 4 allowed licenses | exit 0 | S2, S5 |
| T14 | `test_nuget_license_outside_the_list_fails` | gate self-test | GPL-3.0-only | license-not-allowed | S2, S3 |
| T15 | `test_npm_license_outside_the_list_fails` | gate self-test | GPL-3.0-only | license-not-allowed | S5 |
| T16 | `test_sdk_license_outside_the_list_fails` | gate self-test | LicenseRef | license-not-allowed | S5 |
| T17 | `test_compound_expression_needs_approval` | gate self-test | MIT OR Apache-2.0 | license-not-allowed | S5 |
| T18 | `test_approval_of_either_scope_covers_a_tool` | gate self-test | scopes tool, shipped | exit 0 | S5 |
| T19 | `test_direct_dependency_of_a_source_project_is_shipped` | gate self-test | AwesomeAssertions in Core | shipped; needs scope shipped | S2, S5 |
| T20 | `test_private_package_with_runtime_assets_is_shipped` | gate self-test | PrivateAssets=all | shipped; needs scope shipped | S5 |
| T21 | `test_transitive_dependency_of_a_source_project_is_shipped` | gate self-test | Mono.Cecil through ArchUnitNET | shipped; needs scope shipped | S5 |
| T22 | `test_sonar_passes_as_an_approved_tool` | gate self-test | unmodified copy | exit 0; record approved for `tool` | S2, S3 |
| T23 | `test_sonar_without_approval_fails_like_any_package` | gate self-test | approval removed | tool, license-not-allowed | S5 |
| T24 | `test_sonar_in_what_ships_fails` | gate self-test | public reference in Core | shipped, license-not-allowed | S2, S3 |
| T25 | `test_record_that_differs_from_the_nuspec_fails` | gate self-test | wrong record | license-mismatch | S5 |
| T26 | `test_record_that_differs_from_the_npm_lock_fails` | gate self-test | wrong record | license-mismatch | S5 |
| T27 | `test_license_given_as_a_file_is_not_compared` | gate self-test | Sonar record renamed | exit 0 | S5 |
| T28 | `test_missing_source_projects_fail` | gate self-test | no src/ | exit 2, `src` | S3 |
| T29 | `test_missing_lock_file_of_a_source_project_fails` | gate self-test | no lock file | exit 2, `packages.lock.json` | S3 |
| T30 | `test_missing_lock_file_of_a_test_project_fails` | gate self-test | no lock file | exit 2, `packages.lock.json` | S5 |
| T31 | `test_project_that_was_not_restored_fails` | gate self-test | no project.assets.json | exit 2 | S3 |
| T32 | `test_package_absent_from_the_packages_folder_fails` | gate self-test | no nuspec | exit 2, `nuspec` | S5 |
| T33 | `test_missing_npm_lock_fails` | gate self-test | no package-lock.json | exit 2 | S3 |
| T34 | `test_missing_global_json_fails` | gate self-test | no global.json | exit 2 | S5 |
| T35 | `test_missing_registry_fails` | gate self-test | no licenses.json | exit 2 | S5 |
| T36 | `test_unreadable_json_fails` | gate self-test | truncated JSON in 4 files | exit 2, file name | S5 |
| T37 | `test_malformed_registry_fails` | gate self-test | duplicate key, missing fields, unknown values | exit 2, `licenses.json` | S5 |

## 5. Invariants

| ID | Invariant | Tested by | Source |
|----|-----------|-----------|--------|
| INV-1 | Every failing case first proves that the unmodified copy passes, then changes one thing | all cases | S3 |
| INV-2 | Expected violations are the whole content of stderr | `assert_violations` | S5 |

## 6. Existing tests

Search before writing; do not duplicate.

| Existing test | Covers | Action |
|---------------|--------|--------|
| none | the repository had no tests of this unit (the Python tests under reference/ cover the reference only) | new |

## 7. Red run

Tests were added on top of commit 12dc329 (skeleton and contract, no gates). After `npm ci --prefix tests/Gates`: `python3 -m unittest test_check_licenses` in tests/Gates.

All 37 cases fail at the first run of the gate: the stub returns exit code 3 with
`error: check_licenses is not implemented` (the baseline assertion expects exit 0).
`registry/licenses.json` does not exist yet; no test reads it before the baseline assertion.

## 8. Assumptions and open questions

Findings about wrong tests or sources go to `registry/findings.json`.

- The tests assume one `violation:` line per (ecosystem, name, version), even if several projects use the package.
- The tests rely on these records existing after implementation: NUnit 5.0.0, Mono.Cecil 0.11.6, AwesomeAssertions 9.6.0, SonarAnalyzer.CSharp 10.37.0.15768, jscpd 5.4.3 (license MIT), jscpd-darwin-arm64 5.4.3, dotnet-sdk 10.0.404; NUnit must have no approval requirement (nuspec MIT).
- The contract does not say whether an unknown `ecosystem` or `scope` value is malformed; the tests read 'does not match the format' as exit 2.
