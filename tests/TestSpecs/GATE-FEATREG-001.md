# Test Specification: GATE-FEATREG-001

- **ID:** GATE-FEATREG-001
- **Title:** upstream-features.json lists every upstream feature, parameter, format, algorithm, platform and operation; check_upstream_features.py proves completeness
- **Status:** Red
- **Last updated:** 2026-12-03

## 1. Sources

| # | Kind | Reference |
|---|------|-----------|
| S1 | requirement | docs/CatBoost_DotNet_Technical_Specification.md, sections 2 and 3 |
| S2 | requirement | architecture spine, AD-13, AD-18, INV-6 |
| S3 | requirement | _bmad-output/epic-s0-reference-and-gates/tickets/story-every-upstream-feature-and-parameter-is-registered.md, requirements 1-4 and Notes |
| S4 | requirement | story-every-upstream-feature-and-parameter-is-registered-plan.md, frozen intent, owner decisions of 2026-12-02 and I/O matrix |
| S5 | C++ and other upstream sources at b1bd2a6d77219e82a1acfcedfccb8e6f6c1ee084 | the files named in section 2.3; read to fix the syntax the enumeration rules accept, none is ported |
| S6 | requirement | product owner, test session of 2026-12-03: close FND-005…009 and FND-013…015; rules enumerate upstream sources instead of listing missed names; an exclusion is allowed only for what the core, the CLI and the Python package do not have; no existing check is weakened |
| S7 | requirement | registry/findings.json, FND-005…FND-009, FND-013…FND-015 |
| - | upstream test | none |

## 2. Behaviour under test

### 2.1 Commands

| Command | Behaviour | Source |
|---------|-----------|--------|
| `registry/inventory_upstream_features.py [--source DIR] [--out FILE] [--tests FILE]` | writes the registry; defaults: `registry/upstream-features.json`, `registry/upstream-tests.json`; without `--source` copies `catboost/` from the image `catboost-reference:v1.2.10`; exit 0, or 2 with `error: ...` | S4 |
| `tests/Gates/check_upstream_features.py [--root DIR] [--source DIR]` | reads `registry/upstream-features.json`, `registry/feature-exclusions.json`, `registry/upstream-tests.json` of the root; exit 0 and `check_upstream_features: ok`; exit 1 with one `violation: <code>: <key> [<detail>]` line per problem (all problems in one run); exit 2 with `error: ...`; writes nothing into the root; works without the generator file (no shared code) | S4 |

Exit 2: the source directory does not exist, or neither `--source` nor docker/the image is available
(the message contains `source`); an enumeration list of section 2.3 is empty (the message names
**every** empty list); one of the three registry files is missing or not valid JSON (the message
contains the file name); the registry has no entries; its `source_sha` is not the pinned one (the
message contains `sha`). The generator exits 2 for the source cases and for an empty list other than
the `exclusion:*` ones.

### 2.2 Registry format

`{"schema_version": 1, "source_sha": <pinned SHA>, "entries": [...]}`. Every entry has exactly these fields:

| Field | Value |
|-------|-------|
| `id` | `AREA-NAME-NNN`, unique; kept on regeneration, also when new upstream items appear |
| `kind` | `feature`, `parameter`, `format`, `algorithm`, `platform`, `operation` |
| `scope`, `name` | as in section 2.3; no spaces |
| `key` | `<kind>:<scope>:<name>`; entries are matched with the sources by it |
| `aliases` | list, `[]` when none |
| `source` | `{"sha": <pinned SHA>, "path": <existing file under the source root, with />}` |
| `csharp_counterpart` | `null` until ported |
| `platform` | non-empty string, `any` by default |
| `upstream_tests` | `{"status": "candidate-unverified" \| "verified" \| "none-found", "ids": [<id of upstream-tests.json>]}`; `ids` is empty exactly for `none-found` |
| `tests` | C# test IDs, `[]` until written |
| `status` | `not-ported` (generated), `ported` (needs `csharp_counterpart`), `not-a-feature` (only `feature` and `operation`; needs a non-blank `not_feature_reason`) |
| `acceptance_criterion` | non-empty string |
| `not_feature_reason`, `notes` | string or `null` |

Candidate links are found by name; the matching rule is the generator's, but a test whose name is
`test_<name>` is a candidate, and an entry whose name occurs in no upstream test is `none-found`.
The `notes` of `parameter:training:per_object_feature_penalties` name the dump risk
`UsedFeaturesPerObject` (S3 Notes).

