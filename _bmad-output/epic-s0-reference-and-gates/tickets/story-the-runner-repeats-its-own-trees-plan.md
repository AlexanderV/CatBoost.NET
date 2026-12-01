---
title: 'The runner repeats its own trees'
type: feature
ticket: '2'
created: '2026-12-01'
status: built
baseline_revision: '47c31e2e4d7df37ef200c28be9b1944a1e999d0b'
route: 'full'
route_source: 'auto'
risk: 'high'
review: 'quick'
review_source: 'pinned'
lenses_ran: ['quick']
review_loop_iteration: 0
context:
  - '{project-root}/_bmad-output/arch-spine-catboost-net/arch-spine-catboost-net.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** Еталон збирається, але не вміє виконати тест за єдиним описом і дати golden fixtures, тому stories 3, 6 і 9 не мають очікуваних значень.

**Approach:** Runner у `reference/runner/` читає JSON-опис тесту, двічі незалежно виконує його в контейнері еталона, звіряє обидва запуски й лише тоді пише fixtures з маніфестом у `tests/TestData/`.

## Boundaries & Constraints

**Always:** очікувані значення походять лише з бінарників еталона; два запуски в окремих контейнерах мають бути тотожними без допусків; мінливі поля моделі виключаються за явним списком, записаним у маніфесті; fixtures не змінюються, доки всі вибрані описи не пройшли перевірку й обидва запуски; upstream-код та алгоритми не змінюються.

**Рішення власника продукту (2026-12-01):** лише CLI; образ і `reference.lock` не змінюються. Листок кожного об'єкта дає C++ `calc` на копії JSON-моделі, де значення кожного листка замінене його номером, bias 0, scale 1, `--eval-period 1`; номер є різницею сусідніх накопичених значень. Прогнози зберігаються так, як їх друкує `calc` (щонайбільше 10 значущих цифр); повна точність лишається значенням листків у `model.json`.

**Never:** дампи ітерацій (story 3); C#-код, `src/`, порівняння з C# і допуски AD-22 (story 6); CI та гейти (story 9); native unit-test adapters для внутрішніх алгоритмів (S1); ручне редагування fixtures; `docker login`, публікація образу.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Успіх | Правильний опис | Fixtures і маніфест записані, exit 0 | Немає |
| Очікувана помилка еталона | `expected.outcome = error` | Записані код виходу та повідомлення еталона | Успіх замість помилки: exit не 0 |
| Немає поля | Опис без одного з 8 обов'язкових полів | Нічого не записано | exit не 0, назва поля |
| Невідома операція | `operation: "x"` | Нічого не записано | exit не 0, назва операції |
| Інші входи | SHA-256 файлу не збігається | Нічого не записано, наявні fixtures незмінні | exit не 0, файл, expected, actual |
| Невідтворюваність | Запуски різняться | Нічого не записано | exit не 0, файл і перша відмінність |
| Чужий образ | Image ID не той, що в `reference.lock` | Запуск не починається | exit не 0, expected і actual |

</frozen-after-approval>

## Code Map

- `reference/compare/compare.py` -- `EXCLUDED_MODEL_FIELDS` (мінливі поля), `_commands`, `_run`, `_sha256`; перевикористовувати імпортом, не копіювати; поведінку не змінювати (`test_compare.py` лишається зеленим)
- `reference/compare/cases.json` -- 5 наборів і параметрів, звірених із релізом: adult-logloss, higgs-rmse, cloudness_small-multiclass, querywise-queryrmse, querywise-yetirank
- `reference/compare.sh` -- зразок запуску контейнера (`--network none`, `--user`, монтування, коди 0/1/2, перевірка image ID через `lock.py get`)
- `reference/lock.py`, `reference/reference.lock` -- image ID, digest, `description`; runner лише читає
- Образ `catboost-reference:v1.2.10`: CLI `fit`, `calc`; набори в `/opt/catboost-reference/src/catboost/pytest/data`; `describe.sh`; python 3.12
- Спостереження проби: два однакові `fit -T 1` дають різні `model.bin` (мінливі метадані), але однаковий `model.json` без `model_info`; `model_info.params` містить повні параметри
- `tests/` ще немає; `AGENTS.md` «Запуск і перевірка»; `reference/README.md`

## Tasks & Acceptance

**Execution:**
- [x] `reference/runner/runner.py` -- перевірка опису та SHA-256 входів; операція `fit` (fit, calc, листки); нормалізація; порівняння двох запусків; маніфест; атомарний запис -- один шлях запису fixtures
- [x] `reference/run.sh` -- `reference/run.sh [<опис.json>...]` (без аргументів усі), перевірка image ID, два окремі `docker run`, `--image` -- одна команда
- [x] `reference/cases/*.json` -- 5 описів з `cases.json` (20 ітерацій, seed 0, 1 потік, CPU) і один з очікуваною помилкою (story 6 потребує умов помилок)
- [x] `reference/runner/test_runner.py` -- усі рядки матриці; жоден тест не задає допуску
- [x] `tests/TestData/<case>/` -- створити fixtures командою runner
- [x] `reference/README.md`, `AGENTS.md` -- формати опису й маніфесту, команди запуску та тестів

