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

Реєстр можливостей і тестів upstream та реєстр ліцензій мають власні формати (ліцензії: `tests/Gates/README.md`). Зміни `exceptions.json` погоджує власник продукту (AD-17).
