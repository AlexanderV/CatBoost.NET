---
id: 5
type: story
title: "CI builds and tests every MR on Linux and Windows"
parent: epic-s0-reference-and-gates
covers: [R6, R9]
after: [4]
refined: true
hitl: false
risk: low
---

# CI builds and tests every MR on Linux and Windows

## Description

CI на GitHub запускає збірку, тести та гейти збірки на кожному MR. Передає pipeline у story 9.

## Requirements

1. **Перевірки на MR** (R9)
   **Given** відкритий MR у `master`
   **When** CI відпрацював
   **Then** build, test і гейти збірки виконані на Linux x64

2. **Windows x64** (R6)
   **Given** той самий MR
   **When** CI відпрацював
   **Then** build і test виконані також на Windows x64

3. **Червоний тест видно** (R9)
   **Given** MR з навмисно зламаним тестом
   **When** CI відпрацював
   **Then** перевірка червона й називає тест

## Boundaries

- Не входить: conformance, перегенерація fixtures, перевірки проти обходу, зміна ruleset (story 9).

## References

- parent — _bmad-output/epic-s0-reference-and-gates/epic-s0-reference-and-gates.md, section Requirements
- architecture — _bmad-output/arch-spine-catboost-net/arch-spine-catboost-net.md, Structural seed and operations

## Notes

- Зі story 4: нове попередження NuGet audit може зробити червоним незмінений коміт; у CI вирішити, як із цим бути, не послаблюючи гейти без погодження власника продукту (2026-12-01).
