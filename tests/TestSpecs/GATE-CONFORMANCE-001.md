# Test Specification: GATE-CONFORMANCE-001

- **ID:** GATE-CONFORMANCE-001
- **Title:** Conformance command: comparison of C# results with the golden fixtures by AD-22
- **Status:** Red
- **Last updated:** 2026-12-01

## 1. Sources

Every test derives from a requirement of the specification or from upstream code or tests.
Literature and documentation are not evidence for expected values.

| # | Kind | Reference |
|---|------|-----------|
| S1 | requirement | _bmad-output/epic-s0-reference-and-gates/tickets/story-conformance-compares-c-results-against-the-reference.md, requirements 1-6 |
| S2 | requirement | story-conformance-compares-c-results-against-the-reference-plan.md: Intent, Boundaries, I/O & Edge-Case Matrix, Acceptance Criteria |
| S3 | requirement | architecture spine, AD-18 and AD-22; Consistency conventions |
| S4 | contract | tests/CatBoost.Conformance/README.md; signatures in Ad22.cs and ConformanceCommand.cs |
| S5 | formats | reference/README.md: descriptions, fixtures, manifest, dump version 1 |
| - | C++ source | none: the unit is a repository gate, not a port of upstream code |
| - | upstream test | none |

## 2. Behaviour under test

| Member | Type | Behaviour | Source |
|--------|------|-----------|--------|
| `Ad22.Matches` | method | `\|a - b\| <= 1e-9 * max(\|a\|, \|b\|)`, zero absolute tolerance; NaN and each infinity match only their own kind | S3, S4 |
| `ConformanceCommand.Run` | method | reads descriptions, fixtures and results; writes raw results and `report.json`; exit 0 match, 1 divergence, 2 impossible run | S2, S4 |

Corner cases and upstream quirks (reproduced as they are):

- Everything that AD-22 does not name as tolerant is exact, unknown fields, columns and files included (S2, S4).
- The first divergence is ordered by iteration, then stage; model-wide stages come before the iterations, predictions and metrics after all trees (S2, S4).
- The model.json fields that follow from the used splits (`float_features[f].borders`, `features_info.ctrs`, `ctr_data`, `split_index`) are exact and come after all trees, so another split that changes them is named at stage `split` of its own iteration; the mark of an equivalent choice survives such a consistent result (S4).
- `expected` and `actual` of a divergence are one line: JSON objects and arrays are written compactly (S4).
- An equivalent choice fails like any other divergence and is only marked `exception_candidate` (S3, S4).
- All selected cases are checked before the first comparison and write; an impossible run writes no report (S4).

## 3. Expected values

Expected values come only from the reference (golden fixtures written by the reference runner, or
values written in upstream tests). They are never computed by C# code and never edited by hand.
Tests declare no tolerance of their own; comparison with tolerance lives only in Conformance.

The `expected` of a divergence is the literal found in the fixture; the test helper asserts that the
literal is there before it changes it. The `actual` is the text the test writes. Distorted values and
the values of the "equivalent choice" and "special value" tests are inputs of the comparison, not model
values: they exist only in temporary copies, where the manifest SHA-256 is recomputed when the fixture
side has to change. The only numbers a test derives are the errors of a divergence (S4), chosen to be
exact in binary floating point (halved scale; a leaf moved by 2^24 representable doubles). The pairs of
the `Ad22.Matches` tests are inputs of the rule of AD-22.

| Fixture or upstream test | Case description | Used by |
|--------------------------|------------------|---------|
| tests/TestData/higgs-rmse | reference/cases/higgs-rmse.json | model.json, predictions, leaf indexes, structure, ordering |
| tests/TestData/higgs-rmse-dump | reference/cases/higgs-rmse-dump.json | dump quantities, equivalent choice, equivalent choice with derived fields of the model |
| tests/TestData/adult-logloss | reference/cases/adult-logloss.json | CTR data, Probability, Class, derived fields of the model, one-line values |
| tests/TestData/cloudness_small-multiclass | reference/cases/cloudness_small-multiclass.json | `RawFormulaVal:Class=1` |
| tests/TestData/adult-depth-limit-error | reference/cases/adult-depth-limit-error.json | error condition |
| every fixture of the repository | every description | match of the whole repository |

## 4. Test cases

