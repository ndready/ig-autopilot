---
name: ig-audit
description: Post-mortem on what the Instagram account has already published - which posts worked, which hooks and formats win, what to stop, and the rules for next month. Use when the user shares Instagram insights or past posts, asks "what's working", "why did this flop", "audit my content", "monthly review", or "/ig-audit".
---

# ig-audit

## Data

Use autopilot `data/own_posts.json` (reach, views, likes, comments, saves,
shares per post, plus hook formula and format from the queue) if present,
else ask the user to paste insights or screenshots. Need 8+ posts; with fewer,
say the read is directional.

## Analysis

1. Normalise: per-post rate = saves + shares + comments per 1,000 reach
   ("engaged rate"); views for reels relative to the account median.
2. Rank top 3 and bottom 3. For each, say why in one line: hook formula,
   format, topic, length, posting time.
3. Group by hook formula and by format: average engaged rate and count.
   Only call a pattern with 3+ posts behind it.
4. Check the funnel: profile visits and follows per post if available.

## Output

```
AUDIT  last 30 days  14 posts
WORKS     #5 Time Collapse on reels: 2.4x median views (4 posts)
          Carousels with a template slide: 3x saves
STOP      Story-time reels over 30s: bottom 3 all >35s
TRY       Tuesday 19:30 posts beat 08:00 by 1.6x (5 vs 4 posts)
RULES FOR NEXT MONTH
  1. ...
```

Write the RULES block to `data/learnings.md` (autopilot) or
`~/.claude/instagram/learnings.md`; `/ig-plan` reads it. No invented numbers:
every figure comes from the data.
