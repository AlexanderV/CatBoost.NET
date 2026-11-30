---
id: 1
type: story
title: "The pinned reference builds from source"
parent: epic-s0-reference-and-gates
covers: [R1, R10]
after: []
refined: true
hitl: true
risk: high
---

# The pinned reference builds from source

## Description

Зафіксований upstream збирається в контейнері Linux x64 (образ за digest, фіксовані SIMD і кількість потоків), образ опублікований у GitHub Container Registry (доступ на запис за потреби надає власник продукту). Передає образ і reference.lock у stories 2, 7 і 9.

## Requirements

1. **Збірка з чистого клону** (R1)
   **Given** чистий клон репозиторію на Linux x64 з Docker
   **When** виконано задокументовану команду збірки еталона
   **Then** створюється образ з CatBoost, зібраним з вихідного коду коміту `b1bd2a6d77219e82a1acfcedfccb8e6f6c1ee084`
   **And** базовий образ зафіксований за digest

2. **Опис збірки** (R1)
   **Given** зібраний образ
   **When** прочитано `reference/reference.lock`
   **Then** він містить tag, SHA, конфігурацію збірки, компілятор, залежності, платформу, доступні backends, рівень SIMD і кількість потоків
   **And** значення збігаються з тим, що повідомляє зібраний образ

3. **Інший коміт не проходить** (R1)
   **Given** вихідний код не відповідає зафіксованому SHA
   **When** виконано команду збірки
   **Then** вона завершується помилкою з очікуваним і фактичним SHA

4. **Образ доступний у CI** (R1)
   **Given** зібраний образ
   **When** його опубліковано в GitHub Container Registry за задокументованою командою
   **Then** інший Docker-хост отримує його за digest і запускає без повторної збірки
   **And** digest записаний у `reference/reference.lock`

5. **Ресурси збірки виміряні** (R1)
   **Given** повна збірка з порожнім кешем
   **When** вона завершилась
   **Then** пікова пам'ять і час збірки записані
   **And** відповідь на питання хребта, чи вистачає 16 ГБ, зафіксована
6. **Збірка задокументована** (R10)
   **Given** новий агент
   **When** читає `AGENTS.md`
   **Then** знаходить, як отримати upstream і яка команда збирає еталон

## Boundaries

- Не входить: reference runner, fixtures, дампи, CI.
- Не змінювати upstream-алгоритми.

## References

- parent — _bmad-output/epic-s0-reference-and-gates/epic-s0-reference-and-gates.md, section Requirements
- architecture — _bmad-output/arch-spine-catboost-net/arch-spine-catboost-net.md, AD-4, AD-10, Stack
- spec — docs/CatBoost_DotNet_Technical_Specification.md, §2

## Notes

- Крок людини за потреби: власник продукту надає доступ на запис у GitHub Container Registry.
- Open question: чи вистачить 16 ГБ пам'яті для збірки еталона; відповідь дає ця story.
- Перевірка понад критерії (високий ризик): власник продукту переглядає `reference.lock` проти release CI upstream.