Regeneration over an existing `--out` keeps, per `key`: `id`, `status`, `csharp_counterpart`,
`tests`, `platform`, `acceptance_criterion`, `not_feature_reason`, a non-null `notes`, and
`upstream_tests` whose status is `verified`. Output is deterministic.

### 2.3 Enumeration lists

Paths are relative to the upstream root. Commented-out code never counts. Names are deduplicated
within a list.

| List (`kind:scope`) | Items and names | Aliases |
|---------------------|-----------------|---------|
| `feature:python` | `.py` files under `catboost/python-package/catboost/`, no path component starting with `_` except `__init__.py`. Top-level classes and functions without a leading `_`, and the methods (properties included) without a leading `_` of those classes and of `_`-classes that such a class of the same module derives from. Name: dotted module path from `python-package/` plus `.<Class>`/`.<function>`/`.<Class>.<method>` (the defining class); nested functions do not count | none |
| `feature:docs` | `catboost/docs/en/concepts/*.md`; name is the file stem | none |
| `parameter:training` | in `catboost/private/libs/options/plain_options_helper.cpp`: the first string literal after `plainOptions,` of every `Copy*(` call (may span lines), and every `plainOptions.Has("x")` and `plainOptions["x"]`; calls on other objects (`treeOptions`, ...) do not count. In `text_processing_options.cpp` and `embedding_processing_options.cpp`: the values of `const TString <name>OptionName = "x";` | none |
| `parameter:cli` | `.cpp` files under `catboost/app/` and `catboost/private/libs/` (not `ut` directories): long names of `AddLongOption(['c',] "name"`, and of the first `AddLongName` of an `AddCharOption('c', ...)` chain; same name in several places is one entry | further `AddLongName` literals; `-c` for a short character |
| `parameter:metric` | `catboost/libs/metrics/*.cpp`. Name `<owner>.<param>`: literals of `ValidParams->insert("x")` and `TParamInfo{"x"`; owner is the nearest preceding `<Class>::Create(` / `<Class>::ValidParamSets(` definition (`<Class>`) or `case ELossFunction::<Name>` (`<Name>`). `ValidParams->insert(GetCombinationLossKey(` and `...WeightKey(` give `<owner>.loss`, `<owner>.weight`. `validParams.insert(...)` gives `common.<value>`; `PREDICTION_BORDER_PARAM` is resolved from its definition in `private/libs/options/metric_options.h` | none |
| `parameter:python` | `core.py`: argument names (not `self`, `*args`, `**kwargs`) of `__init__` of `CatBoost`, `CatBoostClassifier`, `CatBoostRegressor`, `CatBoostRanker` and of the functions `train` and `cv`; the first name of every `_process_synonyms_group([...])`; the canonical key of every `params['<canonical>'] = params['<alias>']`. An alias gets no entry of its own | the other names of the synonym group; `<alias>` of the assignment |
| `format:model` | enumerators of `EModelType`, `catboost/libs/model/enums.h` | the strings of the enumerator's comment other than the name itself |
| `format:column` | enumerators of `EColumn`, `catboost/libs/column_description/column.h` | none |
| `algorithm:<Enum>` (list name `algorithm`) | enumerators of every `enum` and `enum class` of `catboost/private/libs/options/enums.h`, namespaces included | none |
| `platform:cmake` | `<platform>` of every `catboost/**/CMakeLists.<platform>.txt` | none |
| `operation:c-api-model`, `operation:c-api-train` | functions declared with `CATBOOST_API` in `catboost/libs/model_interface/c_api.h` and `catboost/libs/train_interface/catboost_api.h` (`#define` lines do not count) | none |
| `operation:cpp-api` | public methods of `ModelCalcerWrapper` in `catboost/libs/model_interface/wrapped_calcer.h`, without constructors and destructor; overloads are one entry | none |
| `operation:cli` | `AddMode("x"` in `catboost/app/*.cpp`: name `x` in `main.cpp`; in `mode_<m>.cpp` name `<m>.x` (`_` of `<m>` written `-`) | none |

Further lists (S6, S7). The first column is the list name used in the exit 2 message; each list is
checked for emptiness on its own. A key produced by several lists is one entry.