All tests are unit tests in tests/CatBoost.Tests/Unit/Conformance: `Ad22_Matches_Tests.cs` (T1-T2) and
`ConformanceCommand_Run_Tests.cs` (T3-T60). `ConformanceWorkspace.cs` is a helper without tests: a
temporary repository root with copies of descriptions and fixtures.

| ID | Test name | Technique | Input | Expected outcome | Source |
|----|-----------|-----------|-------|------------------|--------|
| T1 | `Matches_PairWithinTheRule_ReturnsTrue` | unit | equal values, relative difference below 1e-9, same special kind | true | S3, S4 |
| T2 | `Matches_PairOutsideTheRule_ReturnsFalse` | unit | difference above 1e-9, zero against non-zero, other kind | false | S3, S4 |
| T3 | `Run_RepositoryWithoutResults_PassesEveryCaseByNameAndKeepsTheFixtures` | unit | real root, temporary `--out` | exit 0, lines by name, `conformance: ok`, fixtures unchanged | S1, S2 AC1-2 |
| T4 | `Run_IdenticalResultsDirectory_PassesInTheArgumentOrder` | unit | identical `--results` | exit 0, lines in argument order | S2 'match' |
| T5 | `Run_PassedCaseWithoutResults_WritesTheReportOfTheContract` | unit | one case | every report field | S2 AC1, S4 |
| T6 | `Run_WithoutResults_SavesTheComparedFilesAsTheyAre` | unit | one case | `results/` equals the files | S1.1, S4 |
| T7 | `Run_DistortedResults_SavesThemAndNamesTheSource` | unit | distorted leaf | raw results, `results_source`, count, root unchanged | S1.1, S4 |
| T8 | `Run_WithoutOut_WritesBelowArtifactsOfTheRepositoryRoot` | unit | no `--out` | `artifacts/conformance/<case>/` | S2 AC1 |
| T9 | `Run_EarlierOutputOfTheCase_IsReplaced` | unit | stale output | replaced | S4 |
| T10 | `Run_RelativeResultsAndOut_AreResolvedFromTheCurrentDirectory` | unit | relative paths | exit 0, full path in the report | S4 |
| T11 | `Run_SameJsonValuesInOtherOrderAndNotation_Passes` | unit | key order, `1.0` for `1`, spaces in `training` | exit 0 | S4 |
| T12 | `Run_OtherSplitBorder_FailsAtSplitWithTheCompleteLine` | unit | border changed by 1e-10 relative | exit 1, whole line, no errors | S2 'exact' |
| T13 | `Run_OtherSplitFeature_FailsAtSplit` | unit | other feature | split, iteration 1 | S1.3 |
| T14 | `Run_OtherLeafOfAnObject_FailsAtTreeWithTheCompleteLine` | unit | other leaf | tree, iteration 3 | S1.3 |
| T15 | `Run_OtherNumberOfTrees_FailsAtTree` | unit | 19 and 21 trees | `oblivious_trees (length)` | S1.3 |
| T16 | `Run_LeafArrayOfOtherLength_FailsAtTreeOnly` | unit | 63 leaf values | one divergence | S4 |
| T17 | `Run_OtherErrorCondition_FailsAtPreprocessing` | unit | exit code, type, step | preprocessing with expected and actual | S1.3 |
| T18 | `Run_ChangedExactQuantityOfTheModel_FailsAtItsStage` | unit | leaf weight, border, parameter inside 1e-9 | fails at its stage | S2 'exact' |
| T19 | `Run_OtherCtrData_FailsAtCtr` | unit | CTR counter | stage ctr | S4 |
| T20 | `Run_ChangedExactPredictionColumn_FailsAtPrediction` | unit | Class, SampleId | exact | S3 |
| T21 | `Run_ChangedExactQuantityOfTheDump_FailsAtItsStage` | unit | RNG seed (uint64) and calls, checksum, tree split, leaf weight | stage and path | S2 'exact', S4 |
| T22 | `Run_TolerantQuantityInsideTheTolerance_Passes` | unit | 12 tolerant quantities | exit 0 | S2 'tolerance' |
| T23 | `Run_TolerantQuantityOutsideTheTolerance_FailsWithIndexAndErrors` | unit | same | stage, iteration, index, three errors | S1.4 |
| T24 | `Run_ScaleHalved_ReportsExactAbsoluteRelativeAndUlpErrors` | unit | scale 1 to 0.5 | 0.5, 0.5, 2^52 | S1.4, S4 |
| T25 | `Run_LeafValueMovedByRepresentableSteps_PassesOrReportsTheSteps` | unit | 2^20 and 2^24 doubles | pass; fail with 2^-32 and 2^24 ULP | S1.4 |
| T26 | `Run_SpecialLeafValue_MatchesByKind` | unit | NaN, infinities in model.json | by kind, no errors | S2 'special' |
| T27 | `Run_SpecialPrediction_MatchesByKind` | unit | `nan`, `inf`, `-inf` | by kind | S2 'special' |
| T28 | `Run_SpecialDumpValue_MatchesByKind` | unit | strings in the dump | by kind | S2 'special' |
| T29 | `Run_OtherChosenSplit_IsMarkedOnlyForAnEquivalentChoice` | unit | other split; scores inside or outside tolerance; two candidates, one candidate, not best bin | exit 1; mark only for an equivalent choice | S2 'equivalent choice', S1.6 |
| T30 | `Run_EquivalentChoiceWithAnotherDivergence_IsNotMarked` | unit | earlier stage or score outside tolerance in the record | not marked | S4 |
| T31 | `Run_MissingResultFile_FailsWithItsName` | unit | each file missing | stage by file, `<present>`/`<absent>` | S2 'structure' |
| T32 | `Run_ExtraResultFile_FailsWithItsName` | unit | unknown file | preprocessing | S2 'structure' |
| T33 | `Run_NoResultDirectoryOfTheCase_FailsForEveryFile` | unit | empty `--results` | three missing files | S4 |
| T34 | `Run_SuccessInPlaceOfAnError_FailsWithBothNames` | unit | model instead of error.json | both named | S2 'structure' |
| T35 | `Run_ErrorInPlaceOfSuccess_FailsWithEveryName` | unit | error.json only | four files named | S2 'structure' |
| T36 | `Run_OtherNumberOfRows_FailsAtRows`, `Run_OtherColumns_FailsAtTheHeader` | unit | row and column | `rows (length)`, `header` | S2 'structure' |
| T37 | `Run_MissingOrExtraField_FailsWithItsPath`, `Run_MissingElementOfABorderList_FailsWithTheLengths` | unit | field, element | path | S2 'structure' |
| T38 | `Run_UnknownFieldWithinTolerance_FailsExactly` | unit | unknown field differs by 1e-10 | fails | S2 Boundaries |
| T39 | `Run_MissingDumpRecord_FailsAtItsIteration`, `Run_UnreadableResultFile_FailsWithItsName` | unit | record removed; broken JSON, gzip, repeated key | exit 1 | S4 |
| T40 | `Run_ItemOfTheResultsThatIsNoCase_FailsOnlyWithoutCaseNames` | unit | stray directory | exit 1 only without names | S4 |
| T41 | `Run_LaterStageOfAnEarlierIteration_IsFirst`, `Run_SeveralStagesOfOneIteration_AreOrderedByStage`, `Run_ModelWideDivergences_ComeBeforeTheIterationsExceptTheDerivedFields`, `Run_DivergencesAfterTheTrees_FollowTheLastIteration` | unit | several divergences | agreed order; the derived fields of the model (T56-T59) are after the trees | S2 AC3, S1.5, S4 |
| T42 | `Run_SameStageInDumpAndModel_ListsTheDumpFirst`, `Run_SameStageInDumpAndLeafIndexes_ListsTheDumpFirst` | unit | same iteration and stage | dump first | S4 |
| T43 | `Run_MoreThanOneHundredDivergences_KeepsTheFirstOneHundred` | unit | 2020 divergences | count 2020, 100 kept | S4 |
| T44 | `Run_SeveralFailedCases_PrintsOneLineEachInOrder`, `Run_PassedAndFailedCase_ReportsEach` | unit | several cases | one line per failed case, order | S4 |
| T45 | `Run_BadArguments_IsImpossible`, `Run_OutWithoutValue_IsImpossible`, `Run_RepeatedOption_IsImpossible`, `Run_ResultsThatAreNoDirectory_IsImpossible` | unit | tolerance options, unknown or repeated arguments and cases | exit 2, `error: ` | S2 'impossible', Boundaries |
| T46 | `Run_NoDescriptions_IsImpossible`, `Run_InvalidDescription_IsImpossible`, `Run_UnknownDatasetField_IsImpossible`, `Run_DescriptionWithoutRequiredField_IsImpossible`, `Run_UnreadableDescription_IsImpossible` | unit | no data; unknown fields (`tolerance`, `atol`), other `comparison_policy` | exit 2 | S2 'impossible', S5 |
| T47 | `Run_ManifestThatDiffersFromTheDescription_IsImpossible`, `Run_BrokenFixtures_IsImpossible`, `Run_DumpInOnlyOneOfDescriptionAndFixtures_IsImpossible` | unit | manifest fields, SHA-256, files | exit 2 | S2 'impossible' |
| T48 | `Run_FixturesWithoutDescription_IsImpossibleOnlyWithoutCaseNames`, `Run_SecondSelectedCaseBroken_WritesNothing` | unit | orphan fixtures; second case broken | exit 2, nothing written | S4 |
| T49 | `Run_OutInsideAProtectedDirectory_IsImpossibleAndWritesNothing`, `Run_CaseNameThatLeadsIntoAProtectedDirectory_IsImpossible` | unit | `--out` into tests/TestData or reference | exit 2, root unchanged | S2 Never |
| T50 | `Run_OutOverlappingResults_IsImpossibleAndKeepsTheResults` | unit | `--out` overlaps `--results` | exit 2, results unchanged | S4 |
| T51 | `Run_EquivalentChoiceWithWhatFollowsFromIt_IsMarked` | unit | equivalent choice plus candidates' `chosen` flags, `removed`, `best.bin` and `best.split` of the one candidate, `tree.splits` of the iteration record | exit 1, marked | S3, S4 |
| T52 | `Run_EquivalentChoiceWithAnotherDifferenceInTheRecord_IsNotMarked` | unit | equivalent choice (two candidates, one candidate) plus another candidate's border, bin number, bin entry or `best.bin`; `distribution`; `candidates` shortened; `score_stdev` missing; a score that is no number; between two candidates also `best.bin` or `best.split` of one of them | exit 1, not marked | S4 |
| T53 | `Run_DumpWithByteOrderMark_FailsAsUnreadable` | unit | dump content with a UTF-8 BOM; UTF-16 LE and BE with a BOM | exit 1, one divergence of the whole file, `<unreadable>` | S4 |
| T54 | `Run_TolerantCellWithTrailingNul_FailsExactly` | unit | NUL after a tolerant TSV number, equal to the reference or inside the tolerance | exit 1, exact divergence without errors | S4 |
| T55 | `Run_UnreadableValueOfTheModel_FailsAndReportsEveryCase` | unit | model.json with a lone surrogate in a string; an exact number with exponent 4294967296; two selected cases | exit 1, `<unreadable>`, a report for each case | S4 |
| T56 | `Run_ConsistentOtherFloatSplitInTheLastIteration_FailsAtSplitOfThatIteration`, `Run_ConsistentOtherCtrSplitInTheLastIteration_FailsAtSplitOfThatIteration` | unit | higgs-rmse: border of the first split of the last tree changed, border list and split_index follow; adult-logloss: the same for a CTR split (ctr_data unchanged); built by `ConsistentModel` | first divergence is `split` of iteration 20 at the border, the rest has no iteration (borders, split_index) | S4 |
| T57 | `Run_DivergenceOnlyInTheDerivedFields_FailsWithoutAnIteration` | unit | adult-logloss: only a border, a CTR border, a counter of `ctr_data` and a split_index differ | exit 1; quantization, ctr, ctr, split, all without an iteration | S4 |
| T58 | `Run_DerivedFieldsAndTheEndOfTheModel_AreOrderedAfterTheLastIteration` | unit | higgs-rmse: leaf of the last tree, border, split_index, bias, prediction, metric | order: leaf_estimation 20, quantization, split, leaf_estimation, prediction, metric | S4 |
| T59 | `Run_EquivalentChoiceWithTheDerivedFieldsOfTheModel_IsMarked` | unit | higgs-rmse-dump: equivalent choice (two candidates, one candidate) with model.json borders and split_index following it | exit 1, first divergence in the dump at split 1, marked | S3, S4 |
| T60 | `Run_StructuredValueOnOneSide_IsWrittenInOneLine` | unit | array replaced by a number, object by null, number by an object or array written with line breaks | `expected`/`actual` without line breaks or spaces, stderr line is one line, same in report.json | S4 |

