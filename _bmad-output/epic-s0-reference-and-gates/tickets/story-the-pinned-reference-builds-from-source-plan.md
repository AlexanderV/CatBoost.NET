---
title: 'The pinned reference builds from source'
type: feature
ticket: '1'
created: '2026-11-30'
status: built
baseline_revision: '270040d70b246b043d26670baa2d2a4038393ad9'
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

**Problem:** У репозиторії немає зібраного еталона, тому stories 2, 7 і 9 не мають від чого працювати, а очікувані значення нема звідки брати.

**Approach:** Каталог `reference/` з Dockerfile, який збирає CLI CatBoost з коміту `b1bd2a6d77219e82a1acfcedfccb8e6f6c1ee084`, командами build, verify, compare і publish та з `reference.lock`; збірка звіряється з офіційним бінарником релізу, образ публікується в GitHub Container Registry.

## Boundaries & Constraints

**Always:** SHA перевіряється всередині збірки; базовий образ зафіксований за digest; лише CPU (`HAVE_CUDA=no`, AD-2); в образі лишаються вихідний код з `.git`, `LICENSE` і дерево збірки, щоб stories 2 і 3 дозбирували інкрементально; опис збірки в `reference.lock` походить із самого образу, виміри та результат звірки записують скрипти; AGENTS.md та README каталогу українською, коментарі в скриптах англійською.

**Рішення власника продукту (2026-11-30):**
- База образу: `ubuntu:24.04` за digest, clang-18 з репозиторію Ubuntu; CI-образ upstream не використовується.
- Реєстр: `ghcr.io/alexanderv/catboost-reference`; власник продукту публікує лише з Windows (`reference/publish.sh` у Git Bash). Його токен у WSL не вводиться й не зберігається. Digest власник передає агенту, а агент записує його в `reference.lock`.
- До публікації збірка звіряється з офіційним CPU-прогоном CLI релізу v1.2.10 за AD-22; за будь-якої розбіжності робота зупиняється, і розбіжності показуються власнику.
- Відмінність від release CI фіксується в архітектурному хребті.
- Еталон фіксує 1 потік; опис тест-кейсу (story 2) може це перевизначити.

**Never:** reference runner, fixtures (story 2); дампи та інструментація (story 3); CI і workflows (stories 5, 9); інвентаризація тестів (story 7); `src/`, `tests/`, `registry/`; зміни upstream-коду чи алгоритмів.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Чиста збірка | Чистий клон, Docker, `reference/build.sh` | Образ із CLI; `catboost --version` містить зафіксований SHA | Немає |
| Інший коміт | `reference/build.sh --ref v1.2.9` | Збірка падає до компіляції | Повідомлення з expected і actual SHA |
| Немає VCS-даних | Бінарник повідомляє нульовий хеш | Збірка падає | Повідомлення з expected і actual SHA |
| Звірка з релізом | `reference/compare.sh`, ті самі набори, параметри, seed, `-T 1` | Дерева та прогнози збігаються за AD-22; записаний звіт | exit не 0, перша розбіжність по кожному набору; зупинка до рішення власника, без змін допуску, параметрів чи наборів |
| Чужий образ у publish | Локальний образ не той, що в lock | Push не виконується | Повідомлення з expected і actual image ID |
| Хост без AVX2 або FMA | Запуск образу | Запуск відхиляється | Повідомлення з відсутнім прапорцем |
| Розбіжність lock | Значення `reference.lock` відрізняється від образу | `reference/verify.sh` повертає не 0 | Друкує поле, expected, actual |

</frozen-after-approval>

## Code Map

Upstream (шляхи відносно кореня upstream на зафіксованому SHA):

