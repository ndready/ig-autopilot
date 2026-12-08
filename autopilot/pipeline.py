"""The autopilot steps. Each step is idempotent and safe to re-run."""
import json
import statistics
import subprocess
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import ds, fixtures, llm, render
from .config import DATA, QUEUE, REPORTS, log, now, read_json, slug, tz, write_json
from .humanizer import humanize
from .ig import IG, IGError

HOOKS = ("ig-reel", ["hooks.json"])


def _formula_id(v):
    """Models sometimes return '#22 Contrarian Flip' instead of 22."""
    import re as _re
    m = _re.search(r"\d+", str(v or ""))
    return int(m.group(0)) if m else v
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


# ------------------------------------------------------------------ insights
def insights(cfg, ig: IG):
    media = ig.my_media(30)
    by_id = {p["published"]["id"]: p for p in _queue_posts() if p.get("published")}
    rows = []
    for m in media:
        try:
            ins = ig.insights(m["id"], m.get("media_product_type"))
        except IGError as e:
            log(f"insights {m['id']}: {e}")
            ins = {}
        q = by_id.get(m["id"], {})
        rows.append({**m, **{k: v for k, v in ins.items() if v is not None},
                     "format": q.get("format"), "hook_formula": q.get("hook_formula"), "hook": q.get("hook")})
    write_json(DATA / "own_posts.json", {"updated": now(cfg).isoformat(), "posts": rows})
    try:
        write_json(DATA / "profile.json", ig.profile())
    except IGError as e:
        log(f"profile: {e}")
    log(f"insights: {len(rows)} posts")
    return rows


# ------------------------------------------------------------------ viral
def viral(cfg, ig: IG):
    thr = float(cfg["automation"].get("outlier_multiple", 3.0))
    accounts, skipped, cands = {}, [], []
    for u in cfg.get("competitors", []):
        try:
            bd = ig.discover(u)
        except IGError as e:
            skipped.append({"username": u, "reason": str(e)[:160]})
            continue
        media = bd.get("media", {}).get("data", [])
        eng = [m.get("like_count", 0) + m.get("comments_count", 0) for m in media]
        if len(eng) < 5:
            skipped.append({"username": u, "reason": "fewer than 5 visible posts"})
            continue
        med = statistics.median(eng) or 1
        latest = media[0]
        accounts[u] = {"followers": bd.get("followers_count"), "median_engagement": med,
                       "latest": {"permalink": latest.get("permalink"), "caption": (latest.get("caption") or "")[:600],
                                  "timestamp": latest.get("timestamp")}}
        for m, e in zip(media, eng):
            mult = e / med
            if mult >= thr:
                cands.append({"id": m["id"], "account": u, "multiple": round(mult, 1), "engagement": e,
                              "format": m.get("media_product_type") or m.get("media_type"),
                              "permalink": m.get("permalink"), "timestamp": m.get("timestamp"),
                              "caption": (m.get("caption") or "")[:700]})
    cands.sort(key=lambda c: c["multiple"], reverse=True)
    top = cands[:10]
    enriched = {}
    if top:
        res = llm.run(cfg, "viral", [("ig-viral", []), HOOKS],
                      "These posts beat their own account's median engagement by the multiple shown "
                      "(Business Discovery API: likes + comments). For each: classify the hook by formula id "
                      "from hooks.json, quote the hook (first line of caption), score it with the hooks.json "
                      "rubric, say in one line why it worked, and write YOUR VERSION for our niche (keep the "
                      "formula and structure, replace every specific, never copy wording).\n\n"
                      "Return JSON: {\"outliers\": [{\"id\", \"formula_id\", \"formula\", \"hook\", \"hook_score\", "
                      "\"why_it_worked\", \"your_version\"}]}\n\nPOSTS:\n" + json.dumps(top, ensure_ascii=False, indent=1),
                      fixture=lambda: fixtures.viral(top))
        enriched = {o["id"]: o for o in res.get("outliers", [])}
    outliers = [{**c, **enriched.get(c["id"], {})} for c in top]
    write_json(DATA / "outliers.json", {"updated": now(cfg).isoformat(), "threshold": thr,
                                        "accounts": accounts, "skipped": skipped, "outliers": outliers})
    log(f"viral: {len(outliers)} outliers from {len(accounts)} accounts, {len(skipped)} skipped")
    return outliers


# ------------------------------------------------------------------ plan
def day_wants(cfg, d):
    """What one day should hold: [(format, time, trial)] in posting order."""
    sch = cfg["schedule"]
    r = sch.get("reels")
    if not r:
        s = sch["slots"].get(DAYS[d.weekday()])
        return [(s[0], s[1], False)] if s else []
    ramp = date.fromisoformat(str(r.get("ramp_start", d.isoformat())))
    late = (d - ramp).days >= 7 * int(r.get("ramp_after_weeks", 2))
    n_reel = int(r.get("ramp_to" if late else "per_day", 1))
    n_trial = int(r.get("trials_ramp_to" if late else "trials_per_day", 0))
    learned = read_json(DATA / "timing.json", {}).get("instagram", {})
    def pick(learned_t, default_t, n):  # learned hours first, topped up from config; never two reels at one time
        seen, res = set(), []
        for t in list(learned_t or []) + list(default_t or []):
            if t not in seen:
                seen.add(t)
                res.append(t)
        return res[:n]
    reel_t = pick(learned.get("times"), r.get("times", ["19:30"]), n_reel)
    trial_t = [t for t in pick(learned.get("trial_times"), r.get("trial_times", ["09:00"]), n_trial + n_reel) if t not in reel_t][:n_trial]
    out = [("reel", t, False) for t in reel_t]
    out += [("reel", t, True) for t in trial_t]
    c = sch.get("carousels", {})
    if DAYS[d.weekday()] in c.get("days", []):
        out.append(("carousel", c.get("time", "11:00"), False))
    return sorted(out, key=lambda x: x[1])


def week_slots(cfg, start=None):
    t = now(cfg)
    if start is None:
        days_ahead = (7 - t.weekday()) % 7 or 7  # next Monday
        start = (t + timedelta(days=days_ahead)).date()
    me = cfg["account"]["handle"]
    live = [p for p in _queue_posts() if p.get("status") != "cancelled" and p.get("account", me) == me]
    slots = []
    for i in range(7):
        d = start + timedelta(days=i)
        have = {}
        for p in live:
            if p["date"] == d.isoformat():
                k = (p["format"], bool(p.get("trial")))
                have[k] = have.get(k, 0) + 1
        for fmt, hm, trial in day_wants(cfg, d):
            k = (fmt, trial)
            if have.get(k, 0) > 0:  # this kind is already queued for the day
                have[k] -= 1
                continue
            when = datetime.fromisoformat(f"{d.isoformat()}T{hm}").replace(tzinfo=tz(cfg))
            if when < t + timedelta(hours=1):
                continue  # too late to schedule this slot
            slots.append({"date": d.isoformat(), "weekday": DAYS[d.weekday()], "format": fmt, "time": hm, "trial": trial})
    return start, slots


