---
title: 'A solution builds and tests with strict gates'
type: feature
ticket: '4'
created: '2026-12-01'
status: built
baseline_revision: '3e071c1e4e895376b04b1b3c861e5e8e5bb993c8'
route: 'full'
route_source: 'auto'
risk: 'medium'
review: 'quick'
review_source: 'pinned'
lenses_ran: ['quick']
review_loop_iteration: 0
context:
  - '{project-root}/_bmad-output/arch-spine-catboost-net/arch-spine-catboost-net.md'
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** C#-коду, solution і гейтів ще немає, тож наступні stories не мають куди писати код і чим ловити порушення.

**Approach:** Порожній каркас solution за Structural seed з суворими гейтами збірки, перевірками дублювання й ліцензій, самотестами гейтів на навмисних порушеннях, шаблоном TestSpec, схемою ID та порожніми реєстрами.

## Boundaries & Constraints

**Always:** SDK 10.0.404 без roll-forward; версії лише в `Directory.Packages.props` і за таблицею Stack; lock-файли пакетів; nullable, warnings as errors, code style у збірці, SonarAnalyzer, deterministic; `src/` (крім `CatBoost.ML`) з `IsAotCompatible`; дозволені ліцензії: те, що постачається, MIT, Apache-2.0, BSD-2-Clause, BSD-3-Clause; інструменти ті самі плюс SonarAnalyzer.CSharp; тести пишуться й комітяться червоними в окремій сесії до реалізації (AD-18); Seqeron лише читати; коментарі, TestSpec і повідомлення англійською.

**Рішення власника продукту (2026-12-01):** дублікати шукає `jscpd` 5.4.3 (npm, версія та integrity в lock-файлі); поріг: мінімум 50 токенів і 5 рядків, будь-який клон у `src/` падає; перейменовані копії не шукаються.

**Never:** алгоритмічний код і публічний API; CI (story 5); conformance runner (story 6); наповнення реєстрів (stories 7, 8); перевірки проти обходу, захищені шляхи (story 9); пороги coverage і mutation; зміни в `reference/` чи `tests/TestData/`; `NoWarn`, `#pragma warning disable`, обхід спонсорської чи ліцензійної перевірки пакета.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Чистий клон | SDK 10.0.404, Linux | build і test без жодного попередження | exit 0 |
| Гейт збірки | Порушення nullable, code style або Sonar | Build падає | ID правила у виводі |
| Заборонене в `src/` | Окремо: `System.Random`, `DllImport`/`LibraryImport`, посилання на `reference/`, trim-небезпечний виклик, залежність проти шарів | build або test падає | Назва правила чи залежності |
| Дублікат | Блок понад поріг у двох файлах `src/` | Перевірка падає | Обидва місця |
| Generics | Один generic-метод з кількома інстанціюваннями | Перевірка проходить | Немає |
| Ліцензія | Ліцензія поза переліком без погодження, або пакет без запису | Перевірка падає | Пакет і причина |
| Sonar | SonarAnalyzer.CSharp як інструмент / у тому, що постачається | Проходить / падає | Пакет і причина |
| Немає даних для перевірки | Немає `src/`, lock-файлу, restore чи інструмента | Перевірка падає, а не проходить порожньою | exit != 0 з причиною |

</frozen-after-approval>

## Code Map

- Репозиторій: немає жодного `.sln`, `.csproj`, `.editorconfig`, `global.json`; є `reference/`, `tests/TestData/`, `docs/`; `.gitignore` уже містить dotnet-шаблон; `.gitattributes` дає LF
- `~/.dotnet/dotnet` -- SDK 10.0.404; node 22, python 3.12 (Python-гейти лише на stdlib, як `reference/`)
- Spine, Design paradigm -- напрямок шарів; AD-3, AD-6, AD-11, AD-21; Stack; Structural seed
- `/mnt/d/Prototype/Bio/Seqeron/Directory.Build.props`, `.editorconfig`, `docs/templates/testspec-template.md` -- зразки (лише читати; літературні джерела замінюються еталоном)
- `AGENTS.md`, «Запуск і перевірка» -- рядок `TODO (S0)` про build і test; conformance лишається TODO для story 6
- Перевірено пробою (restore): пакети Stack ставляться разом; `Verify.NUnit` 33.8.0 ламає build через SponsorCheck і має ліцензію OSMF EULA, тому на нього не посилатися
- Частина nuspec має ліцензію файлом, а не SPDX (SonarAnalyzer.CSharp), тому запис ліцензії ведеться вручну й звіряється з nuspec там, де там є вираз

## Tasks & Acceptance

**Execution:** гілка `story/s0-4-solution-gates` від `master`; порядок: каркас, тестова сесія, реалізація гейтів.

