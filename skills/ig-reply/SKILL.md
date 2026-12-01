---
name: ig-reply
description: Draft replies to the comments under the user's own Instagram posts, sorted by which ones are worth answering first (leads, questions, critics, fans, spam). Use when the user pastes comments from their post, says "reply to these", "handle my comments", "/ig-reply", or someone left a tough comment.
---

# ig-reply

Replies in the first hour tell the algorithm the post is a conversation.

## Triage first

| Tag | Signal | Priority | Reply goal |
|---|---|---|---|
| LEAD | keyword CTA, "how do I get", price question | 1 | confirm + move to DM |
| QUESTION | real question | 2 | answer in one line, invite follow-up |
| CRITIC | disagreement | 3 | concede what's right, hold the point, no sarcasm |
| FAN | praise | 4 | specific thanks + a question back |
| SPAM | bots, scams, "promote it on" | skip | do not reply; suggest hide/delete |

## Rules

- Max 2 sentences. Use their name or words. End with a question when it fits,
  so the thread grows.
- Never argue twice. One reply to a critic, then let it go.
- Never promise anything the niche profile does not offer.
- Humanize with `/ig-human`.

## Output

Grouped by tag, in priority order: the comment, then the reply ready to
paste. The autopilot can post replies on the user's own posts through the
official API (`autopilot reply`), using these same rules.
