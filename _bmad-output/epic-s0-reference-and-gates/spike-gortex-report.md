# Spike 10: чи допомагає Gortex орієнтуватися в upstream CatBoost

Дата: 2026-12-01. Рішення ухвалив власник продукту (2026-12-01): Gortex не використовувати, рядок `Decision:` у Notes епіка. Нижче рекомендація spike, яка була його підставою.

## Висновок і рекомендація

**Коротко: Gortex не потрібен як основа роботи; його можна брати лише для названих задач.** Він не дав кращої точності, ніж звичайний `grep`, а коштував більше часу й токенів.

### Що показали вимірювання

6 питань по upstream, кожне три способи: Gortex з `compile_commands.json`, Gortex без нього, звичайний пошук (`grep` і читання файлів).

| | Gortex з compdb | Gortex без compdb | Звичайний пошук |
|---|---|---|---|
| Правильних відповідей | 6 з 6 | 6 з 6 | 6 з 6 |
| Токени (сума) | 308 142 | 313 676 | 259 645 |
| Час (сума) | 270 с | 272 с | 105 с |

- **Точність однакова.** Gortex не знайшов жодного зв'язку, якого не знайшов пошук.
- **Gortex дорожчий:** приблизно 1.2x токенів і 2-8x часу. Час змішаний з навантаженням 15 одночасних сесій, тож його не варто брати як точне число.
- **Вхід у роботу дорогий:** індекс будується близько 17 хв і займає до 9.6 ГБ за `memory.peak` контейнера. Це з кешем сторінок. Реальний RSS демона 0.5-1.7 ГБ.
- **`compile_commands.json` нічого не дав.** У образі немає `clangd`, тому граф в обох індексах однаковий (2 203 876 ребер).

### Чому він не годиться для інвентаризації й повноти

- Граф будується розбором коду без розкриття макросів. Тести upstream це `Y_UNIT_TEST*` (58 729 вузлів `macro`), а відсутність ребра не означає відсутності зв'язку. Тому граф не доводить повноти реєстрів.
- У сесіях знайдено слабкі місця: `find_implementations` порожній для успадкування C++ структур, `search_text` обрізає видачу приблизно на 160 збігів, `read_file` ігнорує діапазон рядків, виклик `TApproxDefs::CalcLeafValues` у шаблоні (`master.cpp:717`) не пов'язаний з визначенням.
- Перелік тестів (Q1) вирішується однією командою `grep` за ~16 с.

### Що це означає для stories

- **Story 7 (інвентаризація тестів):** основа лишається `grep`/`find` по `/opt/catboost-reference/src`. Якщо власник все ж погодить Gortex, то лише як необов'язкове джерело кандидатів, не як гейт і не як доказ повноти.
- **Порт з S1:** для трасування викликів Gortex прийнятний як довідник. Кожен висновок про дискретну поведінку перевіряється за кодом, бо на шаблонних і макросних викликах він мовчить.
- **AD-18:** індекс над C++ upstream правило не порушує. Підключати Gortex до C# `src/` не можна: тестова сесія отримала б графовий доступ до реалізації. Індексувати слід лише копію upstream в окремому контейнері, як у цьому spike.
- **Ліцензія:** Apache-2.0. Рішення епіка дозволяє її для інструментів збірки й тестів. У `src/` це не залежність.

### Що слід пам'ятати про обмеження

Питання здебільшого лексичні, тому вони не перевіряють сильну сторону графа, наприклад «що зламається, якщо змінити сигнатуру». Правильні відповіді складав той самий агент через `grep`, що зсуває оцінку на користь `grep`. Токени дані лише сумою, без поділу на вхідні й вихідні. Повний список у розділі «Обмеження дослідження».

**Рішення власника продукту:** Gortex не використовувати (`Decision:` у Notes епіка, 2026-12-01).

## Налаштування

| Що | Значення |
|---|---|
| Gortex | `v0.64.12+824fbf792`, `gortex_linux_amd64.tar.gz` |
| SHA-256 | `ad9180abfe0a72d7d89327ec8ab62a6718c18f11ab4a9933361218aa44264d89` (`sha256sum -c checksums.txt --ignore-missing`: OK) |
| Підпис | `cosign` недоступний, `.sig`/`.pem` не перевірені (лише SHA-256 з `checksums.txt` того ж релізу) |
| Образ еталона | `catboost-reference:v1.2.10`, `sha256:4b91b72937c7964ce199a85daef82c382b60ce1342b5135a7824a6cb341245f9` (= `image.published_digest` у `reference/reference.lock`) |
| Код | `/opt/catboost-reference/src` (1.3 ГБ) і `build` (484 МБ) з образу, 25 390 файлів |
| compdb | `ninja -t compdb` в одноразовому контейнері без мережі, без запису в `reference/`; 7450 записів, з них 4446 справжніх компіляцій (решта фіктивні цілі, відфільтровано) |