def plan(cfg, start=None, research=True):
    from . import keeper, learning, topics
    start, slots = week_slots(cfg, start)
    if not slots:
        return {"posts": [], "engage": [], "ideas": [], "week_start": start.isoformat()}
    own = read_json(DATA / "own_posts.json", {}).get("posts", [])
    outl = read_json(DATA / "outliers.json", {})
    learn = (DATA / "learnings.md").read_text(encoding="utf-8") if (DATA / "learnings.md").exists() else ""
    lstate = read_json(DATA / "learning.json", {})
    recent = [f"{p.get('topic')} | {p.get('hook')}" for p in _queue_posts()][-60:]
    perf = [{k: p.get(k) for k in ("caption", "format", "hook_formula", "reach", "views", "saved", "shares", "like_count", "comments_count")}
            for p in own[:20]]
    for p in perf:
        p["caption"] = (p.get("caption") or "")[:120]
    pool = list(outl.get("accounts", {}).keys()) or cfg.get("competitors", [])
    season = topics.seasonal(start.month)
    if research:
        reddit = topics.reddit_questions()
        web = topics.web_research(cfg, start)
        write_json(DATA / "topic_sources.json", {"week": start.isoformat(), "seasonal": season, "reddit": reddit, "web": web})
        keeper.add_ideas(web, "weekly-research")
    else:
        src = read_json(DATA / "topic_sources.json", {})
        reddit, web = src.get("reddit", []), src.get("web", [])
    bank_top = [{k: i.get(k) for k in ("idea", "angle", "why_now", "style", "pillar", "score", "source")}
                for i in sorted(keeper.fresh(), key=lambda i: -(i.get("score") or 0))[:40]]
    trends = read_json(DATA / "format_trends.json", {}).get("trends", [])
    sstats = keeper.style_stats()
    user = (
        f"Plan the week starting {start}. The formats and times are FIXED by these slots:\n{json.dumps(slots)}\n\n"
        f"STEP 1 - IDEAS. Collect about {min(40, max(24, 2 * len(slots)))} candidate ideas from these 5 sources and score each out of 100:\n"
        "  demand (0-30: outlier multiple or seasonal heat or how often real people ask it), "
        "feel (0-30: hits a feeling the audience already has - guilt, 'I'm bad with money', broke by the 20th, the app "
        "they quit - or a scene they recognise, so a stranger stops in 1 second), "
        "sendability (0-20: would someone DM this to a specific friend or reply 'this is me'?), "
        "pillar fit (0-20: sits squarely in one content pillar and the 'one page, one habit' positioning). "
        "Demand is 0-30 as above; total out of 100 (cap at 100). A concrete number helps but is not the point: our data "
        "(2026-12-08) shows feeling-first posts win and calculation-first posts get 0-3 views. "
        "Then SUBTRACT up to 30 for low stakes (a trivial $5-$20 payoff with no yearly/lifetime total or surprising gap) "
        "and up to 30 for sameness (the same sub-theme as a recent post, e.g. another 'daily spending number').\n"
        "  Ideas that win in US money content right now: the real yearly/lifetime cost of a normal habit (car payment, "
        "subscriptions, DoorDash, a $6 latte), 'guess the number' on interest and payoff time, paycheck breakdowns at real "
        "salaries ($45k, $60k, $85k after tax), this-or-that money choices (lease vs buy, 15 vs 30-year loan, Roth vs "
        "traditional), compound growth by age, money myths people repeat, 'rich habit vs broke habit', timely rules "
        "(new year limits, tax season, holiday spending). Use them as angles, with our own numbers.\n"
        f"  a) Niche outliers (reuse their structure, never their wording): "
        f"{json.dumps([{k: o.get(k) for k in ('formula_id', 'hook', 'your_version', 'multiple')} for o in outl.get('outliers', [])], ensure_ascii=False)}\n"
        f"  b) Seasonal moments this month: {season}\n"
        f"  c) Real questions this week on Reddit: {json.dumps([r['title'] for r in reddit][:30], ensure_ascii=False)}\n"
        f"  d) Our winners to remix (2 new versions each: new hook, other format): {json.dumps(lstate.get('remix', []), ensure_ascii=False)}\n"
        f"     Threads posts that won on replies: {json.dumps(read_json(DATA / 'threads_winners.json', {}).get('winners', []), ensure_ascii=False)}\n"
        f"  e) Fresh web research for this week (timely, sourced; 'why now' raises demand): {json.dumps(web, ensure_ascii=False)}\n"
        f"  f) Idea bank (researched daily, pre-scored; prefer these): {json.dumps(bank_top, ensure_ascii=False)}\n"
        "STEP 1b - FORMAT. Give every post a `style` from the format-library skill that fits the idea (reel styles for "
        "reels, carousel styles for carousels). Mix styles across the week (no style more than twice in a row). Lean on "
        f"styles that win for us {json.dumps(sstats, ensure_ascii=False)} but keep about 1 in 5 posts on a style we have "
        f"tried least, so we keep learning. Current format trends: {json.dumps(trends[:6], ensure_ascii=False)}\n"
        "STEP 2 - PICK. Fill each slot with the highest-scoring ideas (score >= 75 only), spread across pillars. "
        "Slots with trial=true are TRIAL reels: Instagram shows them to non-followers first and shares them with followers "
        "only if they do well. Use them to test a bolder hook, a new hook formula, or a strong idea from a different "
        "pillar (score >= 70 is fine). Never put the same topic on two slots, and no sub-theme more than twice a week.\n\n"
        f"Content pillars and target share (%): {cfg.get('content_pillars')}\n"
        f"Paused hook formulas (do not use): {learning.banned_formulas()}\n"
        f"Topics already used recently (do not repeat): {recent}\n"
        f"Our recent performance: {json.dumps(perf, ensure_ascii=False)}\n"
        f"Learnings from the last audit:\n{learn or '(none yet)'}\n"
        f"Accounts you may pick for engagement (ONLY these handles): {pool}\n\n"
        "Keep every string short (idea and angle: one sentence each). "
        "Return JSON: {\"ideas\": [{\"idea\", \"source\" (outlier|seasonal|reddit|remix), \"score\", \"demand\", \"feel\", \"sendability\", \"fit\"}], "
        "\"posts\": [{\"date\", \"time\", \"format\", \"topic\", \"angle\", \"pillar\", \"score\", "
        "\"hook_formula\" (int), \"hook\", \"style\", \"source\"}], \"engage\": [{\"username\", \"role\" (reach|peer|buyer), \"why\"}], "
        "\"notes\"}. One post per slot, same order."
    )
    res = llm.run(cfg, "plan", [("ig-plan", []), ("format-library", []), ("onepage-brand", []), HOOKS], user, fixture=lambda: fixtures.plan(slots), max_tokens=16000)
    posts = res.get("posts", [])
    # enforce slots even if the model drifted
    for p, s in zip(posts, slots):
        p.update({"date": s["date"], "time": s["time"], "format": s["format"], "trial": s.get("trial", False)})
    res["posts"] = posts[: len(slots)]
    res["engage"] = [e for e in res.get("engage", []) if e.get("username") in pool][:10]
    res["week_start"] = start.isoformat()
    write_json(DATA / "plans" / f"{start}.json", res)
    log(f"plan: {len(res['posts'])} posts, {len(res['engage'])} accounts to engage")
    return res


