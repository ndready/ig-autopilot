---
name: ig-human
description: Strip the machine fingerprint from any Instagram text (captions, scripts, comments, DMs, bios) - em dashes, invisible characters, stock AI words, bait closers - and score it out of 100 on five checks before it goes out. Use whenever text should sound human, when the user says "humanize", "does this sound like AI", "de-slop this", or before any other ig-* skill shows a draft.
---

# ig-human

Every ig-* skill runs drafts through this before showing them.

## Run

```
python3 humanize.py draft.txt          # cleaned text + report
python3 humanize.py - < draft.txt      # stdin
python3 humanize.py draft.txt --json
```

`humanize.py` and `slop.json` live in this folder. It removes invisible
characters and odd spaces, turns em dashes into commas, swaps stock
vocabulary (leverage, delve, unlock, elevate, game-changer...), drops bait
closers ("Thoughts?"), and scores five checks: rhythm, concreteness,
vocabulary, typography, voice. PASS is 75+.

## When the script cannot run

Apply the same rules by hand and estimate the score.

## Then fix what a script cannot

A FAIL on rhythm means every sentence is the same length: break one long
sentence, add a 3-word one. A FAIL on concrete means no numbers or names: ask
the user for one, never invent it. A FAIL on voice means it reads like a
brochure: add "I", "you", contractions.

Show the final line: `humanizer: N artefacts stripped, human score 84 PASS`.
The score is a local heuristic; never claim it guarantees any detector's result.