Покриття цілі `catboost` (за compdb): із 765 `.cpp` у `catboost/` скомпільовано 495; із 162 `.cpp` у `ut`-каталогах 116 (тести `libs/*/ut`, `private/libs/*/ut`), CUDA-тести, тести python-package, jvm та spark не покриті (вони є лише в дереві). Із `library/` скомпільовано 453 з 784, з `util/` 201 з 441.

## Вимірювання індексації

| Спосіб | Час `track --wait` | Пік пам'яті (cgroup `memory.peak` контейнера, включно з кешем сторінок) | Вузлів / ребер | Пам'ять у спокої |
|---|---|---|---|---|
| Gortex без compdb | 1051 с | 9.64 ГБ | 370 889 / 2 203 876 | ~0.5 ГБ (демон) |
| Gortex з compdb | 1002 с | 9.19 ГБ | 370 890 / 2 203 876 | ~0.2-0.5 ГБ |

Індексація з compdb нічого не прискорила й не додала (`semantic enrichment providers: 0`, `clangd` відсутній). Peak включає читання 1.3 ГБ джерел і `sqlite` WAL; реальний RSS демона по `gortex status` зазвичай 0.5-1.7 ГБ.

## Питання та результати

Правильні відповіді складено вручну за кодом (`grep` по дереву з образу) і зберігалися окремо від сесій. Токени: загальна кількість з звіту підагента (`subagent_tokens`); розділу на вхідні/вихідні звіт сесії не дає, тож цю частину критерію 1 не виконано (див. «Обмеження»); час це `duration_ms` підагента. Усі сесії свіжі (по одній на питання й спосіб), моделі однакові (sonnet). Пам'ять способів із Gortex: див. таблицю вище, пам'ять сесій не вимірювалась окремо. «cc» = Gortex з compdb, «nocc» = Gortex без, «plain» = звичайний пошук.

## Q1 Перелік тестів upstream для story 7

Питання: каталоги `catboost/` з C++ тестами `Y_UNIT_TEST*` (без cuda, python-package, jvm-packages, spark), кількість файлів. Правильно: 21 каталог, 108 файлів.

| Спосіб | Знайдено | Пропуски | Хибні зв'язки | Токени | Час | Спроб інструментів |
|---|---|---|---|---|---|---|
| cc | 21/108, збіг | 0 | 0 | 59 771 | 129 с | 20 |
| nocc | 21/108, збіг | 0 | 0 | 62 818 | 126 с | 18 |
| plain | 21/108, збіг | 0 | 0 | 41 676 | 16 с | 3 |

Gortex-сесії обходили ліміт видачі `search_text` (~160) обробкою по піддеревах і перевіряли двома способами; `find_files` повертав порожнє.

## Q2 Трасування від `TrainOneIteration` до `CalcStatsAndScores`

Правильно: `TrainOneIteration` (train.cpp:170) -> `GreedyTensorSearch` (greedy_tensor_search.cpp:1899) -> `GreedyTensorSearchOblivious` (:1171) -> `CalcScores` (:869) -> `CalcBestScore` (:634) -> `CalcStatsAndScores` (scoring.cpp:773).

| Спосіб | Знайдено | Пропуски | Хибні зв'язки | Токени | Час |
|---|---|---|---|---|---|
| cc | весь ланцюжок, включно з розгалуженням leafwise | 0 | 0 | 51 169 | 32 с |
| nocc | весь ланцюжок | 0 (сам визнав, що не перевіряв, чим вибирається oblivious-гілка) | 0 | 47 911 | 32 с |
| plain | весь ланцюжок, з поясненням умов гілок (`IsLeafwiseScoringApplicable`) | 0 | 0 | 47 036 | 23 с |

Gortex будує ланцюжок графом викликів `get_callers`; plain читав код і дав більше контексту.

## Q3 Виклики `CalcLeafValues`

Правильно: 3 місця виклику: `train.cpp:149` -> `leafwise_approx_calcer.cpp:311`; `train.cpp:323` -> `approx_calcer.cpp:1074`; `distributed/master.cpp:717` -> статичні `TSetApproxes*Defs::CalcLeafValues` (`master.cpp:805`, `827`).

