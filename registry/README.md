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

Реєстр можливостей upstream і реєстр ліцензій мають власні формати (ліцензії: `tests/Gates/README.md`); реєстри тестів і можливостей upstream описано нижче. Зміни `exceptions.json` погоджує власник продукту (AD-17).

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

## Реєстр можливостей upstream: `upstream-features.json`

Можливості, параметри з aliases, формати, алгоритми, платформи та публічні операції upstream `v1.2.10`. Файл створює генератор; вручну заповнюють лише поля, які повторна генерація зберігає.

```
python3 registry/inventory_upstream_features.py [--source <каталог>] [--out <файл>] [--tests <файл>]
python3 tests/Gates/check_upstream_features.py [--root <каталог>] [--source <каталог>]
```

Без `--source` обидві команди копіюють `catboost/` з образу `catboost-reference:v1.2.10`.

**Формат.** `{"schema_version": 1, "source_sha": <SHA>, "entries": [...]}`. Поля запису (усі обов'язкові):

| Поле | Зміст |
|---|---|
| `id` | `AREA-NAME-NNN`; зберігається при повторній генерації |
| `kind` | `feature`, `parameter`, `format`, `algorithm`, `platform`, `operation` |
| `scope`, `name` | за таблицею переліків нижче |
| `key` | `<kind>:<scope>:<name>`; за ним записи звіряють із джерелами |
| `aliases` | інші імена; `[]`, якщо немає |
| `source` | `{"sha", "path"}` |
| `csharp_counterpart` | `null`, поки не перенесено |
| `platform` | платформа перевірки; `any` за замовчуванням |
| `upstream_tests` | `{"status": "candidate-unverified" \| "verified" \| "none-found", "ids": [...]}`; ID з `upstream-tests.json` |
| `tests` | ID C#-тестів |
| `status` | `not-ported`, `ported` (потребує `csharp_counterpart`), `not-a-feature` (лише `feature` і `operation`, потребує `not_feature_reason`) |
| `acceptance_criterion` | критерій приймання |
| `not_feature_reason`, `notes` | рядок або `null` |

Повторна генерація зберігає за `key`: `id`, `status`, `csharp_counterpart`, `tests`, `platform`, `acceptance_criterion`, `not_feature_reason`, непорожні `notes` і `upstream_tests` зі статусом `verified`.

**Зв'язок із тестами.** Лише за назвою й лише з тестами `catboost/` (тести `library/` та `util/` збігалися б випадково). Назву ділять на слова (`_`, `-`, camelCase); для Python береться останній компонент, для метрик клас без `T` і `Metric` разом із параметром. Кандидат: тест `test_<назва>` або, для назв від 4 символів, тест, що містить ці слова підряд. Не більше 20 кандидатів, точні збіги та коротші назви першими. `candidate-unverified` не доводить покриття: коли позицію беруть у роботу, зв'язок перевіряють вручну й ставлять `verified`. `none-found` означає, що за цим правилом тесту не знайдено.

**Переліки звірки.** Шляхи від кореня upstream; закоментований код не рахується.

| `kind:scope` | Перелік у джерелах |
|---|---|
| `feature:python` | `.py` під `catboost/python-package/catboost/` без компонентів на `_` (крім `__init__.py`): публічні класи й функції верхнього рівня, їх публічні методи та методи `_`-класів, від яких вони походять у тому ж модулі |
| `feature:docs` | `catboost/docs/en/concepts/*.md` (назва файлу) |
| `parameter:training` | `plain_options_helper.cpp`: ключі `Copy*(plainOptions, ...)`, `plainOptions.Has("x")`, `plainOptions["x"]`; `*OptionName` з `text_processing_options.cpp` і `embedding_processing_options.cpp` (`catboost/private/libs/options/`) |
| `parameter:cli` | `AddLongOption`, `AddCharOption` з `AddLongName` у `.cpp` під `catboost/app/` та `catboost/private/libs/` (не `ut`); aliases: інші `AddLongName` і `-c` |
| `parameter:metric` | `catboost/libs/metrics/*.cpp`: `ValidParams->insert`, `TParamInfo{`, `validParams.insert`; назва `<клас чи ELossFunction>.<параметр>` або `common.<параметр>` |
| `parameter:python` | `core.py`: аргументи `__init__` чотирьох класів `CatBoost*`, `train` і `cv`; перші імена груп `_process_synonyms_group` і канонічні ключі `params['a'] = params['b']`; решта імен є aliases |
| `parameter:metric` (`loss.<p>`) | `.cpp`, `.h` під `catboost/libs/` та `catboost/private/libs/` (не `ut`): другий аргумент `GetParamOrDefault(`; `find`, `contains`, `at` на `GetLossParamsMap()`, `GetParamsMap()`, `lossParams`, `metricParams` чи змінній, ініціалізованій із них |
| `feature:python` (поза `.py`) | публічні імена `catboost/__init__.py` без `class`/`def` у `.py` та методи їхніх класів із `_catboost.pyx`; `<ім'я> = _catboost.<x>` у публічних модулях |
| `feature:python` (`catboost.metrics.*`) | значення `ELossFunction`, не пропущені `IsSkipInMetricsParamsExport`, з суфіксами `TParamSet` із `ValidParamSets` (разом із делегуванням у `default`) |
| `parameter:python` (методи) | аргументи всіх функцій і методів, що є `feature:python`, `__init__` публічних класів і класів `.pyx`; `C = A` чи `C = not A` між аргументами однієї функції робить `A` alias для `C` |
| `format:dataset`, `format:pairs`, `format:baseline` | схеми `T*Factory::TRegistrator<...>("x")` завантажувачів даних, пар і baseline |
| `format:file` | `catboost/docs/en/concepts/input-data_*.md`, `output-data_*.md` |
| `format:model` | `EModelType` (`catboost/libs/model/enums.h`); aliases з коментарів |
| `format:column` | `EColumn` (`catboost/libs/column_description/column.h`) |
| `algorithm:<Enum>` | усі enum у `catboost/private/libs/options/enums.h` |
| `platform:cmake` | суфікси `catboost/**/CMakeLists.<platform>.txt` |
| `operation:c-api-model`, `operation:c-api-train` | функції `CATBOOST_API` у `model_interface/c_api.h` і `train_interface/catboost_api.h` |
| `operation:cpp-api` | публічні методи `ModelCalcerWrapper` (`wrapped_calcer.h`) |
| `operation:cli` | `AddMode` у `catboost/app/*.cpp` (`<режим>` або `<режим>.<підрежим>`) |

Перелік вважати повним лише в межах таблиці: пропущену конструкцію upstream записують знахідкою. Значення полів неправильного типу чи порожні команда відхиляє кодом `bad-value`.

**Виключення прив'язок: `feature-exclusions.json`.** Параметри, що є лише в R (`@param`, `\item <ім'я>` та аргументи функцій верхнього рівня у `catboost/R-package/R/*.R`), Spark (`final val ...Param` у `params/*.scala`) чи JVM (аргументи `public` методів у `src/main/java`). Ім'я покрите ядром, CLI чи Python-пакетом, якщо без урахування регістру та `_`, `-`, `.` збігається з назвою чи alias запису `parameter`, `algorithm` або `format`, чи з частиною назви `parameter:metric` після крапки (короткі прапорці CLI не покривають нічого; виключення покритого імені є порушенням); кожне непокрите має запис `{"name", "binding", "source", "reason", "status", "approval"}`. `status` `proposed` чи `approved`; `approved` ставить власник продукту разом з `approval` `{"by", "date"}`. Записи ведуться вручну.

**Повнота.** `check_upstream_features.py` не імпортує генератор і перелічує джерела власним кодом: Python читає через `tokenize` (генератор через `ast`). Незалежність часткова: правила переліку спільні, а кілька регулярних виразів для C++ та інших файлів майже збігаються з генераторовими, тому спільна сліпа пляма пройде непоміченою. Код `0`: `check_upstream_features: ok`; `1`: рядки `violation: <код>: <key> [<деталь>]`; `2`: `error: ...`. Коди порушень: `tests/TestSpecs/GATE-FEATREG-001.md`, розділ 2.5.
