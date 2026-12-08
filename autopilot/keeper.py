"""The keeper: runs every day so the schedule is never empty and nothing weak goes out.

1. Idea bank (data/idea_bank.json): fresh researched ideas, scored. Refilled daily from a web scan of
   what US money conversations are about right now, plus weekly research, Reddit, competitor outliers,
   our own winners; topped up with evergreen ideas so it never runs dry (>= 40 fresh ideas).
2. Coverage: every Instagram and Threads slot for the next 7 days is filled.
3. Quality floor: a queued post that is held, flagged by the gate, below the editor floor, or missing its
   media is regenerated in the same slot (up to 2 tries). Publishing never ships a held post.
4. Timely ideas: a sourced idea that matters this week takes over the next open trial-reel slot.
5. Format trends: once a week, what presentation formats are working now (feeds the planner).
"""
import hashlib
import json
from datetime import date, datetime, timedelta

from . import llm, pipeline, pipeline_threads, topics
from .config import DATA, log, now, read_json, write_json

BANK = DATA / "idea_bank.json"
FLOOR = 7.0          # editor overall (1-10). The editor is strict: 8 means genuinely good.
FLOOR_V3 = 6.0       # bar 3 editor (2026-12-08) adds scroll_stop + talkability and scores ~0.5 lower on the same work
MIN_FRESH = 40
HORIZON_DAYS = 7
OLD_BAR_PER_RUN = 10  # queued posts written to an older content standard are rebuilt, at most this many a day
IDEA_RUBRIC = ("score 0-100: demand 25 (most US workers 22-35 face it), sendability 25, stakes 25 (a big yearly/10-year/lifetime number or a surprising gap), math 15, fit 10; an idea that only applies to a narrow group (one loan program, one state, one app) scores 60 at most")


def _id(text):
    return hashlib.sha1(text.lower().strip().encode()).hexdigest()[:10]


def bank():
    return read_json(BANK, {"ideas": []})


def _save_bank(b):
    b["ideas"] = sorted(b["ideas"], key=lambda i: (-(i.get("score") or 0)))[:400]
    write_json(BANK, b)


def add_ideas(ideas, source):
    b = bank()
    have = {i["id"] for i in b["ideas"]}
    n = 0
    for it in ideas:
        text = it.get("idea") or it.get("title") or ""
        if not text:
            continue
        i = _id(text)
        if i in have:
            continue
        b["ideas"].append({"id": i, "idea": text, "angle": it.get("angle"), "why_now": it.get("why_now"),
                           "source": source, "url": it.get("source") if str(it.get("source", "")).startswith("http") else None,
                           "pillar": it.get("pillar"), "style": it.get("style"), "score": it.get("score"),
                           "added": date.today().isoformat(), "expires": it.get("expires"), "used": None})
        have.add(i)
        n += 1
    _save_bank(b)
    return n


def fresh(b=None):
    b = b or bank()
    today = date.today().isoformat()
    return [i for i in b["ideas"] if not i.get("used") and (not i.get("expires") or i["expires"] >= today)]