# ------------------------------------------------------------------ generate + render
def _draft(cfg, spec, fmt, banned, feedback=None, previous=None):
    brief = json.dumps(spec, ensure_ascii=False)
    rules = (f"\nDo NOT use these paused hook formulas: {banned}." if banned else "")
    if feedback:
        rules += ("\n\nYOUR PREVIOUS DRAFT FAILED THE QUALITY GATE. Fix every point and rewrite it fully:\n- "
                  + "\n- ".join(feedback) + "\nPrevious draft:\n" + json.dumps(previous, ensure_ascii=False)[:6000])
    cta = cfg["offer"]["cta_line"]
    brand = ("onepage-brand", [])
    if fmt == "carousel":
        return llm.run(cfg, "carousel", [brand, ("format-library", []), ("ig-carousel", []), ("copywriting", []), ("creative-design", []), HOOKS],
                       "Produce this Instagram carousel from the weekly plan, using the onepage.habits design system templates "
                       "and the carousel `style` in the brief (format-library skill; default notebook).\n" + brief +
                       "\nGenerate 5 cover hooks (different formulas from the brand skill, at least 2 feeling-first ones), score them, put "
                       "the best on the cover (max 10 words, understood in ONE second without math, a feeling, scene or contradiction "
                       "first, max 2 numbers, a curiosity gap the slides close, ==highlight== the one key word). "
                       "8-10 slides. SHOW, don't tell: at least 4 slides are visual templates, and never two `step` slides in a row. "
                       "Templates: `cover` (first), `bars` (2-4 bars: items [[label, \"$1,560\"], ...] for a gap between choices), "
                       "`big` (one huge `number` + `title`: the yearly/10-year/lifetime total), `split` (items that add up to a whole: "
                       "where a paycheck goes), `versus` (left/right: {label, value, note<=8 words}), `checklist` (3-5 actions, <=6 "
                       "words each), `step` (label + title + `math` lines with [+$x]/[-$x], last line starts with '='), `table` "
                       "(kicker 'screenshot this', 3-6 rows + total), `cta` (last; title = a send/save line naming a person; body "
                       "includes 'Examples, not advice.'). Shape: hook -> why it matters -> the surprising number (big or bars) -> "
                       "how it works (step/split/versus) -> what to do (checklist) -> table to screenshot -> cta. Use the stakes: "
                       "show the yearly or 10-year total, not just the monthly one. Max 25 words per slide, grade 6, one ==highlight== "
                       "per slide at most. Every number must agree across slides. Caption (no hashtags, no disclaimer, the system adds "
                       f"them): hook line, 1-2 lines of context with the key number, then one CTA (default: {cta})." + rules +
                       "\nReturn JSON: {\"style\", \"hooks\": [{\"formula\", \"text\", \"score\"}], \"slides\": [{\"template\", "
                       "\"hook\", \"sub\", \"kicker\", \"label\", \"title\", \"body\", \"number\", \"math\": [...], \"items\": [...], "
                       "\"left\": {...}, \"right\": {...}, \"rows\": [[label, value]], \"total\": [label, value]}], \"caption\", \"alt_text\"}",
                       fixture=lambda: fixtures.carousel(spec))
    return llm.run(cfg, "reel", [brand, ("format-library", []), ("ig-reel", []), ("copywriting", []), ("creative-design", []), HOOKS],
                   "Produce this reel from the weekly plan. It is a FACELESS VOICED reel in the onepage.habits design system: a calm "
                   "voice reads each beat's `line`; the screen SHOWS each beat as a moving visual (sound-off viewers read the screen "
                   "only), with a small hand-written `label`. Every beat cuts to a new colour, so the screen keeps changing.\n" + brief +
                   "\nOUR DATA (2026-12-08): viewers leave our reels at a median 2.7 seconds. The first second decides everything, and "
                   "a hook that needs math to understand loses them. Short beats long.\n"
                   "What makes people stop, watch to the end and send it:\n"
                   "- FEELING FIRST: the hook names a feeling they already have (guilt, 'I'm bad with money', broke by the 20th) or a "
                   "thing they own or do (gym card, the Target run, the card statement), plus at most ONE number. Max 2 numbers, "
                   "and 2 only as a direct A-vs-B contrast. Never a chain like '$40 a month, 5 visits a year: $96 a visit'.\n"
                   "- STAKES in one number: the yearly or lifetime total, or the gap between two choices, said once and shown big.\n"
                   "- A CURIOSITY GAP in the first second that the last beat closes.\n"
                   "- One concrete scene people recognise (the Target run, the 3rd streaming app, the car payment, the friend's "
                   "wedding), not abstract advice.\n"
                   "- A twist or reveal in the second half (the number is bigger than they guessed, the 'cheap' option costs more).\n"
                   "\nRules: 3-4 beats. Voice-over 22-38 words in total (10-18 seconds at our voice speed; short sentences). Beat 1: `line` IS the hook "
                   "(max 12 spoken words, one breath, no setup); `text` is the hook itself (max 10 words, feeling/scene/contradiction "
                   "first, max 2 numbers, ==highlight== the key word) and becomes the reel cover. "
                   "EVERY middle beat gets a `visual` from the format-library schema: receipt, quiz + reveal, versus, flip, count, "
                   "checklist, bars, split, growth. Pick the visual that SHOWS that beat's idea (two choices -> versus or bars; where money goes -> split or "
                   "receipt; money over time -> growth or count; a number people misjudge -> quiz then reveal). `text` (max 7 words) "
                   "is a fallback headline. `label` is short and hand-written ('the math', 'the twist', 'guess'), never repeats the text. "
                   "Last beat: pay off the hook with the payoff number in one short sentence that loops back to the hook, label "
                   "'remember', then at most ONE short call to action that fits the post (rotate: 'save this for payday', "
                   "'comment your number', 'send it to the friend who...', 'follow for part 2'; often none is best). "
                   "`line` has NO markup. Every number on screen must match the voice-over and the math must be right. "
                   "`series`: the style's series name from the format-library (e.g. 'receipt check', 'guess the number'). "
                   "Plain words, grade 6, contractions. Caption (no hashtags, no disclaimer, the system adds them): hook line, 1-2 "
                   f"lines of context with the payoff number, one CTA (default: {cta})." + rules +
                   "\nReturn JSON: {\"style\", \"series\", \"hooks\": [{\"formula\", \"text\", \"score\"}] (5 hooks, different formulas), "
                   "\"beats\": [{\"line\", \"text\", \"label\", \"visual\", \"cta\" (bool)}], \"cover_text\", "
                   "\"cover_sub\" (optional, <=5 words of tension like 'most people guess wrong', or empty; never 'the math in 30 seconds'), \"caption\"}",
                   fixture=lambda: fixtures.reel(spec))


