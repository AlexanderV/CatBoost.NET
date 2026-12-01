---
title: 'The runner dumps every training iteration'
type: feature
ticket: '3'
created: '2026-12-01'
status: built
baseline_revision: '245b1f8cec0c738800a09274bfab83558fdce178'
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

**Problem:** Runner дає лише кінцеву модель і прогнози. Без стану кожної ітерації та оцінок кандидатів S1 не зможе порівнювати покроково (AD-22), а story 6 не знає формату дампа.

**Approach:** Окремий похідний образ еталона з невеликим патчем upstream, увімкнений лише змінними середовища, вивантажує стан кожної ітерації та всіх кандидатів на спліт і має режим перевірки, який приймає дамп ітерації k як початковий стан. Runner пише дампи поряд з golden fixtures.

## Boundaries & Constraints

**Always:** дамп лише читає стан: без нових викликів RNG, без зміни порядку обчислень; без змінних середовища інструментований бінарник поводиться як еталон; дерева, листки й прогнози інструментованих запусків побайтово тотожні неінструментованим; два запуски дають тотожні дампи; числа записані без втрати точності (NaN/Inf за видом); патч не чіпає CMake; образ `catboost-reference:v1.2.10` та наявні `model.json`, `predictions.tsv`, `leaf_indexes.tsv`, `error.json` не змінюються.

**Рішення власника продукту (2026-12-01):** у git комітяться дампи лише кількох малих випадків, доданих для цього (числові та категоріальні/CTR ознаки, мало borders, разом до кількох МБ); наявні п'ять випадків дампляться на вимогу без коміту.

**Never:** C#-код, `src/`, порівняння з C# і допуски (story 6); CI та гейти (story 9); тестова точка входу C#-рушія та native adapters (S1); несиметричні дерева, GPU, distributed; ручне редагування fixtures; `docker login` чи публікація образу агентом.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Дамп | Опис з дампом, N ітерацій | Стан кожної з N ітерацій і кожен вибір спліту, exit 0 | Немає |
| Неповний дамп | Записів ітерацій менше N або обраний спліт не позначений | Fixtures не записані | exit 1, випадок та ітерація |
| Інструментування змінило результат | Модель чи прогнози різняться | Fixtures не записані | exit 1, файл і перша відмінність |
| Чужий образ | Image ID інструментованого не той, що в lock | Запуск не починається | exit 2, expected і actual |
| Покроковий режим | Стан після ітерації k, k = 1…N−1 | Запис ітерації k+1 тотожний наскрізному | exit 1, k і перша відмінність |
| Поганий стан | Файл стану пошкоджений чи не пасує параметрам | Навчання не починається | Помилка еталона, ніколи не тихе навчання з нуля |

</frozen-after-approval>

## Code Map

Upstream (у `/opt/catboost-reference/src`, шляхи від `catboost/`; копія: `reference/README.md`):

- `libs/train_lib/train_model.cpp` -- цикл `Train()` ~420-502; точка дампа ітерації після `TimeHistory` ~499; вихід для виродженого розв'язку ~440-450 її минає; `TryLoadProgress` ~393-411 (поряд подання стану)
- `private/libs/algo/learn_context.{h,cpp}` -- `TLearnProgress`: `Folds[].BodyTailArr[].Approx`, `AveragingFold`, `AvrgApprox`, `TestApprox`, `Rand`, `TreeStruct` (розмір = номер ітерації), `LeafValues` (MVS читає останнє дерево), `UsedCtrSplits`, `UsedFeatures*`, `ModelShrinkHistory`, `StartingApprox`; перестановки фолдів будуються з seed
- `libs/helpers/restorable_rng.h` -- стан `TRestorableFastRng64`: `Seed1, Seed2, Seq1, Seq2, CallCount`; відновлення через `Advance`
- `private/libs/algo/greedy_tensor_search.cpp` -- `GreedyTensorSearchOblivious` ~1171; `CalcBestScore` ~634; `SelectBestCandidate` ~934 (другий випадковий розіграш з головного RNG ~952, ваги, gain); `scoreStDev` ~1186; видалення зайвого спліту ~1263-1273
- `private/libs/algo/tensor_search_helpers.cpp` -- `SetBestScore` ~716-740 (повні оцінки бінів існують лише тут; перший розіграш з локального RNG); `TCandidateInfo::GetSplit` ~40-127 (бін → ознака й border: float, one-hot, CTR, pack, bundle, group)
- `private/libs/algo/split.cpp` ~21-84 -- значення border, one-hot, CTR
- Факти: CPU за замовчуванням `Plain`; Logloss і YetiRank тримають у fold approx `exp(approx)`; YetiRank оцінюється поточково; категоріальний член bundle з одним значенням має необчислений слот (дампити як є)

