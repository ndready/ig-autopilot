"""Threads steps: plan + write the week, publish what is due, reply, insights, token refresh."""
import json
import statistics
from datetime import datetime, timedelta

from . import llm
from .config import DATA, QUEUE, ROOT, log, now, read_json, slug, tz, write_json
from .humanizer import humanize
from .threads import Threads, ThreadsError

TQUEUE = ROOT / "queue_threads"
HOOKS = ("ig-reel", ["hooks.json"])


def _tcfg(cfg):
    t = cfg.get("threads", {})
    t.setdefault("enabled", False)
    t.setdefault("slots", ["11:00", "19:00"])
    t["topic_tags"] = ["Personal Finance", "Budgeting", "Money Tips", "Saving Money", "Debt"]  # design system: exactly one per post
    t.setdefault("mix", {"take": 5, "money_math": 2, "question": 3, "poll": 1, "bridge": 1})
    t.setdefault("auto_reply", True)
    return t


def day_slots(t, d):
    """Posting times for date d. With posts_per_day set, times are spread evenly across the
    window, ramping from posts_per_day to ramp_to after ramp_after_weeks."""
    n = t.get("posts_per_day")
    if not n:
        return list(t["slots"])
    if t.get("ramp_to") and t.get("ramp_start"):
        from datetime import date as _date
        weeks = (d - _date.fromisoformat(str(t["ramp_start"]))).days // 7
        if weeks >= int(t.get("ramp_after_weeks", 2)):
            n = int(t["ramp_to"])
    n = int(n)
    learned = read_json(DATA / "timing.json", {}).get("threads", {})
    pool = []  # learned hours first, topped up from config so the day always gets n posts
    for x in (learned.get("ramp_times") or []) + (learned.get("times") or []) + (t.get("ramp_times") or []) + (t.get("times") or []):
        if x not in pool:
            pool.append(x)
    if len(pool) >= n:
        return sorted(pool[:n])
    h0, m0 = map(int, t.get("window", ["08:00", "22:00"])[0].split(":"))
    h1, m1 = map(int, t.get("window", ["08:00", "22:00"])[1].split(":"))
    a, b = h0 * 60 + m0, h1 * 60 + m1
    step = (b - a) / max(1, n - 1)
    out = []
    for i in range(n):
        m = int(round(a + i * step))
        m = m - m % 5 + (7 if i % 2 else 3)  # avoid round o'clock times
        out.append(f"{m // 60:02d}:{m % 60:02d}")
    return out


def _posts():
    out = []
    for f in sorted(TQUEUE.glob("*.json")):
        p = read_json(f, {})
        p["_file"] = f
        out.append(p)
    return out


def _save(p):
    f = p.pop("_file")
    write_json(f, p)
    p["_file"] = f


# ---------------- insights + winners ----------------
def insights(cfg, th: Threads):
    rows = []
    for m in th.my_posts(50):
        if m.get("is_reply"):
            continue
        rows.append({**m, **th.insights(m["id"])})
    meta = {p.get("published", {}).get("id"): p for p in _posts() if p.get("published")}
    for r in rows:
        q = meta.get(r["id"], {})
        r["pillar"], r["hook_formula"] = q.get("pillar"), q.get("hook_formula")
    write_json(DATA / "threads_posts.json", {"updated": now(cfg).isoformat(), "posts": rows})
    # winners = last 14 days, ranked by replies then views
    recent = [r for r in rows if r.get("timestamp", "") >= (now(cfg) - timedelta(days=14)).strftime("%Y-%m-%d")]
    recent.sort(key=lambda r: ((r.get("replies") or 0), (r.get("views") or 0)), reverse=True)
    winners = [{"text": r.get("text"), "replies": r.get("replies"), "views": r.get("views"),
                "permalink": r.get("permalink"), "pillar": r.get("pillar")} for r in recent[:2]
               if (r.get("replies") or 0) > 0 or (r.get("views") or 0) > 0]
    write_json(DATA / "threads_winners.json", {"updated": now(cfg).isoformat(), "winners": winners})
    log(f"threads insights: {len(rows)} posts, {len(winners)} winners for Instagram")
    return rows


