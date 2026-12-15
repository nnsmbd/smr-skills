# last30days в smr-skills

Копия скилла из [mvanhorn/last30days-skill](https://github.com/mvanhorn/last30days-skill), версия 4.10.0, коммит `8f7ae4f` (11.12.2026), лицензия MIT — [LICENSE](LICENSE). Изменений в тексте нет. Папка `assets/` (14 МБ демо-картинок и mp3) не взята: скилл её не использует.

Основная установка — плагин Claude Code (имя вызова `last30days:last30days`), его вызывает `learn` в утреннем режиме:

```bash
claude plugin marketplace add mvanhorn/last30days-skill
claude plugin install last30days@last30days-skill
```

Эта копия — резерв и фиксация версии. Без плагина (Codex и др.): `cp -R skills/last30days ~/.agents/skills/`. Нужен Python 3.12+.

Обновление: после обновления плагина повторить копию из `~/.claude/plugins/cache/last30days-skill/last30days/<версия>/skills/last30days/` без `assets/`, обновить версию и коммит здесь.
