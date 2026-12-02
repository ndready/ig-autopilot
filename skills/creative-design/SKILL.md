---
name: creative-design
description: Visual design rules for carousels, reels and story cards (layout choice per slide, hierarchy, data visuals). Use when planning slides or on-screen text.
---
# Creative design for faceless money content

The brand look is fixed (paper/ink/accent palette, serif headlines, sans body). Design work here is choosing the RIGHT LAYOUT for each idea and writing text that fits it.

## Principles
- One focal point per frame. The biggest thing on screen is the number or the claim, never decoration.
- Hierarchy in 3 levels max: headline (big), support line (medium), label (small).
- Sound-off first: a reel must make sense with the on-screen text alone.
- Thumb-stop cover: 4-8 words, huge, high contrast, a number if possible.
- Consistency builds recognition: same cover style, same progress bar, same handle position.
- White space is a feature. If text needs to shrink below readable, cut words instead.

## Carousel slide layouts (pick per slide with `layout`)
- `cover`: the hook. title 4-10 words; sub = who it's for or the promise (max 10 words).
- `big_number`: one stat that matters. `number` (e.g. "$720"), `label` (what it is, max 8 words), optional `body` (one line of context).
- `compare`: before/after or option A vs B. `bars`: 2-3 items of {"label", "value"} with numbers ($ or %), plus `title`. The renderer draws proportional bars, so values must be real numbers.
- `steps`: a sequence. `title` + `items`: 3-5 short steps (max 7 words each). Numbered automatically.
- `checklist`: things to check/do. `title` + `items`: 3-5 items (max 7 words each). Drawn as tick boxes. Best "save this" slide.
- `math`: the worked example. `title` + `lines`: 2-5 lines like "$2,800 take-home", "- $1,200 rent", "= $1,600 left". The last line is highlighted as the result.
- `text`: plain title + body (max 25 words) when nothing else fits.
- `cta`: title (save/send prompt) + body.

## Recommended carousel arc (8-10 slides)
cover -> text (why it matters, the felt problem) -> big_number (the hidden cost) -> math (worked example) -> steps or compare (how) -> checklist (save slide) -> text or big_number (the payoff) -> cta.
Never use the same layout on two slides in a row except `text`.

## Reels (voiced)
- `text` per beat: max 7 words, ideally a number or a result. Change the number on screen when the voice says it.
- Beat 1 text = hook. Last beat text = the rule to remember (e.g. "Bills under 50% of pay").

## Story cards
- One line tease + "New post" kicker. Never the whole answer.
