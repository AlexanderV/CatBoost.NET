# Conformance

Єдине місце, де результати C# порівнюються з еталоном за AD-22. Це консольний застосунок, а не NUnit-проєкт. Цей файл є контрактом: його перевіряють тести `tests/CatBoost.Tests/Unit/Conformance` і реалізує проєкт (AD-18). Очікувані значення дають лише fixtures еталона; C#-алгоритмів і обчислення очікуваних значень тут немає.

## Команда

```bash
dotnet run --project tests/CatBoost.Conformance -- [--results <каталог>] [--out <каталог>] [<case>…]
```

Те саме з коду: `ConformanceCommand.Run(arguments, repositoryRoot, output, error)`, де `repositoryRoot` містить `reference/cases/` і `tests/TestData/`. Команда з консолі шукає `CatBoost.sln` у поточному каталозі чи вище.

| Аргумент | Дія |
|---|---|
| `<case>…` | назви описів `reference/cases/<case>.json`; без них усі описи |
| `--results <каталог>` | результати C#: `<каталог>/<case>/` з тією самою розкладкою, що fixtures без `manifest.json`. Без аргументу результатами є копії fixtures (S0) |
| `--out <каталог>` | куди писати; за замовчуванням `<repositoryRoot>/artifacts/conformance` |

Відносні шляхи `--results` і `--out` рахуються від поточного каталогу. Інших аргументів немає; жоден аргумент, опис чи метод не приймає допуску.

| Код | Значення | Вивід |
|---|---|---|
| 0 | усі випадки пройшли | `output`: рядок `<case>: passed` на кожен випадок і останній рядок `conformance: ok` |
| 1 | є розбіжність | `error`: на кожен випадок, що впав, один рядок про першу розбіжність, потім `conformance: failed` |
| 2 | запуск неможливий | `error`: рядок `error: <пояснення>`; звіти не пишуться |

Рядок розбіжності:

```
<case>: failed at <stage>[, iteration <n>]: <file> <path>: expected <expected>, actual <actual>[, absolute error <x>, relative error <y>, ulp error <z>][ [exception_candidate]]
```

Для розбіжності всього файлу `<path>` порожній (`model.json : expected …`). Похибки є лише для скінченних чисел, порівняних з допуском: абсолютна `|a − b|`, відносна `|a − b| / max(|a|, |b|)`, ULP це кількість кроків між двома `double`. Порядок рядків випадків той самий, що порядок аргументів; без аргументів за назвою.

### Коли запуск неможливий (код 2)

Усі вибрані випадки перевіряються до першого порівняння та запису.

