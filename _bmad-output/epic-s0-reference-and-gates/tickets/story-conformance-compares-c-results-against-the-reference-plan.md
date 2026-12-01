---
title: 'Conformance compares C# results against the reference'
type: feature
ticket: '6'
created: '2026-12-01'
status: built
baseline_revision: 'b1b327460733cf7d6dc129e3c08dcd31fc6fd0db'
route: 'full'
route_source: 'auto'
risk: 'high'
review: 'quick'
review_source: 'pinned'
lenses_ran: ['quick']
review_loop_iteration: 1
context:
  - '{project-root}/_bmad-output/arch-spine-catboost-net/arch-spine-catboost-net.md'
  - '{project-root}/reference/README.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** Немає місця, де C#-результати порівнюються з еталоном за AD-22, тож наступні зрізи не мають чим довести відповідність.

**Approach:** `tests/CatBoost.Conformance` стає консольним C# runner: читає ті самі `reference/cases/*.json`, еталонні fixtures і каталог результатів C#, порівнює їх за AD-22 в одному місці, зберігає сирі результати, середовище, тип порівняння та diff і називає першу розбіжність за стадіями. У S0 «результати C#» це копії виходів еталона.

## Boundaries & Constraints

**Always:**
- Відносний допуск 1e-9 (`atol` = 0) заданий однією константою; ні опис, ні аргументи, ні API порівняння його не приймають.
- З допуском лише те, що називає AD-22 (оцінки сплітів, approx, значення листків, `scale_and_bias`, прогнози, ймовірності, метрики); NaN та ±Inf збігаються за видом. Усе інше, зокрема невідоме поле, точно: жодна частина артефакту не лишається непорівняною.
- Перша розбіжність (рішення власника продукту, 2026-12-01): спершу ітерація, потім стадія §6.2. Спільне для моделі (preprocessing, решта quantization) іде перед ітераціями; далі для кожного дерева split, leaf estimation, tree. Поля `model.json`, що походять із вжитих сплітів (`borders` у `features_info`, `features_info.ctrs`, `ctr_data`, `split_index`), порівнюються точно, але впорядковуються після всіх дерев і перед прогнозами; прогнози й метрики останні (рішення власника продукту, 2026-12-01, за review).
- Перевірка без даних, некоректний опис чи fixture, що не збігається з маніфестом, дають помилку, а не успіх.
- Контракт, потім червоні тести й TestSpec в окремій сесії, потім реалізація (AD-18); коментарі, повідомлення та TestSpec англійською.

**Never:** шлях запису в `tests/TestData/` чи `reference/`; C#-алгоритми та обчислення очікуваних значень; калібрування `atol`; матриця AOT, без AVX2, Windows-conformance (S1); крок CI (story 9); зміни `reference/`, fixtures, наявних тестів і гейтів; нові пакети.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Збіг | без `--results` (копії fixtures) або тотожний каталог | звіт на кожен випадок, `conformance: ok` | exit 0 |
| Точна величина | інший спліт, листок об'єкта, кількість дерев, умова помилки, стан RNG | випадок падає зі стадією, шляхом, expected, actual | exit 1 |
| Допуск | число всередині / поза 1e-9 | проходить / падає з індексом, абсолютною, відносною та ULP-похибкою | exit 0 / 1 |
| Особливі значення | NaN, +Inf, -Inf проти іншого виду чи числа | падає; однаковий вид проходить | exit 1 |
| Рівнозначний вибір | інший спліт, еталонні оцінки в дампі в межах допуску | падає з позначкою `exception_candidate` | exit 1 |
| Структура | бракує чи є зайвий файл, рядок, поле, елемент; success замість error | падає з назвою | exit 1 |
| Неможливий запуск | немає описів чи fixtures, невідоме поле опису, інший `comparison_policy`, SHA-256 fixture не з маніфесту, `--out` у захищеному каталозі | повідомлення `error: …` | exit 2 |

</frozen-after-approval>

## Code Map

- `tests/CatBoost.Conformance/CatBoost.Conformance.csproj` -- порожній проєкт без SDK тестів; стане `Exe`
- `tests/CatBoost.Tests/CatBoost.Tests.csproj`, `packages.lock.json` -- додати посилання на Conformance (зміна конфігурації збірки, погоджується в MR)
- `reference/runner/runner.py` -- перевірка опису, список мінливих полів, написання маніфесту; лише читати, C# перевіряє опис незалежно
- `reference/README.md` -- формати опису, fixtures, маніфесту, дампа (версія 1)
- `reference/instrumented/upstream.patch` (~860-960) -- `gain` вирішує вибір між кандидатами, розіграна оцінка біна `bins[][4]` між бінами одного кандидата; лише читати
- `tests/TestData/<case>/` -- 8 випадків: `model.json` (`oblivious_trees`, `features_info`, `ctr_data`, `scale_and_bias`, `model_info`), `predictions.tsv` (10 значущих цифр), `leaf_indexes.tsv`, `error.json`, `dump.jsonl.gz` (2)
- `registry/findings.json`, `tests/TestSpecs/_template.md`, `AGENTS.md` («TODO (S0)»)

## Tasks & Acceptance

**Execution:** гілка `story/s0-6-conformance` від `master`.