# ---------------- plan + write ----------------
def week(cfg, start=None):
    t = _tcfg(cfg)
    if not t["enabled"]:
        log("threads disabled")
        return []
    tnow = now(cfg)
    if start is None:
        start = (tnow + timedelta(days=(7 - tnow.weekday()) % 7 or 7)).date()
    slots = []
    live = [p for p in _posts() if p.get("status") != "cancelled"]
    mins = lambda hm: int(hm[:2]) * 60 + int(hm[3:5])
    for i in range(7):
        d = start + timedelta(days=i)
        want = day_slots(t, d)
        have = [p["time"] for p in live if p.get("date") == d.isoformat()]
        need = len(want) - len(have)
        for hm in want:
            if need <= 0:
                break
            if any(abs(mins(hm) - mins(h)) < 45 for h in have):
                continue  # an existing post already covers this time
            when = datetime.fromisoformat(f"{d.isoformat()}T{hm}").replace(tzinfo=tz(cfg))
            if when >= tnow + timedelta(minutes=30):
                slots.append({"date": d.isoformat(), "time": hm})
                need -= 1
    if not slots:
        return []
    perf = read_json(DATA / "threads_posts.json", {}).get("posts", [])[:30]
    perf = [{k: p.get(k) for k in ("text", "pillar", "views", "replies", "likes")} for p in perf]
    learn = (DATA / "learnings.md").read_text(encoding="utf-8") if (DATA / "learnings.md").exists() else ""
    outl = [o.get("your_version") for o in read_json(DATA / "outliers.json", {}).get("outliers", []) if o.get("your_version")]
    ig_week = [{"date": p["date"], "format": p["format"], "hook": p.get("hook")} for p in _ig_queue() if p["date"] >= start.isoformat()]
    recent_texts = [p.get("text", "")[:80] for p in _posts()][-40:]
    # scale the pillar mix to the number of slots
    mix, total = t["mix"], sum(t["mix"].values())
    want = {k: max(1, round(v * len(slots) / total)) for k, v in mix.items()}
    user = (
        f"Write the Threads posts for these slots (one post per slot, same order): {json.dumps(slots)}\n"
        f"Pillar counts to hit (approximately): {json.dumps(want)}\n"
        f"Topic tags to rotate (pick one per post, exact spelling): {t['topic_tags']}\n"
        f"This week's Instagram posts (bridge posts point at a carousel on the same or previous day): {json.dumps(ig_week, ensure_ascii=False)}\n"
        f"Our Threads performance so far: {json.dumps(perf, ensure_ascii=False)}\n"
        f"Niche hook ideas proven elsewhere: {json.dumps(outl[:6], ensure_ascii=False)}\n"
        f"Our Instagram winners (rewrite 1-2 of them as text posts with a new opening line): "
        f"{json.dumps([{'hook': w.get('hook'), 'caption': w.get('caption')} for w in read_json(DATA / 'learning.json', {}).get('remix', [])], ensure_ascii=False)}\n"
        f"Audit rules:\n{learn or '(none yet)'}\n"
        f"Do not repeat these recent posts: {json.dumps(recent_texts, ensure_ascii=False)}\n"
        f"Fresh researched ideas you can use (idea bank): {json.dumps(_bank_ideas(), ensure_ascii=False)}\n"
        "Give every post a `style` from the format-library skill's Threads styles and rotate them.\n\n"
        "Follow the onepage-brand skill's Threads rules. OUR DATA (2026-12-08): our 2 feeling-first takes ('Budgeting apps "
        "don't fail because you're lazy.', 'Guilt isn't a savings plan.') earned 65% of all views and 7 of 8 replies; posts "
        "opening with 'Say you...' or a calculation got 0-3 views, and ending every post with 'Open your bank app' and "
        "'Send this to the friend who' made us read like a bot. So: 1-3 short lines written like a person talking; line 1 "
        "is a feeling, a belief-flip or a scene, understood without math; then at most ONE number; end on a stance or a "
        "question answerable in 3 words. NEVER open with 'Say...', never give step-by-step instructions, never write "
        "'Send this to...'. Vary openers across the day, and no more than 2 posts on the same sub-theme (e.g. holiday "
        "gifts) on one day. Lowercase casual is fine, at most one emoji, exactly one topic tag, polls have exactly 2 "
        "options and a point of view in the question. For `take`, `this-or-that`, `receipt` and "
        "`myth-or-math` posts also write `card`: the post as one graphic line for an image card (max 12 words, "
        "==highlight== the key word, [+$x]/[-$x] money markup ok). Cards make Threads posts stand out in the feed.\n"
        "Return JSON: {\"posts\": [{\"date\", \"time\", \"pillar\" (money_math|take|question|poll|bridge), "
        "\"hook_formula\" (int or null), \"text\" (<= 280 chars, usually 60-220, no hashtags), \"topic_tag\", \"poll\" (exactly 2 options, poll only), "
        "\"card\" (take / this-or-that / receipt / myth-or-math), \"style\"}]}"
    )
    res = llm.run(cfg, "threads", [("onepage-brand", []), ("format-library", []), ("ig-threads", []), ("copywriting", []), HOOKS], user,
                  fixture=lambda: _fixture(slots, t), max_tokens=16000)
    try:  # independent editor: weak posts are rewritten before they are queued
        from . import editor
        res["posts"] = editor.review_threads(cfg, res.get("posts", []))
    except Exception as e:
        log(f"threads: editor skipped: {e}")
    made = []
    TQUEUE.mkdir(parents=True, exist_ok=True)
    for post, s in zip(res.get("posts", []), slots):
        text, rep = humanize(post.get("text", ""))
        if not text:
            continue
        when = datetime.fromisoformat(f"{s['date']}T{s['time']}").replace(tzinfo=tz(cfg))
        item = {"date": s["date"], "time": s["time"], "scheduled_at": when.isoformat(),
                "pillar": post.get("pillar"), "hook_formula": _int(post.get("hook_formula")),
                "text": text[:500], "topic_tag": post.get("topic_tag") if post.get("topic_tag") in t["topic_tags"] else t["topic_tags"][0],
                "poll": [o[:25] for o in (post.get("poll") or [])][:2] or None,
                "humanizer": {"score": rep["score"], "verdict": rep["verdict"]},
                "editor": post.get("editor"), "style": post.get("style"), "bar": 3,
                "status": "queued", "attempts": 0}
        if item["pillar"] == "bridge":
            img = _bridge_image(s["date"])
            if img:
                item["image"] = img
        f = TQUEUE / f"{s['date']}-{s['time'].replace(':', '')}-{slug(text, 24)}.json"
        if post.get("card") and not item.get("image"):
            try:  # HotTake card from the design system, tagged with the post's topic
                from . import ds
                TIMG.mkdir(parents=True, exist_ok=True)
                img = TIMG / (f.stem + ".jpg")
                ds.hottake(post["card"], item["topic_tag"], ds.RHYTHM[len(made) % len(ds.RHYTHM)], img)
                item["image"] = f"queue_threads/img/{img.name}"
                item["card"] = post["card"]
            except Exception as e:
                log(f"threads: hottake card skipped: {e}")
        if not f.exists():
            write_json(f, item)
            made.append(f.name)
    log(f"threads: {len(made)} posts queued")
    return made


