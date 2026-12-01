---
id: 7
type: story
title: "Every upstream test is registered"
parent: epic-s0-reference-and-gates
covers: [R5, R10]
after: [1, 4, 10]
refined: true
hitl: false
risk: high
---

# Every upstream test is registered

## Description

Усі upstream-тести зафіксованої версії внесені в реєстр зі стабільними ID та повними полями. Бере зі spike 10 рішення про Gortex, передає чинну схему ID у story 8.

## Requirements

1. **Повний перелік тестів** (R5)
   **Given** джерела upstream на зафіксованому SHA
   **When** виконано команду повноти
   **Then** C++ unit, CLI/integration/pytest, CPU/GPU, distributed, model export та інші тести мають унікальний ID, C++ джерело, upstream test ID, C# відповідник, платформу, тести, статус і критерій приймання
   **And** ще не наявні поля позначені явно, а не пропущені

2. **Пропуск виявляється** (R5)
   **Given** з реєстру прибрано один запис або обов'язкове поле
   **When** виконано команду повноти
   **Then** вона падає з назвою тесту чи поля

3. **Непридатність не призначається сама** (R5)
   **Given** тест, який агент вважає суто інфраструктурним
   **When** його внесено
   **Then** він має письмове обґрунтування й не вважається непридатним без погодження власника продукту

4. **Формат задокументований** (R10)
   **Given** новий агент
   **When** читає документацію
   **Then** знаходить формат реєстру та команду повноти

5. **Gortex за рішенням spike 10** (R10)
   **Given** власник продукту в spike 10 вирішив підключити Gortex
   **When** story його використовує
   **Then** версія закріплена, ліцензія записана й дозволена, запуск і використання описані в `AGENTS.md`, тестова сесія не отримує через нього C# реалізацію (AD-18), а повнота реєстру доводиться не графом
   **And** якщо рішення «ні», критерій не застосовується

## Boundaries

- Не входить: перенесення самих тестів (AD-20, наступні зрізи); можливості та параметри (story 8).

## References

- parent — _bmad-output/epic-s0-reference-and-gates/epic-s0-reference-and-gates.md, section Requirements
- architecture — _bmad-output/arch-spine-catboost-net/arch-spine-catboost-net.md, AD-13, AD-20
- spec — docs/CatBoost_DotNet_Technical_Specification.md, §6.2

## Notes

- Перевірка понад критерії (високий ризик): незалежний підрахунок тестів в upstream звіряється з реєстром.
