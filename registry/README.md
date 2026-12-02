# Реєстри та схема ID

## ID одиниці перевірки

`AREA-NAME-NNN`, регулярний вираз `^[A-Z][A-Z0-9]*-[A-Z][A-Z0-9]*-[0-9]{3}$`.

- `AREA`: модуль (`CORE`, `DATA`, `FEATURES`, `MODEL`, `METRICS`, `INFERENCE`, `TRAINING`, `ANALYSIS`, `API`, `CLI`, `ML`) або наскрізна область (`ARCH`, `GATE`).
- `NAME`: одне слово великими літерами та цифрами.
- `NNN`: три цифри, нумерація в межах `AREA-NAME`.

Один ID зв'язує запис реєстру upstream, TestSpec (`tests/TestSpecs/{ID}.md`), тести та звіти. ID не перевикористовується. Шаблон TestSpec: `tests/TestSpecs/_template.md`.

## Посилання на upstream

| Поле | Зміст |
|---|---|
| `source.sha` | зафіксований коміт `b1bd2a6d77219e82a1acfcedfccb8e6f6c1ee084` (CatBoost `v1.2.10`) |
| `source.path` | шлях C++ файлу від кореня upstream, з `/` |
| `upstream_test_id` | `<шлях файлу тесту від кореня upstream>::<ім'я тесту>`; `null`, якщо upstream-тесту немає |

Запис без C++ джерела (наприклад, про гейти) має `source: null` і пояснює походження в `description`.

## Реєстри

| Файл | Що містить |
|---|---|
| `findings.json` | знахідки: хибні тести чи специфікації, розбіжності еталона з документацією, помилки upstream |
| `limitations.json` | відомі обмеження порту |
| `exceptions.json` | відхилення від критеріїв (AD-16, AD-22 та інші), погоджені власником продукту |

Кожен файл: `{"schema_version": 1, "entries": [...]}`. Спільні поля запису:

| Поле | Зміст |
|---|---|
| `id` | `FND-NNN`, `LIM-NNN` або `EXC-NNN` |
| `unit` | ID `AREA-NAME-NNN` або `null` |
| `title` | коротка назва англійською |
| `description` | суть англійською |
| `source` | `{"sha": ..., "path": ...}` або `null` |
| `upstream_test_id` | рядок або `null` |
| `date` | `YYYY-MM-DD` |

Додаткові поля:

- `findings.json`: `status` (`open` або `resolved`), `resolution` (рядок або `null`);
- `limitations.json`: `scope` (що саме не підтримується);
- `exceptions.json`: `criterion` (який критерій порушено, наприклад `AD-16`), `justification`, `approval` (`{"by": ..., "date": ...}`). Запис без `approval` не є винятком.

Реєстр можливостей upstream і реєстр ліцензій мають власні формати (ліцензії: `tests/Gates/README.md`); реєстр тестів upstream описано нижче. Зміни `exceptions.json` погоджує власник продукту (AD-17).

## Реєстр тестів upstream: `upstream-tests.json`

Перелік усіх тестів upstream `v1.2.10` (SHA з таблиці вище), з яким звіряють повноту перенесення (AD-20). Файл створює скрипт, вручну його не редагують, крім полів статусу, відповідника й тестів, які заповнюють наступні зрізи.

```
python3 registry/inventory_upstream_tests.py [--source <каталог>] [--out <файл>]
python3 tests/Gates/check_upstream_tests.py [--root <каталог>] [--source <каталог>] [--counts]
```

Без `--source` обидві команди копіюють `catboost/`, `library/`, `util/` з образу `catboost-reference:v1.2.10` (`/opt/catboost-reference/src`), тож потрібен Docker і локальний образ; Gortex не використовується (рішення spike 10).

**Обсяг.** `catboost/`, `library/`, `util/`: код, що збирається в бінарники еталона. `contrib/` не входить: це сторонні бібліотеки, чиї тести не є поведінкою CatBoost і не мають бути перенесені (рішення власника продукту, 2026-12-02).

**Формат.** `{"schema_version": 1, "source_sha": <SHA>, "entries": [...]}`. Поля запису (усі обов'язкові; відсутнє значення пишеться явно як `null` чи `[]`):

| Поле | Зміст |
|---|---|
| `id` | `AREA-NAME-NNN`; `AREA` це верхній каталог upstream (`CATBOOST`, `LIBRARY`, `UTIL`), `NAME` це ім'я файлу тесту, `NNN` нумерує тести файлу (за потреби до `NAME` додано цифру для унікальності) |
| `upstream_test_id` | `<шлях>::<Suite>::<Test>` для C++ (`Y_UNIT_TEST*`, `UNIT_TEST*` у `UNIT_TEST_SUITE*`, `TEST`, `TEST_F`, `TEST_P`, `TYPED_TEST`; тест без набору позначений набором `Global`), `<шлях>::<test>` чи `<шлях>::<Class>::<test>` для pytest (параметризована функція це один запис), `<шлях>::<Class>::<method>` для JVM (`@Test`) і C# (`[TestMethod]`), `<шлях>::<опис>` для R `test_that` (пробіли замінено на `_`), `<шлях>::<fn>` для Rust `#[test]` і JS `function test*` у `tests/` |
| `kind` | `cpp`, `pytest`, `jvm`, `r`, `rust`, `dotnet`, `js` |
| `source` | `{"sha", "path"}` |
| `csharp_counterpart` | C# відповідник чи `null`, поки тест не перенесено |
| `platform` | платформа перевірки; `any` за замовчуванням |
| `tests` | ID C#-тестів (`[]`, поки не написано) |
| `status` | `not-ported`, `ported` (потребує `csharp_counterpart`), `unfit-proposed`, `unfit` |
| `acceptance_criterion` | критерій приймання перенесення |
| `unfit_rationale` | обґрунтування (`null`, поки тест вважається придатним) |

Тест, який вважається інфраструктурним чужої мови, агент позначає `unfit-proposed` з `unfit_rationale`. `unfit` потребує запису в `exceptions.json`, чий `unit` дорівнює `id` тесту і який має `approval`.

**Повнота.** `check_upstream_tests.py` не використовує генератор: тести в джерелах він рахує сам (повнофайлові регулярні вирази, тоді як генератор читає рядки й `ast`). Код `0`: `check_upstream_tests: ok`; `1`: рядки `violation: <код>: <upstream_test_id> [<поле>]` (`missing-test`, `stale-entry`, `missing-field`, `duplicate-id`, `bad-id`, `bad-source`, `bad-kind`, `bad-status`, `rationale-missing`, `unfit-not-approved`); `2`: `error: ...` (немає джерел чи реєстру, джерела без тестів, порожній чи пошкоджений реєстр, `source_sha` не збігається). `--counts` друкує кількості за видами з джерел і з реєстру.