TIMG = TQUEUE / "img"


def _bank_ideas():
    try:
        from . import keeper
        return [{k: i.get(k) for k in ("idea", "angle", "why_now")} for i in sorted(keeper.fresh(), key=lambda i: -(i.get("score") or 0))[:15]]
    except Exception:
        return []


def _int(v):
    import re
    m = re.search(r"\d+", str(v or ""))
    return int(m.group(0)) if m else None


def _ig_queue():
    out = []
    for f in sorted(QUEUE.glob("*/post.json")):
        p = read_json(f, {})
        p["_dir"] = f.parent.name
        out.append(p)
    return out


def _bridge_image(date):
    """Cover slide of the latest Instagram carousel on or before this date."""
    cands = [p for p in _ig_queue() if p.get("format") == "carousel" and p["date"] <= date and p.get("files")]
    if not cands:
        return None
    p = cands[-1]
    return f"queue/{p['_dir']}/{p['files'][0]}"


# ---------------- publish ----------------
def due(cfg):
    if not _tcfg(cfg)["enabled"]:
        return []
    t = now(cfg)
    return [p for p in _posts() if p.get("status") in ("queued", "error") and p.get("attempts", 0) < 3
            and datetime.fromisoformat(p["scheduled_at"]) <= t]


def publish(cfg, th: Threads):
    base = cfg["automation"].get("media_base_url", "").rstrip("/")
    done = []
    for p in due(cfg)[:2]:
        try:
            poll = p.get("poll") if p.get("pillar") == "poll" else None
            # Threads refuses a poll on an image post: polls go out as text
            img = f"{base}/{p['image']}" if p.get("image") and base and not poll else None
            res = th.post(p["text"], topic_tag=p.get("topic_tag"), poll=poll, image_url=img)
            p.update(status="published", published={**res, "at": now(cfg).isoformat()})
            p.pop("error", None)
            done.append(p["_file"].name)
            log(f"threads publish: {p['_file'].name} -> {res.get('permalink')}")
        except ThreadsError as e:
            p["attempts"] = p.get("attempts", 0) + 1
            p.update(status="error", error=str(e))
            log(f"threads publish FAILED {p['_file'].name}: {e}")
        _save(p)
    return done