def _template_for(date_str):
    """Rotate the reel templates evenly within the week, never the same template twice in a row."""
    week = datetime.fromisoformat(date_str).isocalendar()[:2]
    used = [p.get("template") for p in _queue_posts()
            if p.get("format") == "reel" and datetime.fromisoformat(p["date"]).isocalendar()[:2] == week]
    counts = {t: used.count(t) for t in render.TEMPLATES}
    last = used[-1] if used else None
    return min(render.TEMPLATES, key=lambda t: (t == last, counts[t], render.TEMPLATES.index(t)))


BAR = 3  # content standard version: 2 = visual beats/slides, stakes, novelty, strict editor (2026-12-04);
#           3 = feeling-first hooks (max 2 numbers), 3-4 beat reels of 10-18s, scroll-stop + talkability editor (2026-12-08)


def generate(cfg, plan_obj, only=None):
    from . import learning, quality, voice
    handle = cfg["account"]["handle"]
    brand = cfg["brand"]
    banned = learning.banned_formulas()
    made = []
    recent_hooks = [p.get("hook") for p in _queue_posts() if p.get("hook")][-60:]
    for spec in plan_obj["posts"]:
        if only and spec["date"] != only:
            continue
        d = QUEUE / (f"{spec['date']}-{spec['time'].replace(':', '')}-{slug(spec['topic'])}" + (f"-{spec['variant']}" if spec.get("variant") else ""))
        if (d / "post.json").exists():
            log(f"generate: {d.name} exists, skipping")
            continue
        fmt = spec["format"]
        if fmt not in ("carousel", "reel"):
            log(f"generate: unknown format {fmt}")
            continue
        # novelty is checked against other posts, not against the old version of this same slot
        slot_hooks = {p.get("hook") for p in _queue_posts() if p.get("date") == spec["date"] and p.get("time") == spec["time"]}
        others = [h for h in recent_hooks if h not in slot_hooks]
        out = _draft(cfg, spec, fmt, banned)
        best_hook = lambda o: (max(o.get("hooks") or [{}], key=lambda h: h.get("score", 0) or 0) or {}).get("text")
        ok, fails, qrep = quality.check(fmt, out, best_hook(out), recent=others)
        best = (out, fails, qrep)
        for attempt in range(2):
            if ok:
                break
            log(f"generate: {spec['date']} gate failed ({len(fails)}): {fails}")
            out = _draft(cfg, spec, fmt, banned, feedback=fails, previous=out)
            ok, fails, qrep = quality.check(fmt, out, best_hook(out), recent=others)
            if len(fails) < len(best[1]):
                best = (out, fails, qrep)
        if not ok:
            out, fails, qrep = best
        # independent editor: one rewrite with its notes if the draft is below the bar
        from . import editor
        try:
            ed = editor.review(cfg, fmt, out, spec)
            last = (out, ed)
            for _round in range(3):  # up to 3 editor rewrites from the latest attempt; keep the best-scoring draft
                if ed["pass"] or not last[1].get("notes"):
                    break
                log(f"generate: editor {last[1]['overall']} (best {ed['overall']}) -> rewrite: {last[1]['notes'][:2]}")
                notes = ["EDITOR: " + n for n in last[1]["notes"]]
                out2 = _draft(cfg, spec, fmt, banned, feedback=notes, previous=last[0])
                ok2, fails2, qrep2 = quality.check(fmt, out2, best_hook(out2), recent=others)
                if not ok2 and len(fails2) > len(fails):  # fix the gate first, then let the editor look again
                    out2 = _draft(cfg, spec, fmt, banned, feedback=fails2 + notes, previous=out2)
                    ok2, fails2, qrep2 = quality.check(fmt, out2, best_hook(out2), recent=others)
                    if not ok2 and len(fails2) > len(fails):
                        continue
                ed2 = editor.review(cfg, fmt, out2, spec)
                last = (out2, ed2)
                if ed2["overall"] >= ed["overall"]:
                    out, fails, qrep, ed = out2, fails2, qrep2, ed2
        except Exception as e:  # the editor improves posts; it never blocks them
            log(f"generate: editor skipped: {e}")
            ed = {}
        cap, rep = humanize(out.get("caption", ""))
        full_caption, tags = ds.caption(cap, None, _last_hashtags(cfg))
        best_h = max(out.get("hooks", [{}]), key=lambda h: h.get("score", 0) or 0) if out.get("hooks") else {}
        best_h["formula"] = _formula_id(best_h.get("formula", spec.get("hook_formula")))
        when = datetime.fromisoformat(f"{spec['date']}T{spec['time']}").replace(tzinfo=tz(cfg))
        post = {**spec, "hook": best_h.get("text", spec.get("hook")), "hook_formula": best_h.get("formula", spec.get("hook_formula")),
                "hook_score": best_h.get("score"), "hooks": out.get("hooks"), "caption": full_caption[:2200], "hashtags": tags,
                "humanizer": {"score": rep["score"], "verdict": rep["verdict"], "fixes": rep["fixes"]},
                "quality": qrep, "editor": {k: ed.get(k) for k in ("overall", "pass", "scores", "notes")} if ed else None,
                "scheduled_at": when.isoformat(), "status": "queued", "attempts": 0, "design": "onepage.habits",
                "bar": BAR}
        post["style"] = out.get("style") or spec.get("style") or "notebook"
        post["ground"], post["page"] = _visual_slot(cfg, post)
        d.mkdir(parents=True, exist_ok=True)
        if fmt == "carousel":
            for s_ in out["slides"]:
                for k in ("title", "body", "sub", "label", "hook", "kicker"):
                    if s_.get(k):
                        s_[k] = humanize(s_[k])[0]
            post["slides"] = out["slides"]
            post["alt_text"] = out.get("alt_text")
            post["files"], post["design_lint"] = ds.carousel(post, d, post["page"])
            cover_title = next((x.get("hook") for x in post["slides"] if x.get("template") == "cover"), post["hook"])
        else:
            for b in out["beats"]:
                b["text"] = humanize(b.get("text", ""))[0]
                b["line"] = ds.plain(humanize(b.get("line", ""))[0])
            post["beats"] = out["beats"]
            post["series"] = out.get("series") or ""
            post["cover_text"] = out.get("cover_text") or out["beats"][0]["text"]
            post["cover_sub"] = out.get("cover_sub") or ""
            post["files"], post["cover"], post["voice"] = _render_reel(cfg, post, d)
            cover_title = post["cover_text"]
        if cfg["schedule"].get("daily_story") and not post.get("trial"):
            sf = ds.story(cover_title, ds.ground_after(post["ground"]), d / "story.jpg", fmt).name
            post["story"] = {"file": sf, "scheduled_at": (when + timedelta(hours=2)).isoformat(), "status": "queued"}
        write_json(d / "post.json", post)
        made.append(d)
        recent_hooks.append(post.get("hook"))
        from . import gitsync
        gitsync.checkpoint(f"generate: {d.name}")
        log(f"generate: {d.name} ({fmt}, editor {ed.get('overall')}, hook #{post['hook_formula']} score {post['hook_score']}, "
            f"grade {qrep['grade']}, gate {'pass' if not qrep['fails'] else 'FLAGGED ' + str(len(qrep['fails']))})")
    return made