| List name | `kind:scope` and items | Aliases |
|-----------|------------------------|---------|
| `parameter:loss` (FND-005) | `parameter:metric`, name `loss.<p>`, for every loss parameter read in `.cpp`/`.h` under `catboost/libs/` and `catboost/private/libs/` (not `ut`): the literal second argument of `GetParamOrDefault(`; the literal of `M.find("p")`, `M.contains("p")`, `M.at("p")` where `M` is a `GetLossParamsMap()` or `GetParamsMap()` call, a variable named `lossParams` or `metricParams`, or a variable initialised in that file from one of those calls. Other objects do not count | none |
| `feature:export` (FND-006) | `feature:python`. (a) Public names of `catboost/__init__.py` (strings of `__all__ = [...]` and `__all__.extend([...])`, imported names, top-level assignment targets; no leading `_`) that no public `.py` module defines by a top-level `class` or `def`: `catboost.<Name>`. (b) For such a name defined as a `class` in `_catboost.pyx`: its `def` methods without a leading `_`, `catboost.<Class>.<method>`. (c) Top-level `<name> = _catboost.<x>` in a public `.py` module, `<name>` without a leading `_`: `<module>.<name>` | none |
| `feature:metric-class` (FND-006) | `feature:python`, `catboost.metrics.<Metric><suffix>`: `<Metric>` is every enumerator of `ELossFunction` for which `IsSkipInMetricsParamsExport` (`libs/metrics/metric.cpp`) does not return true; the suffixes are the last strings of the `TParamSet`s in `<Class>::ValidParamSets()`, `<Class>` being what `ValidParamSets(ELossFunction)` returns for that case | none |
| `parameter:method` (FND-009, FND-014) | `parameter:python`: argument names (not `self`, `cls`, `*args`, `**kwargs`) of every function and method that is a `feature:python` item of a `.py` file, of the `__init__` of its public classes, and of the methods and `__init__` of the classes of (b) | In every function of a public `.py` module, `C = A` or `C = not A` where `C` and `A` are different arguments of that function makes `A` an alias of `C` (`C` gets an entry; `A` gets none) |
| `format:dataset`, `format:pairs`, `format:baseline` (FND-013) | non-empty scheme strings of `TDatasetLoaderFactory::`, `TPairsDataLoaderFactory::` and `TBaselineReaderFactory::TRegistrator<...> <var>("x")` in `.cpp` under `catboost/libs/` and `catboost/private/libs/` | none |
| `format:file` (FND-013) | stems of `catboost/docs/en/concepts/input-data_*.md` and `output-data_*.md` | none |

The C/C++ API and CLI elements of the owner's four capability sources are the `operation` entries;
`not-a-feature` with a reason marks the ones that are not capabilities.

### 2.4 Binding-only parameters

| List | Items |
|------|-------|
| `exclusion:r` | `catboost/R-package/R/*.R`: names of `#' @param <name>` (comma lists split) and of `#' ... \item <identifier>` lines that hold nothing else |
| `exclusion:spark` | `<name>` of `final val <name>: <...>Param` in `catboost/spark/**/src/main/**/params/*.scala` |
| `exclusion:jvm` | parameter names of `public` methods and constructors in `catboost/jvm-packages/**/src/main/java/**/*.java` |

`exclusion:r` also holds (FND-007) the argument names, except `...`, of every function assigned at
the start of a line (`name <- function(`, `name$member <- function(`) in `catboost/R-package/R/*.R`;
functions nested in a body do not count.

A name is covered, that is, present in the core, the CLI or the Python package, when it equals,
ignoring case and `_`, `-`, `.`, the name or an alias of a `parameter`, `algorithm` or `format`
entry, or the part after the last `.` of a `parameter:metric` name. Short CLI flags (aliases that
start with `-`) cover nothing (FND-008). An exclusion of a covered name is a violation
(`stale-exclusion`) whatever its status (S6). Every uncovered name of a binding needs an entry in
`registry/feature-exclusions.json`: `{"schema_version": 1, "source_sha": SHA, "entries": [{"name",
"binding": "r"|"spark"|"jvm", "source": {"sha", "path"}, "reason", "status":
"proposed"|"approved", "approval": null | {"by", "date": "YYYY-MM-DD"}}]}`.
Its key in violations is `exclusion:<binding>:<name>`.

### 2.5 Violation codes