## 5. Invariants

| ID | Invariant | Tested by | Source |
|----|-----------|-----------|--------|
| INV-1 | No run changes tests/TestData or reference/ | T3, T7, T49 | S2 Never |
| INV-2 | There is one tolerance, 1e-9 with `atol` 0, and no argument or description sets another | T5, T45, T46 | S2 Boundaries |
| INV-3 | A run without data is never a success | T46-T48 | S2 Boundaries |
| INV-4 | A divergence never passes silently, an equivalent choice included | T29, T30, T51-T55, T59 | S3 |

## 6. Existing tests

Search before writing; do not duplicate.

| Existing test | Covers | Action |
|---------------|--------|--------|
| reference/compare/test_compare.py | one-off C++ against C++ check of the reference build | none: another unit |
| reference/runner/test_runner.py | validation of descriptions by the reference runner | none: the C# check is independent (T46) |
| tests/CatBoost.Tests/Architecture/LayerDirectionTests.cs | layers under src/ | none |

## 7. Red run

Tests committed in d4b480a77ef684dc0bfca5af27aa714351325294 on top of the contract b432ea4 (stubs only).
Commands: `dotnet build CatBoost.sln` (0 warnings, 0 errors), then `dotnet test CatBoost.sln`.

Observed 2026-12-01: 226 tests, 224 failed, 2 passed, 0 skipped.