def _feed(cfg):
    me = cfg["account"]["handle"]
    return sorted([p for p in _queue_posts() if p.get("status") != "cancelled" and p.get("account", me) == me],
                  key=lambda p: p["scheduled_at"])


def _visual_slot(cfg, post):
    """Ground (grid colour rhythm) and notebook page number for a post, from the posts before it."""
    before = [p for p in _feed(cfg) if p["scheduled_at"] < post["scheduled_at"] and p.get("_dir", Path()).name != post.get("_dirname")]
    prev = next((p.get("ground") for p in reversed(before) if p.get("ground")), None)
    return ds.ground_for(len(before) + 1, prev), f"page {len(before) + 1:02d}"


def _last_hashtags(cfg):
    fe = [p for p in _feed(cfg) if p.get("hashtags")]
    return fe[-1]["hashtags"] if fe else []


def _render_reel(cfg, post, d):
    """Voiced reel when the TTS model is available, silent text reel otherwise. Returns (files, cover, voice_info)."""
    from . import voice
    handle, brand = cfg["account"]["handle"], cfg["brand"]
    post["template"] = post.get("template") or _template_for(post["date"])
    vcfg = cfg.get("tts", {})
    if vcfg.get("enabled", True) and voice.available():
        try:
            wav = d / "voice.wav"
            timing = voice.synth([ds.plain(b["line"]) for b in post["beats"]], wav, voice=vcfg.get("voice", "af_heart"),
                                 speed=float(vcfg.get("speed", 1.08)))
            video, cover = ds.reel_voiced(post, d, timing, wav, post.get("ground", "cobalt"), post.get("page", "page 01"))
            wav.unlink(missing_ok=True)
            return [video], cover, {"voice": vcfg.get("voice", "af_heart"), "duration": timing["duration"]}
        except Exception as e:  # never block a post on TTS
            log(f"voice failed, falling back to text reel: {e}")
    # no voice model: same design, silent track, timings from word counts
    t, tb = 0.0, []
    for b in post["beats"]:
        ws = ds.plain(b.get("line") or b.get("text") or "").split() or ["."]
        dur = max(2.4, len(ws) / 2.6)
        step = dur / len(ws)
        tb.append({"line": b.get("line"), "start": t, "end": t + dur,
                   "words": [{"word": w, "start": round(t + k * step, 3), "end": round(t + (k + 1) * step, 3)} for k, w in enumerate(ws)]})
        t += dur
    wav = d / "silence.wav"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", f"{t:.2f}", str(wav)], check=True)
    video, cover = ds.reel_voiced(post, d, {"duration": t, "beats": tb}, wav, post.get("ground", "cobalt"), post.get("page", "page 01"))
    wav.unlink(missing_ok=True)
    return [video], cover, None


# ------------------------------------------------------------------ engage list
def engage(cfg, plan_obj):
    accts = read_json(DATA / "outliers.json", {}).get("accounts", {})
    items = []
    for e in plan_obj.get("engage", []):
        a = accts.get(e["username"])
        if a and a.get("latest", {}).get("caption"):
            items.append({"username": e["username"], "role": e.get("role"), "permalink": a["latest"]["permalink"],
                          "caption": a["latest"]["caption"]})
    drafts = {}
    if items:
        res = llm.run(cfg, "comments", [("ig-comment", [])],
                      "Write ONE comment (the best of your three options) for each post. "
                      "Return JSON: {\"comments\": [{\"username\", \"comment\"}]}\n\n" + json.dumps(items, ensure_ascii=False, indent=1),
                      fixture=lambda: fixtures.comments(items))
        drafts = {c["username"]: humanize(c["comment"])[0] for c in res.get("comments", [])}
    for it in items:
        it["comment"] = drafts.get(it["username"], "")
    return items