# ---------------- replies ----------------
def reply(cfg, th: Threads):
    t = _tcfg(cfg)
    if not (t["enabled"] and t["auto_reply"]):
        return []
    me = th.me().get("username", "").lower()
    seen = set(read_json(DATA / "threads_replied.json", []))
    cutoff = (now(cfg) - timedelta(days=3)).strftime("%Y-%m-%d")
    pending = []
    for m in th.my_posts(15):
        if m.get("is_reply") or m.get("timestamp", "") < cutoff:
            continue
        for r in th.replies(m["id"]):
            if r["id"] in seen or (r.get("username") or "").lower() == me or r["id"] in {x["id"] for x in pending}:
                continue
            pending.append({"id": r["id"], "username": r.get("username"), "text": (r.get("text") or "")[:400],
                            "post": (m.get("text") or "")[:200]})
    pending = pending[: int(cfg["automation"].get("max_replies_per_run", 15))]
    sent = []
    if pending:
        res = llm.run(cfg, "threads-replies", [("ig-threads", []), ("ig-reply", [])],
                      "These are replies under OUR Threads posts. Triage and answer each (1-2 sentences, conversational). "
                      "SPAM or bots get reply null. Return JSON: {\"replies\": [{\"id\", \"tag\", \"reply\" (string or null)}]}\n\n"
                      + json.dumps(pending, ensure_ascii=False, indent=1),
                      fixture=lambda: {"replies": [{"id": x["id"], "tag": "SPAM" if "follow" in x["text"].lower() else "FAN",
                                                    "reply": None if "follow" in x["text"].lower() else "Same here. Which one did you cut first?"} for x in pending]})
        for r in res.get("replies", []):
            if r.get("reply"):
                try:
                    th.post(humanize(r["reply"])[0][:500], reply_to=r["id"])
                    sent.append(r)
                except ThreadsError as e:
                    log(f"threads reply {r['id']}: {e}")
                    continue
            seen.add(r["id"])
    write_json(DATA / "threads_replied.json", sorted(seen)[-2000:])
    log(f"threads reply: {len(sent)} sent, {len(pending) - len(sent)} skipped")
    return sent


# ---------------- weekly report section ----------------
def report_lines(cfg, week_start):
    if not _tcfg(cfg)["enabled"]:
        return []
    posts = [p for p in _posts() if p["date"] >= week_start]
    lines = ["", "## Threads this week", "", f"{len(posts)} posts queued (about {round(len(posts) / 7)} a day). Tags rotate; polls and bridge posts included.", "",
             "| Day | Time | Pillar | Post |", "|---|---|---|---|"]
    for p in posts:
        lines.append(f"| {p['date']} | {p['time']} | {p.get('pillar')} | {p['text'][:90].replace('|', '/')} |")
    win = read_json(DATA / "threads_winners.json", {}).get("winners", [])
    if win:
        lines += ["", "**Threads winners sent to the Instagram planner:**"] + [f"- {w['text'][:120]} ({w.get('replies')} replies, {w.get('views')} views)" for w in win]
    handles = cfg.get("competitors", [])[:5]
    if handles:
        lines += ["", "**Threads engagement round (manual, ~10 min/day):** reply to a recent post of: " +
                  ", ".join(f"[@{h}](https://www.threads.com/@{h})" for h in handles)]
    return lines


def _fixture(slots, t):
    bank = [
        ("money_math", 6, "Three $25 'pay later' plans are one $75 bill nobody budgeted for.", None),
        ("take", 22, "Cutting lattes won't fix your month. Your three biggest bills will.", None),
        ("question", None, "What's the one subscription you'd keep if you could only keep one?", None),
        ("poll", None, "How do you get paid?", ["Monthly", "Every 2 weeks", "Weekly", "It varies"]),
        ("bridge", None, "Put my whole budget on one page this week. Five blanks, ten minutes on payday. It's the carousel on my IG.", None),
        ("take", 5, "Guilt isn't a savings plan.\nA $25 automatic transfer on payday is.", None),
        ("take", 2, "Stop saving what's left at the end of the month. There's never anything left.", None),
    ]
    out = []
    for i, s in enumerate(slots):
        p, f, txt, poll = bank[i % len(bank)]
        out.append({**s, "pillar": p, "hook_formula": f, "text": txt, "topic_tag": t["topic_tags"][i % len(t["topic_tags"])], "poll": poll})
    return {"posts": out}
