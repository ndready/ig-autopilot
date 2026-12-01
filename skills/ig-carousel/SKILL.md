---
name: ig-carousel
description: Build an Instagram carousel - the cover slide that stops the scroll, 5-9 content slides, the save-worthy payoff and CTA slide, plus rendered 1080x1350 images when the autopilot renderer is available. Use when the user says "carousel", "slides for Instagram", "turn this into a carousel", "/ig-carousel", or has a list-shaped idea.
---

# ig-carousel

Carousels win on saves and shares. Every slide must earn the next swipe.

## Structure

```
Slide 1   COVER   hook (formula from ../ig-reel/hooks.json), max 9 words, + 1 small subline
Slide 2   STAKES  why this matters / the mistake, one sentence
Slides 3-8 BODY   one point per slide: title (max 6 words) + body (max 30 words)
Slide N-1 PAYOFF  the summary or the template - the thing people save
Slide N   CTA     one action + handle
```

6-10 slides total. Slide titles readable at phone size. Numbers on slides
when it's a list ("1/5").

## Process

1. Read the niche profile (brand colors and fonts too).
2. Pick 3 cover hooks from different formulas, score them, use the best.
3. Write slides as JSON so the renderer can draw them:

```json
{"format": "carousel", "slides": [
  {"kind": "cover", "title": "...", "sub": "..."},
  {"kind": "body", "n": "1/5", "title": "...", "body": "..."},
  {"kind": "cta", "title": "...", "body": "..."}]}
```

4. Caption with `/ig-caption`, humanize with `/ig-human`.
5. If the ig-autopilot repo is in the workspace, render:
   `python -m autopilot render --post path/to/post.json` and show the PNGs.
   Otherwise deliver the slide copy as a table.
