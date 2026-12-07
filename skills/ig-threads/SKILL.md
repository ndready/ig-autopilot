---
name: ig-threads
description: Write a week of Threads posts for the same brand as the Instagram account - belief-flip takes, short money-math lines, real questions, polls and bridge posts to Instagram - each short, in a person's voice, with one topic tag, built to earn replies. Use when the user says "Threads posts", "write for Threads", "plan my Threads week", "/ig-threads", or wants to test hooks on Threads before Instagram.
---

# ig-threads

Threads is where the brand talks and tests ideas; Instagram is where the
winners become carousels and reels. A Threads post wins when it earns
replies in its first hour. People reply to a PERSON with a view, not to a lesson.

## What our data says (2026-12-08)

Our top 2 posts took 65% of all views and 7 of 8 replies. Both opened with a
feeling and took the reader's side:
- "Budgeting apps don't fail because you're lazy." (57 views, 4 replies)
- "Guilt isn't a savings plan. A $25 automatic transfer on payday is." (25 views, 3 replies)
Posts that opened with "Say you..." or a calculation got 0-3 views. Posts that all
ended "Open your bank app..." and "Send this to the friend who..." read like a bot.

## Before you write

Read the niche profile (see `/ig-reel` step 1) and, if present:
`data/threads_posts.json` (what earned replies), `data/learnings.md`,
`data/outliers.json` (hooks proven in the niche).

## The pillars (default mix for 12 posts)

| Pillar | Count | Shape |
|---|---|---|
| take | 5 | a belief-flip or "not your fault" line people agree with or argue with, then at most one number |
| money_math | 2 | one surprising number in a named scene, said like a person ("your gym membership costs $96 a visit.") |
| question | 3 | a real question with a stance, answerable in 3 words ("be honest: what did you quit first, the app or the budget?") |
| poll | 1 | a question + 2 short options (max 25 characters each), with a point of view in the question |
| bridge | 1 | one line pointing at this week's Instagram carousel (image attached by the system) |

## Rules

- 1-3 short lines, usually 60-220 characters, hard max 300. No hashtags: the
  system attaches ONE topic tag (from the config list) per post.
- Line 1 is a feeling, a belief-flip or a scene, understood without math. Lowercase is fine.
- At most ONE number (two only as an A-vs-B contrast). Never a worked example.
- Never open with "Say..." or a hypothetical setup. No step-by-step ("Open your bank app...").
  No "Send this to the friend who..." on Threads.
- End on a stance, or a question answerable in 3 words; never bait closers ("Agree?", "Thoughts?").
- Vary the opener and the shape across the day; no two posts on the same sub-theme
  (e.g. holiday gifts) on the same day.
- Numbers: real ones from the user, or clearly an example. Never claim personal results that were not given.
- No investment, stock, crypto or loan advice. No links in the text.
- Run every post through `/ig-human`.

## Replies

When replying under the account's own posts: 1-2 sentences, answer first,
then one follow-up question when natural. Skip spam. One reply to a critic,
never a second.

## Output (autopilot)

```json
{"posts": [{"date": "YYYY-MM-DD", "time": "HH:MM", "pillar": "take",
  "hook_formula": 5, "text": "...", "topic_tag": "Budgeting",
  "poll": ["Option A", "Option B"]}]}
```

`poll` only for pillar poll. Interactive use: return the same posts as a
table for the user to copy.