| Code | When | Detail (third token) |
|------|------|----------------------|
| `missing-entry` | item of a list without a registry entry | |
| `stale-entry` | entry without an item in the sources | |
| `missing-field` | entry or exclusion without a field (a missing `key`, `kind`, `scope` or `name` must at least give exit 1) | field |
| `missing-alias` | alias of the sources absent from `aliases` | alias |
| `duplicate-id` | `id` used twice | |
| `bad-id`, `bad-key`, `bad-source` | wrong `id` pattern; `key` differs from `kind:scope:name`; wrong SHA or nonexistent path | |
| `bad-status` | unknown status; `ported` without counterpart; `not-a-feature` on another kind; unknown exclusion status | |
| `reason-missing` | `not-a-feature` or exclusion without a non-blank reason | |
| `bad-value` (FND-015) | `platform` or `acceptance_criterion` not a non-blank string; `tests` or `aliases` not a list of non-blank strings; `csharp_counterpart` neither null nor a non-blank string; `notes` or `not_feature_reason` neither null nor a string | field |
| `bad-tests` | `upstream_tests` malformed or status and `ids` inconsistent | |
| `unknown-test` | id absent from `upstream-tests.json` | test id |
| `missing-risk-note` | `per_object_feature_penalties` without `UsedFeaturesPerObject` in `notes` | |
| `missing-exclusion` | binding-only parameter neither covered nor excluded | |
| `stale-exclusion` | exclusion absent from that binding's sources, or covered (2.4) | |
| `exclusion-not-approved` | `approved` without a non-blank `by` and a `YYYY-MM-DD` `date` | |

A single injected problem yields exactly that one violation.

## 3. Expected values

Not applicable: no model values. Expected keys and aliases follow from the synthetic tree in the
test module and the rules of section 2.

| Fixture or upstream test | Case description | Used by |
|--------------------------|------------------|---------|
| not applicable | | |

## 4. Test cases

Module `tests/Gates/test_check_upstream_features.py`; technique: gate self-test on a synthetic
upstream tree and a temporary root.

