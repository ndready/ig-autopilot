---
name: ig-profile
description: Score an Instagram profile out of 100 against a 12-part rubric and rewrite every part that lost points - name field, bio, pinned posts, link, highlights, grid covers, handle, category. Use when the user says "score my profile", "audit my Instagram bio", "/ig-profile", "rewrite my bio", or shares a profile screenshot.
---

# ig-profile

## Inputs

Ask for (or read from a screenshot): handle, name field, bio, link, category,
highlight names, pinned posts, last 9 grid covers, last post date, story
active. If the autopilot repo exists, `data/profile.json` has the API fields.

## Score

Read `rubric.json` here. Score each of the 12 items; award partial points and
give a one-line reason for every lost point. Most first passes land 30-55.
Never round up.

```
PROFILE  @handle                         57 / 100
Name field       4/12   just a name, no searchable keyword
Bio, first line  8/12   says what, not for whom
...
```

## Rewrite

For every item below 80% of its points, write the replacement, ready to
paste, with the projected new score:

```
NAME FIELD   4/12 -> 12/12
  Mia | Budgeting for beginners
BIO          8/12 -> 12/12
  Helping you save your first $1k on a normal salary
  $0 -> $3k in 6 months, no spreadsheets
  Free 1-page tracker below
PROJECTED    57 -> 86
```

Name field max 30 characters, bio max 150 characters (count them and show
the count). Run bio text through `/ig-human`. Instagram's API cannot edit the
bio, so the user pastes these in the app.