- All 224 failures are `System.NotImplementedException : The method or operation is not implemented.`:
  32 test cases of `Ad22_Matches_Tests` and 192 of `ConformanceCommand_Run_Tests`.
- The 2 passing tests are the existing architecture tests of ARCH-LAYERS-001.

### Second red run

Gaps found by a verification session; the contract was narrowed in 1fbea95 and T51-T55 were written without
reading the C# code of Conformance. Tests committed in 5507937cce16487cee965a40f32827b3a6143ce6.
Commands: `dotnet build CatBoost.sln` (0 warnings, 0 errors), then `dotnet test CatBoost.sln`.

Observed 2026-12-01: 263 tests, 32 failed, 231 passed, 0 skipped.

- T52, all 22 cases: `exception_candidate` is `true`, expected `false`.
- T53, all 3 cases: exit code 0, expected 1.
- T54, all 3 cases: exit code 0, expected 1.
- T55, all 4 cases: exit code 2, expected 1. Run from the console, the same results give
  `error: Cannot read incomplete UTF-16 JSON text as string with missing low surrogate.` (surrogate) and
  `error: The exponent value in the specified JSON number is too large. (Parameter 'exponent')` (exponent).
- T51, all 5 cases, passed: that behaviour already works and guards the narrowing of the mark.
- The 226 tests of the first red run passed.

