<!-- bmad:context -->
<!-- Verified 2026-11-30 against 26807db. Managed by bmad-project-context; edits inside this block are replaced on refresh. Keep anything you want preserved outside the markers. -->

## CatBoost.NET

Повний порт CatBoost на C# (`net10.0`), не обгортка. Еталон поведінки, чисел і швидкості: upstream C++ `v1.2.10` (`b1bd2a6d77219e82a1acfcedfccb8e6f6c1ee084`). У `src/` поки порожній каркас без алгоритмів і публічного API. Вимоги: `docs/CatBoost_DotNet_Technical_Specification.md`. Рішення AD-1…AD-22, за якими пишеться код: `_bmad-output/arch-spine-catboost-net/arch-spine-catboost-net.md`. Бібліотеку використовуватиме Seqeron (`D:/Prototype/Bio/Seqeron`, у WSL `/mnt/d/Prototype/Bio/Seqeron`).

## Політика

- Роботу веди в окремій гілці: коміть, пуш і відкривай MR (pull request) у `master`. MR мерджить лише власник продукту; прямих комітів і push у `master` не роби.
- Повідомлення комітів, назви й описи MR пиши англійською і лише про саму зміну: без `Co-Authored-By`, згадок про Claude чи Anthropic, підписів і службових рядків.
- Production-код не залежить від native CatBoost (P/Invoke, C++ CLI, Python, сервіс); C++ еталон живе тільки в `reference/` та benchmark-контурі.
- Очікувані значення дає лише еталон. Golden fixtures створює reference runner, не C#-код і не ручне редагування.
- Не послаблюй перевірки заради зеленого CI: без `[Ignore]`, `[Explicit]`, `Assert.Ignore`, `Assert.Inconclusive`, `Assume`, фільтрів тестів, нових `NoWarn` чи `#pragma warning disable`, ширших допусків і зміни seed. Хибний тест оформлюй як знахідку.
- Без погодження власника не змінюй і не видаляй наявні fixtures, тести чужої story, `reference/`, реєстр винятків, пороги, конфігурацію збірки й аналізаторів та самі гейти (AD-17).
- Seqeron лише читай.
- Зберігай upstream copyright і NOTICE (Apache-2.0); нову залежність додавай тільки з перевіреною ліцензією.

## Де що

- Нові каталоги створюй за розділом «Structural seed» хребта: `reference/`, `src/`, `tests/`, `benchmarks/`, `registry/`.
- Проєктуєш публічний API чи пакети? Спершу перевір у Seqeron, як бібліотеку там підключатимуть (`net10.0`, warnings as errors).
- Пишеш TestSpec або тести? Зразок дисципліни: у Seqeron `docs/templates/testspec-template.md` і `docs/checklists/`. Очікувані значення бери з еталона, а не з літератури, як там.

## Запуск і перевірка

