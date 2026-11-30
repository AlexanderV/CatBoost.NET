# CatBoost.NET

Повнофункціональна реалізація [CatBoost](https://github.com/catboost/catboost) мовою C# для .NET. Це порт, а не обгортка над native-бібліотекою. Оригінальна C++ реалізація є еталоном алгоритмів, числових результатів і продуктивності.

**Стан:** є лише постановка задачі, коду ще немає.

Вимоги та критерії приймання: [docs/CatBoost_DotNet_Technical_Specification.md](docs/CatBoost_DotNet_Technical_Specification.md).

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

## Мова

Спілкування з агентами та документація ведуться українською. Це задано в `_bmad/config.toml`.

## BMad Loop (необов'язково)

BMad Loop автоматично виконує тікети один за одним. Для щоденної роботи з проєктом він не потрібен.

**Зараз він у цьому проєкті не запускається:** реліз `bmad-loop` 0.13.2 підтримує лише BMAD v6, а проєкт використовує v7. Режим для v7 є тільки в гілці `main` інструмента і позначений як експериментальний.

Коли вийде реліз із підтримкою v7, знадобляться:

- Claude Code CLI (команда `claude` у PATH);
- термінальний мультиплексор: `tmux` на Linux, macOS і WSL або `psmux` на Windows (підтримка Windows експериментальна);
- сам інструмент і реєстрація хуків: `bmad-loop init --cli claude`.

`bmad-loop init` записує у `.claude/settings.json` абсолютні шляхи вашої машини, тому цей файл не комітиться.