| Спосіб | Знайдено | Пропуски | Хибні зв'язки | Токени | Час |
|---|---|---|---|---|---|
| cc | 3/3, усі розв'язані правильно; для `master.cpp:717` явно зазначив, що Gortex ребро не побудував | 0 | 0 | 51 812 | 30 с |
| nocc | 3/3; перегрузку зіставив за аргументами, не за графом («Gortex не розв'язує перевантаження») | 0 | 0 | 53 447 | 37 с |
| plain | 3/3, плюс інстанціації `MapSetApproxes<>` | 0 | 0 | 46 284 | 25 с |

Gortex розв'язав перевантаження `CalcLeafValues` між двома файлами (ребра AST-resolved у cc), але шаблонний виклик не зв'язав.

## Q4 Нащадки `TAdditiveMultiTargetMetric`

Правильно: 4 класи (`TSurvivalAftMetric` :375, `TMultiRMSEMetric` :448, `TMultiRMSEWithMissingValues` :519, `TMultiCrossEntropyMetric` :6224), база :99, транзитивних немає.

| Спосіб | Знайдено | Пропуски | Хибні зв'язки | Токени | Час |
|---|---|---|---|---|---|
| cc | 4/4 | 0 | 0 | 50 364 | 27 с |
| nocc | 4/4 | 0 | 0 | 51 791 | 28 с |
| plain | 4/4 | 0 | 0 | 40 726 | 16 с |

`find_implementations` повернув порожньо в обох Gortex-сесіях, відповідь отримана через `find_usages` (ребра `inherit`) і `search_text`.

## Q5 Файли `catboost/libs/data` з `TRestorableFastRng64`

Правильно: 8 файлів (`objects_grouping.{h,cpp}`, `quantization.{h,cpp}`, `load_and_quantize_data.cpp`, `ut/objects_grouping_ut.cpp`, `ut/quantization_ut.cpp`, `ut/target_ut.cpp`).

| Спосіб | Знайдено | Пропуски | Хибні зв'язки | Токени | Час |
|---|---|---|---|---|---|
| cc | 8/8; номери рядків для 5 файлів не перевірені | 0 | 0 | 44 879 | 22 с |
| nocc | 8/8 з числом збігів на файл | 0 | 0 | 44 250 | 16 с |
| plain | 8/8 з рядками; у вступі сказано «Seven», далі «eight», підсумок правильний | 0 | 0 (внутрішня суперечність у тексті) | 41 120 | 11 с |

У nocc зазначено, що фільтр шляху `search_text` не спрацював і відповідь отримана фільтрацією видачі на 136 збігів.

## Q6 Місця `ELossFunction::Quantile` у `case` або `==`

Правильно: 12 місць у 6 файлах (8 `case`: metric.cpp:1079, 6369, 6630; optimal_const_for_loss.h:196; target_classifier.cpp:65; tensor_search_helpers.cpp:179; ders_helpers.cpp:84; catboost_options.cpp:116; 4 `==`: metric.cpp:1105, 1108, 1153, 7054).

| Спосіб | Знайдено | Пропуски | Хибні зв'язки | Токени | Час |
|---|---|---|---|---|---|
| cc | 12/12 | 0 | 0 | 50 147 | 29 с |
| nocc | 12/12 | 0 | 0 | 53 459 | 33 с |
| plain | 12/12 | 0 | 0 | 42 803 | 15 с |

## Підсумок по способах

| Спосіб | Правильних відповідей | Токени (сума по 6) | Час (сума по 6) |
|---|---|---|---|
| cc | 6/6 | 308 142 | 270 с |
| nocc | 6/6 | 313 676 | 272 с |
| plain | 6/6 (одна суперечність у тексті Q5) | 259 645 | 105 с |

(Суми: cc 59 771 + 51 169 + 51 812 + 50 364 + 44 879 + 50 147; nocc 62 818 + 47 911 + 53 447 + 51 791 + 44 250 + 53 459; plain 41 676 + 47 036 + 46 284 + 40 726 + 41 120 + 42 803; час за `duration_ms`.)

## Обмеження дослідження

- Питання здебільшого лексичні й добре розв'язуються `grep`; 6 питань не розрізняють Gortex і пошук за точністю. Граф міг би виграти на питаннях типу «що зламається, якщо змінити сигнатуру», які тут не ставились.
- Правильні відповіді складав той самий агент (через `grep`), що налаштовував сесії; це зміщує оцінку на користь plain. Сесії відповідачів не мали доступу до файлу відповідей (його зашифровано, ключ поза scratchpad), але повного механічного ізоляційного бар'єра не було: заборона читати чужі каталоги задана текстом промпта, не пісочницею.
- Токени дані лише сумарно (немає розділу на вхідні й вихідні), час змішаний з навантаженням 15 сесій, що йшли одночасно.
- Пам'ять вимірювалась на рівні контейнера (cgroup), для окремих запитів не вимірювалась.
- `compile_commands.json` дав порожній ефект через відсутність `clangd` в образі; з `clangd` результат міг би відрізнятись, але його встановлення потребує мережі й виходить за межі spike.
- Підпис релізу (`cosign`) не перевірено.

## Команди повтору

Усі робочі файли в scratchpad (не в репозиторії); `$W` це довільний порожній каталог поза репозиторієм.

```bash
IMG=catboost-reference:v1.2.10   # sha256:4b91b72937c7964ce199a85daef82c382b60ce1342b5135a7824a6cb341245f9
mkdir -p $W/gortex $W/src $W/build && cd $W/gortex
gh release download v0.64.12 -R zzet/gortex -p gortex_linux_amd64.tar.gz -p checksums.txt
sha256sum -c checksums.txt --ignore-missing && mkdir bin && tar -xzf gortex_linux_amd64.tar.gz -C bin
docker run --rm --network none $IMG tar -C /opt/catboost-reference/src   -cf - . | tar -C $W/src   -xf -
docker run --rm --network none $IMG tar -C /opt/catboost-reference/build -cf - . | tar -C $W/build -xf -
# compdb (stdout only; the image is not modified):
docker run --rm --network none $IMG bash -c 'cd /opt/catboost-reference/build && ninja -t compdb' > $W/cc.json
# keep only real compile entries (non-empty command, .c/.cc/.cpp file) and put the result at the root of a copy of src:
python3 -I -c "import json,sys;d=json.load(open(sys.argv[1]));json.dump([e for e in d if (e.get('command') or e.get('arguments')) and e['file'].endswith(('.c','.cc','.cpp'))],open(sys.argv[2],'w'))" $W/cc.json $W/cc.filtered.json
cp -r $W/src $W/src-cc && cp $W/cc.filtered.json $W/src-cc/compile_commands.json
# offline container, no project, no ~/.claude (src-cc or src):
docker run -d --name gx --network none --user 1000:1000 -e HOME=/tmp/home -e DO_NOT_TRACK=1 \
  --tmpfs /tmp:exec,size=8g \
  -v $W/src-cc:/opt/catboost-reference/src:ro -v $W/build:/opt/catboost-reference/build:ro \
  -v $W/gortex/bin/gortex:/usr/local/bin/gortex:ro \
  --entrypoint /opt/catboost-reference/entrypoint.sh $IMG \
  bash -c 'mkdir -p /tmp/home && exec gortex daemon start --tools full'
docker exec gx gortex track /opt/catboost-reference/src --name catboost --wait --wait-timeout 60m
docker exec gx cat /sys/fs/cgroup/memory.peak
docker exec -w /opt/catboost-reference/src gx gortex query callers CalcLeafValues
```

`gortex init` і `gortex install` не виконувались; на хості нічого не встановлювалось (`~/.gortex` відсутній).

## Докази незачепленості

- `git status --short` до й після: однаковий, лише новий файл плану (`_bmad-output/epic-s0-reference-and-gates/tickets/spike-gortex-upstream-catboost-plan.md`) і цей звіт.
- Контейнери `--network none`, змонтовані лише копії коду (`:ro`), бінарний файл Gortex і `build` (`:ro`); репозиторій проєкту й `~/.claude` не монтувались; змінних облікових даних немає.
- `~/.claude`: хеш списку файлів (без `projects/` цього проєкту, історії й сесій) до й після відрізняється, але змінились лише файли самого Claude Code, що працює на хості (`.last-update-result.json`, `backups/.claude.json.backup.*`, кеш каталогу моделей, синхронізація плагінів/skills); Gortex на хості не запускався і контейнери не мали доступу до `~/.claude`. Строгий хеш «до = після» як у плані підтвердити неможливо через живу сесію Claude Code; це зазначено як відхилення від критерію 3.
- `Decision:` у Notes епіка цей spike не додавав: `git status` не показує змін у файлі епіка. Рядки про spike 10 (95-97 у файлі епіка) існували до роботи.
