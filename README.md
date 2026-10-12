# smr-skills

Доступ к VPS, статус размещения и восстановление: [DEPLOYMENT.md](DEPLOYMENT.md).

## Статейник 2.0.1

[Навык](skills/statejnik/SKILL.md) для подготовки и проверки статей. Требует Python 3.8+; анализ предоставленных SEO/HTML-данных — Node 20+.

Пакет размещён в приватном `nnsmbd/smr-skills` с подтверждённым Samir отдельным разрешением автора на размещение в этом репозитории. Условия [LICENSE.md](skills/statejnik/LICENSE.md) и [GIFT-LICENSE.md](skills/statejnik/GIFT-LICENSE.md) сохранены; разрешение не означает открытого распространения.

Персональная `LICENSE.txt`, настройки, образцы голоса, фото и зависимости в Git не входят. Для проверенной установки нужна собственная персональная `LICENSE.txt` версии 2.0.1: разместите её локально в `skills/statejnik/`, затем выполните [INSTALL.md](skills/statejnik/INSTALL.md). Пример для Codex из корня репозитория:

```bash
python3 skills/statejnik/tools/install-local.py --project /absolute/path/to/content-project --client codex
```

Установщик сверяет исходные файлы по манифесту, сохраняет прежний навык и настройки и устанавливает пакет в `~/.agents/skills/statejnik`. Зависимости и локальные проверки запускаются из установленной папки по INSTALL.md. Сразу после установки агент читает SKILL.md и AUTOPILOT.md и собирает настройки выбранного проекта. Выпуск по умолчанию ручной; CMS, расписание и внешняя публикация требуют отдельной настройки и разрешения.
