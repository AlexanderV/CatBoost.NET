---
id: 4
type: story
title: "A solution builds and tests with strict gates"
parent: epic-s0-reference-and-gates
covers: [R5, R6, R8, R10]
after: []
refined: true
hitl: true
risk: medium
---

# A solution builds and tests with strict gates

## Description

Solution за Structural seed збирається без попереджень, із закріпленими SDK та пакетами, аналізаторами, перевірками дублювання й ліцензій; містить шаблон TestSpec, схему ID та порожні реєстри; власник продукту затверджує інструмент і поріг дублікатів. Передає їх у stories 5, 6 і 7.

## Requirements

1. **Чиста збірка** (R6)
   **Given** чистий клон на Linux з SDK 10.0.404
   **When** виконано команди build і test
   **Then** вони проходять без попереджень
   **And** `global.json` закріплює SDK, версії пакетів централізовані й відповідають таблиці Stack

2. **Гейти збірки** (R6)
   **Given** навмисна зміна з порушенням nullable, code style або правила SonarAnalyzer
   **When** виконано build
   **Then** він падає з назвою правила

3. **Заборонені залежності коду** (R6)
   **Given** у `src/` додано `System.Random`, P/Invoke, посилання на `reference/`, trim-небезпечний виклик або залежність проти напрямку шарів
   **When** виконано build і test
   **Then** кожна зміна окремо дає помилку

4. **Дублювання** (R8)
   **Given** у `src/` додано блок-дублікат понад вибраний поріг
   **When** виконано перевірку
   **Then** вона падає з обома місцями
   **And** інстанціювання generics дублюванням не вважається

5. **Ліцензії** (R8)
   **Given** залежність, що постачається, поза MIT, Apache-2.0, BSD-2-Clause, BSD-3-Clause, або інструмент збірки чи тестів з іншою ліцензією, крім SonarAnalyzer.CSharp, без погодження власника продукту, або залежність без запису про перевірену ліцензію
   **When** виконано перевірку
   **Then** вона падає з назвою пакета та причиною
   **And** SonarAnalyzer.CSharp проходить як записаний виняток лише серед інструментів; у тому, що постачається, він падає

6. **Заготовки для наступних stories** (R5, R10)
   **Given** новий агент
   **When** читає репозиторій
   **Then** є шаблон TestSpec, схема ID `AREA-NAME-NNN` з посиланням на C++ джерело та upstream test ID, порожні реєстри знахідок, обмежень і винятків
   **And** `AGENTS.md` називає команди build і test

## Boundaries

- Не входить: алгоритмічний код, CI, conformance, пороги coverage і mutation.
- Seqeron лише читати.

## References

- parent — _bmad-output/epic-s0-reference-and-gates/epic-s0-reference-and-gates.md, section Requirements
- architecture — _bmad-output/arch-spine-catboost-net/arch-spine-catboost-net.md, AD-3, AD-6, AD-11, AD-21, Consistency conventions, Stack, Structural seed and operations
- template — /mnt/d/Prototype/Bio/Seqeron/docs/templates/testspec-template.md

## Notes

- Open question: інструмент і поріг виявлення дублікатів пропонує реалізація, затверджує власник продукту.
- Decision: дозволені ліцензії залежностей: для того, що постачається, MIT, Apache-2.0, BSD-2-Clause, BSD-3-Clause; для інструментів збірки й тестів ті самі плюс SonarAnalyzer.CSharp як погоджений виняток; решта лише з погодженням власника продукту (2026-11-30).