| ID | Class and test | Expected outcome | Source |
|----|----------------|------------------|--------|
| T1 | `InventoryTests.test_registers_exactly_the_items_of_every_list` | registers exactly the items of every list (generator contract, 2.1-2.3) | S4 |
| T2 | `InventoryTests.test_registry_carries_schema_version_and_source_sha` | registry carries schema version and source sha (generator contract, 2.1-2.3) | S4 |
| T3 | `InventoryTests.test_every_entry_has_every_field_with_unported_defaults` | every entry has every field with unported defaults (generator contract, 2.1-2.3) | S4 |
| T4 | `InventoryTests.test_ids_are_unique` | ids are unique (generator contract, 2.1-2.3) | S4 |
| T5 | `InventoryTests.test_aliases_are_recorded_on_the_canonical_entry` | aliases are recorded on the canonical entry (generator contract, 2.1-2.3) | S4 |
| T6 | `InventoryTests.test_upstream_test_of_the_same_name_is_an_unverified_candidate` | upstream test of the same name is an unverified candidate (generator contract, 2.1-2.3) | S4 |
| T7 | `InventoryTests.test_entry_without_an_upstream_test_says_so` | entry without an upstream test says so (generator contract, 2.1-2.3) | S4 |
| T8 | `InventoryTests.test_per_object_feature_penalties_refers_to_the_dump_risk` | per object feature penalties refers to the dump risk (generator contract, 2.1-2.3) | S4 |
| T9 | `InventoryTests.test_generation_is_deterministic` | generation is deterministic (generator contract, 2.1-2.3) | S4 |
| T10 | `InventoryTests.test_regeneration_keeps_manual_fields` | regeneration keeps manual fields (generator contract, 2.1-2.3) | S4 |
| T11 | `InventoryTests.test_new_upstream_item_does_not_renumber_existing_ids` | new upstream item does not renumber existing ids (generator contract, 2.1-2.3) | S4 |
| T12 | `InventoryTests.test_missing_source_is_an_error` | missing source is an error (generator contract, 2.1-2.3) | S4 |
| T13 | `InventoryTests.test_no_image_is_an_error` | no image is an error (generator contract, 2.1-2.3) | S4 |
| T14 | `InventoryTests.test_empty_list_is_an_error` | empty list is an error (generator contract, 2.1-2.3) | S4 |
| T15 | `CompletenessTests.test_complete_registry_passes` | complete registry passes (violations, 2.5; criteria 1-2) | S4 |
| T16 | `CompletenessTests.test_check_does_not_need_the_generator` | check does not need the generator (violations, 2.5; criteria 1-2) | S4 |
| T17 | `CompletenessTests.test_check_writes_nothing_into_the_root` | check writes nothing into the root (violations, 2.5; criteria 1-2) | S4 |
| T18 | `CompletenessTests.test_removed_entry_of_every_kind_is_named` | removed entry of every kind is named (violations, 2.5; criteria 1-2) | S4 |
| T19 | `CompletenessTests.test_every_removed_entry_is_reported_in_one_run` | every removed entry is reported in one run (violations, 2.5; criteria 1-2) | S4 |
| T20 | `CompletenessTests.test_new_item_in_the_source_is_missing` | new item in the source is missing (violations, 2.5; criteria 1-2) | S4 |
| T21 | `CompletenessTests.test_entry_absent_from_the_source_is_stale` | entry absent from the source is stale (violations, 2.5; criteria 1-2) | S4 |
| T22 | `CompletenessTests.test_removed_field_is_named_with_the_entry` | removed field is named with the entry (violations, 2.5; criteria 1-2) | S4 |
| T23 | `CompletenessTests.test_entry_without_an_identity_field_is_not_a_pass` | entry without an identity field is not a pass (violations, 2.5; criteria 1-2) | S4 |
| T24 | `CompletenessTests.test_every_removed_alias_is_named` | every removed alias is named (violations, 2.5; criteria 1-2) | S4 |
| T25 | `CompletenessTests.test_duplicate_id_is_reported` | duplicate id is reported (violations, 2.5; criteria 1-2) | S4 |
| T26 | `CompletenessTests.test_malformed_values_are_reported` | malformed values are reported (violations, 2.5; criteria 1-2) | S4 |
| T27 | `CompletenessTests.test_per_object_feature_penalties_without_the_risk_fails` | per object feature penalties without the risk fails (violations, 2.5; criteria 1-2) | S4 |
| T28 | `NotAFeatureTests.test_feature_and_operation_with_a_reason_pass` | feature and operation with a reason pass (statuses, 2.2) | S4 |
| T29 | `NotAFeatureTests.test_without_a_reason_fails` | without a reason fails (statuses, 2.2) | S4 |
| T30 | `NotAFeatureTests.test_other_kinds_cannot_be_marked` | other kinds cannot be marked (statuses, 2.2) | S4 |
| T31 | `UpstreamTestLinkTests.test_verified_link_to_a_registered_test_passes` | verified link to a registered test passes (test links, 2.2; criterion 3) | S4 |
| T32 | `UpstreamTestLinkTests.test_unknown_test_id_is_named` | unknown test id is named (test links, 2.2; criterion 3) | S4 |
| T33 | `UpstreamTestLinkTests.test_inconsistent_link_fails` | inconsistent link fails (test links, 2.2; criterion 3) | S4 |
| T34 | `ExclusionTests.test_every_binding_only_parameter_without_an_exclusion_is_named` | every binding only parameter without an exclusion is named (exclusions, 2.4) | S4 |
| T35 | `ExclusionTests.test_new_binding_parameter_is_named` | new binding parameter is named (exclusions, 2.4) | S4 |
| T36 | `ExclusionTests.test_exclusion_without_a_reason_fails` | exclusion without a reason fails (exclusions, 2.4) | S4 |
| T37 | `ExclusionTests.test_removed_exclusion_field_is_named` | removed exclusion field is named (exclusions, 2.4) | S4 |
| T38 | `ExclusionTests.test_approved_without_a_name_and_a_date_fails` | approved without a name and a date fails (exclusions, 2.4) | S4 |
| T39 | `ExclusionTests.test_approved_with_a_name_and_a_date_passes` | approved with a name and a date passes (exclusions, 2.4) | S4 |
| T40 | `ExclusionTests.test_unknown_status_fails` | unknown status fails (exclusions, 2.4) | S4 |
| T41 | `ExclusionTests.test_exclusion_absent_from_the_binding_is_stale` | exclusion absent from the binding is stale (exclusions, 2.4) | S4 |
| T42 | `ExclusionTests.test_exclusion_of_a_core_parameter_is_stale` | exclusion of a core parameter is stale (exclusions, 2.4) | S4 |
| T43 | `UnusableInputTests.test_empty_list_is_not_a_pass` | empty list is not a pass (exit 2, 2.1) | S4 |
| T44 | `UnusableInputTests.test_missing_source_is_an_error` | missing source is an error (exit 2, 2.1) | S4 |
| T45 | `UnusableInputTests.test_no_image_is_an_error` | no image is an error (exit 2, 2.1) | S4 |
| T46 | `UnusableInputTests.test_missing_file_is_an_error` | missing file is an error (exit 2, 2.1) | S4 |
| T47 | `UnusableInputTests.test_unreadable_file_is_an_error` | unreadable file is an error (exit 2, 2.1) | S4 |
| T48 | `UnusableInputTests.test_empty_registry_is_an_error` | empty registry is an error (exit 2, 2.1) | S4 |
| T49 | `UnusableInputTests.test_registry_of_another_sha_is_an_error` | registry of another sha is an error (exit 2, 2.1) | S4 |
| T50 | `ValueTests.test_empty_or_wrongly_typed_value_is_named` | `bad-value` with the field | FND-015 |
| T51 | `ValueTests.test_filled_optional_values_pass` | exit 0 | FND-015 |
| T52 | `BindingRuleTests.test_exclusion_of_a_name_the_core_cli_or_python_has_is_a_violation` | `stale-exclusion` for `top_size`, `weights`, `models`, `export_parameters`, `ostr_type`, an algorithm, a format alias, metric parameters | S6 |
| T53 | `BindingRuleTests.test_new_r_function_argument_without_documentation_is_named` | `missing-exclusion` | FND-007 |
| T54 | `SourceRuleTests.test_new_upstream_constructs_are_missing` | `missing-entry` for each new construct | S6, FND-005, 006, 013, 014 |
| T55 | `SourceRuleTests.test_new_synonym_resolved_in_code_is_a_missing_alias` | `missing-alias` | FND-009 |