- .NET SDK 10.0.404 без roll-forward (`global.json`; у WSL `~/.dotnet/dotnet`). Build: `dotnet build CatBoost.sln` (будь-яке попередження є помилкою). Test: `dotnet test CatBoost.sln`.
- Гейти (контракт у `tests/Gates/README.md`): один раз `npm ci --prefix tests/Gates`; дублікати `python3 tests/Gates/check_duplicates.py`; ліцензії `dotnet restore CatBoost.sln && python3 tests/Gates/check_licenses.py`; самотести гейтів на навмисних порушеннях `python3 -m unittest discover tests/Gates`; повнота реєстру тестів upstream `python3 tests/Gates/check_upstream_tests.py` (потрібен образ еталона), реєстр перегенеровує `python3 registry/inventory_upstream_tests.py`; формат у `registry/README.md`, Gortex для цього не використовується (spike 10).
- Реєстр можливостей upstream: `registry/upstream-features.json` і виключення `registry/feature-exclusions.json`; повнота `python3 tests/Gates/check_upstream_features.py` (потрібен образ еталона), реєстр перегенеровує `python3 registry/inventory_upstream_features.py`; формат у `registry/README.md`.
- Новий пакет: версія лише в `Directory.Packages.props`, закоміть оновлені `packages.lock.json` і додай запис у `registry/licenses.json`.
- Шаблон TestSpec: `tests/TestSpecs/_template.md`; схема ID `AREA-NAME-NNN` і реєстри знахідок, обмежень та винятків: `registry/README.md`.
- CI (`.github/workflows/ci.yml`) на кожному MR у `master`: `build-test (linux-x64)` і `build-test (windows-x64)` (restore з `--locked-mode`, build, test), `gates (linux-x64)` (гейти, їх самотести, Python-тести `reference/`). Нове попередження NuGet audit робить CI червоним навіть без змін: онови пакет, а послаблення погоджує власник.
- Conformance (C# проти еталона за AD-22): `dotnet run --project tests/CatBoost.Conformance -- [--results <каталог>] [--out <каталог>] [<case>…]`. Без аргументів порівнює копії всіх fixtures (S0), звіти пише в `artifacts/conformance/<case>/`. Коди виходу: 0 збіг, 1 розбіжність, 2 запуск неможливий. Формат результатів, звіту та класифікація полів у `tests/CatBoost.Conformance/README.md`; порівняння з допуском реалізуй лише там.
- Еталон (деталі в `reference/README.md`): `reference/build.sh` збирає образ `catboost-reference:v1.2.10` (з порожнім кешем близько 22 хв), `reference/verify.sh` звіряє його з `reference/reference.lock`, `reference/compare.sh` звіряє з CLI релізу, тести звірки: `python3 -m unittest discover reference/compare`. `reference.lock` і `compare/report.md` пишуть скрипти; вручну агент записує лише `image.published_digest` та `instrumented.instrumented_published_digest`.
- Reference runner: `reference/run.sh [<опис.json>...]` (без аргументів усі з `reference/cases/`) двічі виконує описи еталоном і пише golden fixtures у `tests/TestData/`; `reference/run.sh --image <ref>` лише порівнює іншу збірку з закоміченими. Тести runner: `python3 -m unittest discover reference/runner`. Формати опису та маніфесту в `reference/README.md`.
- Дамп ітерацій: `reference/build-instrumented.sh` збирає `catboost-reference-instrumented:v1.2.10` (еталон плюс `reference/instrumented/upstream.patch`, без мережі), `reference/verify.sh --instrumented` його звіряє; `reference/run.sh` дампить описи з `"dump": true`, `reference/run.sh --dump <каталог поза репозиторієм> [<опис.json>...]` будь-які інші. Формат дампа та покроковий режим у `reference/README.md`.
- Upstream-код на зафіксованому коміті лежить в образі: `/opt/catboost-reference/src` (дерево збірки поряд у `build`). Копія на хост, у порожній каталог поза репозиторієм: `docker run --rm catboost-reference:v1.2.10 tar -C /opt/catboost-reference/src -cf - . | tar -C <каталог> -xf -`.
- Пам'яті 16 ГБ для збірки еталона вистачає (пік близько 4 ГБ при 8 компіляціях).
- Образ у `ghcr.io` публікує лише власник продукту з Windows (`reference/publish.sh`); `docker login` не виконуй.
- Працюй у Linux (WSL2). Golden fixtures створюються лише в контейнері еталона Linux x64; Windows x64 є платформою перевірки.
- `bmad-loop` у Windows не оновлюй і не перемикай: збірка з `main` на закріпленому коміті ставиться тільки у WSL, з S1.

## Відмінності від звичних практик

- Коментарі, XML-документацію, повідомлення винятків і TestSpec пиши англійською; спілкування та проєктні документи українською.
- Код за SOLID, .NET Design Guidelines і рекомендованими практиками C#. Дублювання в `src/` заборонене: спільна поведінка має одну реалізацію (AD-3).
- Відтворюй еталон разом із його помилками; наближення замість upstream-алгоритму не допускається.
- Випадковість бери з генераторів `Core`, портованих з upstream, а не з `System.Random`.
- Де порядок впливає на дискретний результат, використовуй порти контейнерів із `Core`, а не `Dictionary`, `Array.Sort` чи LINQ-сортування (AD-19).
- У теці епіка файли, крім тікетів і планів, не називай `story-*`, `spike-*` чи `bug-*.md`: `tickets.py` вважає їх тікетами старого формату й перестає читати дерево.

## Тести

- Тести пиши й коміть до реалізації, в окремій сесії, яка не читає C# реалізацію; вони мають падати. Сесія реалізації не змінює тести, TestSpec і fixtures своєї story (AD-18). Виняток: на Python-тести в `reference/` це не поширюється (рішення епіка S0, 2026-12-01).
- Кожен тест виводиться з `tests/TestSpecs/{AREA-NAME-NNN}.md`, а той посилається на вимогу постановки або upstream-код чи тест.
- У `tests/CatBoost.Tests` одна техніка на каталог: `Unit/<Area>`, `Properties`, `Metamorphic`, `Algebraic`, `Combinatorial`, `Fuzzing`, `Snapshots`, `Architecture`. Порівняння з еталоном лише в `tests/CatBoost.Conformance`, заміри швидкості лише в `benchmarks/`. Не змішуй техніки в одному файлі.
- Unit-тести: один канонічний файл `{Class}_{Method}_Tests.cs`, методи `Method_Scenario_ExpectedResult`, Arrange-Act-Assert, file-scoped namespace за каталогом.
- Перед новим тестом знайди наявні; дублів не створюй.
- Мутаційне тестування (Stryker.NET) обов'язкове. Вижилий мутант означає слабкий або відсутній тест: посиль чи додай тест у канонічному файлі методу. Окремого каталогу `Mutation/` не створюй.
- Unit-тест перевіряє точне очікуване значення. «Не впало», not-null, лише діапазон або тавтологія не приймаються.
- Власних допусків у тестах немає; порівняння з допуском реалізоване тільки в Conformance (AD-22).
<!-- /bmad:context -->
