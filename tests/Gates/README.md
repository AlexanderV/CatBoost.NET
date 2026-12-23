# Гейти: контракт

Контракт фіксує поведінку, яку перевіряють самотести (`tests/Gates/test_*.py`) і яку реалізують гейти (AD-18). Скрипти використовують лише стандартну бібліотеку Python 3.12.

Гейти реалізовані: `check_duplicates.py`, `check_licenses.py`, `registry/licenses.json`, а для build `Directory.Build.props`, `Directory.Build.targets`, `.editorconfig` і `src/BannedSymbols.txt`.

## Спільні правила скриптів

| Код виходу | Значення |
|---|---|
| 0 | перевірку виконано, порушень немає |
| 1 | перевірку виконано, є порушення |
| 2 | перевірку виконати не можна: немає даних чи інструмента, дані пошкоджені, хибні аргументи |
| 3 | не використовується (був код заглушки) |

- Порушення та помилки йдуть у stderr, по одному рядку; повідомлення англійською. Успіх: рядок `<ім'я скрипту>: ok` у stdout (`check_duplicates: ok`, `check_licenses: ok`).
- Помилка (код 2) має вигляд `error: <пояснення>` і називає те, чого бракує (назви наведені нижче).
- Скрипт повідомляє всі знайдені порушення, а не лише перше.
- Скрипт нічого не пише в `--root`.
- Перевірка без даних падає з кодом 2, а не проходить порожньою.

## `check_duplicates.py`

```
npm ci --prefix tests/Gates
python3 tests/Gates/check_duplicates.py [--root <каталог>]
```

- `--root`: корінь репозиторію; за замовчуванням репозиторій, у якому лежить скрипт.
- Інструмент: `jscpd` 5.4.3 лише з `node_modules` поряд зі скриптом (не з `--root` і не з `PATH`). Тому «інструмента немає» перевіряється запуском копії скрипту без `node_modules`.
- Вхід: усі файли `*.cs` під `<root>/src`, крім каталогів `bin/` та `obj/`, незалежно від `.gitignore`.
- Поріг: клон має щонайменше 50 токенів і 5 рядків; будь-який клон падає, зокрема в межах одного файлу. Перейменовані копії (інші ідентифікатори чи літерали) не шукаються. Тести тримають помітний запас від порогу, бо межа залежить від токенізації `jscpd`.
- Режим `jscpd` `weak`: коментарі не порівнюються, тому спільна шапка файлу не є клоном, а різні коментарі не ховають клон. Обмеження розміру файлу `jscpd` (1 МБ за замовчуванням) піднято.
- `jscpd` читає копію вхідних файлів у тимчасовому каталозі, тому конфігурації та ignore-файли репозиторію не діють. Маркери `jscpd:ignore` у копії знешкоджуються (номери рядків ті самі), тому коментарі `jscpd:ignore-start`/`ignore-end` клон не ховають.
- Клони поза `src/` не перевіряються. Інстанціювання generic-типів чи методів клонами не є.
- Порушення (код 1), по рядку на клон; шляхи відносно `--root` з `/`:

  ```
  duplicate: src/A/First.cs:<start>-<end> src/B/Second.cs:<start>-<end>
  ```

- Код 2: немає `<root>/src` або в ньому немає жодного `*.cs` (повідомлення містить `src`); немає `jscpd` (повідомлення містить `jscpd`); `jscpd` завершився помилкою.
- Каркас без алгоритмічного коду (є лише `src/CatBoost.Cli/Program.cs`) проходить.

## `check_upstream_tests.py`

```
python3 tests/Gates/check_upstream_tests.py [--root <каталог>] [--source <каталог>] [--counts]
```

- Незалежно перераховує тести в `catboost/`, `library/`, `util/` upstream (без `--source` бере їх з образу `catboost-reference:v1.2.10`) і звіряє з `registry/upstream-tests.json`.
- Код 1: відсутній запис або обов'язкове поле (повідомлення містить upstream test ID чи назву поля), непогоджений `unfit`. Код 2: немає джерел чи реєстру.
- Формат реєстру та генератор: `registry/README.md`. Самотести: `test_check_upstream_tests.py`.