- `build/build_native.py:578-679` -- прапорці CMake і виклик ninja; `--have-cuda` за замовчуванням False
- `-DCATBOOST_COMPONENTS=app`, ціль `catboost`, результат `catboost/app/catboost`; без цього прапорця вимагаються Java, R, Python-пакет
- `ci/toolchains/clangs.toolchain` -- clang-18, lld; `ci/conan/profiles/manylinux2014.x86_64.profile` -- libstdc++11, cppstd 20
- `cmake/conan_provider.cmake`, `conanfile.py` -- openssl/3.0.15, ragel/6.10, swig/4.0.2, yasm/1.3.0; `--build=missing`; upstream не має lockfile; Conan старіший за 2.9.2 дивиться в заморожений center.conan.io
- `CMakeLists.txt` -- `CATBOOST_MAX_LINK_JOBS` (5); паралельність компіляції через `ninja -j`
- Версія: `--version` друкує git-коміт, не `1.2.10`; без `.git` мовчки нульовий хеш
- SIMD: базово SSE4.2; AVX2/FMA вибираються під час виконання за CPUID (`library/cpp/dot_product`, `library/cpp/fast_exp`, `catboost/libs/helpers/math_utils.cpp`); AVX-512 не знайдено
- Потоки: `-T`; default залежить від CPU та cgroup quota (`util/system/info.cpp`)

Звірка з релізом:

- Асет `catboost-linux-x86_64-1.2.10` релізу `v1.2.10` (287 580 072 байти); GitHub не дає його digest, тому SHA-256 фіксується при першому завантаженні. Окремого CPU-асета немає: офіційний Linux-бінарник зібраний з CUDA і запускається з `--task-type CPU`
- Набори в upstream `catboost/pytest/data/`: `adult` (категорії), `higgs` (числові), `cloudness_small` (multiclass), `querywise` (ranking); файли `train_small`/`train`, `test_small`/`test`, `train.cd`

Облікові дані Docker: у WSL `~/.docker/config.json` без `auths` і `credsStore`; образи Docker Desktop спільні для WSL і Windows; Git Bash є в `C:\Program Files\Git`.

Репозиторій: `reference/` ще немає; `AGENTS.md`, розділ «Запуск і перевірка» має TODO (S0); `.gitattributes` вже задає LF. Машина: Docker Desktop у WSL2, 8 CPU, 15,4 ГіБ, swap 4 ГіБ; токен `gh` не має `write:packages`.

## Tasks & Acceptance

**Execution:**
- [x] `reference/Dockerfile` -- стадії toolchain, source з перевіркою SHA, build (ninja `catboost`); вимірювання піку пам'яті й часу -- відтворювана збірка
- [x] `reference/conan.lock`, `reference/conan.profile` -- зафіксовані ревізії залежностей і закріплена версія Conan
- [x] `reference/image/describe.sh`, `reference/image/entrypoint.sh` -- образ повідомляє свій опис (JSON) і перевіряє AVX2/FMA
- [x] `reference/build.sh` -- одна команда збірки; `--ref`, `--no-cache`, `--jobs`
- [x] `reference/verify.sh` -- звірка `reference.lock` з описом образу та версією бінарника
- [x] `reference/compare.sh`, `reference/compare/compare.py`, `reference/compare/cases.json` -- завантажити асет релізу з перевіркою SHA-256, навчити обома бінарниками (по 20 ітерацій, `--random-seed 0`, `-T 1`, `--task-type CPU`: Logloss на `adult`, RMSE на `higgs`, MultiClass на `cloudness_small`, QueryRMSE і YetiRank на `querywise`), порівняти моделі JSON та прогнози `calc`
- [x] `reference/compare/report.md` -- звіт: хеші обох бінарників і наборів, команди, по кожному набору кількість порівняних значень, найбільша відносна різниця, результат
- [x] `reference/compare/test_compare.py` -- `compare.py` падає на зміненому спліті, значенні поза допуском, іншій кількості дерев і NaN проти числа
- [x] `reference/publish.sh` -- для Git Bash на Windows: без файлів і токенів із WSL, перевіряє image ID, пушить, друкує digest; нічого не пише в репозиторій; має `--dry-run`
- [x] `reference/reference.lock` -- tag, SHA, конфігурація, компілятор, залежності, платформа, backends, SIMD, потоки, digest бази та образу, розмір, пік пам'яті, час, image ID, SHA-256 асета релізу та результат звірки
- [x] `_bmad-output/arch-spine-catboost-net/arch-spine-catboost-net.md` -- AD-4, Stack і `updated`: еталон збирається на `ubuntu:24.04` з clang-18 із репозиторію Ubuntu, CPU-only; release CI upstream використовує manylinux2014 (glibc 2.17) і публікує CUDA-збірку; вказати результат звірки з релізом
- [x] `reference/README.md`, `AGENTS.md` -- як отримати upstream, зібрати, перевірити, звірити з релізом, опублікувати з Windows; відповідь про 16 ГБ