### Green run

Observed 2026-12-01 at fe0338ae22a3c6b6702611d6f19c02c592aeeabe: `dotnet build CatBoost.sln` (0 warnings,
0 errors), then `dotnet test CatBoost.sln`: 263 tests, 263 passed, 0 failed, 0 skipped.

### Third red run

Contract amended in ffebc65 (derived model.json fields after all trees; one-line values). T41 is changed (test
renamed to `Run_ModelWideDivergences_ComeBeforeTheIterationsExceptTheDerivedFields`) and T56-T60 are added,
written without reading the C# code of Conformance. Commands: `dotnet build CatBoost.sln` (0 warnings,
0 errors), then `dotnet test CatBoost.sln --no-build`. Tests committed in b5c68a2.

Observed 2026-12-01: 273 tests, 11 failed, 262 passed, 0 skipped.

- `Run_ModelWideDivergences_ComeBeforeTheIterationsExceptTheDerivedFields`: the quantization of `has_nans` is
  not second; the borders and `ctrs` are still reported before the iterations.
- `Run_ConsistentOtherFloatSplitInTheLastIteration_FailsAtSplitOfThatIteration`: first divergence is
  `quantization` (`features_info.float_features[21].borders (length)`), expected `split` of iteration 20.
- `Run_ConsistentOtherCtrSplitInTheLastIteration_FailsAtSplitOfThatIteration`: first divergence is `quantization`
  (`features_info.ctrs[4].borders[0]`), expected `split` of iteration 20.
