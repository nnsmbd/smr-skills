# voice - паспорт голоса Самира

Один голос на все навыки контента. `~/golos` - ссылка на эту папку (её ставит
`scripts/install-voice-skills.sh`), поэтому правки, которые `anti-ai` и `scenarist` пишут в
`~/golos/tak-ne-govoryat.md`, сразу лежат в репозитории и коммитятся как обычные файлы.

| Файл | Что это | Кто меняет |
|---|---|---|
| `obrazcy/` | живые тексты Самира, по файлу на текст | агент по просьбе Самира, только тексты Самира |
| `pasport.json` | цифры голоса | `python3 ~/.claude/skills/anti-ai/scripts/pasport.py ~/golos/obrazcy --out ~/golos/pasport.json` |
| `pasport.md` | словесный паспорт с дословными примерами | агент по образцам, правки Самира главнее |
| `tak-ne-govoryat.md` | личная база «так не говорят» | только правки Самира и находки слепого проверяющего |
| `brands/<бренд>/` | паспорта клиентских брендов (тот же набор файлов) | для сценариев и текстов от лица бренда |

## Как это связано с writer

`writer` остаётся главным источником правил голоса: `voice-core.md`, `corpus/voice-cues.md`,
одобренные Самиром пункты. `voice/` - рабочая база для программ `anti-ai` и `scenarist`:
цифры, образцы целиком и личная база правок. Новое правило голоса, которое Самир утвердил,
идёт в `writer` (по `learn-from-edits.md`); правка фразы - строкой в `tak-ne-govoryat.md`.

## Обновление

Раз в месяц-два или после 3-5 новых постов: добавить образцы, пересчитать `pasport.json`,
перечитать `pasport.md`, показать Самиру изменения. Тексты, которые целиком написала
нейросеть и Самир не правил и не проверял, в образцы не класть.

## Образцы

Посты - по одному файлу на тему (короткие посты одного дня склеены). Без дублей репостов
(seemorereal/125, 215, 222, 282, 299), служебных сообщений и самого бланка чек-листа в 118.
Статьи - текст с сайта без frontmatter, картинок и блока загрузки.

| Файл | Источник |
|---|---|
| `site-2026-09-07-task-tr4cker.md` | https://ai.bysmr.uz/task-tr4cker, 2026-09-07 |
| `site-2026-11-17-konkurent-agent.md` | https://ai.bysmr.uz/konkurent-agent, 2026-11-17 |
| `site-2026-11-23-portfolio.md` | https://ai.bysmr.uz/portfolio, 2026-11-23 |
| `tg-2024-10-13-tseli-i-sravnenie.md` | https://t.me/seemorereal/29, https://t.me/seemorereal/31, 2024-10-13 |
| `tg-2024-10-21-odin-trafik-i-tov.md` | https://t.me/seemorereal/36, https://t.me/seemorereal/37, https://t.me/seemorereal/38, 2024-10-21 |
| `tg-2024-11-12-prilozheniya-produktivnosti.md` | https://t.me/seemorereal/45, 2024-11-12 |
| `tg-2025-07-10-chek-list-osoznannosti.md` | https://t.me/seemorereal/117, https://t.me/seemorereal/118, https://t.me/seemorereal/119, 2025-07-10 |
| `tg-2025-11-27-bullet-journal.md` | https://t.me/seemorereal/166, 2025-11-27 |
| `tg-2025-12-09-portfolio-v-telegram.md` | https://t.me/seemorereal/171, https://t.me/seemorereal/172, https://t.me/seemorereal/173, 2025-12-09 |
| `tg-2025-12-31-opory.md` | https://t.me/seemorereal/179, 2025-12-31 |
| `tg-2026-01-01-400-marketologov-i-tseli.md` | https://t.me/seemorereal/182, https://t.me/seemorereal/183, 2026-01-01 |
| `tg-2026-01-06-tseli-proga.md` | https://t.me/seemorereal/187, 2026-01-06 |
| `tg-2026-03-03-task-tracker-zapusk.md` | https://t.me/seemorereal/210, https://t.me/seemorereal/242, 2026-03-03 |
| `tg-2026-10-21-stagnatsiya-po-postam.md` | https://t.me/seemorereal/280, 2026-10-21 |
| `tg-2026-10-24-vse-lyudi-neobychnye.md` | https://t.me/seemorereal/286, 2026-10-24 |
| `tg-2026-11-17-anons-konkurent-agent.md` | https://t.me/seemorereal/294, 2026-11-17 |
| `tg-2026-11-23-anons-portfolio.md` | https://t.me/seemorereal/296, https://t.me/seemorereal/297, 2026-11-23 |