Репозиторій:

- `reference/runner/runner.py`, `test_runner.py`, `reference/run.sh` -- перевірка опису, два запуски, `publish`/`check`; перевикористати, один шлях запису
- `reference/build.sh`, `lock.py`, `publish.sh`, `reference.lock` -- `publish.sh` читає lock за назвами ключів по рядку: нові ключі мають бути унікальними (`instrumented_*`)
- `reference/README.md`, `AGENTS.md`

## Tasks & Acceptance

**Execution:**
- [x] `reference/instrumented/upstream.patch` -- дамп ітерації (трасувальна куля: approx і RNG на `higgs-rmse` крізь образ і runner), потім кандидати зі сплітами, потім режим подання стану; нова логіка в окремому header, у наявних файлах лише виклики
- [x] `reference/instrumented/Dockerfile`, `reference/build-instrumented.sh` -- `FROM` еталонний образ, `git apply`, `ninja catboost` без мережі; секція `instrumented` у lock з image ID, SHA-256 бінарника та патча, без переписування решти
- [x] `reference/lock.py`, `reference/publish.sh` -- запис і перевірка секції; публікація інструментованого образу власником
- [x] `reference/runner/runner.py`, `reference/run.sh` -- поле опису `dump`; два інструментовані запуски, звірка з неінструментованими, перевірка повноти, покроковий режим для всіх k; маніфест з інструментованим образом
- [x] `reference/cases/`, `tests/TestData/` -- нові малі випадки з `dump` (числовий і категоріальний/CTR); наявні п'ять без закомічених дампів; fixtures лише командою runner
- [x] `reference/runner/test_runner.py` -- усі рядки матриці із заглушкою CLI
- [x] `reference/README.md`, `AGENTS.md` -- отримання й інструментування upstream, формат дампа, команди
- [x] `reference/reference.lock` -- після публікації власником записати digest інструментованого образу

**Acceptance Criteria:**
- Given опис з N ітераціями, when навчено інструментованим еталоном, then дамп має approx і стан RNG кожної з N ітерацій
- Given той самий запуск, when прочитано дамп, then для кожного вибору спліту є всі оцінені кандидати з ознакою, border і оцінкою, а обраний позначений
- Given той самий опис, when навчено обома збірками (з дампом і без), then дерева та значення тотожні
- Given дамп ітерацій 1…k, when його подано еталону як початковий стан, then ітерація k+1 дає те саме дерево, що наскрізне навчання
- Given новий агент, when читає документацію та `AGENTS.md`, then знаходить, як отримати та інструментувати upstream, формат дампа й команду
- Given образ, опублікований власником, when CI бере його за digest з `reference.lock`, then отримує інструментований еталон

## Implementation Notes