**Acceptance Criteria:**
- Given опис тесту, when runner виконує його, then збережені дерева, листок кожного test-об'єкта в кожному дереві, прогнози, повні параметри, SHA еталона та середовище
- Given записані fixtures, when прочитано маніфест, then там SHA еталона, image ID, команди, параметри, seed, SHA-256 кожного входу й виходу та виключені поля
- Given незмінні описи, when команду виконано вдруге, then `git status` не показує змін у `tests/TestData`
- Given листки з fixtures, when за ними та `leaf_values` відновлено raw прогнози, then runner підтверджує збіг із прогнозами еталона в межах точності друку, інакше падає
- Given щойно зібраний образ (`build.sh --no-cache`), when повторено запуск, then обидва запуски тотожні (перевірка понад критерії)
- Given новий агент, when читає `AGENTS.md`, then знаходить команду runner

## Implementation Notes

- `runner.py` має три підкоманди: `run` (у контейнері, один прохід), `publish` (на хості, єдиний запис fixtures: два проходи тотожні та image ID і бінарник ті, що в lock) і `check` (для `--image`, нічого не пише).
- `describe.sh` читає git-копію upstream і не працює під uid хоста, тому `run.sh` викликає його окремим контейнером, як `verify.sh`.
- Повідомлення помилки еталона містить backtrace з адресами, що змінюються між запусками; записується stderr від першого рядка `(<тип винятку>) …`.
- Несиметричні дерева (`trees`) runner відхиляє: п'ять випадків їх не мають.
- Випадок помилки: `adult-depth-limit-error` (`depth` 17).
- Незалежна разова перевірка: листки `higgs-rmse` з fixtures збіглися з обчисленими з `splits` та значень ознак (101 об'єкт, 20 дерев).
- Понад критерії (2026-12-01): образ, зібраний `docker build --no-cache` під окремим тегом (2687 с; image ID і бінарник інші), дав `reference/run.sh --image` exit 0: обидва запуски тотожні й збігаються з fixtures. `build.sh` не використано, щоб не перевішувати тег `v1.2.10`.

## Plan Change Log

## Review Triage Log

- 2026-12-01, quick pass 1. Verdicts: high 0, medium 0, low 6, false 0, maybe-false 1.

| # | Finding | Verdict | Route | Evidence / action |
|---|---|---|---|---|
| 1 | A failed restore in `publish` loses the previous fixtures | low | rejected | Needs two failing renames on one filesystem or an interrupt between two lines; fixtures are in git. A fix adds guards. |
| 2 | CLI log-file parameters are accepted | low | patch | `catboost fit --help` lists `--learn-err-log`, `--test-err-log`, `--json-log`, `--profile-log`, `--trace-log`. Suffix `_log` rejected now. |
| 3 | Templated exception type names do not match the message pattern | low | patch | `app/main.cpp:40` prints `CurrentExceptionMessage()`, whose type name is not restricted to `[\w:]`. Pattern widened. |
| 4 | Some failures do not name the case | low | patch | `_reference_steps` was outside the `try`; confirmed by reading `run_case`. |
| 5 | Bad `reference.lock` exits 1 instead of 2 | low | patch | `lock.py get` on a missing file exits 1. `|| exit 2` added. |
| 6 | Test hard-codes the number of descriptions | low | patch | Now compares description names with fixture directory names. |
| 7 | Tests were not written before the implementation (AD-18) | maybe-false | defer | The epic exempts stories 1-3 from C# tests and TestSpec, silent on ordering. The owner's decision would settle it; medium if true, unverified. |

## Design Notes

- Опис: `{"dataset": {"name", "files": {"learn"|"test"|"column_description": {"path", "sha256"}}}, "operation": "fit", "parameters": {"fit": {...}, "prediction_types": [...]}, "seed": 0, "backend": "cpu", "threads": 1, "expected": {"outcome": "success"}, "comparison_policy": "ad22"}`. `seed`, `threads`, `backend` задаються тільки своїми полями; той самий ключ у `parameters` є помилкою. Допусків в описі немає.
- Fixtures випадку: `model.json` (без мінливих полів), `predictions.tsv`, `leaf_indexes.tsv`, `manifest.json`. Маніфест не містить часу запуску, щоб перегенерація не давала diff.
- Python є лише оркестратором C++ ядра (§6.1). Свіжозібраний образ для понадкритеріальної перевірки має інший image ID, тому передається через `--image`, а `reference.lock` не переписується; його fixtures пишуться в тимчасовий каталог і порівнюються з закоміченими.

## Verification

**Commands:**
- `python3 -m unittest discover reference/runner` -- expected: exit 0
- `python3 -m unittest discover reference/compare` -- expected: exit 0
- `reference/run.sh` двічі -- expected: exit 0, другий раз без змін у `tests/TestData`
- `reference/verify.sh` -- expected: exit 0