- [x] `tests/CatBoost.Conformance/` -- контракт: сигнатури та заглушки; посилання з `CatBoost.Tests`
- [x] Окрема тестова сесія: `tests/TestSpecs/GATE-CONFORMANCE-001.md`, `tests/CatBoost.Tests/Unit/Conformance/*_Tests.cs` -- кожен рядок матриці; спотворення лише в тимчасових копіях; червоний коміт
- [x] `tests/CatBoost.Conformance/` -- трасувальна куля `higgs-rmse` крізь команду, далі решта артефактів, дамп, рівнозначний вибір, звіт
- [x] `tests/CatBoost.Conformance/README.md`, `AGENTS.md` -- команда, коди виходу, формат результатів і звіту, класифікація полів; прибрати TODO (S0)
- [x] `registry/findings.json` -- `predictions.tsv` має 10 цифр і з'їдає до половини допуску (переглянути в S1)
- [x] Окрема сесія звіряє правила порівняння з AD-22 пункт за пунктом

**Acceptance Criteria:**
- Given опис reference runner, when виконано conformance, then у `artifacts/conformance/<case>/` лежать сирі результати та звіт із середовищем, SHA еталона, параметрами, типом порівняння, статусом і diff
- Given незмінені fixtures, when виконано одну команду, then exit 0 і `git status` не показує змін у `tests/TestData/`
- Given розбіжності на кількох стадіях, when виконано conformance, then звіт називає першу за погодженим порядком
- Given новий агент, when читає `AGENTS.md`, then знаходить команду conformance

## Implementation Notes

- Коміти: контракт `b432ea4`, червоні тести `d4b480a` (226 тестів, 224 червоні), реалізація `27ca030`.
- Окрема сесія звірки з AD-22: пункти 1-3, 6, 7 чисті, 5 незастосовний у S0. Знайшла п'ять дефектів: позначка `exception_candidate` за сторонньої різниці в записі `split`; дамп із BOM чи UTF-16 проходив; число TSV з NUL проходило; нечитане значення давало exit 2; `--out` через посилання з `..` у цілі вів у fixtures. Контракт уточнено (`1fbea95`), червоні тести `5507937` (32 червоні з 37), виправлення `fe0338a`.
- Тестів із символічними посиланнями немає (на Windows потрібні підвищені права); обидва такі випадки перевірені вручну на копії.
- Лишається: позначка не звіряє split із `model.json` того самого вибору з дампом (різні нотації); gzip із дописаними байтами чи без трейлера читається, бо так поводиться `GZipStream`, а записи порівнюються повністю.
- Windows x64 локально не перевірений.
- Тести й TestSpec сесія реалізації не змінювала. Конфігурація збірки: `CatBoost.Conformance` став `Exe`, `CatBoost.Tests` посилається на нього (з `packages.lock.json`); це погоджується в MR.

## Plan Change Log

## Review Triage Log

Прохід 1 (quick, 2026-12-01): high 2, medium 0, low 1, false 1, maybe-false 0.

| # | Знахідка | Вердикт | Маршрут | Доказ і дія |
|---|---|---|---|---|
| 1 | Справді інший спліт названо стадією `quantization` чи `ctr` | high | intent_gap (разом з 2) | Відтворено на `higgs-rmse`: інший border в останньому дереві разом із `features_info` дає `failed at quantization`. `model.json` містить лише вжиті borders (111 з 111). Власник вирішив (2026-12-01): похідні поля після всіх дерев; виправлено в `ffebc65`, `7632eb8` |
| 2 | `exception_candidate` губиться, коли `model.json` результатів узгоджений з дампом | high | intent_gap (разом з 1) | За кодом `EquivalentChoice.Precedes`: будь-яка раніша позиція знімає позначку, а похідні `features_info`, `ctr_data`, `split_index` мають ранні позиції. Окремим запуском не відтворено; закрито тим самим виправленням, тест `Run_EquivalentChoiceWithTheDerivedFieldsOfTheModel_IsMarked` |
| 3 | Рядок розбіжності займає кілька рядків | low | patch (виправлено в `c7c5ecf`) | Відтворено: `float_features` замінений числом друкує багаторядковий JSON; `JsonValues.Text` повертає сирий текст |
| 4 | TestSpec змінено після реалізації | false | rejected | Коміт `03b404a` зробила друга тестова сесія (транскрипт), яка не читала `.cs` у `tests/CatBoost.Conformance/` |

Прохід 2 (виправлення за вибором власника «точково»): окрема тестова сесія додала 11 червоних тестів (`b5c68a2`), реалізація виправила (`7632eb8`, `c7c5ecf`); одне твердження тестової сесії було неможливим (`FND-003`) і виправлено нею в `a34bd61`. Повний прогін: build без попереджень, 273 тести. Дельту виправлення я прочитав сам, другий незалежний review не запускався.

## Design Notes

- Команда: `dotnet run --project tests/CatBoost.Conformance -- [--results <dir>] [--out <dir>] [<case>…]`; `<dir>/<case>/` має ту саму розкладку, що fixtures без маніфесту. Консольний застосунок, а не NUnit-проєкт: приймає каталог результатів, а в S1 викликатиме C#-рушій.
- Стадії: `features_info` (крім похідних `borders` і `ctrs`) це quantization; похідні поля після всіх дерев; `ctr_data` CTR; кандидати й спліти split; `leaf_values`, `leaf_weights`, `scale_and_bias` leaf estimation; кількість і форма дерев, листки об'єктів, стан дампа tree; `predictions.tsv` prediction; `model_info.training` metric; `model_info.params` і `error.json` preprocessing.
- Рівнозначність: між кандидатами порівнюється `gain` найкращих бінів, у межах кандидата розіграна оцінка біна. Без дампа позначки немає, випадок просто падає.

## Verification

**Commands:**
- `dotnet build CatBoost.sln` -- expected: 0 warnings
- `dotnet test CatBoost.sln` -- expected: усі проходять
- `dotnet run --project tests/CatBoost.Conformance` -- expected: exit 0, 8 випадків
- `python3 tests/Gates/check_duplicates.py && python3 tests/Gates/check_licenses.py && python3 -m unittest discover tests/Gates` -- expected: ok
