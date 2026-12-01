---
id: 6
type: story
title: "Conformance compares C# results against the reference"
parent: epic-s0-reference-and-gates
covers: [R4, R10]
after: [3, 4]
refined: true
hitl: false
risk: high
---

# Conformance compares C# results against the reference

## Description

C# runner читає той самий опис тесту, а одна команда застосовує правила AD-22 в одному місці й показує першу розбіжність за стадіями. Передає команду в story 9.

## Requirements

1. **Незалежний C# runner** (R4)
   **Given** опис тесту, який виконує reference runner
   **When** C# runner читає той самий опис і копію виходів еталона як результати C#
   **Then** він зберігає сирі результати, середовище, тип порівняння та diff
   **And** не має шляху запису в golden fixtures

2. **Збіг проходить** (R4)
   **Given** fixtures еталона та тотожні результати
   **When** виконано одну команду conformance
   **Then** вона проходить

3. **Точні величини** (R4)
   **Given** спотворені результати: копії з іншим сплітом, листком об'єкта, кількістю дерев або умовою помилки
   **When** виконано conformance
   **Then** кожен випадок падає з expected і actual

4. **Допуск і особливі значення** (R4)
   **Given** числа всередині та поза відносним допуском 1e-9 і розбіжність виду NaN чи Inf
   **When** виконано conformance
   **Then** значення всередині допуску проходять, інші падають з індексом та абсолютною й відносною похибкою
   **And** допуск заданий в одному місці, тест не може задати власний

5. **Перша розбіжність** (R4)
   **Given** розбіжності на кількох стадіях
   **When** виконано conformance
   **Then** звіт називає найпершу з них за порядком §6.2
   **And** у S0 це стадії, для яких еталон віддає дані (split, tree, листки, prediction); решта доводяться у зрізах, де вони з'являться

6. **Рівнозначний вибір не проходить мовчки** (R4)
   **Given** інший спліт, оцінки кандидатів якого в дампі різняться менше за допуск
   **When** виконано conformance
   **Then** випадок падає й позначений як кандидат у реєстр винятків

7. **Команда задокументована** (R10)
   **Given** новий агент
   **When** читає `AGENTS.md`
   **Then** знаходить команду conformance

## Boundaries

- Не входить: C#-алгоритми, калібрування `atol` (S1), матриця AOT, без AVX2, Windows (S1).

## References

- parent — _bmad-output/epic-s0-reference-and-gates/epic-s0-reference-and-gates.md, section Requirements
- architecture — _bmad-output/arch-spine-catboost-net/arch-spine-catboost-net.md, AD-18, AD-22
- spec — docs/CatBoost_DotNet_Technical_Specification.md, §5.1, §6.1, §6.2

## Notes

- Перевірка понад критерії (високий ризик): окрема сесія звіряє правила порівняння з AD-22 пункт за пунктом.
- From story 2: fixture predictions are calc output with at most 10 significant digits (rounding up to 5e-10 relative); full precision exists only for leaf values in model.json.