- Патч: заголовок `reference_dump.h` і виклики в `train_model.cpp`, `greedy_tensor_search.cpp`, `tensor_search_helpers.cpp`, `preprocess.cpp` (останній поза Code Map: лише там відомий порядок перемішаного learn, без якого approx не зіставити з об'єктами). У `SelectBestCandidate` два множники отримали імена, щоб записати ті самі значення.
- Стан дампиться явно й для `used_ctr_splits` та `used_features`: upstream додає CTR навіть для спліту, який потім видаляє як зайвий, тож із дерев їх не відновити.
- В upstream немає `rapidjson/document.h`; стан читається `NJson` (строгий парсер для перевірки, `ReadJsonFastTree` для чисел без втрати точності).
- Заголовок файла стану має побайтово збігатися із заголовком поточного запуску, тому `params` (разом із `flat_params`) мають бути тими самими.
- Runner на кожному дампі також подає еталону обрізаний, пошкоджений і чужий стан та вимагає помилку.
- Двоє нових випадків: `higgs-rmse-dump` і `adult-logloss-dump` (CTR, комбінації, видалений зайвий спліт), разом близько 800 КБ.
- Перевірено 2026-12-01: тести runner (53) і compare (21) проходять; `build-instrumented.sh --no-cache`; `run.sh` двічі без змін удруге; `run.sh --image` інструментованим образом без змінних збігається з fixtures; `verify.sh` і `verify.sh --instrumented`; `run.sh --dump` на п'яти наявних випадках і шести разових (Ordered, model shrink, rsm з Bayesian, штрафи ознак, one-hot, Langevin) з покроковим режимом для всіх k.
- Не зроблено: публікація інструментованого образу власником і запис `instrumented_published_digest`; перегляд `upstream.patch` власником.

- Після рев'ю (2026-12-01): інструментований образ перезібрано; повна верифікація, `run.sh --dump` на п'яти наявних випадках та `run.sh --image` пройшли. Шість разових конфігурацій повторено на ньому ж на прохання власника: покроковий режим пройшов для всіх k, дампи побайтово тотожні попереднім.
- Власник продукту опублікував інструментований образ (2026-12-01); digest записано в `reference.lock`, анонімний запит маніфесту та `verify.sh --instrumented` за digest пройшли. Це закриває «Не зроблено: публікація» вище; перегляд `upstream.patch` власником лишається.

## Plan Change Log

## Review Triage Log

- 2026-12-01, quick pass 1. Verdicts: high 0, medium 1, low 4, false 1, maybe-false 0.

| # | Finding | Verdict | Route | Evidence / action |
|---|---|---|---|---|
| 1 | `OnSplitChoice` dereferences a returned candidate with no scored bin | medium | patch | `SelectBestCandidate` starts at `-inf`, so an unscored candidate is returned with `BestBinId == -1`; upstream breaks only after the hook. Now recorded as not chosen. Checked by compilation only, the branch was not reproduced. |
| 2 | `Restore` does not check shrink history length, CTR `target_border_idx` and `border_count`, estimated `bin` | low | rejected | Confirmed by reading; only a hand-edited state reaches it, damaged and foreign states are refused. The fix adds guards. |
| 3 | Sorting by timestamp reorders learn without `learn_shuffle` | false | rejected | With `has_time` the CLI loads the pool as `EObjectsOrder::Ordered` (`train_model.cpp:1233`), so the sort is skipped. The hook first added for it was removed. |
| 4 | `--dump-all` skips the dump preconditions | low | patch | Failed late with `KeyError`. Checked in `_wants_dump`, with a test. |
| 5 | README verifies the published instrumented image without pulling it | low | patch | `verify.sh` starts with `docker image inspect`. `docker pull` added. |
| 6 | The instrumented image is not published | low | rejected | The intent leaves publication to the product owner; the plan task stays open. |

## Design Notes

- **Дамп:** gzip JSON Lines, стискається в контейнері без часу в заголовку. `header` (версія формату, перестановки фолдів, початковий стан); на кожен вибір спліту `split` (iteration, depth, StDev, розподіл, scoreBeforeSplit; на кандидата ознака, border/one-hot/CTR, безшумна оцінка та розіграна, а для найкращого біна ще друга розіграна оцінка, ваги, gain; обраний і видалений спліти); на кожну ітерацію `iteration` (RNG, усі approx, дерево, значення листків). Оцінки пишуться з тих самих змінних, що використовує upstream; `GetInstance` повторно не викликається.
- **Подання стану:** після побудови `LearnProgress` з тих самих параметрів і seed стан замінюється даними дампа. Самих approx і RNG недостатньо: потрібні кількість дерев, листки останнього дерева (MVS) та використані CTR-спліти, усе з записів 1…k того самого дампа. `--iterations` не змінюється, бо від нього залежать defaults. Snapshot upstream відхилено: він не доводить, що дампа достатньо.
- **Перевірка k+1:** порівнюються записи дампа, а не фінальна модель.

## Verification

**Commands:**
- `python3 -m unittest discover reference/runner` -- exit 0
- `python3 -m unittest discover reference/compare` -- exit 0
- `reference/build-instrumented.sh` -- exit 0
- `reference/run.sh` двічі -- exit 0, другий раз без змін у `tests/TestData`
- `reference/verify.sh` -- exit 0

**Manual checks (if no CLI):**
- Понад критерії (високий ризик): власник продукту переглядає `upstream.patch`.
