---
title: 'Every upstream feature and parameter is registered'
type: feature
ticket: '8'
created: '2026-12-02'
status: built
baseline_revision: '5cf03d4587f9c0047fb87b9ac5c0f1fc407fe928'
route: 'full'
route_source: 'auto'
risk: 'high'
review: 'quick'
review_source: 'pinned'
lenses_ran: ['quick']
review_loop_iteration: 0
context:
  - '{project-root}/_bmad-output/arch-spine-catboost-net/arch-spine-catboost-net.md'
  - '{project-root}/registry/README.md'
  - '{project-root}/tests/Gates/README.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** Реєстру можливостей, параметрів з aliases, форматів, алгоритмів, платформ і публічних операцій upstream немає, тож INV-6 («100% реєстру») і story 9 не мають із чим звіряти.

**Approach:** Генератор читає upstream з образу еталона й пише реєстр із усіма полями (R5), пов'язаний з ID тестів зі story 7; окрема команда повноти іншим способом перелічує ті самі джерела й падає з назвою пропущеного.

## Boundaries & Constraints

**Always:** джерело лише `/opt/catboost-reference/src` на SHA `b1bd2a6d…`; ID за схемою `registry/README.md`; відсутнє значення пишеться явно (`null`, `[]`, `not-ported`); поле тестів посилається на ID зі `registry/upstream-tests.json` зі статусом `candidate-unverified` (чи `verified` після ручної перевірки) або явно каже, що upstream-тесту не знайдено; повторна генерація зберігає ручні статуси; для кожного виду записів задокументовано перелік звірки; команда повноти не використовує код генератора; лише стандартна бібліотека Python 3.12, коди виходу за `tests/Gates/README.md`; розбіжності з документацією upstream (вибіркова звірка) йдуть у `registry/findings.json`; запис `per_object_feature_penalties` посилається на ризик `UsedFeaturesPerObject`; AD-18: перша сесія пише лише TestSpec і червоні Python-тести, комітить і зупиняється, реалізація в новій сесії без зміни тестів.

**Рішення власника продукту (2026-12-02):**
- Можливості перелічуються з чотирьох джерел: публічні класи, функції та методи Python-пакета; сторінки `docs/en/concepts`; C/C++ API; команди CLI (§2). Кожен елемент має запис або позначку «не можливість» з причиною.
- Параметри та aliases: C++ параметри навчання, опції CLI, параметри метрик і loss, параметри та синоніми Python-пакета. Параметр, що є лише в R, JVM чи Spark, не пропускається мовчки: він потрапляє в окремий список виключень із причиною для кожного; список погоджує власник, до того кожен запис `proposed`.
- Зв'язок із тестами за збігом назви позначається «кандидат, не перевірений»; вручну його перевіряють, коли позицію беруть у роботу.

**Never:** реалізовувати можливості; змінювати `reference/`, fixtures, наявні гейти, тести й `upstream-tests.json`; додавати нові перевірки в CI (story 9); Gortex.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Повний реєстр | Згенерований із джерел | exit 0, `<script>: ok` | Немає |
| Прибрано запис | Будь-який із видів | exit 1, назва пропущеного | Усі пропуски за один запуск |
| Прибрано поле чи alias | Неповний запис | exit 1, запис і поле | Немає |
| Посилання на неіснуючий тест | ID немає в `upstream-tests.json` | exit 1 | Немає |
| Лише R/JVM/Spark | Параметра немає ні в реєстрі, ні у виключеннях | exit 1, назва параметра | Виключення без причини теж exit 1 |
| Непогоджене виключення | `approved` без імені й дати погодження | exit 1 | `proposed` проходить |
| Немає джерел | Ні образу, ні `--source`, або порожній перелік виду | exit 2, `error: …` | Порожнім не проходить |

</frozen-after-approval>

## Code Map

- `registry/README.md`, `registry/inventory_upstream_tests.py`, `tests/Gates/check_upstream_tests.py`, `tests/Gates/test_check_upstream_tests.py` -- зразки формату, генератора, незалежної перевірки й самотестів (story 7).
- `registry/upstream-tests.json` -- ID тестів для зв'язку; лише читати.
- Upstream `catboost/private/libs/options/plain_options_helper.cpp` -- параметри навчання (`CopyOption*`, близько 150 ключів), перейменування.
- `catboost/private/libs/app_helpers/bind_options.cpp` (та інші `AddLongOption` у `app/`, `private/libs/`) -- опції CLI.
- `catboost/python-package/catboost/core.py:1581-1660` -- групи синонімів; публічні класи та функції.
- `catboost/libs/metrics/metric.cpp` -- `ValidParams` метрик і loss.
- `catboost/private/libs/options/enums.h` -- алгоритми (`ELossFunction`, `EGrowPolicy`, `EBootstrapType`, `EFstrType` тощо).
- Формати: `catboost/libs/model/enums.h` (`EModelType`), `catboost/libs/column_description/column.h` (`EColumn`).
- Платформи: суфікси `catboost/**/CMakeLists.<platform>.txt`.
- Лише R/JVM/Spark: `catboost/R-package/R/catboost.R` (описи параметрів і функцій), `catboost/spark/catboost4j-spark/core/src/main/scala/ai/catboost/spark/params/*.scala`, `catboost/jvm-packages/`.
- Операції: `catboost/libs/model_interface/c_api.h`, `catboost/libs/train_interface/catboost_api.h`, `catboost/app/main.cpp` (`modChooser.AddMode`).
- Документація для вибіркової звірки: `catboost/docs/en/` (`toc.yaml`, `concepts/`, `references/`).

