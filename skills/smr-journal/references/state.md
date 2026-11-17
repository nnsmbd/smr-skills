# Состояние и команды

Одна структура для Claude Code и Codex: JSON и Markdown в приватном Git, без базы данных и сервисов. `scripts/journal.py` — Python 3.9+, только стандартная библиотека.

## Где хранить базу — решено 17.11.2026

Владелец выбрал: папка **`journal/` в приватном `nnsmbd/smr-skills`** (ветка `main`, рядом со всеми скиллами). Локально: `~/orca/smr-skills/journal`.

Скрипт находит базу по `--base`, `SMR_JOURNAL_BASE` или `~/.config/smr-journal/config.json` (пишется `init --remember`, лежит вне Git). На новом компьютере: клонировать `smr-skills`, затем

```bash
python3 scripts/journal.py init --base ~/orca/smr-skills/journal --remember
```

`init` не перезаписывает существующие файлы базы. Коммит изменений базы — в `main` репозитория `smr-skills` после каждого GATE.

## Структура базы

```
journal.json            схема, настройки автопоиска
sources.json            разрешённые источники сигналов (путь, тип, доступ)
decisions.jsonl         все решения владельца: gate, решение, цитата, причина
topics/<id>.json        карточка темы, статус, решение GATE 1, история
runs/<run>.json         запуск поиска: режим, предложенные темы (0–5), пробелы, вопросы
runs/<ts>-signals.md    сжатая сводка сигналов (темы коммитов, имена файлов — без содержимого)
articles/<slug>/
  state.json            формат, глубина, гейты (решение + SHA-256), проверки, публикации, история
  research.md           исследование, первоисточники с датами
  claims.json           реестр фактов
  draft.md              статья в формате smr-web (frontmatter + ## разделы)
  visuals/concepts.md   концепции, строка «count: N»
  visuals/final/        готовые изображения (имена = имена файлов на сайте)
  telegram.md           анонс
  versions/<gate>-<sha> точные одобренные версии
private/                в Git не попадает: сырые выгрузки, чувствительные материалы
```

## Статусы темы

`proposed` → `selected` (GATE 1 approve) → `in_work` → `published`; либо `rejected`, `parked`. Отклонённые остаются: по ним работает проверка дублей и калибровка.

## Реестр фактов `claims.json`

```json
{"claims": [{"id": "c1", "text": "…", "type": "FACT", "material": true,
             "status": "verified", "source": "путь/URL + фрагмент", "checked_at": "2026-11-13"}]}
```

- `type`: FACT, OBSERVATION, CALCULATED, USER_CLAIM, HYPOTHESIS, EXPERIMENT_PROPOSAL.
- `status`: verified, unverified, limited (сформулировано с оговоркой), removed.
- `material: true` + `unverified` блокирует GATE 5. `verified` без `source` — ошибка. Маркеры `[НУЖНО ПОДТВЕРДИТЬ`, `TODO:` в тексте — блокер.

## Гейты

| Gate | Артефакт (хешируется) | Требует |
|---|---|---|
| topic | карточка темы | — |
| draft | `draft.md` | статья начата по выбранной теме |
| concepts | `visuals/concepts.md` | действующий draft |
| visuals | файлы `visuals/final/` | действующие draft + concepts; при `count: 0` — `visuals-none` |
| site | статья + картинки в smr-web (без строк status/publishedAt) | draft/concepts/visuals, факты, `check` ok, preview ok — всё на текущей версии |
| telegram | `telegram.md` | сайт `live` после verify-live |

`decide <gate> approve` — только с `--quote` (слова владельца). `reject` / `revise` / `park` — только с `--reason`. Изменение артефакта после одобрения автоматически снимает действие одобрения.

## Команды

```bash
J="python3 <skill>/scripts/journal.py"
$J status [--slug S]                       # где мы и что дальше
$J sources-add --kind repo|github|notes|articles|telegram --path P --access private|public   # github: owner/repo, читает заголовки коммитов через gh
$J scan --days 30 --web nnsmbd/smr-web     # сводка сигналов → runs/*-signals.md (--web: папка или GitHub-репо)
$J run-open [--mode manual|auto]           # → run-id
$J topic-add --run R --file card.json      # валидирует карточку; максимум 5 за запуск
$J run-close --run R [--note "почему 0"] [--gap …] [--question …]
$J dupes --title "…" --web nnsmbd/smr-web  # пересечения с темами и статьями
$J decide topic approve|reject|park --topic T --quote/--reason
$J article-start --topic T --slug S [--format …] [--category …]
$J claims-check --slug S
$J decide draft|concepts|visuals|site|telegram approve|reject|revise --slug S --quote/--reason
$J visuals-none --slug S                   # после утверждённых концепций «count: 0»
$J telegram-skip --slug S --reason "…"
$J assemble --slug S --web <smr-web>       # draft + visuals/final (+ placement.json) → smr-web
$J sync-from-web --slug S [--web <smr-web>]  # правка на сайте (админка) → draft.md; админка = решение владельца
$J check --slug S [--allow-placeholders]   # статика + парсер сайта lib/journal-files.ts
$J check-record --slug S --kind preview --result ok|fail --note "что проверено"
$J publish-prepare --slug S                # после GATE 5: status published + publishedAt
$J verify-live --slug S --url https://ai.bysmr.uz/S
$J publish-record --slug S --target site|telegram --status live|failed|not_deployed|posted|not_posted
$J decisions --last 20                     # недавние решения владельца для калибровки
$J auto status|configure|record-schedule|disable
```

Код выхода 2 — ошибка/запрет с объяснением; 1 — проверка нашла проблемы.
