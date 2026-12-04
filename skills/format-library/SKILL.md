---
name: format-library
description: onepage.habits presentation formats (reel styles with per-beat visuals, carousel styles, Threads styles) and the rules for matching a format to the content. Use when planning or writing any post.
---
# Format library (all formats are drawn in the onepage.habits design system)

Pick the format that makes THIS idea easiest to understand and most worth sending or saving. Form follows content:
- "Send this" content is surprising, relatable or a little provocative (myths, this-or-that, guess-the-number).
- "Save this" content is reference: steps, checklists, tables, formulas.
- Interactive formats (quiz, poll, this-or-that) pull comments; use them when the answer surprises people.
- Series beat one-offs: the same named series every week trains people to come back.

## Reel styles (set `style` on the reel; use the beat visuals it lists)
| style | series name | best for | beat visuals |
|---|---|---|---|
| notebook | "one page" | a habit with a short worked calculation | headline beats, one `count` for the result |
| receipt | "receipt check" | small spends that add up, BNPL, subscriptions, "where did $X go" | `receipt` (items build line by line, `cut` items struck out, total), then `count` |
| quiz | "guess the number" | a number people get wrong (interest, yearly cost, time to pay off) | `quiz` (question + 3 options, 3-2-1 countdown) then `reveal` (same options, answer lit), then headline beats for the why |
| versus | "this or that" | two choices: weekly vs monthly, avalanche vs snowball, rent vs commute | `versus` (left/right label, value, short note) then the verdict |
| myth | "myth or math" | a popular money belief that is wrong or incomplete | `flip` (myth struck through, then the math) |
| countup | "the real number" | one big surprising total (yearly cost, interest paid) | `count` first, then how it adds up |
| checklist | "do this tonight" | a 3-5 step action people should save | `checklist` (items tick in one by one) |
| breakdown | "paycheck breakdown" | where a real salary or paycheck goes (rent, car, food, saving) | `split` (the paycheck carved up), `bars` for the biggest leak, `count` for the yearly total |
| growth | "what it becomes" | small amounts over years: investing, debt interest, a habit cost by age 40 | `count` for the monthly amount, `growth` (columns by age/year), `versus` start-now vs start-later |
| showdown | "cost of" | two lifestyles or choices with very different totals | `bars` (2-4 bars grow), `versus`, then `count` for the gap |

Beat visual schema (in each beat: `"visual": {...}`; leave it out for a plain headline beat):
- receipt: {"type":"receipt","title":"The ==$40== Target run","items":[["Snacks","[-$12]"],["Candle","[-$18]","cut"]],"total":["Total","[-$40]"]}  (3-6 items)
- quiz: {"type":"quiz","question":"...?","options":["$10","$20","$40"],"answer":"$20"}; the next beat repeats it with "type":"reveal"
- versus: {"type":"versus","left":{"label":"monthly","value":"$800","note":"<= 6 words"},"right":{"label":"weekly","value":"$200","note":"<= 6 words"}}
- flip: {"type":"flip","myth":"<= 8 words","fact":"<= 10 words with the number","flip_at":1.6}
- count: {"type":"count","number":"$1,825","label":"a year from ==$5== a day"}
- checklist: {"type":"checklist","title":"Do this tonight","items":["...","..."]}  (3-5 items, <= 6 words each)
- bars: {"type":"bars","title":"Same coffee, ==one year==","items":[["Cafe daily","$1,825"],["Brew at home","$292"]]}  (2-4 bars, values grow and count up)
- split: {"type":"split","title":"Your ==$3,000== paycheck","items":[["Needs","$1,500"],["Wants","$900"],["Future you","$600"]]}  (2-5 parts that add up to the whole)
- growth: {"type":"growth","title":"$200 a month at 7%","items":[["25","$0"],["35","$34,600"],["45","$104,200"],["55","$243,000"]]}  (3-5 columns, labels <= 6 chars, last is the payoff)
EVERY middle beat gets a visual (at most one plain headline beat in the middle), at least 2 different types per reel; each beat cuts to a new colour automatically. The quiz must reveal the right answer and the math must be correct (growth figures: state the rate and use a correct future-value calculation).

## Carousel styles (set `style`; all use the design-system templates cover/step/table/cta/stat)
| style | best for | shape |
|---|---|---|
| notebook | paycheck splits, how-to math | cover, why, 3-6 steps with math, table, cta |
| quiz | a number people misjudge | cover asks the question ("guess before you swipe"), step labelled "your guess" with options as math lines, step "the answer" with the math, steps for why, table, cta |
| myth | correcting a belief | cover = the myth flipped, steps alternate label "myth" / "math", table, cta |
| receipt | where money leaks | cover, table early (the receipt), steps on what to cut, table again with the new total, cta |
| checklist | an action plan to save | cover, why, steps each one action (label "step 1"...), table as the checklist summary, cta |
| stat | a sourced fact (only with a real source name + year) | stat template up front, then steps |

## Threads styles (set `style` on each post)
- fill-blank: "my rent is ___% of my take-home." invites 3-word replies.
- this-or-that: 2-option poll with the math in the text.
- receipt: a tiny itemised list with a total, one surprise line.
- myth-or-math: myth on line 1, math on line 2.
- rate-it: "rate this split: ..." asks for a 1-10 reply.
- take: one sharp line + a HotTake card.
- bridge: points to today's carousel.
Rotate styles; no style more than twice in a row.
