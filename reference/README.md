# Еталон CatBoost

Збірка CLI CatBoost `v1.2.10` з коміту `b1bd2a6d77219e82a1acfcedfccb8e6f6c1ee084` у контейнері Linux x64 (AD-4). Це єдине джерело очікуваних значень (AD-10). Production-код у `src/` від нього не залежить.

## Що в образі

| Шлях | Вміст |
|---|---|
| `/opt/catboost-reference/src` | upstream-код із `.git` та `LICENSE` |
| `/opt/catboost-reference/build` | дерево збірки CMake та Ninja |
| `/opt/catboost-reference/conan2` | залежності Conan |
| `/usr/local/bin/catboost` | зібраний CLI |

- База: `ubuntu:24.04` за digest, пакети apt зі snapshot Ubuntu, clang 18 з репозиторію Ubuntu, Conan закріпленої версії, ревізії залежностей у `conan.lock`.
- Лише CPU (`HAVE_CUDA=no`, AD-2).
- SIMD: базово SSE4.2, гілки AVX2 та FMA upstream вибирає під час виконання. Образ не запускається на хості без `avx2` і `fma`, тому на всіх хостах виконується одна гілка коду.
- Потоки: 1 (`CATBOOST_REFERENCE_THREADS=1`). CLI завжди отримує `-T`; опис тест-кейсу може задати інше значення.
- Upstream-код і алгоритми не змінюються.

### Відмінності від release CI upstream

Release CI upstream збирає Linux-бінарник на manylinux2014 (glibc 2.17) і публікує збірку з CUDA. Еталон збирається на `ubuntu:24.04` (glibc 2.39) з clang 18 із репозиторію Ubuntu і без CUDA; CI-образ upstream не використовується. Прапорці CMake ті самі, що передає `build/build_native.py` для цілі `catboost` без CUDA, toolchain `ci/toolchains/clangs.toolchain`. Профіль Conan відповідає upstream `manylinux2014.x86_64.profile` без налаштувань `os.libc`.

## Вимоги

Linux x64 (WSL2 Ubuntu 24.04), Docker з buildx, bash, python3, curl, мережа (GitHub, snapshot.ubuntu.com, PyPI, ConanCenter та джерела залежностей), процесор з AVX2 і FMA.

## Команди

Усі команди запускаються з кореня репозиторію.

| Команда | Дія |
|---|---|
| `reference/build.sh` | будує образ `catboost-reference:v1.2.10` і записує `reference.lock` |
| `reference/build.sh --no-cache` | те саме з порожнім кешем; записує час повної збірки |
| `reference/build.sh --jobs <n>` | кількість паралельних компіляцій (за замовчуванням `nproc`, не більше 8) |
| `reference/build.sh --ref <git-ref>` | бере інший ref; коміт, відмінний від зафіксованого, ламає збірку до компіляції |
| `reference/verify.sh` | звіряє `reference.lock` з описом образу та версією бінарника; `--image <ref>` перевіряє інший образ |
| `reference/compare.sh` | звіряє збірку з офіційним CLI релізу, пише `compare/report.md` і результат у lock |
| `python3 -m unittest discover reference/compare` | тести самої звірки |

Запуск еталона:

```bash
docker run --rm catboost-reference:v1.2.10 catboost --version
docker run --rm --volume "$PWD:/work" catboost-reference:v1.2.10 catboost fit ... -T 1
```

## Як отримати та інструментувати upstream

Код на зафіксованому коміті вже є в образі. Скопіювати його на хост (у порожній каталог поза репозиторієм):

```bash
mkdir -p ~/catboost-upstream
docker run --rm catboost-reference:v1.2.10 tar -C /opt/catboost-reference/src -cf - . | tar -C ~/catboost-upstream -xf -
```

Без образу той самий код дає `git`:

```bash
git init ~/catboost-upstream
git -C ~/catboost-upstream fetch --depth 1 https://github.com/catboost/catboost.git b1bd2a6d77219e82a1acfcedfccb8e6f6c1ee084
git -C ~/catboost-upstream checkout --detach FETCH_HEAD
```

Інкрементальна дозбірка йде поверх образу: похідний Dockerfile (`FROM catboost-reference:v1.2.10`) або контейнер, у якому після змін виконується

```bash
ninja -C /opt/catboost-reference/build catboost
```

Зміна C++ файлів дозбирується без мережі. Зміна CMake-файлів повторно запускає CMake і `conan install`, а Conan тоді потребує доступу до ConanCenter.

## Звірка з релізом

`compare.sh` завантажує `catboost-linux-x86_64-1.2.10` (перевіряє SHA-256 з `compare/cases.json`) у `~/.cache/catboost-reference`, обома бінарниками в контейнері еталона навчає моделі на наборах з `catboost/pytest/data` та порівнює моделі JSON і прогнози `calc`. Реліз upstream для Linux є збіркою з CUDA і запускається з `--task-type CPU`.

