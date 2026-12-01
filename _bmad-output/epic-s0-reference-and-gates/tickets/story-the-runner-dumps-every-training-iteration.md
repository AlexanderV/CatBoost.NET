---
id: 3
type: story
title: "The runner dumps every training iteration"
parent: epic-s0-reference-and-gates
covers: [R3, R10]
after: [2]
refined: true
hitl: false
risk: high
---

# The runner dumps every training iteration

## Description

Інструментований еталон вивантажує approx, стан RNG та оцінки кандидатів на спліт для кожної ітерації, не змінюючи дерев. Передає формат дампа в story 6, а інструментований образ у story 9.

## Requirements

1. **Стан кожної ітерації** (R3)
   **Given** опис тесту з N ітераціями
   **When** навчання виконано інструментованим еталоном
   **Then** дамп містить approx і стан RNG для кожної з N ітерацій

2. **Кандидати на спліт** (R3)
   **Given** той самий запуск
   **When** прочитано дамп
   **Then** для кожного вибору спліту є всі оцінені кандидати з ознакою, border і оцінкою
   **And** обраний спліт позначений

3. **Інструментування нічого не змінює** (R3)
   **Given** той самий опис тесту
   **When** навчено інструментованою та неінструментованою збірками
   **Then** дерева та значення тотожні

4. **Стану достатньо для покрокового режиму** (R3)
   **Given** дамп ітерації k
   **When** стан approx і RNG подано еталону як початковий
   **Then** ітерація k+1 дає те саме дерево, що в наскрізному навчанні

5. **Формат і інструментування задокументовані** (R10)
   **Given** новий агент
   **When** читає документацію
   **Then** знаходить, як отримати та інструментувати upstream, формат дампа й команду
   **And** `AGENTS.md` називає цю команду
6. **Інструментований образ доступний у CI** (R3)
   **Given** зібраний інструментований еталон
   **When** образ опубліковано в GitHub Container Registry
   **Then** CI отримує його за digest, записаним у `reference/reference.lock`

## Boundaries

- Не входить: тестова точка входу C#-рушія (S1).
- Не змінювати поведінку еталона: дамп лише читає стан; подання початкового стану є окремим режимом перевірки, який не впливає на звичайні запуски.

## References

- parent — _bmad-output/epic-s0-reference-and-gates/epic-s0-reference-and-gates.md, section Requirements
- architecture — _bmad-output/arch-spine-catboost-net/arch-spine-catboost-net.md, AD-22, Structural seed and operations

## Notes

- Перевірка понад критерії (високий ризик): власник продукту переглядає патч інструментування upstream.
- Інструментований образ публікує лише власник продукту з Windows (токен у WSL не вводиться); зміна CMake в образі еталона повторно запускає conan install і потребує мережі (reference/README.md).
