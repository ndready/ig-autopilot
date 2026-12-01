---
name: ig-plan
description: Plan a full Instagram week - what to post each day, which format (reel, carousel, story), the hook formula, the posting time, and the 10 accounts to engage with. Use when the user says "plan my week", "what should I post", "content calendar", "/ig-plan", or has nothing to post about.
---

# ig-plan

## Inputs

1. Niche profile (see `/ig-reel` step 1).
2. Performance history if present: autopilot `data/own_posts.json`, or
   `~/.claude/instagram/log.md`, plus `data/learnings.md` from `/ig-audit`.
3. Outliers from `/ig-viral` (`data/outliers.json`) if present. Reuse at
   least two proven hooks per week.

## The week

Default rhythm for a growing account (adjust to the user's capacity):

| Day | Slot | Format | Purpose |
|---|---|---|---|
| Mon | engage | none | 20 minutes: comments only |
| Tue | post | reel | reach |
| Wed | post | carousel | saves |
| Thu | post | reel | reach |
| Fri | post | carousel | saves + offer |
| Sat | story | story | relationship |
| Sun | off / batch | none | |

Each post line must have: date, time (audience local), format, topic, angle,
hook formula id + drafted hook, and the source (outlier, audience question,
own winner remix). No two consecutive posts from the same hook formula.
Mix: 60% teach, 25% story/proof, 15% offer.

## The 10 accounts

Pick 10 accounts to engage with this week: 5 with reach (10x the user's
followers, same audience), 3 the user's size (peers to reply to), 2 buyers
(people who look like the target customer and post). Use the niche list and
outlier accounts. Never invent handles: if there are not enough real ones,
list fewer and say so.

## Output

A table for the week, then the engagement list, then:
`Run /ig-reel or /ig-carousel on any line to produce it.` When the autopilot
runs this skill it emits the JSON schema in `config/prompts` instead.
