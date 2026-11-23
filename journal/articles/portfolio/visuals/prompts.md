# Промпты обложки portfolio-site

Утверждено (GATE 3): генерируем все три варианта A, B, C, владелец выбирает одну обложку.
Сначала ChatGPT, затем Higgsfield. Референсы прикладывать к каждому запросу как образец стиля, не сюжета:
- references/konkurent-cover-v2.webp - фактура печати, halftone, коллажность, много чёрного слева
- references/task-tracker-cover.webp - направленная композиция, рваные красные штрихи, глаз
- references/eye-iris.png - фактура радужки фирменного глаза

Файлы результата: visuals/final/cover-a.webp, cover-b.webp, cover-c.webp (после выбора - cover.webp).

---

## ChatGPT

Как пользоваться: новый чат → приложить 3 референса → вставить «Блок дизайн-системы» + промпт варианта.
Один вариант = один запрос. Если формат вышел не 16:9 - написать «сделай горизонтально 16:9, сцену не меняй».

### Блок дизайн-системы (вставлять перед каждым вариантом)

```text
Create a cover image for an article in my design journal. Follow my design system strictly.

DESIGN SYSTEM — SMR
- Background: near-black #0A0A0A, large areas of pure empty black (negative space).
- Surfaces: #111111; thin borders/lines: #262626.
- Accent: deep burgundy #9E2E31. Brighter red #C14649 only inside the eye's iris, sparingly.
- Light elements: off-white #FAFAFA, used rarely, as small highlights.
- No other colours: no blue, purple, green, yellow, no gradients across the background.
- Style: minimal dark editorial art poster. About 95% calm editorial, 5% experimental brand detail.
- Texture: analog screen-print, grain, halftone dots, slightly ragged burgundy brush strokes.
- Brand motif: a stylized eye whose iris is made of concentric red lines with grain and halftone
  (see the attached eye reference).
- The attached images are STYLE references only (texture, palette, composition) — do not copy their subjects.

HARD REQUIREMENTS
- Horizontal 16:9 (wide), the subject sits in the right two-thirds, the left third stays mostly black.
- No text, no letters, no numbers, no words in any language, no UI labels.
- No human faces, no people, no robots, no brains, no hands typing.
- No logos (no Tilda, Next.js, GitHub, Apple, Chrome or any other).
- No neon glow, no 3D render, no glassmorphism, no realistic fake screenshots.
- Flat graphic, print-like, not photographic.
```

### Вариант A. «Восемь первых экранов»

```text
SCENE: one simple browser window frame (just a thin rectangle outline with a top bar, no logos,
no text). Inside it: a plain off-white silhouette block where a portrait photo would be
(an abstract rounded shape, NOT a person, no face) and one thick burgundy bar where a headline would be.
This same window is repeated 8 times as semi-transparent overlapping layers, each shifted slightly:
moved right, moved left, scaled up, cropped at the middle, squeezed in height — like onion-skin
film frames of the same layout adjusted again and again. The layers create a restless, obsessive rhythm.
In the lower right corner, a small stylized SMR eye with a red concentric iris quietly watches the pile.
Mood: endless polishing of one first screen.
```

### Вариант B. «Сайт, который никто не видел»

```text
SCENE: a vast empty black space. Slightly right of centre floats one single, perfectly composed
website window — clean geometric blocks in #111111 and burgundy, glowing faintly off-white at the edges
(no text, no logos, no realistic UI). It is finished and beautiful, but completely isolated.
Around it, thin ragged burgundy threads (like links or roads) come from the edges of the image
toward the window — and every thread breaks off before reaching it, leaving small torn ends and gaps.
Far in the background, a large stylized SMR eye with a red concentric iris is half-closed, not looking at the window.
Mood: a polished thing nobody has been shown yet. Quiet, a bit melancholic, not sad.
```

### Вариант C. «Глаз из правок»

```text
SCENE: a large stylized SMR eye on the right side of the image, cropped by the right edge.
Its iris is built from hundreds of thin concentric rings, like tree growth rings.
Each ring is made of tiny torn fragments of web interface shapes: pieces of buttons, card outlines,
image frames, thin bars — all abstract, no text, no icons, no logos.
Outer rings are rough and chaotic, inner rings become more orderly. The pupil is empty pure black.
Burgundy and black dominate, with rare off-white fragments; halftone and grain everywhere.
Continue the collage style of the attached konkurent cover reference.
Mood: one thing improved in circles, over and over.
```

---

## Higgsfield

Те же сцены, укороченные. Референсы те же. Negative (если есть поле):
`text, letters, numbers, watermark, logo, face, person, robot, brain, neon glow, 3d render, glassmorphism, ui screenshot, gradient background, blue, purple, green`

### A

```text
Dark editorial art poster, 16:9, black background #0A0A0A, left third empty.
One simple browser window outline with a top bar, inside an abstract off-white portrait-shaped block (not a person)
and a thick burgundy headline bar. The same window repeated 8 times as semi-transparent overlapping layers,
each shifted, scaled or cropped, like onion-skin film frames of one layout adjusted again and again.
Small stylized eye with concentric red iris in the lower right corner watching.
Palette strictly black, burgundy #9E2E31, red #C14649 only in the iris, off-white #FAFAFA accents.
Analog screen-print texture, grain, halftone, ragged burgundy strokes. Flat, graphic, minimal.
No text, no numbers, no logos, no faces.
```

### B

```text
Dark editorial art poster, 16:9, vast black space #0A0A0A.
One single perfectly composed abstract website window floating right of centre, geometric blocks in dark grey and burgundy,
faint off-white edge light, finished but isolated. Thin ragged burgundy threads come from the image edges toward it
and every thread breaks off before reaching it, torn ends and gaps.
Large stylized eye with concentric red iris far in the background, half-closed, looking away.
Palette strictly black, burgundy #9E2E31, red #C14649 only in the iris, off-white accents.
Screen-print texture, grain, halftone. Flat, graphic, minimal, quiet mood.
No text, no numbers, no logos, no faces.
```

### C

```text
Dark editorial collage poster, 16:9, black background #0A0A0A, left side mostly empty.
Large stylized eye on the right, cropped by the right edge. Its iris is made of hundreds of thin concentric rings
like tree growth rings, each ring built from tiny torn fragments of abstract web interface shapes:
button pieces, card outlines, image frames, thin bars. Outer rings chaotic, inner rings orderly, empty black pupil.
Palette strictly black, burgundy #9E2E31, red #C14649, rare off-white fragments.
Screen-print collage texture, grain, halftone. Flat, graphic.
No text, no numbers, no logos, no faces.
```

---

## Alt-тексты (для выбранного)

- A: «Одно окно сайта, повторённое восемь раз со сдвигом слоями, и маленький красный глаз, который на это смотрит»
- B: «Идеально собранное окно сайта в пустоте, красные нити-ссылки обрываются, не дойдя до него»
- C: «Красный глаз, радужка которого собрана из колец обрывков интерфейса: кнопок, карточек, рамок»