## `check_upstream_features.py`

```
python3 tests/Gates/check_upstream_features.py [--root <каталог>] [--source <каталог>]
```

- Незалежно перераховує можливості, параметри, формати, алгоритми, платформи та операції upstream (без `--source` бере `catboost/` з образу `catboost-reference:v1.2.10`) і звіряє з `registry/upstream-features.json`, `registry/feature-exclusions.json` та `registry/upstream-tests.json`.
- Код 1: пропущений чи зайвий запис, поле, alias, виключення, невідомий ID тесту, непогоджене `approved`. Код 2: немає джерел чи реєстру, порожній перелік.
- Формат, переліки звірки та генератор: `registry/README.md`. Самотести: `test_check_upstream_features.py`. У CI гейт ще не запускається (story 9).

## `check_licenses.py`

```
dotnet restore CatBoost.sln
python3 tests/Gates/check_licenses.py [--root <каталог>] [--packages <каталог>]
```

- `--root`: як вище.
- `--packages`: каталог глобальних пакетів NuGet; за замовчуванням `NUGET_PACKAGES`, інакше `~/.nuget/packages`.
- Мережу скрипт не використовує і `dotnet` не запускає.

### Що перевіряється

| Ecosystem | Звідки список | Використання |
|---|---|---|
| `nuget` | `packages.lock.json` кожного проєкту (`*.csproj` під `src/`, `tests/`, `benchmarks/`), прямі й транзитивні, зокрема неявні (`autoReferenced`); записи типу `Project` пропускаються; також `.config/dotnet-tools.json`, якщо він є (інструменти) | shipped або tool |
| `npm` | усі записи `node_modules/*` у `tests/Gates/package-lock.json`, зокрема пакети інших платформ | tool |
| `dotnet-sdk` | `sdk.version` з `global.json`; ім'я `dotnet-sdk` | tool |

**shipped** визначається з графа залежностей проєктів під `src/` (`obj/project.assets.json`): пряма залежність без `PrivateAssets="all"` (`suppressParent` не `All`) або будь-який пакет із runtime чи native assets у такому проєкті, разом з їхніми транзитивними залежностями. Решта є **tool**. Пакет, ужитий і так, і так, перевіряється як shipped.

### `registry/licenses.json`

Записи ведуться вручну.

```json
{
  "schema_version": 1,
  "packages": [
    {
      "ecosystem": "nuget",
      "name": "SonarAnalyzer.CSharp",
      "version": "10.37.0.15768",
      "license": "LicenseRef-SonarSource-SALv1",
      "evidence": "license file inside the package",
      "approval": {
        "by": "product owner",
        "date": "2026-11-30",
        "scope": "tool",
        "reason": "Approved exception for a build tool"
      }
    }
  ]
}
```

| Поле | Обов'язкове | Зміст |
|---|---|---|
| `ecosystem` | так | `nuget`, `npm` або `dotnet-sdk` |
| `name`, `version` | так | точна версія; інша версія потребує нового запису; імена `nuget` порівнюються без урахування регістру; для `npm` ім'я без `node_modules/` |
| `license` | так | SPDX-ідентифікатор чи вираз, або `LicenseRef-...` для ліцензії без SPDX (значення в прикладі лише ілюструє форму) |
| `evidence` | так | де перевірено ліцензію |
| `approval` | ні | погодження власника продукту; `null` або відсутнє, якщо його немає |
| `approval.by`, `.date` (`YYYY-MM-DD`), `.scope`, `.reason` | так, якщо є `approval` | `scope`: `tool` покриває лише tool, `shipped` покриває shipped і tool |

Дозволені без погодження значення `license` (точний збіг, і для shipped, і для tool): `MIT`, `Apache-2.0`, `BSD-2-Clause`, `BSD-3-Clause`. Будь-яке інше значення, зокрема складений вираз, потребує `approval`, чий `scope` покриває використання. `SonarAnalyzer.CSharp` не зашитий у скрипт: це звичайний запис із `approval.scope = "tool"`, тому в shipped він падає. Записи, яких ніщо не використовує, дозволені.

