---
id: 11
type: story
title: "CI reproduces the reference and checks the registries"
parent: epic-s0-reference-and-gates
covers: [R7, R9]
after: [5, 6, 8]
refined: true
hitl: false
risk: medium
---

# CI reproduces the reference and checks the registries

## Description

CI перегенеровує fixtures у контейнері еталона, запускає conformance і перевірки повноти реєстрів тестів і можливостей на кожному MR. Це доводить відтворюваність еталона й повноту реєстрів (R7, R9); захист від обходу та обов'язковість перевірок дає story 9.

## Requirements

1. **Fixtures відтворюються** (R7)
   **Given** MR зі зміненою вручну понад допуск AD-22 fixture (зокрема fixture дампа), у тому числі разом із маніфестом, з новою fixture, чий вручну написаний маніфест не збігається з відтвореним, або з каталогом fixture без опису
   **When** CI перегенерує fixtures у контейнері еталона
   **Then** перевірка червона
   **And** нова fixture з новим описом випадку, яку CI відтворив сам, приймається без людини

2. **Повнота реєстрів** (R9)
   **Given** MR, який прибирає запис із реєстру тестів чи можливостей upstream
   **When** CI відпрацював
   **Then** перевірка червона й називає пропущений запис
   **And** чистий MR проходить ту саму перевірку

3. **Conformance у CI** (R9)
   **Given** MR зі зміненим байтом fixture без оновлення маніфесту
   **When** CI запускає conformance
   **Then** завдання conformance червоне, а не пропущене
   **And** чистий MR його проходить

4. **Завдання запускаються завжди** (R9)
   **Given** MR, що змінює лише документи
   **When** CI відпрацював
   **Then** завдання перегенерації, повноти реєстрів і conformance виконані й зелені

## Boundaries

- Не входить: ruleset, мітки власника, захищені шляхи, заборона змінювати тести своєї story (story 9).
- CI не змінює й не комітить fixtures: перегенерація йде в тимчасовій копії.
- Нові завдання не мають фільтрів шляхів, job-level `if` чи `needs`: пропущене завдання на GitHub зеленіє.
- Наявні завдання `build-test` і `gates` не змінюються.

## References

- parent — _bmad-output/epic-s0-reference-and-gates/epic-s0-reference-and-gates.md, section Requirements
- architecture — _bmad-output/arch-spine-catboost-net/arch-spine-catboost-net.md, AD-4, AD-17, AD-22, Structural seed and operations
- spec — docs/CatBoost_DotNet_Technical_Specification.md, §6.2, §8

## Notes

- Decision: story 11 виділено зі story 9 за другою незалежною перевіркою: вона доводить відтворення еталона й повноту реєстрів у CI, а захист і ruleset лишаються в story 9 (власник продукту, 2026-12-23).
- Decision: `reference/run.sh` у цій story можна змінювати з погодженням власника в MR; перший крок плану вимірює на раннері `.Id` і `RepoDigests` образів, час і трафік кожного завдання та за цими даними вирішує, чи змінювати `run.sh`. Ризик: `.Id` потрапляє в `manifest.json`, тож fixture, відтворена на раннері, може відрізнятися від створеної у WSL (власник продукту, 2026-12-23).
- Decision: фільтр шляхів у CI не вводиться, навіть якщо завдання повільні; прискорення (кеш образів) вирішує власник (власник продукту, 2026-12-23).
- Decision: маніфест нової fixture порівнюється з відтвореним за полями, що не залежать від часу й машини; решта не входить в обсяг AD-17. Перегенеровані fixtures порівнює команда conformance або побайтово (власник продукту, 2026-12-23).
- Ризик: образ еталона відмовляється працювати на хості без avx2 і fma; перша перегенерація поза машиною власника може показати це на раннері GitHub.
- Зі story 2: `reference/run.sh` вимагає, щоб `.Id` локального образу дорівнював `image.image_id` з `reference.lock`; `run.sh --image <ref>` лише порівнює з наявними fixtures і нічого не пише, тож дампи не перевіряє.
- Story 3: `reference/run.sh` без аргументів потребує обох образів; CI бере інструментований за `instrumented.instrumented_published_digest` з `reference/reference.lock`.
- Зі stories 7 і 8: `check_upstream_tests.py` і `check_upstream_features.py` читають upstream з образу еталона або з `--source <каталог>` (checkout зафіксованого SHA). Знахідки FND-005…009 і FND-013…015 закриті (2026-12-03); реєстр можливостей повний лише в межах правил переліку з `registry/README.md`, які команда повноти ділить із генератором.
