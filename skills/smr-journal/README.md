# smr-journal

Персональный редакционный маршрут журнала [ai.bysmr.uz](https://ai.bysmr.uz) по спецификации [`docs/smr-journal-spec.md`](../../docs/smr-journal-spec.md) (v1.0). Вход для агента — [SKILL.md](SKILL.md).

## Установка

```bash
bash skills/smr-journal/scripts/install.sh --target both     # Claude Code (~/.claude/skills) и Codex (~/.codex/skills)
bash skills/smr-journal/scripts/install.sh --target claude --force   # обновление с резервной копией
```

Нужно: Python 3.9+ (стандартная библиотека), для схем — Node 20+, Google Chrome и установленные зависимости smr-web (`npm ci`: оттуда берётся `playwright-core`).

## Первый запуск

1. Владелец выбирает, где хранить рабочую базу (приватный Git) — см. [references/state.md](references/state.md).
2. `python3 ~/.claude/skills/smr-journal/scripts/journal.py init --base <путь> --remember`
3. Источники сигналов: `journal.py sources-add --kind repo --path ~/orca/smr-skills` и т. п.
4. В чате: «найди темы для журнала» или «продолжи статью» — агент начинает с `journal.py status`.

## Проверки

```bash
python3 -m unittest discover -s skills/smr-journal/tests
SMR_WEB=<чистая копия smr-web с node_modules> python3 -m unittest discover -s skills/smr-journal/tests   # + реальный парсер сайта
```

Тесты используют временные папки и фиктивный сайт: ничего не публикуют и не пишут в Telegram.

## Что встроено, а что нет

| Работает и проверено | Не встроено (делает агент доступными инструментами или владелец) |
|---|---|
| база, темы 0–5, решения с причинами, гейты с SHA-256, реестр фактов, продолжение в новой сессии | генерация изображений ChatGPT |
| сборка в `content/journal` + `public/blog/articles`, проверка статьи парсером сайта, защита чужих правок | отправка поста в Telegram |
| рендер схем HTML/SVG → WebP через Chrome | создание расписания автопоиска |
| подготовка публикации и проверка живой страницы | деплой (`smr-web/scripts/deploy.sh`) |
