# CatBoost.NET

Повнофункціональна реалізація [CatBoost](https://github.com/catboost/catboost) мовою C# для .NET. Це порт, а не обгортка над native-бібліотекою. Оригінальна C++ реалізація є еталоном алгоритмів, числових результатів і продуктивності.

**Неофіційний проєкт:** CatBoost.NET не пов'язаний з YANDEX LLC чи авторами CatBoost і не схвалений ними.

**Стан:** є постановка задачі, архітектура, еталон та порожній каркас solution з гейтами; алгоритмів і публічного API ще немає.

Вимоги та критерії приймання: [docs/CatBoost_DotNet_Technical_Specification.md](docs/CatBoost_DotNet_Technical_Specification.md).

Архітектурні рішення, за якими пишеться код: [архітектурний хребет](_bmad-output/arch-spine-catboost-net/arch-spine-catboost-net.md).

## Налаштування після клонування

Проєкт ведеться з [BMAD Method](https://github.com/bmad-code-org/BMAD-METHOD) у Claude Code. Конфігурація BMAD лежить у репозиторії, а самі скіли ні: їх треба відновити з `skills-lock.json`.

Потрібні:

- [Node.js](https://nodejs.org/) 22 або новіший;
- [uv](https://docs.astral.sh/uv/getting-started/installation/) для скриптів BMAD;
- доступ до GitHub.

У корені репозиторію:

```bash
npx skills experimental_install -a claude-code -y
```

Команда відновлює скіли зафіксованих версій у `.claude/skills/` і створює службову теку `.agents/`. Обидві теки є в `.gitignore`. Команда `experimental_install` у `skills` CLI позначена як експериментальна.

Після цього перезапустіть Claude Code і напишіть `bmad help`. Якщо BMAD запропонує доналаштування, напишіть `bmad setup`.

## Збірка та перевірка

Потрібні .NET SDK 10.0.404 (закріплений у `global.json`), Node.js 22 і Python 3.12.

```bash
npm ci --prefix tests/Gates
dotnet build CatBoost.sln
dotnet test CatBoost.sln
python3 tests/Gates/check_duplicates.py
python3 tests/Gates/check_licenses.py
python3 -m unittest discover tests/Gates
```

Що перевіряє кожен гейт: [tests/Gates/README.md](tests/Gates/README.md).

CI ([.github/workflows/ci.yml](.github/workflows/ci.yml)) запускає build і test на Linux x64 та Windows x64, а гейти й Python-тести на Linux x64 для кожного MR у `master`.

## Мова

Спілкування з агентами та документація ведуться українською. Це задано в `_bmad/config.toml`.

## BMad Loop (необов'язково)

BMad Loop автоматично виконує тікети один за одним. Для щоденної роботи з проєктом він не потрібен.

Проєкт використовує BMAD v7, а реліз `bmad-loop` 0.13.2 підтримує лише v6. Режим для v7 є тільки в гілці `main` інструмента і позначений як експериментальний.

S0 виконується story за story (`bmad-build`) без нього. З S1 `bmad-loop` ставиться зі збірки з `main`, закріпленої на конкретному коміті, і лише у WSL; інструмент у Windows не змінюється. Коміт ще не вибраний. Коли вийде реліз із підтримкою v7, перейдемо на нього.

У WSL знадобляться:

- Claude Code CLI (команда `claude` у PATH) версії 2.1.277 або новішої, щоб читався `AGENTS.md`;
- `tmux`;
- сам інструмент і реєстрація хуків: `bmad-loop init --cli claude`.

`bmad-loop init` записує у `.claude/settings.json` абсолютні шляхи вашої машини, тому цей файл не комітиться.

## Ліцензія

[Apache-2.0](LICENSE). Відомості про CatBoost — у [NOTICE](NOTICE), про сторонні інструменти розробки — у [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
