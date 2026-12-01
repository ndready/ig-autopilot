---
name: ig-viral
description: Find the reels and posts in a niche that did far better than their own account normally does (outliers), pull out the hook that worked, rank them in a swipe file, and rewrite each hook as the user's own version. Use when the user gives competitor or niche accounts, says "what's going viral", "find outliers", "steal hooks", or "/ig-viral".
---

# ig-viral

Raw views lie: a big account always gets big numbers. An outlier is a post
that beat its own account's usual performance.

## Get the data

In order of preference:
1. Autopilot `data/outliers.json` (built by `autopilot viral` from Instagram's
   Business Discovery API: last 25 posts per account, likes + comments).
2. A table the user pastes: account, post, views or likes, date.
3. Screenshots of the account grids (read the counts off them).

Never invent numbers. If there is no data, ask for it.

## Score

For each account: usual = median of its last 10-25 posts. Multiple = post /
usual. Outlier if multiple >= 3x. Rank all outliers across accounts by
multiple, not by raw count.

## Swipe file

```
SWIPE FILE   ranked by how far each beat its account
60.0x  @acct  #9 The Steal     "Steal this four line follow-up. It took me two years."   hook 57
37.5x  @acct  #3 Nobody Tells  "Nobody tells you your first 30 reels are supposed to flop" hook 86
 1.3x  not an outlier          "In this video I am going to show you my morning routine"  hook 13
```

Classify every hook by its formula in `../ig-reel/hooks.json` and score it with
that rubric. Note the format and what the body delivered.

## Your version

For the top 3 outliers, keep the formula and structure, replace every
specific with the user's own (topic, number, timeframe). Never copy the
wording; the structure is the asset.

```
THE HOOK THAT WORKED  60.0x   Steal this four line follow-up. It took me two years.
YOUR VERSION                  Steal this three-line budget. It took me two years of broke Fridays.
```

Offer to send any of them to `/ig-reel` or `/ig-carousel`.
