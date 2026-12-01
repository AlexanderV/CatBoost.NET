# Test Specification: <AREA-NAME-NNN>

<!-- Copy to tests/TestSpecs/<AREA-NAME-NNN>.md. ID schema: registry/README.md. Write in English. -->

- **ID:** <AREA-NAME-NNN>
- **Title:** <unit under test>
- **Status:** Draft | Red (tests committed and failing) | Green | Verified
- **Last updated:** <YYYY-MM-DD>

## 1. Sources

Every test derives from a requirement of the specification or from upstream code or tests.
Literature and documentation are not evidence for expected values.

| # | Kind | Reference |
|---|------|-----------|
| S1 | requirement | <docs/CatBoost_DotNet_Technical_Specification.md section, or architecture decision> |
| S2 | C++ source | <path at b1bd2a6d77219e82a1acfcedfccb8e6f6c1ee084, with lines> |
| S3 | upstream test | <path::test name, or "none"> |

## 2. Behaviour under test

| Member | Type | Behaviour | Source |
|--------|------|-----------|--------|
| | | | |

Corner cases and upstream quirks (reproduced as they are):

- <case> (<source>)

## 3. Expected values

Expected values come only from the reference (golden fixtures written by the reference runner, or
values written in upstream tests). They are never computed by C# code and never edited by hand.
Tests declare no tolerance of their own; comparison with tolerance lives only in Conformance.

| Fixture or upstream test | Case description | Used by |
|--------------------------|------------------|---------|
| <tests/TestData/... or "not applicable"> | | |

## 4. Test cases

One technique per directory and file. Unit tests: `{Class}_{Method}_Tests.cs`,
methods `Method_Scenario_ExpectedResult`, exact expected values.

| ID | Test name | Technique | Input | Expected outcome | Source |
|----|-----------|-----------|-------|------------------|--------|
| T1 | | | | | S1 |

## 5. Invariants

| ID | Invariant | Tested by | Source |
|----|-----------|-----------|--------|
| INV-1 | | | |

## 6. Existing tests

Search before writing; do not duplicate.

| Existing test | Covers | Action |
|---------------|--------|--------|
| | | |

## 7. Red run

Command, commit and observed failures before the implementation exists (AD-18).

## 8. Assumptions and open questions

Findings about wrong tests or sources go to `registry/findings.json`.

- <item, or "None">
