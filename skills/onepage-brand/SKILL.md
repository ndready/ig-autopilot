---
name: onepage-brand
description: The onepage.habits design system (voice, words, hooks, CTAs, captions, Threads rules, slide templates). Every post must follow it.
---
# onepage.habits brand (from the OnePage.Habits design system)

onepage.habits is a faceless money-habits channel for English-speaking US workers, 22-32, broke before payday.
Positioning: money habits that fit on one page. No app, no guilt, real math. Every post carries "Examples, not advice."

## Name
Always lowercase: onepage.habits / @onepage.habits. Never OnePage, One Page Habits, ONEPAGE.

## Voice
A friend who is good at math. Direct, warm, never judging. Second person ("you"), never "we".
Lead with a FEELING the reader already has (guilt, "I'm bad with money", broke by the 20th, the app you quit),
a scene they recognise, or a contradiction. The number comes second and backs the feeling up.
One habit, one number that matters, one takeaway per post. Grade 6. Sounds like a person talking, not a lesson.
Label every personal number as an example. At most one CTA; rotate them and never use the same one twice in a row.

## Scroll-stop rules (from our own data, 2026-12-08)
Our reels lose people in about 2 seconds (median watch time 2.7s) and our Threads winners were feelings, not math:
"Budgeting apps don't fail because you're lazy." (57 views, 4 replies) and "Guilt isn't a savings plan." (25 views,
3 replies) earned 65% of all Threads views; posts that opened with a calculation got 0-3 views.
- The first line must be understood in ONE second without doing math. Max 2 numbers in a hook, and 2 only when they
  are a direct A-vs-B contrast. Never a chain like "$40 a month, 5 visits a year: $96 a visit".
- Take the reader's side first (it's not your fault / you're not lazy / the system is weird), then give the fix.
- Name one concrete thing they own or do (gym membership, the Target run, the card statement, payday), not a category.
- Say something a reader could agree with OUT LOUD or argue with. Bland and correct loses to clear and a little bold.
- Before / after:
  - "$40 a month, 5 visits a year: ==$96== a visit." -> "Your gym membership costs ==$96== a visit."
  - "Say rent is $1,200 and take-home is $3,000. That's 40%..." -> "If rent eats 40% of your paycheck, you're not bad with money. You're doing math on hard mode."
  - "Start now, not Jan 4: you'll be $200 ahead" -> "January you won't be ==more disciplined==."
Never: stock or crypto names, product recommendations, shame, hype, all caps, more than one exclamation mark, emoji in graphics, hashtag stacks.
Money style: $1,320 with comma, whole dollars, weekly over monthly when it feels doable.

## Words
{
 "use": [
  "paycheck",
  "payday",
  "bills",
  "future you",
  "little treat",
  "left to spend",
  "real math",
  "one page",
  "a week",
  "guilt-free",
  "broke by the 20th",
  "small win"
 ],
 "avoid": {
  "financial freedom": "a calmer payday",
  "wealth": "money left over",
  "investing secrets": "(do not say)",
  "cut back": "plan for",
  "wasting money": "money that leaked",
  "you need to": "one way is"
 },
 "number_style": [
  "Always $ with comma: $1,320",
  "Money in as [+$120], money out as [-$160]",
  "Round to whole dollars",
  "Weekly beats monthly when it's smaller and feels doable"
 ]
}
Never say: guaranteed, get rich, secret, the rich don't want you to know, you should buy, invest in {ticker}

## Markup for on-screen text (the renderer understands it)
- ==word== highlights the ONE word or number that matters (one per slide/beat).
- [+$120] money in (green), [-$1,320] money out (red). The sign always shows.
- **bold**. Do not put markup in voice-over lines or captions.

## Hooks (max 10 words, readable in 1 second, feeling/scene/contradiction first, max 2 numbers, ==highlight== the key word)
Feeling-first patterns (use these as often as the number formulas below):
- Permission: "You're not bad with money. Your ==payday== is." / "Guilt isn't a ==savings plan==."
- Not-your-fault flip: "Budgeting apps don't fail because you're ==lazy==."
- Named scene + one number: "Your gym membership costs ==$96== a visit."
- Quiet truth: "January you won't be ==more disciplined==."
- Identity call-out: "If you're broke by the 20th, ==read this==." (only with a real payoff)
Formulas: [{"id": "split", "pattern": "Split a =={$amount}== paycheck in {n} lines", "pillar": "paycheck_math"}, {"id": "timing", "pattern": "Broke by the {day}th is a ==timing== problem", "pillar": "paycheck_math"}, {"id": "check", "pattern": "The =={n}-second== balance check", "pillar": "paycheck_math"}, {"id": "not_x_its_y", "pattern": "Your {small_thing} is ==not== why you're broke", "pillar": "spending_traps"}, {"id": "forgot", "pattern": "{n} subscriptions you ==forgot== you pay for", "pillar": "spending_traps"}, {"id": "real_cost", "pattern": "That {$price} {thing} really costs =={$real}==", "pillar": "spending_traps"}, {"id": "weeks_not_years", "pattern": "Your first ==$1,000== takes {n} weeks, not {n} years", "pillar": "first_1k"}, {"id": "per_day", "pattern": "Saving {$x} a day is ==not== small", "pillar": "first_1k"}, {"id": "bnpl", "pattern": "BNPL is ==not== free money", "pillar": "debt_basics"}, {"id": "minimum", "pattern": "Paying the minimum on {$balance} takes =={n} years==", "pillar": "debt_basics"}, {"id": "treat", "pattern": "A {$x} treat that ==fits== the plan", "pillar": "little_treats"}, {"id": "vs", "pattern": "{option_a} vs {option_b}: the =={period}== math", "pillar": "any"}]
Examples: {"paycheck_math": ["Split a ==$2,400== paycheck in 4 lines", "Broke by the 20th is a ==timing== problem", "The ==10-second== balance check", "Biweekly pay has ==2 bonus checks== a year", "$200 a week beats ==$800== a month"], "spending_traps": ["Your ==$7 latte== is not why you're broke", "3 subscriptions you ==forgot== you pay for", "That $40 Target run really costs ==$160== a month", "Free shipping cost you ==$23== today"], "first_1k": ["Your first ==$1,000== takes 20 weeks, not 20 years", "Saving $5 a day is ==not== small", "Round-ups saved ==$31== this month. Here's the math", "Where to keep $1,000 is ==not== under the mattress"], "debt_basics": ["BNPL is ==not== free money", "4 payments of $50 is still ==$200==", "Paying the minimum on $3,000 takes ==9 years==", "Avalanche vs snowball in ==3 numbers=="], "little_treats": ["A ==$25== treat budget, no guilt", "Daily $6 or weekly $25? ==Same== money", "The treat is ==not== the problem. The surprise is"]}