- Немає `reference/cases/` або описів у ньому; невідомий `<case>`, повтор `<case>`, невідомий чи повторений аргумент, аргумент без значення.
- Некоректний опис: правила ті самі, що в `reference/README.md` (обов'язкові поля, невідомі та повторені поля, значення полів, `comparison_policy` лише `ad22`). C# перевіряє їх незалежно від runner.
- Немає каталогу fixtures випадку чи `manifest.json`; маніфест не читається; файл із `outputs` відсутній або має інший SHA-256; у каталозі fixtures є зайвий файл; `case`, `operation`, `backend`, `threads`, `seed`, `parameters`, `expected`, `comparison_policy`, `dataset` чи `inputs` маніфесту не збігаються з описом; дамп є лише в одному з двох (`dump` опису та `dump.jsonl.gz` в `outputs`).
- Без `<case>`: у `tests/TestData/` є каталог без опису.
- `--results` не є каталогом.
- `--out` веде в `tests/TestData/` чи `reference/` (також через символічне посилання, зокрема з `..` у його цілі, `..` або назву випадку) або перетинається з `--results`. Команда не має шляху запису в golden fixtures.

## Що пишеться

На кожен випадок:

```
<out>/<case>/results/       сирі результати: порівняні файли як є
<out>/<case>/report.json
```

Попередні `results/` і `report.json` випадку замінюються.

### `report.json`

| Поле | Зміст |
|---|---|
| `case` | назва випадку |
| `status` | `passed` або `failed` |
| `comparison_type` | `ad22` (`comparison_policy` опису) |
| `relative_tolerance`, `atol` | `1e-9` і `0` |
| `reference_sha` | `reference.sha` з маніфесту |
| `reference` | `reference` з маніфесту |
| `environment` | `reference` (`environment` маніфесту) і `conformance` (`os`, `architecture`, `runtime`) |
| `parameters` | `dataset`, `operation`, `parameters`, `seed`, `backend`, `threads`, `expected` з опису |
| `results_source` | `reference_copy` або повний шлях `<results>/<case>` |
| `exception_candidate` | `true`, якщо перша розбіжність походить від рівнозначного вибору (нижче) |
| `divergence_count` | кількість усіх розбіжностей |
| `first_divergence` | `null` або перший запис `divergences` |
| `divergences` | diff: щонайбільше 100 перших розбіжностей у порядку стадій |

Запис розбіжності:

| Поле | Зміст |
|---|---|
| `stage` | `preprocessing`, `quantization`, `ctr`, `split`, `leaf_estimation`, `tree`, `prediction` або `metric` |
| `iteration` | номер ітерації з 1 (дерево 0 це ітерація 1) або `null` |
| `file` | назва файлу артефакту |
| `path` | місце у файлі (нижче); порожній рядок означає весь файл |
| `expected`, `actual` | текст значення як у файлі, але в одному рядку: об'єкт чи масив JSON записується компактно, без переносів і відступів (JSON-рядок у лапках, довгий обрізаний). Для відсутнього з одного боку елемента `<present>` і `<absent>`; для різної довжини числа елементів |
| `absolute_error`, `relative_error`, `ulp_error` | похибки числа поза допуском; інакше `null` |

Шляхи (індекси з 0): у JSON `oblivious_trees[0].splits[1].border`, `scale_and_bias[1][0]`, `model_info.training.metrics.learn_metrics_history[0].RMSE`; у TSV `<колонка>[<рядок даних>]`, наприклад `RawFormulaVal[5]` чи `Tree=2[0]`, а також `header` і `rows (length)`; у дампі `header.rng.seed1`, `split[iteration=1,depth=0].candidates[0].best.gain`, `iteration[2].leaf_values[0][3]` (`iteration=1` та `iteration[2]` це номери ітерацій з 1, а не індекси). Різна довжина масиву: шлях із суфіксом ` (length)`, наприклад `oblivious_trees (length)`.

Якщо запис неможливий уже під час запису (код 2), частина звітів може лишитися.

## Що порівнюється

Порівнюється вся розкладка: набір файлів, кожен рядок, поле й елемент. Бракує чи є зайвий файл, рядок, колонка, поле або елемент: розбіжність. Порядок ключів JSON не має значення, порядок елементів і рядків має. Зміна заголовка TSV дає розбіжність `header` (у позиції першої колонки, якої бракує чи яка зайва) і далі по розбіжності на кожну таку колонку з її назвою в `path`; клітинки зіставляються за назвою колонки. Каталог усередині результатів випадку є зайвим елементом `<назва>/`. Каталогу `<results>/<case>` немає: бракує всіх файлів. Без `<case>` зайвий елемент у `--results`, що не є випадком, теж дає код 1. Нечитаний файл результатів (пошкоджений JSON чи gzip, повторений ключ, значення, яке не можна прочитати, як-от самотній сурогат чи надмірний порядок числа, посилання в нікуди) є розбіжністю з `actual` = `<unreadable>`, а не помилкою запуску. Артефакти, зокрема вміст дампа, це UTF-8 без BOM; інше кодування чи BOM є розбіжністю. Число в TSV зі сторонніми символами (також NUL) не є числом і порівнюється точно.

### Допуск

Одна константа `Ad22.RelativeTolerance = 1e-9`, `atol` = 0: `|a − b| ≤ 1e-9 · max(|a|, |b|)`. NaN збігається лише з NaN, нескінченність лише з нескінченністю того самого знака (`Ad22.Matches`). NaN і нескінченності читаються з усіх форм артефактів: літерали `NaN`, `Infinity`, `-Infinity` у JSON, такі самі рядки в дампі, `nan`, `inf`, `-inf` у TSV.

Решта порівнюється точно: числа за значенням (цілі без втрати розрядів), рядки посимвольно, різні типи JSON не збігаються. Невідоме поле, колонка чи файл порівнюються точно.

### Класифікація полів

| Артефакт | З допуском | Стадія |
|---|---|---|
| `error.json` | нічого | `preprocessing` |
| `model.json`: `features_info`, крім похідних полів нижче | нічого | `quantization` |
| `model.json`: похідні від вжитих сплітів: `features_info.float_features[f].borders`, `features_info.ctrs`, `ctr_data` | нічого | `quantization` (borders), `ctr` (`ctrs`, `ctr_data`); без ітерації, після всіх дерев (нижче) |
| `model.json`: `oblivious_trees[i].splits[j].split_index` (номер у списку вжитих borders) | нічого | `split`, без ітерації, після всіх дерев (нижче) |
| `model.json`: решта `oblivious_trees[i].splits[j]` | нічого | `split`, ітерація `i+1` |
| `model.json`: `oblivious_trees[i].leaf_values` | значення | `leaf_estimation`, ітерація `i+1` |
| `model.json`: `oblivious_trees[i].leaf_weights` | нічого | `leaf_estimation`, ітерація `i+1` |
| `model.json`: кількість дерев; довжини `splits`, `leaf_values`, `leaf_weights` дерева; інші поля дерева | нічого | `tree`; ітерація першого дерева, якого бракує чи яке зайве, або дерева з іншою формою |
| `model.json`: `scale_and_bias` | числа | `leaf_estimation`, без ітерації (після всіх дерев) |
| `model.json`: `model_info.training` (рядок із JSON, порівнюється як JSON) | `metrics.learn_best_error`, `test_best_error`, `learn_metrics_history`, `test_metrics_history` | `metric` |
| `model.json`: решта `model_info` та невідомі поля | нічого | `preprocessing` |
| `leaf_indexes.tsv` | нічого | `tree`; колонка `Tree=i` це ітерація `i+1` |
| `predictions.tsv` | колонки `RawFormulaVal`, `Probability`, `LogProbability`, `Exponent`, `RMSEWithUncertainty` (також із суфіксом `:Class=…`) | `prediction` |
| дамп: `header` (`params` порівнюється як JSON) | `starting_approx`, `approx` | `preprocessing`, `features_checksum` це `quantization` |
| дамп: `split` | `score_stdev`, `score_before_split`; оцінки `bins[][3]` і `bins[][4]`; `best.score`, `.score_stdev`, `.drawn`, `.weighted_score`, `.gain` | `split`, ітерація запису |
| дамп: `iteration` | `leaf_values`, `starting_approx`, `approx` | `tree.splits` це `split`; `leaf_values`, `leaf_weights` це `leaf_estimation`; решта `tree` |

Якщо форма дерева в `model.json` різна, елементи `leaf_values` і `leaf_weights` масиву іншої довжини не порівнюються. Бракує чи є зайвий файл: `model.json`, `error.json`, дамп і невідомий файл це `preprocessing`, `leaf_indexes.tsv` це `tree`, `predictions.tsv` це `prediction`. Записи дампа зіставляються за видом, ітерацією та глибиною.

Нотація моделі з несиметричними деревами (`trees`) не підтримується runner еталона, тому такі поля порівнюються точно.

### Перша розбіжність

Спершу ітерація, потім стадія §6.2 (рішення власника продукту, 2026-12-01):

1. спільне для моделі: `preprocessing` і решта `quantization` (зокрема `features_checksum` дампа);
2. для кожної ітерації по черзі: `split`, `leaf_estimation`, `tree`;
3. після всіх дерев, у такому порядку: похідні поля `model.json` (`borders`, `features_info.ctrs`, `ctr_data`, `split_index`) за стадіями `quantization`, `ctr`, `split`; далі розбіжності `leaf_estimation` та `tree` без ітерації, `prediction`, `metric`.

Похідні поля є наслідком вибраних сплітів: `model.json` еталона містить лише вжиті borders і CTR. Тому інший спліт, який змінює їх, називається розбіжністю `split` своєї ітерації, а не `quantization` чи `ctr`. Самі похідні поля порівнюються так само точно, і розбіжність лише в них теж падає.

У межах однієї ітерації та стадії спершу записи дампа (за глибиною), потім `model.json`, `leaf_indexes.tsv`. Стадії gradient/histogram еталон у S0 окремо не віддає.

### Рівнозначний вибір

Лише для випадків із дампом. Береться перший вибір спліту (ітерація, глибина), де `chosen` результатів відрізняється від `chosen` еталона. Обидва спліти шукаються серед кандидатів запису `split` еталона:

- у різних кандидатів порівнюється `best.gain`; якщо спліт результатів не є найкращим біном свого кандидата, його розіграна оцінка `bins[][4]` також має збігатися з оцінкою найкращого біна;
- в одного кандидата порівнюються розіграні оцінки `bins[][4]` двох бінів.

Випадок падає так само, а `exception_candidate` стає `true` (у звіті та рядку розбіжності), якщо ці оцінки збігаються за `Ad22.Matches`, раніше цього вибору за порядком стадій розбіжностей немає, і в самому записі `split` немає інших розбіжностей, крім тих, що випливають з вибору: `chosen` (і поля всередині нього), `candidates[i].chosen`, `removed`, а коли обидва спліти є бінами одного кандидата, також `best.bin` і `best.split` цього кандидата. Число поза допуском у записі, інший кандидат, бін, `distribution` чи бракуюче поле позначку скасовують. Такий випадок іде до реєстру винятків лише з погодженням власника продукту. Без дампа позначки немає.