**Acceptance Criteria:**
- Given чистий клон на Linux x64 з Docker, when виконано задокументовану команду, then образ містить CatBoost, зібраний з `b1bd2a6d…`, а базовий образ зафіксований за digest
- Given зібраний образ, when виконано `reference/verify.sh`, then поля опису збірки в lock збігаються з тим, що повідомляє образ
- Given вихідний код іншого коміту, when виконано збірку, then вона падає з expected і actual SHA
- Given наша збірка та офіційний CLI релізу v1.2.10, when на кожному наборі обидва навчають модель з однаковими параметрами та 1 потоком і прогнозують test, then кількість дерев, спліти, borders, форма дерев і класи збігаються точно, значення листків, ваги та прогнози проходять `|a − b| ≤ 1e-9 · max(|a|, |b|)`, NaN та ±Inf збігаються за видом, а результат записаний у `reference/compare/report.md`
- Given хоч одна розбіжність у цій звірці, when її виявлено, then реалізація зупиняється до публікації, а власник отримує набір, місце, expected і actual
- Given опублікований власником образ і переданий ним digest, when Docker-демон із порожнім сховищем тягне його за digest із lock, then образ запускається без повторної збірки
- Given архітектурний хребет, when прочитано AD-4 і Stack, then відмінність збірки від release CI там описана
- Given збірка з порожнім кешем, when вона завершилась, then пік пам'яті (з методом вимірювання), час і відповідь «чи вистачає 16 ГБ» записані
- Given новий агент, when читає `AGENTS.md`, then знаходить спосіб отримати upstream і команду збірки

## Implementation Notes

- Implementation phase boundary: no `git push`, no `docker login`, no publication. Publishing, the owner-provided digest, the clean-daemon pull check and writing that digest happen later, outside this implementation pass. Their tasks and acceptance criterion stay open until then.
- The full build is long: run it in the background and wait for it to finish. If the release comparison shows any divergence, stop there and report it.

- Implementation pass 2026-12-01: local commit `641cef6` on `story/s0-1-reference-build`, not pushed. `--no-cache` build 1287 s, 8 jobs, compile peak 4.03 GB (cgroup), no swap; release comparison matched on all five cases with zero difference.
- Open: publication, `image.published_digest` in `reference.lock`, the clean `docker:dind` pull. `publish.sh` was exercised only with WSL bash: Windows interop failed in the session (`UtilAcceptVsock ... accept4 failed 110`), so the Git Bash `--dry-run` has not run.
- Helper files beyond the task list: `reference/lock.py`, `reference/image/check-sha.sh`, `reference/image/measure.sh`, `reference/.dockerignore`.
- GitHub does report a digest for the release asset now; it equals the SHA-256 pinned in `compare/cases.json`.

- After review (commit `7217397`) the image was rebuilt with an empty cache: 1318 s, compile peak 3.96 GB, 4.9 MB swap sampled, image ID `sha256:4b91b729…`. The release comparison matched again; README, AGENTS.md and `reference.lock` carry the new figures. These supersede the figures above.
- Published by the product owner (2026-12-01); `image.published_digest` = `sha256:4b91b729…`, equal to the image ID. A clean `docker:dind` daemon with no images and no credentials pulled it by digest and ran `catboost --version`; `verify.sh --image <digest ref>` passed. This closes the open items above (publication, digest, clean-daemon pull).

## Plan Change Log

## Review Triage Log

- 2026-12-01, quick pass 1. Verdicts: high 0, medium 3, low 6, false 1, maybe-false 0 (rows below; one finding split in two).