- [x] `global.json`, `CatBoost.sln`, `Directory.Build.props`, `Directory.Packages.props` -- закріплений SDK, `net10.0`, спільні властивості, всі версії Stack, `packages.lock.json` -- каркас
- [x] `src/CatBoost.{Core,Data,Features,Model,Metrics,Inference,Training,Training.Cpu,Analysis,Cli,ML}/`, `src/CatBoost/` -- порожні проєкти з `ProjectReference` лише за діаграмою; `Cli` з мінімальним `Main` -- Structural seed
- [x] `tests/CatBoost.Tests/`, `tests/CatBoost.Conformance/`, `benchmarks/CatBoost.Benchmarks/` -- тестовий проєкт (NUnit, AwesomeAssertions, ArchUnitNET) і два порожні без тестового SDK -- місце для story 6 та S2
- [x] Окрема тестова сесія: `tests/TestSpecs/{ARCH,GATE}-*.md`, `tests/CatBoost.Tests/Architecture/*.cs`, `tests/Gates/test_*.py` -- тести напрямку шарів і самотести кожного рядка матриці на тимчасовій копії репозиторію; закомічені червоними, реалізація їх не змінює -- AD-18
- [x] `.editorconfig`, `Directory.Build.props`, `Directory.Build.targets`, `src/BannedSymbols.txt` -- аналізатори, severity, банінг `System.Random`, `DllImport`, `LibraryImport`, `NativeLibrary`; помилка build на посилання з `src/` у `reference/` -- Req 2, 3
- [x] `tests/Gates/check_duplicates.py`, `tests/Gates/package.json`, `tests/Gates/package-lock.json` -- `jscpd` по `src/` без `bin/` та `obj/`; каркас без коду проходить -- Req 4
- [x] `tests/Gates/check_licenses.py`, `registry/licenses.json` -- усі NuGet (зокрема транзитивні) та інші закріплені інструменти; «постачається» визначається з графа залежностей `src/`; поле погодження власника -- Req 5
- [x] `tests/TestSpecs/_template.md`, `registry/README.md`, `registry/{findings,limitations,exceptions}.json` -- шаблон; схема `AREA-NAME-NNN` з полями C++ джерела (`path` на зафіксованому SHA) та upstream test ID; порожні реєстри з описом полів -- Req 6
- [x] `AGENTS.md`, `README.md` -- команди build, test, гейтів; прибрати «коду ще немає» -- Req 6

**Acceptance Criteria:**
- Given чистий клон на Linux, when виконано команди build і test з `AGENTS.md`, then обидві exit 0 з 0 warnings
- Given кожне порушення з матриці окремо, when виконано самотести гейтів, then відповідна перевірка падає з названою причиною, а на незміненому репозиторії проходить
- Given новий агент, when читає `AGENTS.md`, then знаходить команди, шаблон TestSpec, схему ID та реєстри

## Implementation Notes

- Увімкнено `CentralPackageTransitivePinningEnabled`: без нього `ArchUnitNET.NUnit` у проєкті `src/` тягнув би NUnit 3.13.2 з неперевіреними залежностями.
- `jscpd` запускається в режимі `weak` (коментарі не порівнюються) на копії `*.cs` у тимчасовому каталозі.
- `dotnet-stryker` закріплений лише як `PackageVersion`, без `.config/dotnet-tools.json`: самотест T10 GATE-LICENSE-001 очікує, що запису про ліцензію ще немає (`registry/findings.json`, `FND-001`).
- `Program.Main` став `void` з коментарем: попередній варіант порушував S3400.

## Plan Change Log

## Review Triage Log

Прохід 1 (quick): medium 2, low 1, false 0, maybe-false 0. Спершу тестова сесія додала тести (`9d0f70c`), потім реалізація виправила (`8bd8401`).

| Знахідка | Вердикт | Маршрут | Доказ і дія |
|---|---|---|---|
| Маркери `jscpd:ignore-start/end` у `src/` ховають клон | medium | patch | Відтворено: з маркерами exit 0, без них exit 1. Маркери знешкоджуються в копії, що сканується; червоний тест позеленів |
| Режим `weak`, `--max-size` та ізоляція від конфігурації не мають тестів | low | patch | У GATE-DUPLICATE-001 таких випадків не було; тестова сесія додала T22–T26 |
| `CBN0001` не перевіряє `AdditionalFiles`; `Import` з `reference/` також не ловиться | medium | patch (`AdditionalFiles`); `Import` відхилено | Відтворено: build проходив без попереджень; елемент додано. `Import` (low): малоймовірний, а перевірка імпортів потребує окремої складнішої логіки |

## Design Notes

- Напрямок шарів: проєкт може посилатися лише на досяжне з нього в діаграмі хребта; ArchUnit на порожніх збірках нічого не доводить, тому тест читає граф `ProjectReference`.
- `Training.Cuda` не створюється (наступний етап).
- Гейт-скрипти в `tests/Gates/`, щоб не додавати каталогів поза Structural seed. Вони на Python; виняток AD-18 для `reference/` на них не поширюється.
- Пакети без споживача (FsCheck, Verify, BenchmarkDotNet) отримують лише `PackageVersion`; запис ліцензії з'являється з першим посиланням.

## Verification

**Commands:**
- `npm ci --prefix tests/Gates` -- expected: exit 0, перед гейтом дублікатів
- `dotnet build CatBoost.sln` -- expected: exit 0, `0 Warning(s)`
- `dotnet test CatBoost.sln` -- expected: exit 0, усі тести пройдені, жодного пропущеного
- `python3 -m unittest discover tests/Gates` -- expected: exit 0, кожне навмисне порушення спіймане
- `python3 -m unittest discover reference/runner` та `reference/compare` -- expected: без змін, exit 0