def refill(cfg):
    """Daily scan + scoring + evergreen top-up."""
    t = now(cfg)
    try:
        res = llm.run(cfg, "daily-scan", [("onepage-brand", []), ("format-library", [])],
                      f"Today is {t.date().isoformat()}. Search the web for what US workers aged 22-32 are talking about "
                      "around money in the last 72 hours: news that hits everyday budgets, deadlines this week, prices or rates "
                      "that changed, money posts and debates going viral. Turn the best into 6-10 post ideas for onepage.habits "
                      "(one habit, one calculation, examples not advice; no investing tips). For each: idea, angle (the worked $ "
                      "example), why_now, the best `style` from the format library, pillar, expires (YYYY-MM-DD, when it stops "
                      "being timely), " + IDEA_RUBRIC + ", source URL. Only facts you found.\n"
                      "Return JSON: {\"ideas\": [{\"idea\", \"angle\", \"why_now\", \"style\", \"pillar\", \"expires\", \"score\", \"source\"}]}",
                      fixture=lambda: {"ideas": [{"idea": "Holiday return windows are closing", "angle": "$180 of gifts back",
                                                  "why_now": "returns close in January", "style": "receipt", "pillar": "spending_traps",
                                                  "expires": (t.date() + timedelta(days=10)).isoformat(), "score": 86,
                                                  "source": "https://example.com"}]},
                      max_tokens=6000, tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": 5}])
        log(f"keeper: daily scan +{add_ideas(res.get('ideas', []), 'daily-scan')} ideas")
    except Exception as e:
        log(f"keeper: daily scan skipped: {e}")
    for r in read_json(DATA / "topic_sources.json", {}).get("web", []):
        r.setdefault("score", 80)
    add_ideas(read_json(DATA / "topic_sources.json", {}).get("web", []), "weekly-research")
    add_ideas([{"idea": o.get("your_version"), "score": 78, "style": None} for o in read_json(DATA / "outliers.json", {}).get("outliers", []) if o.get("your_version")], "outlier")
    if len(fresh()) < MIN_FRESH:
        used = [i["idea"] for i in bank()["ideas"]][-120:]
        res = llm.run(cfg, "evergreen", [("onepage-brand", []), ("format-library", []), ("copywriting", [])],
                      f"Our idea bank is low. Write 30 NEW evergreen post ideas for onepage.habits across the pillars "
                      f"{cfg.get('content_pillars')}. Each must be genuinely useful (one habit, one worked $ calculation), "
                      "surprising enough to send or useful enough to save, and fit a format-library style. Score each 0-100 "
                      "honestly: " + IDEA_RUBRIC + ". Do not repeat these: " + json.dumps(used, ensure_ascii=False) +
                      "\nReturn JSON: {\"ideas\": [{\"idea\", \"angle\", \"style\", \"pillar\", \"score\"}]}",
                      fixture=lambda: {"ideas": [{"idea": f"Evergreen idea {k}", "angle": "$100 example", "style": "notebook",
                                                  "pillar": "paycheck_math", "score": 80} for k in range(30)]},
                      max_tokens=8000)
        log(f"keeper: evergreen +{add_ideas(res.get('ideas', []), 'evergreen')} ideas")
    b = bank()
    b["refreshed"] = t.isoformat()
    _save_bank(b)
    return len(fresh())


def rescore(cfg, n=80):
    """Re-score the top fresh ideas with the stakes-weighted rubric (one call)."""
    b = bank()
    pool = sorted([i for i in b["ideas"] if not i.get("used")], key=lambda i: -(i.get("score") or 0))[:n]
    if not pool:
        return 0
    res = llm.run(cfg, "rescore", [("onepage-brand", []), ("copywriting", [])],
                  "Re-score these post ideas for a US money-habits account (audience: workers 22-35). " + IDEA_RUBRIC + ". "
                  "Be strict: 85+ only for ideas most people would stop for and send. Ideas: " +
                  json.dumps([{"i": k, "idea": i["idea"], "angle": i.get("angle")} for k, i in enumerate(pool)], ensure_ascii=False) +
                  "\nReturn JSON: {\"scores\": [{\"i\", \"score\", \"stakes_angle\" (the big number to lead with, <= 12 words)}]}",
                  fixture=lambda: {"scores": [{"i": k, "score": 80, "stakes_angle": ""} for k in range(len(pool))]}, max_tokens=8000)
    for r in res.get("scores", []):
        k = r.get("i")
        if isinstance(k, int) and 0 <= k < len(pool):
            pool[k]["score"] = r.get("score", pool[k].get("score"))
            if r.get("stakes_angle"):
                pool[k]["angle"] = f"{pool[k].get('angle') or ''} | lead with: {r['stakes_angle']}".strip(" |")
            pool[k]["rescored"] = True
    _save_bank(b)
    log(f"keeper: rescored {len(pool)} ideas")
    return len(pool)


def mark_used(topics_used):
    b = bank()
    for i in b["ideas"]:
        if not i.get("used") and any(_close(i["idea"], tp) for tp in topics_used):
            i["used"] = date.today().isoformat()
    _save_bank(b)


def _close(a, b):
    wa, wb = set(str(a).lower().split()), set(str(b).lower().split())
    return len(wa & wb) >= max(3, min(len(wa), len(wb)) // 2)


def format_trends(cfg):
    """Weekly: which presentation formats work right now, mapped onto our building blocks."""
    try:
        res = llm.run(cfg, "format-trends", [("format-library", []), ("creative-design", [])],
                      "Search the web for presentation formats that are working on Instagram Reels, Instagram carousels and "
                      "Threads in the last 30 days, especially for educational and money content (faceless). For each trend: "
                      "what it is, why it works (send/save/comment), and how we can do it with our styles and beat visuals "
                      "(receipt, quiz/reveal, versus, flip, count, checklist, headline; carousel styles; Threads styles). If it "
                      "needs something we cannot render yet, say exactly what. Return 5-8 items with source URLs.\n"
                      "Return JSON: {\"trends\": [{\"name\", \"platform\", \"why\", \"our_version\", \"needs_new_template\" (bool), \"source\"}]}",
                      fixture=lambda: {"trends": [{"name": "Quiz reels", "platform": "instagram", "why": "comments",
                                                   "our_version": "quiz style", "needs_new_template": False, "source": "https://example.com"}]},
                      max_tokens=5000, tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": 5}])
        write_json(DATA / "format_trends.json", {"week": now(cfg).date().isoformat(), **res})
        return res
    except Exception as e:
        log(f"keeper: format trends skipped: {e}")
        return {}


def style_stats():
    """Per-style results from our own posts (shares+saves per reach, views)."""
    own = {p.get("id"): p for p in read_json(DATA / "own_posts.json", {}).get("posts", [])}
    agg = {}
    for p in pipeline._queue_posts():
        mid = (p.get("published") or {}).get("id")
        m = own.get(mid)
        if not m:
            continue
        k = f"{p['format']}:{p.get('style', 'notebook')}"
        reach = m.get("reach") or m.get("views") or 0
        ss = (m.get("shares") or 0) + (m.get("saved") or m.get("saves") or 0)
        a = agg.setdefault(k, {"n": 0, "views": 0, "ss_rate": 0.0})
        a["n"] += 1
        a["views"] += m.get("views") or reach
        a["ss_rate"] += (ss / reach) if reach else 0
    for a in agg.values():
        a["avg_views"] = round(a["views"] / a["n"])
        a["ss_rate"] = round(100 * a["ss_rate"] / a["n"], 2)
    return agg


# ------------------------------------------------------------------ coverage + quality floor
def _weak(p):
    if p.get("hold"):
        return "held"
    if p.get("format") == "reel" and not p.get("files"):
        return "no media"
    if p.get("format") == "carousel" and not (p.get("files") and len(p["files"]) >= 8):
        return "missing slides"
    if (p.get("quality") or {}).get("fails"):
        return "gate: " + "; ".join(p["quality"]["fails"])[:120]
    ed = p.get("editor") or {}
    floor = FLOOR_V3 if int(p.get("bar") or 0) >= 3 else FLOOR
    if ed.get("overall") is not None and ed["overall"] < floor:
        return f"editor {ed['overall']} < {floor}"
    if any(l.get("level") == "error" for l in (p.get("design_lint") or [])):
        return "design lint error"
    return None


def regenerate(cfg, p, reason, idea=None):
    """Replace a weak queued post with a fresh one in the same slot."""
    spec = {k: p.get(k) for k in ("date", "time", "format", "trial", "pillar", "style", "hook_formula")}
    if idea:
        spec.update(topic=idea["idea"][:70], angle=idea.get("angle") or idea["idea"], style=idea.get("style") or spec.get("style"),
                    hook=idea["idea"][:80], source=idea.get("source"), why_now=idea.get("why_now"))
    else:
        spec.update(topic=p.get("topic"), angle=(p.get("angle") or "") + f" (rewrite: previous version was weak: {reason})",
                    hook=p.get("hook"), source=p.get("source"))
    tries = int(p.get("regen_tries", 0))
    spec["variant"] = f"r{tries + 1}"
    made = pipeline.generate(cfg, {"posts": [spec]})
    if made:
        new = read_json(made[0] / "post.json", {})
        p.update(status="cancelled", cancelled_reason=f"replaced ({reason})")
        pipeline._save(p)
        new["regen_tries"] = tries + 1
        write_json(made[0] / "post.json", new)
        log(f"keeper: replaced {p['_dir'].name} ({reason}) -> {made[0].name}")
        return made[0]
    return None


def run(cfg):
    t = now(cfg)
    report = {"at": t.isoformat(), "fresh_ideas": None, "filled_ig": 0, "filled_threads": 0, "replaced": [], "timely": None}
    report["fresh_ideas"] = refill(cfg)
    try:
        if any(not i.get("rescored") for i in fresh()):
            rescore(cfg)
    except Exception as e:
        log(f"keeper: rescore skipped: {e}")
    if t.weekday() == 6 or not (DATA / "format_trends.json").exists():
        format_trends(cfg)

    # 1) quality floor on what is queued in the next 7 days (not the next 90 minutes)
    horizon = (t + timedelta(days=HORIZON_DAYS)).isoformat()
    soon = (t + timedelta(minutes=90)).isoformat()
    ideas = sorted(fresh(), key=lambda i: -(i.get("score") or 0))
    old_bar = 0
    for p in pipeline._feed(cfg):
        if p.get("status") != "queued" or not (soon < p["scheduled_at"] <= horizon):
            continue
        why = _weak(p)
        if not why and int(p.get("bar") or 0) < pipeline.BAR and old_bar < OLD_BAR_PER_RUN:
            why = f"old content standard (bar {p.get('bar') or 1} < {pipeline.BAR})"  # rebuilt to the current brief
            old_bar += 1
        if not why:
            continue
        use = ideas.pop(0) if (int(p.get("regen_tries", 0)) >= 1 and ideas) else None  # second miss: switch topic
        if int(p.get("regen_tries", 0)) >= 2:
            log(f"keeper: {p['_dir'].name} still weak after 2 tries ({why}); holding it and filling the slot from the bank")
            use = ideas.pop(0) if ideas else None
        new = regenerate(cfg, p, why, use)
        report["replaced"].append({"post": p["_dir"].name, "why": why, "new": new.name if new else None})

    # 2) timely idea takes the next open trial-reel slot
    hot = [i for i in fresh() if i.get("why_now") and (i.get("score") or 0) >= 88 and i.get("expires")
           and i["expires"] <= (t.date() + timedelta(days=5)).isoformat()]
    if hot:
        slots = [p for p in pipeline._feed(cfg) if p.get("trial") and p.get("status") == "queued"
                 and (t + timedelta(hours=6)).isoformat() <= p["scheduled_at"] <= horizon and p.get("source") != "timely"]
        if slots:
            h = hot[0]
            new = regenerate(cfg, slots[0], "timely idea", {**h, "source": "timely"})
            if new:
                mark_used([h["idea"]])
                report["timely"] = {"idea": h["idea"], "post": new.name}

    # 3) coverage: fill every empty slot in the next 7 days
    start = t.date()
    _, slots = pipeline.week_slots(cfg, start)
    if slots:
        plan = pipeline.plan(cfg, start, research=False)
        made = pipeline.generate(cfg, plan)
        mark_used([p.get("topic") for p in plan.get("posts", [])])
        report["filled_ig"] = len(made)
    try:
        th = pipeline_threads.week(cfg, start)
        report["filled_threads"] = len(th or [])
    except Exception as e:
        log(f"keeper: threads fill skipped: {e}")
    write_json(DATA / "keeper.json", report)
    log(f"keeper: {json.dumps(report)[:600]}")
    return report