def collabs(cfg, plan_obj, n=5):
    """Draft joint-reel ideas + invite DMs for up to n finance creators. Never sends anything."""
    accts = read_json(DATA / "outliers.json", {}).get("accounts", {})
    pool = []
    for u in list(dict.fromkeys(list(cfg.get("collab_targets") or []) + list(accts) + list(cfg.get("competitors", [])))):
        pool.append({"username": u, "followers": (accts.get(u) or {}).get("followers")})
    # mid-size accounts first: they say yes more often
    pool.sort(key=lambda a: (a["followers"] is None, abs((a["followers"] or 0) - 60000)))
    pool = pool[:n]
    if not pool:
        return []
    topics = [p.get("topic") for p in plan_obj.get("posts", [])][:12]
    res = llm.run(cfg, "collabs", [("ig-comment", [])],
                  "For each account, propose ONE joint reel published as an Instagram Collab post (both accounts co-author it, "
                  "it shows to both audiences). The idea must fit both accounts and our 'one page, one habit' money niche, "
                  "and include one worked $ example. Then write a short, friendly invite DM from us (max 70 words, no flattery "
                  "clichés, no promises of follower numbers, offer to do the script and editing). "
                  f"Our topics this week for context: {topics}\n"
                  "Return JSON: {\"collabs\": [{\"username\", \"idea\", \"dm\"}]}\n\n" + json.dumps(pool, ensure_ascii=False),
                  fixture=lambda: {"collabs": [{"username": a["username"], "idea": "Paycheck split: your version vs mine, same $3,000",
                                                "dm": "Hi! I run @onepage.habits. Want to co-post a reel?"} for a in pool]})
    by = {a["username"]: a for a in pool}
    out = []
    for c in res.get("collabs", []):
        if c.get("username") in by:
            out.append({**by[c["username"]], "idea": c.get("idea", ""), "dm": humanize(c.get("dm", ""))[0]})
    return out


def weekly_report(cfg, plan_obj, items, collab=None):
    outl = read_json(DATA / "outliers.json", {})
    lines = [f"# Week of {plan_obj['week_start']}", "",
             f"Instagram this week: {sum(1 for p in plan_obj.get('posts', []) if p.get('format') == 'reel' and not p.get('trial'))} reels, "
             f"{sum(1 for p in plan_obj.get('posts', []) if p.get('trial'))} trial reels, "
             f"{sum(1 for p in plan_obj.get('posts', []) if p.get('format') == 'carousel')} carousels (new this run).", "",
             "Everything below is generated, rendered and scheduled. Optional: the 10-minute comment round.", "",
             "## Scheduled posts", "", "| Day | Time | Format | Hook | Score |", "|---|---|---|---|---|"]
    for p in sorted(_queue_posts(), key=lambda x: x["scheduled_at"]):
        if p["date"] >= plan_obj["week_start"] and p.get("status") != "cancelled" and p.get("account", cfg["account"]["handle"]) == cfg["account"]["handle"]:
            lines.append(f"| {p['date']} | {p['time']} | {p['format'] + (' (trial)' if p.get('trial') else '')} | #{p.get('hook_formula')} {p.get('hook')} | {p.get('hook_score')} |")
    lines += ["", "## Comment round (post these by hand, ~10 min)", ""]
    if items:
        for it in items:
            lines += [f"- **@{it['username']}** ({it.get('role')}) {it['permalink']}", f"  > {it['comment']}", ""]
    else:
        lines += ["_No readable accounts this week. Add Business/Creator handles to `competitors` in config/niche.yaml._", ""]
    if collab:
        lines += ["## Collab invites (send by hand in the app, then publish the reel as a Collab)", ""]
        for c in collab:
            fol = f"{c['followers']:,} followers" if c.get("followers") else "followers unknown"
            lines += [f"- **@{c['username']}** ({fol}): {c['idea']}", f"  > {c['dm']}", ""]
        lines += ["_Add the creators you want to `collab_targets` in config/niche.yaml (10K-200K followers say yes most)._", ""]
    if outl.get("outliers"):
        lines += ["## Swipe file (niche outliers)", "", "| x | Account | Hook | Your version |", "|---|---|---|---|"]
        for o in outl["outliers"][:6]:
            lines.append(f"| {o['multiple']}x | @{o['account']} | {(o.get('hook') or '')[:80]} | {o.get('your_version', '')} |")
    if outl.get("skipped"):
        lines += ["", "**Skipped accounts:** " + ", ".join(f"@{s['username']} ({s['reason'][:60]})" for s in outl["skipped"])]
    if plan_obj.get("notes"):
        lines += ["", f"_Planner notes: {plan_obj['notes']}_"]
    from . import learning, pipeline_threads
    lines += learning.report_lines()
    from . import keeper, timing
    lines += timing.report_lines(cfg)
    kp = read_json(DATA / "keeper.json", {})
    lines += ["## Content supply and quality", "",
              f"- Idea bank: {len(keeper.fresh())} fresh researched ideas (daily web scan + weekly research + evergreen top-up).",
              f"- Keeper (daily): filled {kp.get('filled_ig', 0)} Instagram and {kp.get('filled_threads', 0)} Threads slots; "
              f"replaced {len(kp.get('replaced', []))} weak posts; timely swap: {((kp.get('timely') or {}).get('idea') or 'none')}.", ""]
    ss = keeper.style_stats()
    if ss:
        lines += ["## Formats that work for us", "", "| Format | Posts | Avg views | Shares+saves per reach |", "|---|---|---|---|"]
        for k, v in sorted(ss.items(), key=lambda kv: -kv[1]["ss_rate"]):
            lines.append(f"| {k} | {v['n']} | {v['avg_views']:,} | {v['ss_rate']}% |")
        lines.append("")
    tr = read_json(DATA / "format_trends.json", {}).get("trends", [])
    if tr:
        lines += ["## Format trends this week", ""] + [f"- **{x.get('name')}** ({x.get('platform')}): {x.get('our_version')}"
                                                       + (" _(needs a new template)_" if x.get("needs_new_template") else "") for x in tr[:6]] + [""]
    ideas = sorted(plan_obj.get("ideas", []), key=lambda i: -(i.get("score") or 0))[:10]
    if ideas:
        lines += ["", "## Top ideas this week (score /100)", "", "| Score | Source | Idea |", "|---|---|---|"]
        lines += [f"| {i.get('score')} | {i.get('source')} | {(i.get('idea') or '')[:90]} |" for i in ideas]
    lines += pipeline_threads.report_lines(cfg, plan_obj["week_start"])
    path = REPORTS / f"week-{plan_obj['week_start']}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


# ------------------------------------------------------------------ publish
def _queue_posts():
    out = []
    for f in sorted(QUEUE.glob("*/post.json")):
        p = read_json(f, {})
        p["_dir"] = f.parent
        out.append(p)
    return out


def _save(p):
    d = p.pop("_dir")
    write_json(d / "post.json", p)
    p["_dir"] = d