| # | Finding | Verdict | Route | Evidence / action |
|---|---|---|---|---|
| 1 | Publication and pull by digest unmet | medium | open, owner step | `published_digest` is null; the plan sequences publication after review. Task and criterion stay open. |
| 2 | Git Bash dry run never ran | medium | open, owner step | Windows interop fails in this session (`UtilAcceptVsock ... accept4 failed 110`), retried. Owner runs `publish.sh --dry-run` before publishing. |
| 3 | `verify.sh` ignores `image.size_bytes`, `repository`, `tag`, `compared_image_id` | low | rejected | The criterion scopes verify to the build description; size, repository and tag are not reported by the image; `publish.sh` already checks `compared_image_id`. |
| 4 | `build.sh` overwrites a committed lock, including the published digest | medium | patch | Confirmed in `lock.py` `write()`. A lock with a published digest is left untouched. |
| 5a | Base image digest duplicated between `FROM` and `ENV` | low | patch | Confirmed; one `ARG` feeds both. |
| 5b | `backends`, `simd`, `toolchain_file` are literals in `describe.sh` | low | rejected | They are fixed facts of this Dockerfile (`HAVE_CUDA=no` is also reported from CMakeCache); deriving them adds code. |
| 6 | Short or empty prediction output and bad JSON crash the comparison | low | patch | `printed_digits` indexes unchecked; `main` does not catch `ValueError`. |
| 7 | "no repository digest" message in `publish.sh` unreachable | low | patch | Under `set -euo pipefail` a failing `grep` ends the script at the assignment. |
| 8a | Spine still lists the 16 GB open question | low | patch | The question is answered by this change. |
| 8b | Spine still says Docker integration is missing | low | defer | Stale before this change. |
| 9 | Plan file not committed | false | rejected | The workflow commits it with the finished story; nothing is lost. |

## Design Notes

- Один образ із деревом збірки, а не slim runtime: runner (story 2) та інструментація (story 3) збираються поверх нього. Його розмір записується в lock.
- Реліз upstream для Linux є CUDA-збіркою; еталон тут CPU-only за AD-2. README це фіксує.
- «Фіксований SIMD» без патчів: runtime dispatch лишається upstream, образ вимагає AVX2+FMA, тому на всіх хостах виконується одна гілка коду. Lock записує `sse4.2 baseline, avx2+fma dispatch`.
- «Фіксована кількість потоків»: значення в lock та env образу; CLI завжди отримує `-T`.
- Пакети apt закріплюються на snapshot Ubuntu; відмінність від release CI upstream (manylinux2014, glibc 2.17) фіксується в хребті та README.
- Публікація є кроком людини після успішної звірки: агент комітить і пушить гілку, власник бере її у Windows-клон, звідти ж `publish.sh` читає очікуваний image ID з lock. Власник робить `docker login ghcr.io` у Windows, запускає `publish.sh`, робить пакет публічним, передає digest і виконує `docker logout ghcr.io`. Агент не виконує `docker login` і перевіряє pull у чистому демоні без облікових даних.
- Звірка з релізом є разовою перевіркою збірки (C++ проти C++), а не conformance C#: простий `compare.py` у `reference/` застосовує лише відносний допуск 1e-9 (`atol` не калібрований до S1). Єдина реалізація порівняння AD-22 лишається за story 6. Метадані моделі (версія, час, шляхи) не порівнюються; перелік виключених полів записується у звіт.
- Якщо `calc` друкує прогнози з округленням, звіт вказує фактичну точність порівняння.
- Якщо CUDA-бінарник релізу не запускається на CPU в контейнері, це зупинка з поясненням, а не заміна бінарника.
- Побітово однакового образу не обіцяно (в бінарнику є дата збірки); CI бере опублікований образ за digest.

## Verification

**Commands:**
- `reference/build.sh --no-cache` -- expected: exit 0, виміри записані
- `reference/build.sh --ref v1.2.9` -- expected: exit не 0, expected і actual SHA
- `python3 -m unittest discover reference/compare` -- expected: exit 0
- `reference/compare.sh` -- expected: exit 0, звіт записаний; інакше зупинка
- `"/mnt/c/Program Files/Git/bin/bash.exe" reference/publish.sh --dry-run` (запуск скрипта через Git Bash) -- expected: друкує команди та image ID, нічого не пушить
- `reference/verify.sh` -- expected: exit 0; після навмисної зміни поля lock exit не 0
- `docker run --rm <image> catboost --version` -- expected: містить `b1bd2a6d77219e82a1acfcedfccb8e6f6c1ee084`
- pull за digest у чистому `docker:dind` і `catboost --version` -- expected: exit 0

**Manual checks (if no CLI):**
- Власник продукту переглядає `reference.lock` проти release CI upstream.
