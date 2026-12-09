# Шаги 7–9. Сборка, сайт, Telegram

Вход: действующие GATE 2, 3, 4 (или 4 не применяется при 0 изображений).

## Контракт smr-web (актуальный)

- Статья: `content/journal/<slug>.md`, разбор — `lib/journal-files.ts` (источник истины формата).
- Картинки: `public/blog/articles/<slug>/…webp` → на сайте `/blog/articles/<slug>/…`.
- Frontmatter: title, slug (= имя файла), status (`draft` | `published`), category (AI / DEVELOPMENT / SYSTEMS / MARKETING / PRODUCT / NOTES), publishedAt (для published), updatedAt, readingMinutes, description, excerpt, cover, coverAlt, spoilers, aliases.
- Тело: только `## разделы`; картинка — строка `![alt](/blog/articles/<slug>/x.webp "подпись")`; `![alt]()` — плейсхолдер, виден на опубликованной странице.
- Черновик виден только локально (`ai.localhost`), на проде — нет. Админка статей не редактирует. Старый адаптер через админку не использовать.

## Шаг 7. Сборка и предпросмотр

Работать **не в папке владельца**, если там незакоммиченные правки: отдельный worktree от `origin/main`.

```bash
WEB=<smr-web>                         # папка владельца, только для git-команд
git -C "$WEB" fetch origin
git -C "$WEB" worktree add --detach /tmp/smr-journal-S origin/main
ln -s "$WEB/node_modules" /tmp/smr-journal-S/node_modules   # если зависимости стоят у владельца
journal.py assemble --slug S --web /tmp/smr-journal-S
journal.py check --slug S
```

`assemble` берёт только одобренные `draft.md` и `visuals/final/`, не перезаписывает файл, изменённый кем-то после прошлой сборки. `check`: frontmatter, разделы, существование картинок и их размер, ссылки, маркеры неподтверждённого, плейсхолдеры, затем настоящий парсер сайта. Ошибки — исправить в базе статьи (текст → снова GATE 2; картинки → GATE 4), пересобрать.

Предпросмотр — реальный рендер:

```bash
cd /tmp/smr-journal-S && npx next dev -p 3301      # фоновой задачей
# открыть http://ai.localhost:3301/S — desktop и телефон: текст, картинки, обложка, спойлеры, ToC
journal.py check-record --slug S --kind preview --result ok --note "desktop+mobile, 2 картинки, без переполнения"
```

Браузер недоступен — так и записать (`--result fail --note "браузер недоступен"`) и сказать владельцу: без предпросмотра GATE 5 не запрашивается.

Показать владельцу итог сборки: ссылка на локальный предпросмотр/скриншоты, что проверено, что нет.

### Переделка уже опубликованной статьи (урок portfolio, 09.12.2026)

- **Сначала `sync-from-web`, потом правка текста.** `sync-from-web` перезаписывает `draft.md` версией с сайта: если запустить его после новой версии, она затрётся (восстанавливать из коммита базы). Поэтому до переделки - `git pull` smr-web и `sync-from-web`, затем новая версия поверх.
- Если владелец решил убрать правку из админки (например, `spoilers`), её удаляют в файле сборки до `assemble` - только по его прямым словам.
- Для обновления: оставить исходный `publishedAt`, добавить `updatedAt` - **до** `decide site approve`. Любая правка файла после GATE 5 меняет SHA, и `publish-record` откажет.

## Шаг 8. GATE 5 и публикация сайта

Спросить **отдельное** разрешение на публикацию. Одобрение текста или визуалов им не является.

```bash
journal.py decide site approve --slug S --quote "<слова владельца>"
journal.py publish-prepare --slug S          # status: published, publishedAt: сегодня
cd /tmp/smr-journal-S
npm run typecheck && npm test                # проверки сайта
git add content/journal/S.md public/blog/articles/S
git commit -m "content(journal): S"          # + строка Co-Authored-By по правилам среды
git push origin HEAD:main                    # только fast-forward; не прошёл — остановиться и сказать
SMR_SSH_KEY=~/.ssh/smr_vps_187_7_70_33_ed25519 ./scripts/deploy.sh
journal.py verify-live --slug S --url https://ai.bysmr.uz/S
journal.py publish-record --slug S --target site --status live --url https://ai.bysmr.uz/S --commit <sha>
```

- Деплой или проверка недоступны (нет ключа, сеть, сервер) — `publish-record --status not_deployed --note "<причина>"`, сообщить владельцу. Не называть статью опубликованной.
- `verify-live` нашёл проблему — `--status failed`, разобрать; не скрывать.
- После прошедшего деплоя `live` записывается только при `verify-live` ok.
- Коммитить только файлы статьи. Ни reset, ни force-push, ни правок чужих файлов. Порядок деплоя — `smr-web/CLAUDE.md` и `DEPLOYMENT.md`.
- После: `git -C "$WEB" worktree remove /tmp/smr-journal-S` (сначала убрать симлинк node_modules).

## Шаг 9. Telegram

Только для подходящей статьи (иначе `journal.py telegram-skip --slug S --reason "…"`). Канал https://t.me/bysmruz.

1. Через `writer` (канал telegram, профиль «Article announcement») — самостоятельный пост: заход с факта → кто я и зачем → одна главная мысль → ссылка внутри последней фразы. Без списка уроков — они в статье. Ориентир 600–1000 знаков. Не копия текста. Доп. ценность (чек-лист, гайд) — только если она реально существует.
2. Сохранить в `telegram.md` (шаблон `templates/telegram.md`), показать владельцу.
3. **GATE 6** — отдельное разрешение: `journal.py decide telegram approve --slug S --quote "…"`.
4. Интеграции с Telegram в скилле нет. Если в среде есть подключённый инструмент публикации — использовать его; иначе владелец публикует сам. Записать факт: `publish-record --target telegram --status posted --url <ссылка на пост>` или `not_posted`.
5. Если владелец опубликовал свой вариант — сохранить его в `telegram.md` вместо черновика (черновик остаётся в истории git) и разобрать правки через `writer` `learn-from-edits`.

## Правки из админки сайта

В админке (`admin.bysmr.uz` → Материалы → Редактировать) владелец сам меняет заголовок, подтексты, обложку, статус и скрытые слова. Сохранение — коммит в `main` smr-web с текстом «правка из админки» и сразу на сайте, без деплоя. После такой правки база отстаёт от сайта, и следующая `assemble` откажется работать. Перед любой новой сборкой статьи:

```bash
git -C <smr-web> pull --ff-only    # или чистый worktree от origin/main
journal.py sync-from-web --slug S --web <smr-web>
```

Коммит из админки записывается как решение владельца (GATE 2 и GATE 5, `source: admin`) с цитатой-ссылкой на коммит. Любая другая правка на сайте синхронизируется, но текст нужно заново показать владельцу.

Деплой с Мака: `deploy.sh` откажется выкатывать HEAD без свежих коммитов из `origin/main` — сначала подтянуть `main`.

## Финал

Коммит базы, короткий отчёт владельцу: что опубликовано и где, что проверено, что осталось.
