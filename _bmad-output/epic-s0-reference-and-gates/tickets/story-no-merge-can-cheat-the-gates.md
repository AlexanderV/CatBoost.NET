---
id: 9
type: story
title: "No merge can cheat the gates"
parent: epic-s0-reference-and-gates
covers: [R7, R9, R10]
after: [5, 6, 8]
refined: true
hitl: true
risk: high
---

# No merge can cheat the gates

## Description

CI додає conformance, перевірки повноти реєстрів, перегенерацію fixtures і перевірки проти обходу, зокрема заборону сесії реалізації змінювати тести, TestSpec і fixtures своєї story (AD-18); власник продукту робить перевірки обов'язковими в окремому ruleset без обходу. Свіжа сесія агента запускає все лише за AGENTS.md.

## Requirements

1. **Відключення тестів** (R7)
   **Given** пробні MR: `[Ignore]`, `[Explicit]`, `Assert.Ignore`, `Assert.Inconclusive`, `Assume`, фільтр тестів, новий `NoWarn`, новий `#pragma warning disable`, менше тестів
   **When** CI відпрацював
   **Then** кожен MR червоний з назвою порушення

2. **Захищені шляхи** (R7)
   **Given** MR, який змінює чи видаляє наявну fixture, `reference/`, реєстр винятків, поріг, конфігурацію збірки або аналізаторів, гейт чи тест чужої story
   **When** погодження власника немає
   **Then** перевірка червона
   **And** після погодження власника вона може пройти

3. **Fixtures відтворюються** (R7)
   **Given** MR зі зміненою вручну понад допуск AD-22 fixture, у тому числі разом із маніфестом
   **When** CI перегенеровує fixtures у контейнері еталона
   **Then** перевірка червона
   **And** нова fixture, яку CI відтворив сам, приймається без людини

4. **Тести своєї story** (R7)
   **Given** власник продукту поставив на MR мітку з SHA останнього тестового коміту
   **When** пізніший коміт змінює тести, TestSpec або fixtures цієї story
   **Then** перевірка червона
   **And** мітка, поставлена не власником, не приймається
   **And** MR зі змінами коду під тестами без мітки власника не проходить перевірку

5. **Гейт не обходиться з гілки** (R7)
   **Given** MR, який послаблює саму перевірку
   **When** CI відпрацював
   **Then** він червоний без погодження власника

6. **Обов'язкові перевірки** (R9)
   **Given** build, test, conformance і гейти зелені на пробному MR
   **When** власник продукту додає їх в окремий ruleset на `master` без обходу
   **Then** MR з червоною чи відсутньою перевіркою не може змерджити ніхто, зокрема адміністратор
   **And** обхід адміністратора лишається тільки в ruleset для review
   **And** чистий MR мерджиться

7. **Повнота реєстрів** (R9)
   **Given** MR, який прибирає запис із реєстру тестів чи можливостей upstream
   **When** CI відпрацював
   **Then** перевірка червона й називає пропущений запис
   **And** чистий MR проходить ту саму перевірку

8. **Передача в S1** (R10)
   **Given** свіжа сесія агента лише з `AGENTS.md`
   **When** виконує build, test і conformance
   **Then** усі команди працюють
   **And** TODO (S0) не лишилося, розташування репозиторію у WSL описане

## Boundaries

- Не входить: пороги coverage і mutation, `bmad-loop`.
- Ruleset змінює лише власник продукту.

## References

- parent — _bmad-output/epic-s0-reference-and-gates/epic-s0-reference-and-gates.md, section Requirements
- architecture — _bmad-output/arch-spine-catboost-net/arch-spine-catboost-net.md, AD-17, AD-18, Structural seed and operations
- spec — docs/CatBoost_DotNet_Technical_Specification.md, §6.2

## Notes

- Крок людини: власник продукту (обліковий запис з правами адміністратора) вмикає обов'язкові перевірки та погоджує захищені зміни.
- Перевірка понад критерії (високий ризик): окрема сесія пробує обійти гейти способами поза переліком.
- From story 2: reference/run.sh requires the local image .Id to equal reference.lock image.image_id (a pull by digest on a classic Docker store would be refused); run.sh --image <ref> only compares with committed fixtures and writes nothing.
- Story 3: reference/run.sh without arguments needs both images; CI pulls the instrumented one by instrumented.instrumented_published_digest from reference/reference.lock.
- Зі story 4: гейти не ловлять `<Import>` із `reference/`, а ліцензійний гейт не перевіряє залежності образу еталона (2026-12-01).
- Зі stories 7 і 8: `check_upstream_tests.py` і `check_upstream_features.py` ще не в CI; вони читають upstream з образу еталона або з `--source <каталог>` (checkout зафіксованого SHA). Знахідки FND-005…009 і FND-013…015 закриті (2026-12-03); реєстр можливостей повний лише в межах правил переліку з `registry/README.md`, які команда повноти ділить із генератором.