- `Run_DivergenceOnlyInTheDerivedFields_FailsWithoutAnIteration`: `features_info.ctrs` is reported as
  `quantization` (expected `ctr`), `split_index` has iteration 1 (expected none).
- `Run_DerivedFieldsAndTheEndOfTheModel_AreOrderedAfterTheLastIteration`: the border comes before the last
  iteration.
- `Run_EquivalentChoiceWithTheDerivedFieldsOfTheModel_IsMarked`, both cases: the first divergence is the
  model-wide `quantization` of the borders, not the dump split, so the mark is lost.
- `Run_StructuredValueOnOneSide_IsWrittenInOneLine`, all 4 cases: `expected` or `actual` is written with
  line breaks and indentation.
- The 262 other tests, T1-T55 apart from the changed T41 test, pass.

## 8. Assumptions and open questions

Findings about wrong tests or sources go to `registry/findings.json`.

Readings chosen where the contract is silent or ambiguous:

- Relative error is `|expected - actual| / max(|expected|, |actual|)`, as in the rule of AD-22; the ULP error is the number of representable doubles between the values (only same-sign pairs are tested).
- The number format of the errors in the divergence line is not fixed: tests compare the values in `report.json` and only the line prefix (and `0.5` for the halved scale).
- Dump path `iteration[N]` names the record of iteration `N` (from 1), like `split[iteration=N,...]`, although the contract says that indices start at 0.
- A missing `iteration` record of the dump belongs to stage `tree`; the path of a missing record is not asserted.
- The text of a line for a whole file (empty path) is asserted only up to the file name.
- The line about an item of `--results` that is not a case has no format: only its name, exit 1 and the last line are asserted.
- Whether a failed run also prints `<case>: passed` lines is not fixed and not asserted.
- `parameters.dataset` of the report is the object of the description (the manifest holds only the name).
- `environment.conformance` values have no fixed format: the tests assert the keys and non-empty strings.
- For a missing or extra tree, row, column or list element only the first (or the named) divergence is asserted where the contract does not say which further entries exist.
- The plan's design note puts "dump state" at stage `tree`; the contract is more precise (header state is `preprocessing` or `quantization`, iteration state is `tree`) and is followed.
- T29 and T30 change only `chosen` of the split record, not the `chosen` flags of the candidates; T51 covers the flags.
- T53: an unreadable file is a divergence of the whole file (empty path). Its stage and `expected` text are not fixed and not asserted.
- T55: the contract does not say whether an unreadable value is reported for the whole file or at its path, nor its stage: only the file and `actual` = `<unreadable>` are asserted.

- T56-T59: the divergences that follow from a consistent other split are asserted by their first element and by `Contain` (the paths of the further split_index values and of the element differences of a border list of equal length are not all listed); only their stage and absent iteration are fixed.
- T57: the order of the `features_info.ctrs` divergence and the `ctr_data` divergence (both stage `ctr`, no iteration) is not fixed; only the stage sequence is asserted.
- T58 does not include a `tree` divergence without an iteration (the contract names no fixture-reachable one); `leaf_estimation` without an iteration is read as coming before `prediction`.
- T60: the `...` cut of a long value is allowed; a compact object has no `": "` or `", "` and no line break. The text of a JSON string key inside a long value is not asserted beyond the first character.
- T56-T59 build the consistent result with `ConsistentModel` (a test helper that rebuilds the border lists and `split_index` from the used splits, in the shape of the reference fixtures); it only prepares inputs.
- T59: in the one-candidate case the choice is fixed by the dump (another bin of feature 7, which has a single border), so the consistent model.json keeps `split_index` and differs only in `features_info.float_features[7].borders[0]` (quantization, no iteration); the `split_index` divergence is asserted only for the two-candidate case, where the border moves from feature 7 to feature 26 and the indices shift.
- The path of a key that is not a plain name is written `ctr_data["<JSON-escaped key>"]` (T57 expects it for the CTR table keys).

Not covered:

- `--out` through a symbolic link, also with `..` in its target, and a result file that is a link to nowhere: creating a link needs elevated rights on Windows. The implementation session checked by hand on a temporary copy, not by a test: an `--out` symbolic link whose target has `..` is refused with exit 2, and a dangling symbolic link among the results gives exit 1 with `<unreadable>`.
- The console entry point (search for CatBoost.sln) and the length at which long values are truncated.
- Acceptance criterion "AGENTS.md names the command": documentation, not a test.
