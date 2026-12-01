---
title: 'CI builds and tests every MR on Linux and Windows'
type: feature
ticket: '5'
created: '2026-12-01'
status: built
baseline_revision: '261e5376bcf9fef84908a43458f0deb194b87cd6'
route: 'oneshot'
route_source: 'auto'
risk: 'medium'
review: 'quick'
review_source: 'pinned'
lenses_ran: ['quick']
review_loop_iteration: 0
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** Build, tests and gates run only when an agent runs them in its own session, so a pull request to `master` carries no independent evidence.

**Approach:** One GitHub Actions workflow for every pull request to `master`: restore, build and test on Linux x64 and Windows x64, and the existing gates (duplicates, licenses, gate self-tests) and Python tooling tests on Linux x64.

**Acceptance criteria:**
- Given an open pull request to `master`, when CI finishes, then build, test and the build gates have run on Linux x64.
- Given the same pull request, then build and test have also run on Windows x64.
- Given a pull request with a deliberately broken test, when CI finishes, then the check is red and its log names the test.

**Out of scope:** conformance, fixture regeneration, anti-bypass checks, ruleset changes (story 9). No gate, analyzer or build setting is weakened, NuGet audit included.

</frozen-after-approval>

## Implementation Notes

- Oneshot: one workflow file of under 100 lines plus a short mention in `AGENTS.md` and `README.md`.
- Risk raised from `low` to `medium`: the owner will trust these checks when merging, so a falsely green job would matter.
- No new repository tests: the criteria are observable only on real GitHub runs, so they are proven with `gh` on the story's pull request and on a throwaway probe pull request.
- NuGet audit (note from story 4): left as is. A new advisory turns CI red; the fix is a package update, and any relaxation needs the product owner.
- Evidence (2026-12-01): PR #11, run 46669528085: all three jobs green, 0 warnings and 2/2 tests on both platforms, both gate scripts `ok`, 99 gate self-tests and 54 + 21 reference tests passed. Probe PR #12, run 46671150852: both `build-test` jobs red, each log names `Probe_DeliberatelyBrokenTest_TurnsTheCheckRed`. The probe PR is closed and its branch deleted.

## Review Triage Log

Pass 1 (quick): high 0, medium 0, low 2, false 0, maybe-false 0.

- low, patch: a failed restore skipped the duplicate code gate while the later gates still ran. The step now has `if: ${{ !cancelled() }}`.
- low, rejected: a pull request retargeted to `master` gets no run until the next push or reopen. Rare here, and the fix (`edited` type) would rerun CI on every title or description edit.

## Verification

**Commands:**
- `dotnet restore CatBoost.sln --locked-mode && dotnet build CatBoost.sln --no-restore && dotnet test CatBoost.sln --no-build` -- expected: exit 0, 0 warnings
- `python3 -m unittest discover reference/runner` and `reference/compare` -- expected: exit 0
- `gh pr checks <story PR>` -- expected: every job green; logs show build and test on both platforms and the three gates on Linux
- `gh run view <probe run> --log-failed` -- expected: both build-and-test jobs red, the log names the broken test