## CTAs (one per post, name a person or a moment)
{
 "rules": "Name a person or a moment. One CTA per post, rotated (never the same type twice in a row). No 'smash that like'. Threads posts usually end with a stance or a 3-word question instead of a CTA.",
 "send": [
  "Send this to the friend who's broke by the 20th",
  "Send this to whoever just said 'it's only $20'",
  "Send this to your BNPL buddy",
  "Send this to the friend starting their first job"
 ],
 "save": [
  "Save this for payday",
  "Save this before your next paycheck",
  "Screenshot the table. That's the whole plan."
 ],
 "follow": [
  "Follow for one money page a day",
  "Follow for page {next}",
  "One page. One habit. Follow for tomorrow's."
 ],
 "comment": [
  "Comment your payday and I'll split it",
  "Which line hurts most? Comment 1, 2, 3 or 4"
 ]
}

## Instagram caption
{
 "structure": [
  "hook line (repeat slide 1, max 10 words)",
  "1-2 lines of context with the key number",
  "CTA from ctas.json",
  "disclaimer",
  "3-5 niche hashtags max"
 ],
 "example": "Split a $2,400 paycheck in 4 lines.\nBills, future you, debt, then $200 a week that's yours. No guilt.\nSend this to the friend who's broke by the 20th.\nExamples, not advice.\n#paycheckbudget #moneyhabits #budgetingtips"
}
Hashtags: 3-5 from ['#moneyhabits', '#paycheckbudget', '#budgetingtips', '#savingmoney', '#personalfinance', '#bnpl', '#debtfree', '#emergencyfund', '#firstjob', '#moneytips'] (the system adds them; do not write hashtags in the caption).

## Threads
{
 "structure": "1-3 short lines (usually 60-220 characters), written like a person talking, lowercase ok. Line 1 is a feeling, a belief-flip or a scene, understood without math. Then at most one number. Ends on a stance people can agree or argue with, or a question answerable in 3 words. Exactly one topic tag from brand.json threads.topic_tags",
 "never": [
  "opening with 'Say ...' or any hypothetical setup",
  "'Open your bank app' or any step-by-step instruction",
  "'Send this to the friend who...' (Threads is a conversation, not a forward)",
  "more than 2 dollar amounts in one post",
  "two posts on the same sub-theme (e.g. holiday gifts) on the same day"
 ],
 "examples": [
  {
   "text": "Budgeting apps don't fail because you're lazy.\nthey fail because they want 15 minutes a day from someone who's tired.",
   "topic": "Budgeting",
   "why": "our top post: takes the reader's side first"
  },
  {
   "text": "Guilt isn't a savings plan.\nA $25 automatic transfer on payday is.",
   "topic": "Saving Money",
   "why": "our #2 post: belief-flip, one number"
  },
  {
   "text": "if rent eats 40% of your paycheck, you're not bad with money.\nyou're doing math on hard mode.",
   "topic": "Personal Finance"
  },
  {
   "text": "your $7 latte is not why you're broke.\nyour $1,100 rent is.",
   "topic": "Personal Finance"
  },
  {
   "text": "saving $5 a day = $1,825 a year.\nnot small.",
   "topic": "Saving Money"
  },
  {
   "text": "4 payments of $50 is still $200.\nbnpl just hides it.",
   "topic": "Debt"
  }
 ]
}
Rules: 1-3 short lines, feeling or belief-flip first, at most one number (two only for an A-vs-B contrast), no "Say...", no step-by-step, no send CTA, exactly one topic tag from Personal Finance, Budgeting, Money Tips, Saving Money, Debt. Polls have exactly 2 options. At most one emoji.

## Carousel templates (1080x1350, 8-10 slides: cover, why, step x3-6, table, cta)
- cover: hook (<=10 words, markup ok), sub (optional, <=10 words), kicker (optional, a hand-written label like "paycheck math").
- step: label (hand-written, e.g. "why", "line 1", "the trick"), title (<=8 words), body (optional, <=20 words), math (optional list of 2-4 lines like "Rent [-$1,100]", last line starts with "=").
- table: kicker (default "screenshot this"), title, rows [[label, value]] (3-6 rows, values with [+$]/[-$] markup), total [label, value].
- cta: title (the send/save line naming a person), body (must include "Examples, not advice.").
- stat (rare): stat, statement, note, source (name + year, must be real and match the number).