### Звірка з метаданими

- `nuget`: з `<packages>/<id>/<version>/<id>.nuspec` (`id` і `version` у нижньому регістрі). Якщо там `<license type="expression">`, він має збігатися з `license` запису. Ліцензія файлом або `licenseUrl` не звіряється.
- `npm`: поле `license` запису lock-файлу, якщо воно є.

### Вивід і коди

Порушення (код 1):

```
violation: <ecosystem> <name> <version> (<shipped|tool>): <code>: <пояснення>
```

| `code` | Коли |
|---|---|
| `no-record` | немає запису для цих ecosystem, name, version |
| `license-not-allowed` | ліцензія поза переліком і `approval` відсутнє або його `scope` не покриває використання |
| `license-mismatch` | ліцензія запису відрізняється від метаданих пакета |

Код 2, повідомлення містить назву з дужок: під `src/` немає проєктів (`src`); у проєкту немає `packages.lock.json` (`packages.lock.json`); у проєкту немає `obj/project.assets.json`, тобто restore не виконано (`project.assets.json`); пакета немає в `--packages` (`nuspec`); немає `tests/Gates/package-lock.json` (`package-lock.json`), `global.json` (`global.json`) або `registry/licenses.json` (`licenses.json`); JSON не читається, не відповідає формату чи містить два записи з тим самим ключем (ім'я файлу).

## Гейти збірки

Вони не є скриптами: це `dotnet build` і `dotnet test`. Будь-яке попередження ламає build. Вивід містить:

| Порушення | Де діє | Ознака у виводі |
|---|---|---|
| nullable | усі проєкти | `error CS86..` |
| code style | усі проєкти | `error IDE....`; гарантовано діє `IDE0161` (namespace блоком замість file-scoped) |
| SonarAnalyzer | усі проєкти | `error S...`; гарантовано діє `S108` (порожній вкладений блок) |
| `System.Random`, `DllImport`, `LibraryImport`, `NativeLibrary` | проєкти під `src/` | `error RS0030` і назва (`Random`, `DllImport`, `LibraryImport`, `NativeLibrary`) |
| посилання на `reference/`: `ProjectReference`, `Reference` з `HintPath`, `Compile`, `EmbeddedResource`, `Content`, `None`, `Analyzer`, `AdditionalFiles`, чий шлях веде в `<root>/reference/` | проєкти під `src/` | `error CBN0001` з `reference/` у тексті |
| trim чи AOT-небезпечний виклик | проєкти під `src/`, крім `CatBoost.ML` | `error IL2...` або `error IL3...` |
| залежність проти напрямку шарів | проєкти під `src/` | падає `dotnet test` (architecture-тест читає граф `ProjectReference`), а не build; у повідомленні обидва проєкти |

- Напрямок шарів: проєкт може посилатися лише на досяжне з нього в діаграмі хребта (Design paradigm and boundaries).
- Увімкнено `CentralPackageTransitivePinningEnabled`: транзитивна залежність, названа в `Directory.Packages.props`, отримує центральну версію.
- `dotnet-stryker` поки закріплений лише як `PackageVersion`; `.config/dotnet-tools.json` з'явиться разом із mutation testing (знахідка `FND-001`).
- Посилання на пакети аналізаторів оголошуються в `Directory.Build.props`. Тому самотест може перевести аналізатор у shipped, додавши в `csproj` проєкту під `src/`:

  ```xml
  <PackageReference Remove="SonarAnalyzer.CSharp" />
  <PackageReference Include="SonarAnalyzer.CSharp" />
  ```

- Restore за замовчуванням не є locked, тож тимчасова копія репозиторію може додати залежність. Копія для самотесту не потребує `.git`, `bin/`, `obj/`, `node_modules/`; restore в ній виконується заново.
