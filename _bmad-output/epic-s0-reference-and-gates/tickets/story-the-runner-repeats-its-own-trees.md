---
id: 2
type: story
title: "The runner repeats its own trees"
parent: epic-s0-reference-and-gates
covers: [R2, R10]
after: [1]
refined: true
hitl: false
risk: high
---

# The runner repeats its own trees

## Description

Runner навчає за єдиним описом тесту й пише golden fixtures з маніфестом. Передає формати опису та маніфесту в stories 3, 6 і 9.

## Requirements

1. **Навчання за описом тесту** (R2)
   **Given** опис тесту з `dataset`, `operation`, `parameters`, `seed`, `backend`, `threads`, `expected`, `comparison_policy`
   **When** runner виконує його в контейнері еталона
   **Then** модель навчається еталоном через C++ API або CLI
   **And** збережені сирі результати (зокрема дерева, листок кожного об'єкта та прогнози), повні параметри, SHA еталона та середовище

2. **Маніфест fixtures** (R2)
   **Given** успішний запуск
   **When** створено golden fixtures
   **Then** маніфест містить SHA еталона, команду, параметри, seed і SHA-256 вхідних даних

3. **Повторюваність** (R2)
   **Given** той самий опис тесту
   **When** runner запущено двічі незалежно
   **Then** дерева та значення обох запусків тотожні
   **And** розбіжність дає ненульовий код завершення

4. **Некоректний опис** (R2)
   **Given** в описі немає обов'язкового поля, є невідома операція або вхідний файл не збігається з SHA-256
   **When** runner запущено
   **Then** він завершується помилкою з назвою причини
   **And** fixtures не створюються й не перезаписуються

5. **Формати задокументовані** (R10)
   **Given** новий агент
   **When** читає документацію
   **Then** знаходить формати опису тесту й маніфесту та команду запуску
   **And** `AGENTS.md` називає цю команду

## Boundaries

- Не входить: дампи ітерацій, native unit-test adapters (S1), порівняння з C#.
- Fixtures пише лише runner; C#-код не має шляху запису в них.

## References

- parent — _bmad-output/epic-s0-reference-and-gates/epic-s0-reference-and-gates.md, section Requirements
- architecture — _bmad-output/arch-spine-catboost-net/arch-spine-catboost-net.md, AD-10, AD-22, Contract index
- spec — docs/CatBoost_DotNet_Technical_Specification.md, §6.1

## Notes

- Тотожність двох запусків суворіша за AD-22: порівняння з допуском з'являється в story 6.
- Перевірка понад критерії (високий ризик): повторити два запуски на щойно зібраному образі.
