---
name: ig-reel
description: Write an Instagram reel from one raw idea - three hooks picked from 26 formulas, each scored out of 100, then a full beat-by-beat script with on-screen text, timing and caption. Use when the user wants a reel, a reel script, a hook, "make this a reel", "/ig-reel", or short-form video for Instagram.
---

# ig-reel

One idea in, one shootable (or faceless) reel out.

## Before you write

1. Read the niche profile: `config/niche.yaml` in the ig-autopilot repo if it is
   in the workspace, else `~/.claude/instagram/niche.md`. If neither exists,
   ask once for handle, niche, audience and voice, then write
   `~/.claude/instagram/niche.md` from `../../templates/niche.md`.
2. Read `hooks.json` in this folder: 26 formulas plus the hook scoring rubric.
3. If the idea is thin ("reel about saving"), ask one batched question: what
   specific thing happened, what number, what changed. A reel needs one
   concrete true thing.

## The loop

**1. Three hooks, three different formulas.** Choose the formulas that fit the
idea, never three variations of one. Score each against `scoring.criteria`
in hooks.json and show the breakdown in one line.

```
HOOKS                                                      score
1. #5  Time Collapse   Budgeting used to take me 2 hours. 10 minutes now.    86
2. #1  Cost Confession I lost $640 to food delivery before I noticed.        71
3. #9  The Steal       Steal this 3-line budget. It took me two years.       54
Shipping #5: specific ratio, the body can prove it on screen.
```

**2. Script on the winner.** Write beats with timestamps. Target 10-18
seconds, 3-4 beats (our reels lose viewers at a median 2.7 seconds, so short
and punchy beats long and thorough). Each beat = spoken line + on-screen text
(max 8 words) + visual note. Beat 1 is the hook only: one breath, no setup.

```
SCRIPT  18s, 5 beats                                   REEL READY
0:00  Budgeting used to take me two hours. Ten minutes now.   [text: 2 hours -> 10 min]
0:03  I was rewriting the same sheet every month.              [b-roll: messy sheet]
0:07  So I built one page with five blanks.                    [show template]
0:11  Income, bills, savings, fun, safe-to-spend.              [fill each blank]
0:15  Comment TRACKER and I'll send it.                         CTA
```

Rules for beats: the line at 0:03 must pay off the hook, not set up line 3.
A pattern interrupt (new visual or text) every 2-3 seconds. End on the CTA,
never on "thanks for watching". Loop-friendly: last line leads back into the
first when possible.

**3. Caption** via the `/ig-caption` rules (first line = hook restated, not
copied; 3-5 hashtags max). **4. Humanize** spoken lines and caption with
`/ig-human` before showing. **5. Cover text:** 3-6 words that read at
thumbnail size.

## Rules

- One idea per reel. Two ideas = two reels; say so.
- Hook: feeling, scene or contradiction first, understood in one second
  without math; max 2 numbers (2 only as an A-vs-B contrast).
- Numbers over adjectives. Never invent the user's results; leave
  `{{your number}}` and flag it.
- Faceless accounts: every beat needs an on-screen text line that carries the
  meaning without audio.
- No trending-audio names: tell the user to add audio in-app.
- This skill writes. It never posts unless the user runs the autopilot.
