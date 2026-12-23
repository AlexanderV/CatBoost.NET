- source_plan: `_bmad-output/epic-s0-reference-and-gates/tickets/story-the-pinned-reference-builds-from-source-plan.md`
  summary: The architecture spine (Середовища) still says Docker integration is missing in WSL.
  evidence: The reference image was built with Docker Desktop in WSL on 2026-12-01; the sentence predates this story.
- source_plan: `_bmad-output/epic-s0-reference-and-gates/tickets/story-the-runner-repeats-its-own-trees-plan.md`
  summary: It is not settled whether AD-18 tests-first applies to Python tooling tests in `reference/`.
  evidence: maybe-false, medium if true (unverified). `runner.py` and `test_runner.py` were written in one session; the epic exempts stories 1-3 from C# tests and the TestSpec format but does not mention ordering. The product owner's decision would settle it.
- source_plan: `_bmad-output/epic-s0-reference-and-gates/tickets/story-the-runner-dumps-every-training-iteration-plan.md`
  summary: The dump and step mode do not carry `UsedFeaturesPerObject`, so per-object feature penalties may not repeat from a dumped state.
  evidence: maybe-false, medium if true (unverified). `Restore` in `reference_dump.h` restores `UsedFeatures` only. A step-mode run with `per_object_feature_penalties` would settle it.
- source_plan: `_bmad-output/epic-s0-reference-and-gates/tickets/story-a-solution-builds-and-tests-with-strict-gates-plan.md`
  summary: Verify.NUnit 33.8.0 from the spine Stack table cannot be used without a product owner decision before the first snapshot test.
  evidence: A scratch build on 2026-12-01 failed with SponsorCheck SC021 and the package declares `OsmfEula.txt`, which is outside the allowed licenses. Options include an older MIT version, sponsoring, or another snapshot tool.

- source_plan: `_bmad-output/epic-s0-reference-and-gates/tickets/spike-gortex-upstream-catboost-plan.md`
  summary: Spike 10 report lacks the input/output token split, per-query memory and a path listing of `~/.claude` changes that criteria 1 and 3 ask for.
  evidence: Session reports give only total tokens; the host Claude Code session changed `~/.claude` files, so the strict before/after check could not be shown; the report states both limits and the owner can decide whether they matter for the Gortex decision.

- source_plan: `_bmad-output/epic-s0-reference-and-gates/tickets/story-every-upstream-test-is-registered-plan.md`
  summary: `check_upstream_tests.py` validates only presence of `platform`, `acceptance_criterion`, `tests` and `kind`, not their types or allowed values.
  evidence: `platform: null` or `tests: "x"` passes `check_entries`; low severity, the README lists `bad-kind` but it fires only on a kind mismatch with the independent count.

- source_plan: `_bmad-output/epic-s0-reference-and-gates/tickets/story-no-merge-can-cheat-the-gates.md`
  summary: The gates do not catch `<Import>` from `reference/`, and the license gate does not check the dependencies of the reference image.
  evidence: `CheckNothingComesFromReference` (CBN0001) covers `ProjectReference`, `Reference`, `Compile` and the other item types, not `<Import>`; image dependencies belong to R8 and AD-21. The product owner decides whether to ban `<Import>` in the gates or to accept the limit in `registry/limitations.json`; the question is outside R7, R9 and R10 of story 9.
