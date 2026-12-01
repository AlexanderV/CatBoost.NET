---
id: 8
type: story
title: "Every upstream feature and parameter is registered"
parent: epic-s0-reference-and-gates
covers: [R5, R10]
after: [7]
refined: true
hitl: false
risk: high
---

# Every upstream feature and parameter is registered

## Description

Можливості, параметри з aliases, формати, алгоритми, платформи та публічні операції внесені в реєстр і пов'язані з тестами. Передає реєстри в story 9.

## Requirements

1. **Повний перелік можливостей** (R5)
   **Given** джерела upstream на зафіксованому SHA
   **When** виконано команду повноти
   **Then** можливості, параметри з aliases, формати, алгоритми, платформи та публічні операції C/C++ API й CLI мають записи з усіма полями реєстру

2. **Пропуск виявляється** (R5)
   **Given** з реєстру прибрано можливість, параметр, формат, алгоритм, платформу або операцію
   **When** виконано команду повноти
   **Then** вона падає з назвою пропущеного
   **And** для кожного виду записів задокументовано, з яким переліком із джерел upstream команда звіряє реєстр

3. **Зв'язок із тестами** (R5)
   **Given** запис реєстру
   **When** переглянуто його поле тестів
   **Then** воно посилається на ID зі story 7 або явно каже, що upstream-тесту немає

4. **Реєстр документований** (R10)
   **Given** новий агент
   **When** читає документацію
   **Then** знаходить, де реєстри та як перевірити повноту

## Boundaries

- Не входить: реалізація можливостей.

## References

- parent — _bmad-output/epic-s0-reference-and-gates/epic-s0-reference-and-gates.md, section Requirements
- architecture — _bmad-output/arch-spine-catboost-net/arch-spine-catboost-net.md, AD-13, Capability map
- spec — docs/CatBoost_DotNet_Technical_Specification.md, §2, §3

## Notes

- Перевірка понад критерії (високий ризик): вибірково звірити з документацією upstream; розбіжності внести в реєстр знахідок.
- Parked (story 3): дамп не містить UsedFeaturesPerObject (неперевірений ризик для покрокового режиму зі штрафами ознак на рівні об'єкта); перевірити й за потреби додати в дамп перед портуванням цих штрафів. Запис параметра per_object_feature_penalties у реєстрі посилається на цей ризик.