The lists of 2.3 and 2.4 added on 2026-12-03 are also covered by the extended synthetic tree in T1,
T5, T15, T18, T19, T24, T34 and T43; FND-008 by the R argument `f` in T34.

## 5. Invariants

| ID | Invariant | Tested by | Source |
|----|-----------|-----------|--------|
| INV-1 | Every failing case starts from inputs the check accepts and injects one problem (or the listed set) | `CompletenessTests`, `ExclusionTests`, `UpstreamTestLinkTests`, `NotAFeatureTests` | S4 |
| INV-2 | The real registries and sources are never touched | all | S4 |
| INV-3 | An empty enumeration never passes | `UnusableInputTests.test_empty_list_is_not_a_pass` | S4 |

## 6. Existing tests

| Existing test | Covers | Action |
|---------------|--------|--------|
| tests/Gates/test_check_upstream_tests.py (GATE-TESTREG-001) | the registry of upstream tests | pattern reused; no overlap |

## 7. Red run

On top of commit `5cf03d4`, with neither script present: `python3 -m unittest discover -s tests/Gates -p test_check_upstream_features.py` runs 49 tests, all 49 fail in `setUp` (`can't open file .../registry/inventory_upstream_features.py`).

### 7.1 Red run of the extension

Test session of 2026-12-03, against the unchanged scripts of `de6406c`: the module runs 55 tests and fails (136 failures and 12 errors, subtests counted). The extended synthetic tree is the common starting point, so the older cases fail too: the current generator and check do not satisfy the new lists of it. The errors are look-ups of entries the generator does not create yet.

## 8. Assumptions and open questions

- Not covered by self-tests, verified in the implementation session against the real sources: the
  entries of `registry/limitations.json` (`UsedFeaturesPerObject`) and `registry/findings.json`
  (sampled comparison with the upstream documentation), the documentation of the lists in
  `registry/README.md`, and `check_upstream_features.py` on the real registry (needs the image).
- The rules of 2.3 and 2.4 were written from the pinned sources. If a rule misses a real upstream
  construct, record a finding; a test session extends the rule and the tests.
- JVM binding code has only data arguments; they are enumerated and excluded with reasons rather
  than skipped (owner decision: no binding parameter is dropped silently).
- Not self-tested: that the real registry and `feature-exclusions.json` satisfy the extended rules;
  the implementation session regenerates the registry, removes the exclusions that became violations
  and adds the new ones as `proposed`.
- `format:file` takes the upstream documentation as the enumeration of the file formats that have no
  loader registrar.
- The `AREA`/`NAME` derivation of `id` is left to the implementation.