## Tasks & Acceptance

**Execution:** (1-2 сесія тестів; решта окрема сесія реалізації)
- [x] `tests/TestSpecs/GATE-FEATREG-001.md` -- TestSpec повноти реєстру -- AD-18
- [x] `tests/Gates/test_check_upstream_features.py` -- червоні самотести за матрицею, пропуск кожного виду -- критерії 1-3
- [x] `registry/inventory_upstream_features.py`, `registry/upstream-features.json` -- генератор і реєстр -- критерії 1, 3
- [x] `registry/feature-exclusions.json` -- виключення R/JVM/Spark з причиною та статусом `proposed` -- рішення 2а
- [x] `tests/Gates/check_upstream_features.py` -- незалежна команда повноти -- критерії 1-3
- [x] `registry/findings.json`, `registry/limitations.json` -- вибіркова звірка з документацією, ризик `UsedFeaturesPerObject` -- Notes
- [x] `registry/README.md`, `tests/Gates/README.md`, `AGENTS.md` -- формат, переліки звірки за видами, команди -- критерії 2, 4

**Acceptance Criteria:**
- Given джерела на зафіксованому SHA, when виконано команду повноти, then кожна позиція всіх видів має запис з усіма полями реєстру.
- Given запис реєстру, when переглянуто поле тестів, then там ID зі story 7 або кандидати з позначкою «не перевірений» або явна відсутність upstream-тесту.
- Given готова робота, when відкрито MR, then його опис виносить список виключень на погодження власника.
- Given новий агент, when читає `AGENTS.md`, then знаходить реєстри та команду повноти.

## Implementation Notes

- 2026-12-02, сесія тестів (AD-18) завершена: пункти 1-2 Execution зроблені, 49 самотестів червоні, бо скриптів ще немає. Сесія реалізації виконує пункти 3-7 і не змінює тести та TestSpec; хибний тест чи пропуск у правилах переліку записує як знахідку. Конкретний контракт (CLI, формати, правила переліку, коди порушень): `tests/TestSpecs/GATE-FEATREG-001.md`.
- 2026-12-02, сесія реалізації: пункти 3-6 зроблені; тести й TestSpec не змінювалися. 1613 записів, 87 виключень (усі `proposed`). Пропуски правил переліку: знахідки FND-005…FND-009 (потрібна окрема тестова сесія); розбіжності з документацією: FND-010…FND-012. Пункт 7 виконано частково: `AGENTS.md` не змінено, бо сесія реалізації отримала завдання від агента, а не від власника.
- 2026-12-02, оркестратор: рядок про реєстр додано в `AGENTS.md` (пункт 7 плану), пункт завершено.
- 2026-12-03, друга сесія тестів (AD-18, доручення власника): TestSpec і самотести розширені, щоб закрити FND-005…009 та FND-013…015; виключення дозволене лише для того, чого немає в ядрі, CLI та Python-пакеті. Нові тести червоні, реалізація не змінювалася. Далі окрема сесія реалізації: генератор, команда повноти, реєстри, `registry/README.md`, статуси знахідок.
- 2026-12-03, друга сесія реалізації: генератор, команду повноти, реєстри, `registry/README.md` і статуси FND-005…009, FND-013…015 оновлено; тести й TestSpec не змінювалися. 2000 записів, 66 виключень (усі `proposed`).

## Plan Change Log

## Review Triage Log

- quick: формати даних і пар (`dsv`, `libsvm`, `dsv-grouped` тощо) не зареєстровані -- `medium`, patch (FND-013): серед записів `format` лише `EModelType` і `EColumn`, а реєстрацію завантажувачів видно в `libs/data`; правило задає TestSpec, тож за планом це знахідка.
- quick: аргументи інших публічних методів Python не мають записів -- `medium`, patch (FND-014): вибіркові 15 імен відсутні в назвах і aliases реєстру.
- quick: команда повноти не повністю незалежна від генератора -- `low`, patch (формулювання `registry/README.md`): регулярні вирази C++ майже однакові; спільний імпорт відсутній.
- quick: команда повноти приймає порожні чи хибно типізовані значення полів -- `medium`, patch (FND-015): `entry_violations` перевіряє для них лише наявність ключа; TestSpec 2.5 не має коду.

## Design Notes

Виключення лежать окремо від `exceptions.json`: той фіксує відхилення від критеріїв і не приймає непогоджених записів.

## Verification

**Commands:**
- `python3 -m unittest discover tests/Gates` -- expected: усі самотести зелені
- `python3 tests/Gates/check_upstream_features.py` -- expected: `check_upstream_features: ok`
- `python3 tests/Gates/check_upstream_tests.py` -- expected: `check_upstream_tests: ok`
