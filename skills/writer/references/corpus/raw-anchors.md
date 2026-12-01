# Raw Anchors

This is the compact provenance index for current evidence. Preserve full supplied originals externally when available; do not use this file as the normal drafting context.

## `tg-task-tracker-launch-001`

```yaml
content_id: task-tracker-launch
channel: telegram
source_type: user-original
approval: approved
canonical: true
derived_from: null
```

Evidence excerpts:

> целуйте мониторы, бот в сети

> Сделал Task Tracker с помощью вайбкодинг, чая с ромашками и не пониманием что такое handler/fallback/callback

> пока бот работает у меня локально (на моем маке), поэтому доступен, когда у меня включен мак.

## `tg-bullet-journal-001`

```yaml
content_id: bullet-journal-system
channel: telegram
source_type: user-original
approval: approved
canonical: true
derived_from: null
```

Evidence excerpt:

> BULLET JOURNAL: Инструмент который превращает хаос в систему 🙂
>
> А если на русском то тупо блокнот с черными точками внутри.

## `tg-reflection-supports-001`

```yaml
content_id: personal-supports
channel: telegram
source_type: user-original
approval: approved
canonical: true
derived_from: null
```

Evidence excerpt:

> Пока что это мысли вслух, в будущем разберу детально и распишу

## `feedback-task-tracker-structure-001`

```yaml
content_id: task-tracker-personal-os
channel: site-blog
source_type: explicit-feedback
date: 2026-08-13
approval: approved
canonical: false
derived_from: task-tracker-site-ai-draft-001
```

Evidence excerpt:

> почему в статье про бота я рассказываю про коммиты и изменения? сценарий статьи бы выглядел так: хук, что такое таск трекер и зачем, техничка, основные функции и их описание краткое, где что делало ии, дальнейшие улучшения, чему меня научил этот бот.

## `feedback-rejected-technical-metaphor-001`

```yaml
content_id: task-tracker-personal-os
channel: site-blog
source_type: explicit-feedback
date: 2026-08-13
approval: rejected
canonical: false
derived_from: assistant-rewrite-suggestion-001
```

Rejected model text:

> День куда-то уезжал сам, а задачи продолжали занимать оперативную память в голове.

User feedback:

> вот это убрать, не смешно плюс не в моем стиле

## `site-konkurent-agent-final-001`

```yaml
content_id: konkurent-agent
channel: site-blog
source_type: user-edited
date: 2026-11-17
approval: approved
canonical: true
derived_from: site-konkurent-agent-ai-draft-002
location: nnsmbd/smr-skills journal/articles/konkurent-agent/draft.md @ 835ef52 (AI drafts: ffc66ef, 4ace756); live https://ai.bysmr.uz/konkurent-agent
```

Samir rewrote the AI draft himself and approved the result (GATE 2). Observed edits: every `—` became ` - `; `Meta Ads Library` → `Фейсбук`, `Instagram` in running text → `инста`, `подписи` → `текста`; `глупый` → `тупой`, `динамичные ролики с продуктом` → `крутые видео`; added `Да, ужас.` after the key number; cut the sections «Что сломалось по дороге» and «Ограничения»; earlier asked to remove the findings block. Explicit feedback during drafting: the central idea is «я, таргетолог, собрал агента, который делает X»; the drafts were too polished; invented details (a joke, «за неделю», «пять минут», «название придумывал мучительно», «бесит») had to go.

## `tg-konkurent-agent-announce-001`

```yaml
content_id: konkurent-agent
channel: telegram
source_type: user-edited
date: 2026-11-17
approval: approved
canonical: false
derived_from: tg-konkurent-agent-ai-draft-001
location: nnsmbd/smr-skills journal/articles/konkurent-agent/telegram.md @ 9598830 (AI draft: 266db28)
```

Published by Samir in t.me/bysmruz. Edits to the AI draft: removed the «Что я из этого вынес» list; moved the link into the last sentence («…без меня - ссылка на статью (url)»). Final length 917 characters.

## `feedback-journal-edits-approved-001`

```yaml
content_id: konkurent-agent
channel: core
source_type: explicit-feedback
date: 2026-11-18
approval: approved
canonical: false
derived_from: site-konkurent-agent-final-001
```

Samir approved all thirteen proposed learnings from the konkurent-agent edits:

> пункты 1-13 утверждаю

