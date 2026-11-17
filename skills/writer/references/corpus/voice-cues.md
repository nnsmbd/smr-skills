# Voice Cues

These cues are executable summaries backed by [raw-anchors.md](raw-anchors.md). Do not treat missing channel evidence as permission to invent a style.

## Approved core cues

```yaml
- cue_id: core-honest-limitation-001
  layer: structure
  scope: core
  rule: State a material limitation instead of hiding it; answer the reader's immediate concern when possible.
  status: approved
  evidence: {source_id: tg-task-tracker-launch-001, evidence_type: user-original}

- cue_id: core-no-performative-tech-jokes-001
  layer: voice-marker
  scope: core
  rule: Do not add technical metaphors solely to sound witty or programmer-like.
  status: approved
  evidence: {source_id: feedback-rejected-technical-metaphor-001, evidence_type: explicit-rejection}
```

## Approved core cues (konkurent-agent learnings, 2026-11-18)

```yaml
- cue_id: core-hyphen-dash-001
  layer: syntax
  scope: core
  rule: Use a spaced hyphen ` - ` where Russian prose takes a dash. Do not use `—` in blog, Telegram, or Instagram text. Ranges in numbers (`май–октябрь`) keep the en dash.
  status: approved
  evidence: {source_id: site-konkurent-agent-final-001, evidence_type: user-edited}

- cue_id: core-colloquial-platforms-001
  layer: lexicon
  scope: core
  rule: In running text name platforms the way Samir says them - `инста`, `Фейсбук`, `комменты`, `текста к постам`. Keep official names (`Instagram`, `Meta`) in lists, metrics, and terms where precision matters.
  status: approved
  evidence: {source_id: site-konkurent-agent-final-001, evidence_type: user-edited}

- cue_id: core-owner-reaction-001
  layer: voice-marker
  scope: core
  rule: One short honest reaction after the key result (`Да, ужас.`) fits Samir. Do not write it for him - use one only when the source contains it; otherwise leave the fact without a reaction.
  status: approved
  evidence: {source_id: site-konkurent-agent-final-001, evidence_type: user-edited}

- cue_id: core-plain-blunt-words-001
  layer: lexicon
  scope: core
  rule: Prefer the blunt everyday word over the careful one (`тупой` over `глупый`, `крутые видео` over `динамичные ролики с продуктом`), unless it changes the meaning.
  status: approved
  evidence: {source_id: site-konkurent-agent-final-001, evidence_type: user-edited}
```

## Approved Telegram cues

```yaml
- cue_id: tg-article-announce-001
  layer: structure
  scope: telegram
  rule: An article announcement is `number or fact hook → who I am and why → the one key idea → link inside the last sentence`. No list of lessons - they stay in the article. Aim for about 600-1000 characters.
  status: approved
  evidence: {source_id: tg-konkurent-agent-announce-001, evidence_type: user-edited}

- cue_id: tg-launch-personality-001
  layer: voice-marker
  scope: telegram
  rule: A rare playful or absurd launch line is allowed when grounded in a real shipped result.
  status: approved
  evidence: {source_id: tg-task-tracker-launch-001, evidence_type: user-original}

- cue_id: tg-process-triad-001
  layer: rhythm
  scope: telegram
  rule: A three-part process detail may end with an honest self-deprecating admission; do not turn it into a quota.
  status: approved
  evidence: {source_id: tg-task-tracker-launch-001, evidence_type: user-original}

- cue_id: tg-plain-translation-001
  layer: structure
  scope: telegram
  rule: A serious description may be followed by a blunt plain-language translation when it clarifies rather than merely jokes.
  status: approved
  evidence: {source_id: tg-bullet-journal-001, evidence_type: user-original}
```

## Approved site-blog cues

```yaml
- cue_id: site-personal-build-structure-001
  layer: structure
  scope: site-blog
  rule: In a personal build story, do not add separate sections for a bug list, a limitations list, or detailed findings. Weave one material limitation into the text as a sentence; leave the rest out.
  status: approved
  evidence: {source_id: site-konkurent-agent-final-001, evidence_type: user-edited}

- cue_id: site-no-bold-001
  layer: lexicon
  scope: site-blog
  rule: No bold emphasis in the article body; let sentence order carry the stress.
  status: approved
  evidence: {source_id: site-konkurent-agent-final-001, evidence_type: user-edited}

- cue_id: site-promise-first-structure-001
  layer: structure
  scope: site-blog
  rule: Build the section order from the article's promise; do not turn a product story into a commit log because repository facts are available.
  status: approved
  evidence: {source_id: feedback-task-tracker-structure-001, evidence_type: explicit-feedback}
```

## Provisional channel status

Instagram, Threads, and X currently have no approved Samir-specific cues. Use platform adapters conservatively and learn from future edits.
