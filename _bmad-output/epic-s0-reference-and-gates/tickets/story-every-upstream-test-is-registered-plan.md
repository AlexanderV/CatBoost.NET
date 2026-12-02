---
title: 'Every upstream test is registered'
type: feature
ticket: '7'
created: '2026-12-02'
status: built
baseline_revision: 'b5762f3ba79486b15d37118954b854a7e531038c'
route: 'full'
route_source: 'auto'
risk: 'high'
review: quick
review_source: pinned
lenses_ran: [quick]
review_loop_iteration: 0
context:
  - '{project-root}/_bmad-output/arch-spine-catboost-net/arch-spine-catboost-net.md'
  - '{project-root}/registry/README.md'
  - '{project-root}/tests/Gates/README.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** Реєстру upstream-тестів немає, тож AD-20 (перенесення 1:1) і story 8, 9 не мають переліку, з яким звіряти повноту.

**Approach:** Скрипт-інвентаризатор читає upstream з образу еталона (`grep`/`find`, без Gortex за рішенням spike 10) і пише `registry/upstream-tests.json`; окрема команда повноти незалежним способом перераховує тести в джерелах і падає з назвою відсутнього тесту чи поля.

## Boundaries & Constraints

**Always:** джерело лише `/opt/catboost-reference/src` на SHA `b1bd2a6d…`; ID за схемою `registry/README.md`; поля, яких ще немає (C# відповідник, тести, статус), позначені явно (`null`/`not-ported`), не пропущені; тест, який агент вважає інфраструктурним, має поле `unfit_rationale` і статус `unfit-proposed`, а не `unfit`; скрипти лише на стандартній бібліотеці Python 3.12, коди виходу за `tests/Gates/README.md`; формат і команда повноти задокументовані в `registry/README.md`, `AGENTS.md` оновлено.

**Рішення власника продукту (2026-12-02):** обсяг реєстру: `catboost/`, `library/`, `util/` (код, що збирається в бінарники еталона); `contrib/` не входить, у `registry/README.md` пояснено чому. AD-18 діє: ця сесія пише лише TestSpec і червоні Python-тести, комітить і зупиняється; генератор, команду повноти й реєстр пише нова сесія, яка тестів не змінює.

**Never:** переносити тести (AD-20, наступні зрізи); можливості й параметри (story 8); Gortex; змінювати наявні реєстри, fixtures, `reference/`, гейти; рахувати повноту графом чи тим самим кодом, що генерує реєстр.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Повний реєстр | Реєстр згенеровано з джерел | exit 0, `<script>: ok` | Немає |
| Прибрано запис | Один тест видалено з реєстру | exit 1, рядок з upstream test ID | Усі пропуски в одному запуску |
| Прибрано поле | Запис без обов'язкового поля | exit 1, назва запису й поля | Немає |
| Немає джерел | Образу чи `--source` немає | exit 2, `error: …` | Не проходить порожньою |
| Інфраструктурний тест | Тест чужомовної інфраструктури | `unfit-proposed` з обґрунтуванням; `unfit` без запису погодження в `exceptions.json` падає | exit 1 |

</frozen-after-approval>

## Code Map

- `registry/README.md` -- схема ID, поля `source`/`upstream_test_id`; сюди додати формат нового реєстру й команду повноти.
- `registry/{findings,limitations,exceptions}.json` -- формат `{schema_version, entries}`; `exceptions.json` лише читати (погодження `unfit`).
- `tests/Gates/` -- зразок скриптів, `gate_harness.py` і самотестів (`test_*.py`), коди виходу.
- `tests/TestSpecs/_template.md` -- шаблон TestSpec для нового ID (`ARCH`/`GATE`-область, напр. `GATE-TESTREG-001`).
- `reference/README.md` -- як отримати upstream з образу (`docker run … tar`); образ `catboost-reference:v1.2.10` наявний локально.
- Upstream: C++ `Y_UNIT_TEST`, `Y_UNIT_TEST_F`, `TEST`, `TEST_F`, `TYPED_TEST` у `*_ut/ut` каталогах (реєстрація через `ya.make`/`UNITTEST`); pytest `catboost/pytest/test.py` (341), `catboost/python-package/ut`; JVM `@Test` (12 файлів), R `test_that` (4), Rust `#[test]` (3), JS (1); `catboost/dotnet/CatBoostNetTests`.
- Не чіпати: `reference/`, `tests/TestData/`, наявні TestSpec і гейти.

## Tasks & Acceptance

**Execution:** (перші два пункти — сесія тестів; решта — окрема сесія реалізації)
- [x] `tests/TestSpecs/GATE-TESTREG-001.md` -- TestSpec повноти реєстру тестів -- AD-18
- [x] `tests/Gates/test_check_upstream_tests.py` -- червоні самотести: пропуск запису, пропуск поля, відсутні джерела, непогоджений `unfit` -- критерії 2, 3
- [x] `registry/inventory_upstream_tests.py` -- генератор реєстру з джерел upstream -- критерій 1
- [x] `registry/upstream-tests.json` -- згенерований реєстр -- критерій 1
- [x] `tests/Gates/check_upstream_tests.py` -- команда повноти з незалежним підрахунком -- критерії 1-3, Notes (високий ризик)
- [x] `registry/README.md`, `AGENTS.md` -- формат реєстру, команда повноти, відмова від Gortex -- критерії 4, 5

**Acceptance Criteria:**
- Given згенерований реєстр, when виконано команду повноти, then exit 0 і кожен тест із джерел має всі поля або явні `null`.
- Given видалений запис чи поле, when виконано команду, then exit 1 з назвою тесту чи поля.
- Given тест, визнаний інфраструктурним, when його внесено, then він має обґрунтування й не `unfit` без погодження.
- Given незалежний підрахунок (інший метод, ніж у генераторі), when порівняно з реєстром, then кількості за видами збігаються.

## Implementation Notes

## Verification

**Commands:**
- `python3 -m unittest discover tests/Gates` -- expected: усі самотести зелені
- `python3 tests/Gates/check_upstream_tests.py` -- expected: `check_upstream_tests: ok`