def due(cfg):
    t = now(cfg)
    items = []
    for p in _queue_posts():
        if (p.get("status") in ("queued", "error") and p.get("attempts", 0) < 3 and not p.get("hold")
                and datetime.fromisoformat(p["scheduled_at"]) <= t):
            items.append(("post", p))
        st = p.get("story")
        if st and p.get("status") == "published" and st.get("status") == "queued" and datetime.fromisoformat(st["scheduled_at"]) <= t:
            items.append(("story", p))
    return items


def _wait_urls(urls, tries=12):
    """GitHub Pages can take a minute or two after deploy. Instagram fails hard on a 404."""
    from .config import DRY
    if DRY:
        return
    import time
    import requests
    for u in urls:
        for i in range(tries):
            try:
                if requests.head(u, timeout=20, allow_redirects=True).status_code == 200:
                    break
            except requests.RequestException:
                pass
            time.sleep(15)
        else:
            raise IGError(f"media not reachable yet: {u}")


def publish(cfg, ig: IG):
    if not cfg["automation"].get("auto_publish", True):
        log("publish: auto_publish is off")
        return []
    base = cfg["automation"].get("media_base_url", "").rstrip("/")
    if not base:
        raise SystemExit("media_base_url is empty in config/niche.yaml (set it to your GitHub Pages URL)")
    done, feed_done = [], False
    for kind, p in due(cfg):
        url = lambda f: f"{base}/queue/{p['_dir'].name}/{f}"
        try:
            files = p["files"] if kind == "post" else [p["story"]["file"]]
            _wait_urls([url(f) for f in files])
            if kind == "post":
                if feed_done:
                    continue  # max one feed post per run
                if p.get("attempts", 0) > 0:  # an earlier attempt may have gone live despite the error
                    since = (datetime.fromisoformat(p["scheduled_at"]) - timedelta(minutes=5)).astimezone(
                        timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
                    live = ig.find_published(p["caption"], since=since)
                    if live:
                        p.update(status="published", published={**live, "at": now(cfg).isoformat(), "recovered": True})
                        p.pop("error", None)
                        log(f"publish: {p['_dir'].name} was already live ({live.get('permalink')}), not posting again")
                        done.append(f"{kind}:{p['_dir'].name}")
                        _save(p)
                        continue
                if p["format"] == "carousel":
                    res = ig.publish_carousel([url(f) for f in p["files"]], p["caption"])
                else:
                    args = (url(p["files"][0]), p["caption"], url(p["cover"]) if p.get("cover") else None)
                    try:
                        res = ig.publish_reel(*args, trial=bool(p.get("trial")))
                    except IGError as e:
                        if not p.get("trial"):
                            raise
                        # e.g. "(code 10)": the account is not eligible for trial reels yet
                        log(f"publish: trial reel refused ({e}), posting as a normal reel")
                        res = ig.publish_reel(*args, trial=False)
                        p["trial_fallback"] = str(e)[:200]
                p.update(status="published", published={**res, "at": now(cfg).isoformat()})
                feed_done = True
            else:
                res = ig.publish_story(url(p["story"]["file"]))
                p["story"].update(status="published", published={**res, "at": now(cfg).isoformat()})
            done.append(f"{kind}:{p['_dir'].name}")
            log(f"publish: {kind} {p['_dir'].name} -> {res.get('permalink')}")
        except IGError as e:
            if kind == "post":
                p["attempts"] = p.get("attempts", 0) + 1
                p.update(status="error", error=str(e))
            else:
                p["story"].update(status="error", error=str(e))
            log(f"publish FAILED {kind} {p['_dir'].name}: {e}")
        _save(p)
    done += crosspost_facebook(cfg)
    return done


def facebook_due(cfg):
    """True when a Facebook slot is open and a recent Instagram reel is waiting for it."""
    fbc = cfg.get("facebook") or {}
    if not fbc.get("enabled"):
        return False
    t = now(cfg)
    times = (read_json(DATA / "timing.json", {}).get("facebook", {}).get("times") or fbc.get("times") or [])
    used = read_json(DATA / "fb_slots.json", {}).get(t.date().isoformat(), [])
    if times and not [hm for hm in times if hm <= t.strftime("%H:%M") and hm not in used]:
        return False
    return any(p["format"] == "reel" and p.get("status") == "published"
               and (p.get("facebook") or {}).get("status") not in ("published", "skipped")
               and (p.get("facebook") or {}).get("attempts", 0) < 3
               and datetime.fromisoformat(p["published"]["at"]) > t - timedelta(days=2)
               and p.get("account", cfg["account"]["handle"]) == cfg["account"]["handle"]
               for p in _queue_posts())


def crosspost_facebook(cfg, limit=1, force=False):
    """Post published IG reels to the linked Facebook Page as Facebook Reels. Never blocks Instagram."""
    fbc = cfg.get("facebook") or {}
    if not fbc.get("enabled"):
        return []
    from .fb import FB, FBError
    fb = FB(cfg)
    base = cfg["automation"]["media_base_url"].rstrip("/")
    t = now(cfg)
    out = []
    times = (read_json(DATA / "timing.json", {}).get("facebook", {}).get("times") or fbc.get("times"))
    if times and not force:
        used = read_json(DATA / "fb_slots.json", {})
        today = t.date().isoformat()
        open_slots = [hm for hm in times if hm <= t.strftime("%H:%M") and hm not in used.get(today, [])]
        if not open_slots:
            return []
        limit = 1
        slot = open_slots[-1]
    todo = [p for p in _queue_posts() if p["format"] == "reel" and p.get("status") == "published"
            and p.get("account", cfg["account"]["handle"]) == cfg["account"]["handle"]
            and not (p.get("facebook") or {}).get("status") in ("published", "skipped")
            and (p.get("facebook") or {}).get("attempts", 0) < 3
            and datetime.fromisoformat(p["published"]["at"]) > t - timedelta(days=2)]
    for p in sorted(todo, key=lambda p: p["published"]["at"])[:limit]:
        f = p.setdefault("facebook", {})
        try:
            res = fb.publish_reel(f"{base}/queue/{p['_dir'].name}/{p['files'][0]}", p["caption"])
            f.update(status="published", published={**res, "at": now(cfg).isoformat()})
            out.append(f"facebook:{p['_dir'].name}")
            if times and not force:
                used = read_json(DATA / "fb_slots.json", {})
                used = {k: v for k, v in used.items() if k >= (t - timedelta(days=7)).date().isoformat()}
                used.setdefault(t.date().isoformat(), []).extend(open_slots)  # late slots are not stacked
                write_json(DATA / "fb_slots.json", used)
            log(f"publish: facebook reel {p['_dir'].name} -> {res.get('permalink')}")
        except (FBError, KeyError, ValueError) as e:
            f["attempts"] = f.get("attempts", 0) + 1
            f.update(status="error", error=str(e)[:300])
            log(f"publish FAILED facebook {p['_dir'].name}: {e}")
        _save(p)
    return out


# ------------------------------------------------------------------ replies
def reply(cfg, ig: IG):
    if not cfg["automation"].get("auto_reply", True):
        return []
    me = cfg["account"]["handle"].lower()
    seen = set(read_json(DATA / "replied.json", []))
    pending = []
    for m in ig.my_media(8):
        for c in ig.comments(m["id"]):
            if c["id"] in seen or c["id"] in {x["id"] for x in pending} or c.get("username", "").lower() == me:
                continue
            if any(r.get("username", "").lower() == me for r in c.get("replies", {}).get("data", [])):
                seen.add(c["id"])
                continue
            pending.append({"id": c["id"], "username": c.get("username"), "text": c.get("text", "")[:500],
                            "post": (m.get("caption") or "")[:200]})
    pending = pending[: int(cfg["automation"].get("max_replies_per_run", 15))]
    sent = []
    if pending:
        res = llm.run(cfg, "replies", [("ig-reply", [])],
                      "Triage and reply to these comments on OUR posts. SPAM gets reply null. "
                      f"LEAD comments with the keyword {cfg['offer']['cta_keyword']}: say it's in the link in bio "
                      "(we cannot DM automatically) and ask one question.\n"
                      "Return JSON: {\"replies\": [{\"id\", \"tag\", \"reply\" (string or null)}]}\n\n"
                      + json.dumps(pending, ensure_ascii=False, indent=1),
                      fixture=lambda: fixtures.replies(pending))
        for r in res.get("replies", []):
            if r.get("reply"):
                try:
                    ig.reply(r["id"], humanize(r["reply"])[0][:300])
                    sent.append(r)
                except IGError as e:
                    log(f"reply {r['id']}: {e}")
                    continue
            seen.add(r["id"])
    write_json(DATA / "replied.json", sorted(seen))
    log(f"reply: {len(sent)} replies sent, {len(pending) - len(sent)} skipped")
    return sent


# ------------------------------------------------------------------ audit
def audit(cfg, ig: IG):
    rows = insights(cfg, ig)
    prof = read_json(DATA / "profile.json", {})
    res = llm.run(cfg, "audit", [("ig-audit", []), ("ig-profile", ["rubric.json"])],
                  "Audit the last 30 days. Then score the profile with the rubric using only the API fields "
                  "given (items you cannot see: mark 'check manually', score 0, and say so), and write paste-ready "
                  "rewrites for name field and bio.\n"
                  "Return JSON: {\"report_md\" (markdown), \"rules\": [3-5 rules for next month], "
                  "\"profile\": {\"score\", \"rewrites\": {\"name_field\", \"bio\"}}}\n\n"
                  f"POSTS: {json.dumps(rows, ensure_ascii=False)[:60000]}\n\nPROFILE: {json.dumps(prof, ensure_ascii=False)}",
                  fixture=lambda: fixtures.audit(rows))
    month = now(cfg).strftime("%Y-%m")
    (DATA / "learnings.md").write_text(f"# Rules from audit {month}\n\n" + "\n".join(f"- {r}" for r in res.get("rules", [])) + "\n",
                                       encoding="utf-8")
    pr = res.get("profile", {})
    rw = pr.get("rewrites", {})
    md = [f"# Monthly audit {month}", "", res.get("report_md", ""), "", "## Rules for next month (the planner now follows these)", ""]
    md += [f"{i}. {r}" for i, r in enumerate(res.get("rules", []), 1)]
    md += ["", f"## Profile score (API-visible items): {pr.get('score')}/100", "",
           "Paste these in the app (the API cannot edit the bio):", "", "```", f"Name: {rw.get('name_field', '')}",
           "Bio:", rw.get("bio", ""), "```"]
    path = REPORTS / f"audit-{month}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(md) + "\n", encoding="utf-8")
    log(f"audit: {path.name}")
    return path


# ------------------------------------------------------------------ cross-platform remix (daily)
def remix_threads(cfg):
    """Turn a Threads post that clearly won into a reel within ~48h: it takes over the next trial-reel slot."""
    posts = read_json(DATA / "threads_posts.json", {}).get("posts", [])
    t = now(cfg)
    recent = [p for p in posts if p.get("timestamp", "") >= (t - timedelta(days=3)).strftime("%Y-%m-%d")]
    views = [p.get("views") or 0 for p in posts[:40] if p.get("views")]
    med = statistics.median(views) if views else 0
    used = set(read_json(DATA / "remixed.json", []))
    win = [p for p in recent if p.get("id") not in used and p.get("text")
           and ((p.get("views") or 0) >= max(500, 2 * med) or (p.get("replies") or 0) >= 5)]
    win.sort(key=lambda p: ((p.get("replies") or 0), (p.get("views") or 0)), reverse=True)
    if not win:
        log("remix: no clear Threads winner in the last 3 days")
        return None
    w = win[0]
    slots = [p for p in _queue_posts() if p.get("trial") and p.get("status") == "queued"
             and datetime.fromisoformat(p["scheduled_at"]) >= t + timedelta(hours=6)]
    slots.sort(key=lambda p: p["scheduled_at"])
    if not slots:
        log("remix: no open trial-reel slot in the queue")
        return None
    old = slots[0]
    spec = {"date": old["date"], "time": old["time"], "format": "reel", "trial": True,
            "topic": (w["text"].split("\n")[0])[:70], "pillar": w.get("pillar") or old.get("pillar"),
            "angle": "Remix of our Threads post that won (" + str(w.get("views")) + " views, " + str(w.get("replies")) +
                     " replies). Keep its core idea and numbers, write a new spoken hook: " + w["text"][:480],
            "hook": (w["text"].split("\n")[0])[:80], "hook_formula": old.get("hook_formula"), "source": "threads-remix"}
    made = generate(cfg, {"posts": [spec]})
    if made:
        old.update(status="cancelled", cancelled_reason=f"replaced by Threads remix {w.get('id')}")
        _save(old)
        write_json(DATA / "remixed.json", sorted(used | {w.get("id")}))
        log(f"remix: Threads {w.get('id')} -> {made[0].name}")
    return made
