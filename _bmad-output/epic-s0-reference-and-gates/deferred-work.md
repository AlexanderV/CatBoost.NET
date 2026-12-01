- source_plan: `_bmad-output/epic-s0-reference-and-gates/tickets/story-the-pinned-reference-builds-from-source-plan.md`
  summary: The architecture spine (Середовища) still says Docker integration is missing in WSL.
  evidence: The reference image was built with Docker Desktop in WSL on 2026-12-01; the sentence predates this story.
- source_plan: `_bmad-output/epic-s0-reference-and-gates/tickets/story-the-runner-repeats-its-own-trees-plan.md`
  summary: It is not settled whether AD-18 tests-first applies to Python tooling tests in `reference/`.
  evidence: maybe-false, medium if true (unverified). `runner.py` and `test_runner.py` were written in one session; the epic exempts stories 1-3 from C# tests and the TestSpec format but does not mention ordering. The product owner's decision would settle it.
