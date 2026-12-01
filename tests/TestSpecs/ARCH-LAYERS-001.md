# Test Specification: ARCH-LAYERS-001

- **ID:** ARCH-LAYERS-001
- **Title:** Layer direction of the projects under src/
- **Status:** Red (tests committed and failing)
- **Last updated:** 2026-12-01

## 1. Sources

Every test derives from a requirement of the specification or from upstream code or tests.
Literature and documentation are not evidence for expected values.

| # | Kind | Reference |
|---|------|-----------|
| S1 | requirement | architecture spine, Design paradigm and boundaries (diagram: an arrow means 'depends on'); AD-12 |
| S2 | requirement | _bmad-output/epic-s0-reference-and-gates/tickets/story-a-solution-builds-and-tests-with-strict-gates.md, requirement 3 |
| S3 | requirement | story-a-solution-builds-and-tests-with-strict-gates-plan.md, I/O & Edge-Case Matrix, rows 'Forbidden in src/' (layers) and 'No data' |
| S4 | requirement | tests/Gates/README.md, build gates |
| - | C++ source | none: the unit is a repository gate, not a port of upstream code |
| - | upstream test | none |

## 2. Behaviour under test

| Member | Type | Behaviour | Source |
|--------|------|-----------|--------|
| `dotnet test` | architecture test | a project under src/ references only projects reachable from it in the diagram; the failure names both projects | S1 |
| `dotnet test` | architecture test | the projects under src/ are exactly the modules of the diagram, so the check cannot pass empty | S3 |

Corner cases and upstream quirks (reproduced as they are):

- The graph is the ProjectReference graph that restore evaluated (obj/project.assets.json), so references added by imported MSBuild files count too (S4).
- A reference that would create a cycle already fails the build, so the self-tests use references against the direction that are acyclic.
- A project outside the diagram is reported by the module-set test only; the direction test checks the modules.
- Training.Cuda and Distributed are not created (S3, plan design notes).

## 3. Expected values

Not applicable: the unit computes no model values, so there are no reference fixtures. Expected exit
codes, rule IDs and messages come from the sources above.

| Fixture or upstream test | Case description | Used by |
|--------------------------|------------------|---------|
| not applicable | | |

## 4. Test cases

| ID | Test name | Technique | Input | Expected outcome | Source |
|----|-----------|-----------|-------|------------------|--------|
| T1 | `SourceProjects_OnDisk_AreExactlyTheModulesOfTheDiagram` | architecture (NUnit) | src/ | 12 modules of the diagram | S1, S3 |
| T2 | `ProjectReferences_OfSourceProjects_FollowTheLayerDirection` | architecture (NUnit) | reference graph | no violations | S1, S2 |
| T3 | `test_unmodified_copy_passes` | gate self-test | unmodified copy | `dotnet test` exit 0 | S3 |
| T4 | `test_reference_to_a_sibling_layer_fails` | gate self-test | Features -> Metrics | exit 1; only the direction test fails, naming both | S1, S2 |
| T5 | `test_reference_to_an_unreachable_engine_fails` | gate self-test | Analysis -> Training.Cpu | same | S1, S2 |
| T6 | `test_reference_from_src_to_a_benchmark_project_fails` | gate self-test | Core -> benchmarks | same | S1 |
| T7 | `test_project_outside_the_diagram_fails` | gate self-test | src/CatBoost.Extra | exit 1; only the module-set test fails, naming it | S3 |

## 5. Invariants

| ID | Invariant | Tested by | Source |
|----|-----------|-----------|--------|
| INV-1 | Violations are injected only into temporary copies outside the working tree | `gate_harness.temporary_directory` | S2 |

## 6. Existing tests

Search before writing; do not duplicate.

| Existing test | Covers | Action |
|---------------|--------|--------|
| none | the repository had no tests of this unit (the Python tests under reference/ cover the reference only) | new |

## 7. Red run

Tests were added on top of commit 12dc329 (skeleton and contract, no gates). All cases are legitimately **green** already (observed 2026-12-01): the current reference graph follows the
diagram and the rule is implemented by the architecture tests themselves, which are the gate. They
guard later changes; the self-tests prove that each forbidden reference turns `dotnet test` red.

Commands: `dotnet test CatBoost.sln`; `python3 -m unittest test_layer_direction` in tests/Gates.

## 8. Assumptions and open questions

Findings about wrong tests or sources go to `registry/findings.json`.

- None
