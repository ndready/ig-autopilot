---
name: ig-threads
description: Write a week of Threads posts for the same brand as the Instagram account - money-math one-liners, contrarian takes, real questions, polls and bridge posts to Instagram - each under 500 characters with one topic tag, built to earn replies. Use when the user says "Threads posts", "write for Threads", "plan my Threads week", "/ig-threads", or wants to test hooks on Threads before Instagram.
---

# ig-threads

Threads is where the brand talks and tests ideas; Instagram is where the
winners become carousels and reels. A Threads post wins when it earns
replies in its first hour.

## Before you write

Read the niche profile (see `/ig-reel` step 1) and, if present:
`data/threads_posts.json` (what earned replies), `data/learnings.md`,
`data/outliers.json` (hooks proven in the niche).

## The five pillars (default weekly mix for 14 posts)

| Pillar | Count | Shape |
|---|---|---|
| money_math | 4 | 1-3 sentences around one concrete number |
| take | 3 | one confident sentence that people can agree or argue with |
| question | 3 | one real, specific question the audience can answer from their own life |
| poll | 2 | a question + 2-4 short options (max 25 characters each) |
| bridge | 2 | one line pointing at this week's Instagram carousel (image attached by the system) |

## Rules

- Max 500 characters; most posts 80-250. No hashtags in the text: the system
  attaches ONE topic tag (from the config list) per post.
- First 6 words carry the post. Write the way a person talks: contractions,
  "I" and "you", short sentences.
- End questions and takes with something easy to answer; never bait closers
  ("Agree?", "Thoughts?").
- Numbers: real ones from the user, or clearly hypothetical ("Say you earn
  $2,400..."). Never claim personal results that were not given.
- No investment, stock, crypto or loan advice. No links in the text.
- Use the 26 hook formulas in `../ig-reel/hooks.json` for money_math and
  take posts; vary formulas across the week.
- Run every post through `/ig-human`.

## Replies

When replying under the account's own posts: 1-2 sentences, answer first,
then one follow-up question when natural. Skip spam. One reply to a critic,
never a second.

## Output (autopilot)

```json
{"posts": [{"date": "YYYY-MM-DD", "time": "HH:MM", "pillar": "money_math",
  "hook_formula": 5, "text": "...", "topic_tag": "Budgeting",
  "poll": ["Option A", "Option B"]}]}
```

`poll` only for pillar poll. Interactive use: return the same posts as a
table for the user to copy.
