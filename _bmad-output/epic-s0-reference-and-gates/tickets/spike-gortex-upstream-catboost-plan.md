---
title: 'Чи допомагає Gortex орієнтуватися в upstream CatBoost'
type: chore
ticket: '10'
created: '2026-12-01'
status: built
baseline_revision: '8807f99bc424ed4741ecf90bf5a7baf1009b0cbe'
route: full
route_source: auto
risk: low
review: quick
review_source: pinned
lenses_ran: [quick]
review_loop_iteration: 0
context:
  - _bmad-output/arch-spine-catboost-net/arch-spine-catboost-net.md
  - reference/README.md
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** Невідомо, чи Gortex дає виграш на C++ коді upstream CatBoost і чи не пропускає зв'язків; від відповіді залежить, як story 7 робить інвентаризацію тестів і чи береться інструмент для порту з S1.

**Approach:** В одноразовому контейнері без мережі й облікових даних запустити Gortex над кодом з образу еталона, поставити 5-7 питань з вручну перевіреними відповідями двом способам (Gortex з `compile_commands.json` і без; звичайний пошук) у свіжих сесіях, записати звіт з рекомендацією. Рішення ухвалює власник продукту.

## Boundaries & Constraints

**Always:** Gortex не нижче v0.64.12, закріплений, з перевіреною контрольною сумою; `gortex init` і `gortex install` не виконуються; після завантаження мережа вимкнена (`--network none`); контейнер без облікових даних і без репозиторію проєкту; образ еталона береться за digest з `reference/reference.lock`. Кожна відповідна сесія свіжа й не бачить ні правильних відповідей, ні результату іншого способу. Звіт англійською в частині команд і коду, решта українською.

**Never:** Змінювати `reference/`, код, гейти, `registry/`, `~/.claude`; встановлювати Gortex на хост чи в проєкт; додавати залежність у `src/`. Не записувати `Decision:` у Notes епіка: це робить лише власник продукту (критерій 5). Підключення Gortex належить story 7, не цьому spike.

</frozen-after-approval>

## Code Map

- `reference/reference.lock` -- `image.published_digest` для образу еталона; `reference/README.md` -- шляхи `/opt/catboost-reference/src` (1.3 ГБ) і `build` (484 МБ, лише ціль `catboost`; `ninja` є в образі).
- `_bmad-output/epic-s0-reference-and-gates/epic-s0-reference-and-gates.md` -- Notes: ліцензійне рішення (MIT, Apache-2.0, BSD для інструментів збірки й тестів), сюди власник пише `Decision:`.
- `_bmad-output/epic-s0-reference-and-gates/spike-gortex-report.md` -- новий звіт (єдиний артефакт).
- Gortex: GitHub `zzet/gortex`, реліз `v0.64.12`, `gortex_linux_amd64.tar.gz` + `checksums.txt` (+ `.sig`/`.pem`), ліцензія Apache-2.0 за GitHub API.
- Робочі файли (Gortex, питання, сирі відповіді, логи сесій) лише в scratchpad, не в репозиторії.

## Tasks & Acceptance

**Execution:**
- [x] Scratchpad -- завантажити tar.gz і checksums.txt v0.64.12, звірити SHA-256 (і підпис, якщо `cosign` доступний), записати версію та суму -- критерій 3
- [x] Scratchpad -- скопіювати `/opt/catboost-reference/src` і `build` з образу за digest у тимчасовий каталог (за AGENTS.md), `ninja -t compdb` у контейнері без запису в `reference/` -- `compile_commands.json`; зафіксувати, яку частину коду й тестів покриває ціль `catboost` -- критерії 1-2
- [x] Scratchpad -- 5-7 питань (мінімум: перелік тестів upstream для story 7; трасування алгоритму через кілька C++ файлів; решта з інвентаризації/порту), правильні відповіді перевірити вручну за кодом і зберегти окремо від сесій -- критерій 2
- [x] Scratchpad -- запустити Gortex у `docker run --network none` без змонтованого проєкту й `~/.claude`, індексувати з `compile_commands.json` і без; зняти пікову пам'ять (`docker stats`/`/usr/bin/time -v`) -- критерії 1, 3
- [x] Агенти -- на кожне питання три свіжі сесії (Gortex з compdb, Gortex без, звичайний пошук); зібрати відповіді, токени (вхідні/вихідні) і час зі звітів сесій -- критерій 1
- [x] `_bmad-output/epic-s0-reference-and-gates/spike-gortex-report.md` -- таблиця по питаннях (знайдено, пропуски, хибні зв'язки проти ручної відповіді, токени, час), пікова пам'ять, команди повтору, версія й сума, докази незачепленості (`git status`, незмінність `~/.claude`), ліцензія Apache-2.0 і її відповідність рішенню епіка, рекомендація «так/ні/лише для названих задач» з наслідками для stories, AD-18 (тестова сесія не бачить C# реалізацію) і чому повнота реєстрів не доводиться графом -- критерії 1-4

**Acceptance Criteria:**
- Given звіт, when читач відкриває його, then для кожного питання видно результат кожного способу, пропуски, хибні зв'язки, токени, час і пам'ять Gortex з compdb і без.
- Given звіт, when відтворюють команди, then вони запускають контейнер без мережі й облікових даних і повторюють результат.
- Given `git status` і `~/.claude` до й після, when порівнюють, then змін від Gortex немає.
- Given звіт, when власник його читає, then рекомендація й обмеження достатні для `Decision:` (рядок пише власник).

## Implementation Notes

Spike implemented by a subagent; the report is `spike-gortex-report.md`. Known deviations, all stated in the report: no input/output token split, `~/.claude` hash not strictly equal (live Claude Code session), no `cosign` signature check, graph-favouring questions absent.

## Plan Change Log

## Review Triage Log

Pass 1 (quick): high 0, medium 3, low 4, false 3.

- medium, patch: repeat commands lacked the compdb filter step; added to the report.
- medium, patch: token ratio, index time and the 9.6 GB headline overstated the data; reworded with the cgroup caveat.
- medium, defer: no input/output token split, no `~/.claude` path listing; recorded in deferred-work.md.
- low, patch: imprecise Decision line citation; reworded.
- low, patch: unticked tasks and empty Implementation Notes; fixed.
- low: Q5 scoring inconsistency and coverage counts without commands; rejected as cosmetic and stated in the report.
- false: criterion 5 numbering (ticket criterion), isolation by prompt only (documented limit), cosign skipped (allowed by the plan).

## Design Notes

- Спосіб порівняння відповідей: правильна відповідь це набір конкретних шляхів/символів; пропуск = елемент набору, якого немає у відповіді; хибний зв'язок = твердження, якого немає в коді.
- Токени береться зі звіту підагента (Agent tool), час із його тривалості; сесії відповідачів не мають доступу до файлу з правильними відповідями.

## Verification

**Commands:**
- `git status --short` -- expected: лише новий звіт і цей план
- `grep -c '^## Q' _bmad-output/epic-s0-reference-and-gates/spike-gortex-report.md` -- expected: 5-7
- `sha256sum -c checksums.txt --ignore-missing` у scratchpad -- expected: OK

**Manual checks:**
- Рядок `Decision:` у Notes епіка відсутній до рішення власника.
