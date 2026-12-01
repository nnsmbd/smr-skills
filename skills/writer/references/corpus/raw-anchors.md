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


## `feedback-site-articles-owner-voice-001`

```yaml
content_id: site-blog-corpus
channel: core
source_type: explicit-feedback
date: 2026-12-01
approval: approved
canonical: false
derived_from: null
```

Samir on the three published ai.bysmr.uz articles (konkurent-agent, portfolio, task-tr4cker):

> все они были проверены мной лично. И некоторые моменты я писал сам лично. Поэтому это, собственно, можно сказать, как свидетельство моего голоса.

Consequence: all three live articles count as approved site-blog evidence. Rank stays below `site-konkurent-agent-final-001`, which Samir rewrote line by line: when a cue rests only on portfolio or task-tr4cker, mark it `candidate` until another source repeats it.

## `site-portfolio-final-001`

```yaml
content_id: portfolio
channel: site-blog
source_type: user-edited
date: 2026-11-23
approval: approved
canonical: true
derived_from: site-portfolio-ai-draft (session drafting with Samir's comments)
location: nnsmbd/smr-web content/journal/portfolio.md @ ce60a44; journal/articles/portfolio/draft.md @ 610fcd6; full text voice/obrazcy/site-2026-11-23-portfolio.md; live https://ai.bysmr.uz/portfolio
```

Drafted with the agent in session, reviewed and partly written by Samir (`feedback-site-articles-owner-voice-001`), approved with «публикуй статью» (GATE 2/5). The live body matches the approved draft word for word; the admin edit of 2026-11-24 changed only metadata. Shape: confession hook («Я делал свой сайт-портфолио 4 месяца») → what took the time with real numbers (198 commits, ~32 on the first screen, 8 photo edits in one day) → three advice sections → honest limitation («ссылку на свой сайт я пока нигде публично не выкладывал») → bonus PDF → three questions to the reader.

## `site-task-tr4cker-final-001`

```yaml
content_id: task-tracker-personal-os
channel: site-blog
source_type: user-edited
date: 2026-09-07
approval: approved
canonical: true
derived_from: task-tracker-site-ai-draft-001 + feedback-task-tracker-structure-001
location: nnsmbd/smr-web content/journal/task-tr4cker.md @ 963c6b9; full text voice/obrazcy/site-2026-09-07-task-tr4cker.md; live https://ai.bysmr.uz/task-tr4cker
```

The published Task Tracker article, built on Samir's structural feedback and reviewed by him. Samir's own markers inside: «Рилсы, TikTok (боже упаси) и дофаминовая яма», «Telegram я открываю раз 500 в день — не шутка», «Ведь я креатор от бога и знаю, как называть проекты», «хотя зачем вам это =))», «Спасибо этим красавцам». Uses `—`, which predates the 2026-11-18 rule: do not copy the dash.

## `tg-portfolio-announce-001`

```yaml
content_id: portfolio
channel: telegram
source_type: user-edited
date: 2026-11-23
approval: approved
canonical: false
derived_from: tg-portfolio-ai-draft
location: journal/articles/portfolio/telegram.md; https://t.me/seemorereal/296 and /297
```

Approved with «текст тг утверждаю». Same announcement shape as konkurent-agent: fact hook with numbers → honest limitation → the one lesson → what is in the article → link in the last sentence. Samir's own follow-up post /297: «Главное в статье не вставил ссылку на сайт..» - a self-ironic correction instead of an edit.

## `tg-seemorereal-archive-001`

```yaml
content_id: multiple
channel: telegram
source_type: user-original
date: 2024-10-13 .. 2026-11-23
approval: approved
canonical: true
derived_from: null
location: voice/obrazcy/tg-*.md (index in voice/README.md); https://t.me/seemorereal
```

Full texts of Samir's public posts, collected 2026-12-01 for the voice passport. Strongest evidence of his unedited voice: lowercase stream-of-thought posts («почему раньше я мог пилить посты как нефиг, а щас...»), «тупо», «хз», «короче», emoji polls at the end, self-irony («то ты лох =)», «не фортануло)»). The two 2026-11 announcements in it are agent drafts approved by Samir, counted under their own entries.
