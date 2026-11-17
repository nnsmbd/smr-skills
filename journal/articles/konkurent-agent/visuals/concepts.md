count: 2

Генератор: Higgsfield (решение владельца 17.11.2026). Дизайн-система: SMR Design System v0.1
(`SMR-design-system.zip`). Референсы лежат в `references/` и прикладываются к генерации как образец
стиля, а не сюжета.

## 1. Обложка · художественный · после заголовка

Смысл: агент собирает огромный поток материала о рынке (реклама, ролики, посты, комментарии),
но этот поток проходит через несколько «остановок» прежде, чем превратиться в понимание.
Главная мысль статьи — «AI делает объём, решения остаются за мной».

Сцена и композиция: слева широкий хаотичный поток фрагментов — вертикальные карточки рекламы,
полосы кадров из видео (кинолента), маленькие пузыри комментариев. Поток летит вправо и проходит
через 6 тонких вертикальных «ворот» (рамок-шлюзов), после каждых ворот становится ровнее
и упорядоченнее. Справа поток упирается в фирменный глаз SMR — радужка из концентрических линий.
Направленная композиция слева направо, как в обложке Task Tracker. Много чёрного пространства.

Референсы:
- `references/task-tracker-art-poster.png` — берём направленный поток в глаз, рваные красные линии,
  фактуру печати, чёрный фон. Не берём самолётик, галочки и часы.
- `references/eye-iris.png` — фактура радужки: концентрические линии, зерно, halftone.

Палитра и ограничения: фон #0A0A0A, бордо #9E2E31 (допустим яркий #C14649 внутри глаза),
светлые элементы #FAFAFA. Без текста, без цифр, без лиц, без логотипов (Instagram, Meta и т.п.),
без роботов и неона. 16:9, 1600×900, итог — WebP до ~600 КБ.

Промпт для Higgsfield (EN — модели лучше держат стиль на английском):

```text
Dark editorial art poster, 16:9, pure black background (#0A0A0A).
A wide chaotic stream of small flat graphic fragments flies from the left edge toward the right:
vertical rectangular ad cards, strips of film frames, tiny speech-bubble shapes, thin lines.
The stream passes through six thin vertical gate frames spaced evenly across the image;
after each gate the fragments become more ordered and aligned, like data being sorted step by step.
On the right the stream flows into a large stylized eye with a textured iris made of
concentric red lines, grain and halftone, framed by sharp ragged brush strokes.
Palette strictly: black, deep burgundy #9E2E31, brighter red #C14649 only inside the iris,
off-white #FAFAFA accents. Analog screen-print texture, sharp directional strokes,
lots of negative space on the left and top. Minimal, graphic, editorial, not 3D.
No text, no letters, no numbers, no logos, no human faces, no robots, no neon, no glassmorphism,
no fake UI screenshots.
```

Negative (если поле есть): `text, letters, numbers, watermark, logo, face, person, robot, brain,
neon glow, 3d render, glassmorphism, ui screenshot, gradient background, blue, purple`

Референсы для загрузки в Higgsfield: `task-tracker-art-poster.png` (стиль), `eye-iris.png` (фактура глаза).

Alt: «Поток рекламных карточек, кадров видео и комментариев проходит через шесть рамок
и упорядочивается, прежде чем попасть в красный глаз».

## 2. Схема «Шесть этапов с остановками» · информационный · раздел «Как он работает сейчас»

Что показывает: 6 этапов исследования по порядку; после каждого — остановка, где агент ждёт моего «ок».

Элементы и подписи (точный текст):
- Заголовок: «Как работает konkurent»
- Блоки (номер Geist Mono, название Unbounded):
  01 План · 02 Наш бренд и аудитория · 03 Выбор конкурентов · 04 Реклама ·
  05 Instagram и покупатели · 06 Итоговый отчёт
- Между блоками — бордовый маркер остановки с подписью «стоп · моё «ок»»
- Внизу строка Geist Mono: «агент собирает и разбирает → отчёт по этапу → я принимаю → следующий этап»

Композиция: как `references/task-tracker-system-diagram.png` — тёмные блоки #111111, рамки #262626,
бордовые соединения, светлый текст. Две строки по 3 блока или одна лента-«змейка».

Чем делать: рекомендую код (HTML/SVG → WebP через `render_visual.mjs`) — кириллица и шрифты
будут точными. Генераторы часто ломают русский текст. Если всё же через Higgsfield — промпт ниже,
и тогда текст надо проверять по буквам.

Промпт для Higgsfield (запасной вариант):

```text
Clean dark technical diagram, 16:9, black background #0A0A0A.
Six rounded rectangular blocks (#111111 fill, thin #262626 border) arranged in two rows of three,
connected left-to-right and top-to-bottom by thin burgundy (#9E2E31) lines.
Between every two blocks a small burgundy stop marker (octagon-like dot).
Each block has a small monospace number (01–06) and a bold geometric sans label in Russian:
"План", "Наш бренд и аудитория", "Выбор конкурентов", "Реклама", "Instagram и покупатели", "Итоговый отчёт".
Title top-left in large bold geometric sans: "Как работает konkurent", short burgundy line above it.
Off-white text #FAFAFA, minimal icons, lots of spacing, editorial, flat, no 3D, no gradients,
no logos, no faces.
```
