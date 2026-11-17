# Видеонавыки

| Вызов | Задача | Источник |
| --- | --- | --- |
| `$ghostedit` | Монтаж talking-head ролика из сырых дублей | [Ghost Editor](https://github.com/kurbaitaev/ghost-editor) |
| `$ffmpeg` | Локальная обработка и проверка видео и звука | [FFmpeg Skill](https://github.com/kajisho5/ffmpeg-skill) |
| `$hyper` | Создание анимированных HTML-сцен и рендер видео | [HyperFrames](https://github.com/heygen-com/hyperframes) |
| `$shorts` | Нарезка длинного видео на вертикальные клипы | [Claude Shorts](https://github.com/AgriciDaniel/claude-shorts) |
| `$openmon` | Видеопроизводство из нескольких этапов | [OpenMontage](https://github.com/OpenMontageInc/OpenMontage) |

## Установка в Codex

Из корня `smr-skills` подготовьте исходные проекты и скопируйте навыки в каталог профиля:

```bash
bash skills/video/install-runtimes.sh
mkdir -p ~/.agents/skills
for name in ghostedit ffmpeg hyper shorts openmon; do
  target="$HOME/.agents/skills/$name"
  if [ -e "$target" ] || [ -L "$target" ]; then
    printf 'Already exists: %s\n' "$target"
    continue
  fi
  cp -R "skills/video/$name" "$target"
done
```

## Установка в Claude Code

Те же обёртки, другой каталог профиля. Исходники общие с Codex (`~/.local/share/smr-video-skills`):

```bash
bash skills/video/install-runtimes.sh
for name in ghostedit ffmpeg hyper shorts openmon; do
  target="$HOME/.claude/skills/$name"
  [ -e "$target" ] && { printf 'Already exists: %s\n' "$target"; continue; }
  cp -R "skills/video/$name" "$target"
done
```

В Claude Code рядом могут стоять навыки `hyperframes*` из плагина HeyGen: `hyper` — закреплённая версия для SMR, вызывать её явно.

Версии закреплены в [sources.tsv](sources.tsv). Исходники остаются в `~/.local/share/smr-video-skills` с лицензиями авторов. Для обновления сохраните прежнюю папку и установите новую ревизию из обновлённого списка.

Перед первым заданием проверьте зависимости выбранного этапа по документации исходного проекта. FFmpeg использует Python 3.10+, FFmpeg 6.1+ и ffprobe. HyperFrames использует Node.js и CLI. Ghost Editor, Claude Shorts и OpenMontage могут требовать дополнительные Python-пакеты, модели или Remotion. Внешние аккаунты, медиатеки и ключи настраиваются для конкретной задачи.