Це разова перевірка збірки (C++ проти C++), а не conformance C#: єдина реалізація порівняння AD-22 буде в `tests/CatBoost.Conformance`. Тут застосовується лише відносний допуск `1e-9` без `atol`.

Коди виходу: 0 збіг, 1 розбіжність, 2 звірку не вдалося виконати. За будь-якої розбіжності публікація не виконується, а допуск, параметри й набори не змінюються без рішення власника продукту.

## `reference.lock`

Файл пишуть скрипти. Єдине значення, яке агент записує вручну, це `image.published_digest` (digest, переданий власником продукту після публікації).

- `image`: репозиторій, тег, image ID, розмір (`size_bytes` з `docker image inspect`, `unpacked_bytes` з `du` всередині образу), час збірки з порожнім кешем, digest опублікованого образу.
- `description`: те, що образ повідомляє про себе (`/opt/catboost-reference/describe.sh`): tag, SHA, конфігурація, компілятор, залежності, платформа, digest бази, backends, SIMD, потоки, пік пам'яті й час кроків збірки.
- `release_comparison`: SHA-256 асета релізу та результат звірки.

Нова збірка з іншим image ID скидає `release_comparison`. Якщо в lock уже записаний `image.published_digest`, `build.sh` не переписує файл і повідомляє про це; щоб записати нову збірку, `reference.lock` видаляють.

## Публікація (лише власник продукту, Windows)

Образ публікується в `ghcr.io/alexanderv/catboost-reference`. Токен із `write:packages` у WSL не вводиться й не зберігається. Образи Docker Desktop спільні для WSL і Windows, тому перебудовувати нічого не треба.

1. Взяти гілку з `reference.lock` у Windows-клон.
2. У Git Bash: `docker login ghcr.io`.
3. `reference/publish.sh --dry-run`, потім `reference/publish.sh`. Скрипт відмовляє, якщо локальний image ID не збігається з lock або звірка з релізом не пройдена.
4. Зробити пакет публічним у налаштуваннях GitHub.
5. Передати агенту рядок `published digest: …`; агент записує його в `image.published_digest`.
6. `docker logout ghcr.io`.

Опублікований образ береться за digest:

```bash
docker pull ghcr.io/alexanderv/catboost-reference@sha256:<digest із lock>
reference/verify.sh --image ghcr.io/alexanderv/catboost-reference@sha256:<digest із lock>
```

Побітово однакового образу повторна збірка не дає (у бінарнику є дата збірки), тому CI бере опублікований образ за digest.

## Пам'ять і час

**Чи вистачає 16 ГБ для збірки: так.** Збірка з порожнім кешем (`reference/build.sh --no-cache`, 8 паралельних компіляцій) на машині з 8 CPU, 15,4 ГіБ пам'яті та 4 ГіБ swap (Docker Desktop, WSL2):

| Крок | Час | Пік пам'яті cgroup (з page cache) | Пік anon (вибірка) | Swap | OOM |
|---|---|---|---|---|---|
| configure (разом із залежностями Conan) | 78 с | 0,74 ГБ | 0,29 ГБ | 0 | 0 |
| compile (`ninja catboost`) | 1006 с | 3,96 ГБ | 3,55 ГБ | 4,9 МБ | 0 |

Уся `docker build` тривала 1318 с (близько 22 хв; базовий образ уже був завантажений). Образ займає 3,9 ГБ диска (стиснений вміст 1,1 ГБ). Вимір стосується лише CLI без CUDA, а не інших компонентів upstream.

Метод: `image/measure.sh` у cgroup v2 кроку збірки читає `memory.peak` (максимум, який фіксує ядро) і щосекунди бере `anon` з `memory.stat` та `memory.swap.current`. Актуальні значення лежать у `reference.lock`.

## Оновлення закріплених входів

Зміни в `reference/` погоджує власник продукту (AD-17).

- Пакети apt: `REFERENCE_APT_SNAPSHOT` у `Dockerfile`.
- Conan: `REFERENCE_CONAN_VERSION`.
- Ревізії залежностей: `conan.lock`, створений `conan lock create` на коді зафіксованого коміту:

```bash
docker build --target source --tag catboost-reference-source reference
docker run --rm --volume "$PWD/reference:/reference" catboost-reference-source \
    conan lock create /opt/catboost-reference/src \
        --profile:host=/reference/conan.profile --profile:build=/reference/conan.profile \
        --build=missing --lockfile-out=/reference/conan.lock
```

## Ліцензії

Upstream CatBoost поширюється під Apache-2.0; його `LICENSE` лишається в образі разом із кодом. Залежності збірки визначає upstream `conanfile.py`; Conan (MIT) є лише інструментом збірки. Пакети Ubuntu та ConanCenter в образі зберігають власні ліцензії.
