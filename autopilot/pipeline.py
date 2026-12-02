"""The autopilot steps. Each step is idempotent and safe to re-run."""
import json
import statistics
from datetime import datetime, timedelta
from pathlib import Path

from . import fixtures, llm, render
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
def week_slots(cfg, start=None):
    t = now(cfg)
    if start is None:
        days_ahead = (7 - t.weekday()) % 7 or 7  # next Monday
        start = (t + timedelta(days=days_ahead)).date()
    slots = []
    for i in range(7):
        d = start + timedelta(days=i)
        s = cfg["schedule"]["slots"].get(DAYS[d.weekday()])
        if s:
            when = datetime.fromisoformat(f"{d.isoformat()}T{s[1]}").replace(tzinfo=tz(cfg))
            if when < t + timedelta(hours=1):
                continue  # too late to schedule this slot
            slots.append({"date": d.isoformat(), "weekday": DAYS[d.weekday()], "format": s[0], "time": s[1]})
    return start, slots


def plan(cfg, start=None):
    start, slots = week_slots(cfg, start)
    own = read_json(DATA / "own_posts.json", {}).get("posts", [])
    outl = read_json(DATA / "outliers.json", {})
    learn = (DATA / "learnings.md").read_text(encoding="utf-8") if (DATA / "learnings.md").exists() else ""
    recent = [p["topic"] for p in _queue_posts()][-30:]
    perf = [{k: p.get(k) for k in ("caption", "format", "hook_formula", "reach", "views", "saved", "shares", "like_count", "comments_count")}
            for p in own[:20]]
    for p in perf:
        p["caption"] = (p.get("caption") or "")[:120]
    pool = list(outl.get("accounts", {}).keys()) or cfg.get("competitors", [])
    user = (
        f"Plan the week starting {start}. The formats and times are FIXED by these slots:\n{json.dumps(slots)}\n\n"
        f"Content mix target (%): {cfg['schedule'].get('mix')}\n"
        f"Topics already used recently (do not repeat): {recent}\n"
        f"Our recent performance: {json.dumps(perf, ensure_ascii=False)}\n"
        f"Learnings from the last audit:\n{learn or '(none yet)'}\n"
        f"Outliers in the niche (reuse at least two hook structures): "
        f"{json.dumps([{k: o.get(k) for k in ('formula_id', 'hook', 'your_version', 'multiple')} for o in outl.get('outliers', [])], ensure_ascii=False)}\n"
        f"Hooks that already won on our Threads (replies) - turn at least one into this week's carousel or reel: "
        f"{json.dumps(read_json(DATA / 'threads_winners.json', {}).get('winners', []), ensure_ascii=False)}\n"
        f"Accounts you may pick for engagement (ONLY these handles): {pool}\n\n"
        "Return JSON: {\"posts\": [{\"date\", \"time\", \"format\", \"topic\", \"angle\", \"pillar\" (teach|story|offer), "
        "\"hook_formula\" (int), \"hook\", \"source\"}], \"engage\": [{\"username\", \"role\" (reach|peer|buyer), \"why\"}], "
        "\"notes\"}. One post per slot, same order."
    )
    res = llm.run(cfg, "plan", [("ig-plan", []), HOOKS], user, fixture=lambda: fixtures.plan(slots))
    posts = res.get("posts", [])
    # enforce slots even if the model drifted
    for p, s in zip(posts, slots):
        p.update({"date": s["date"], "time": s["time"], "format": s["format"]})
    res["posts"] = posts[: len(slots)]
    res["engage"] = [e for e in res.get("engage", []) if e.get("username") in pool][:10]
    res["week_start"] = start.isoformat()
    write_json(DATA / "plans" / f"{start}.json", res)
    log(f"plan: {len(res['posts'])} posts, {len(res['engage'])} accounts to engage")
    return res


# ------------------------------------------------------------------ generate + render
def generate(cfg, plan_obj, only=None):
    handle = cfg["account"]["handle"]
    brand = cfg["brand"]
    made = []
    for spec in plan_obj["posts"]:
        if only and spec["date"] != only:
            continue
        d = QUEUE / f"{spec['date']}-{slug(spec['topic'])}"
        if (d / "post.json").exists():
            log(f"generate: {d.name} exists, skipping")
            continue
        fmt = spec["format"]
        brief = json.dumps(spec, ensure_ascii=False)
        if fmt == "carousel":
            out = llm.run(cfg, "carousel", [("ig-carousel", []), ("ig-caption", []), HOOKS],
                          "Produce this carousel from the weekly plan.\n" + brief +
                          "\nThe planned hook is a starting point: generate 3 cover hooks (different formulas), "
                          "score them, use the best on the cover. 6-9 slides total: cover, body slides, cta. "
                          f"CTA slide must use: {cfg['offer']['cta_line']}\n"
                          "Return JSON: {\"hooks\": [{\"formula\", \"text\", \"score\"}], \"slides\": [{\"kind\" "
                          "(cover|body|cta), \"n\", \"title\", \"sub\", \"body\"}], \"caption\", \"hashtags\": [...], \"alt_text\"}",
                          fixture=lambda: fixtures.carousel(spec))
        elif fmt == "reel":
            out = llm.run(cfg, "reel", [("ig-reel", []), ("ig-caption", []), HOOKS],
                          "Produce this reel from the weekly plan. It is a FACELESS text reel: every beat's on-screen "
                          "`text` (max 8 words) must carry the meaning without audio.\n" + brief +
                          "\n15-25 seconds, 4-6 beats, last beat is the CTA "
                          f"(keyword: {cfg['offer']['cta_keyword']}).\n"
                          "Return JSON: {\"hooks\": [{\"formula\", \"text\", \"score\"}], \"beats\": [{\"t\" (seconds), "
                          "\"line\", \"text\", \"cta\" (bool)}], \"cover_text\", \"caption\", \"hashtags\": [...]}",
                          fixture=lambda: fixtures.reel(spec))
        else:
            log(f"generate: unknown format {fmt}")
            continue
        cap, rep = humanize(out.get("caption", ""))
        tags = " ".join(out.get("hashtags", [])[:5])
        full_caption = (cap + ("\n\n" + tags if tags else ""))[:2200]
        best = max(out.get("hooks", [{}]), key=lambda h: h.get("score", 0) or 0) if out.get("hooks") else {}
        best["formula"] = _formula_id(best.get("formula", spec.get("hook_formula")))
        when = datetime.fromisoformat(f"{spec['date']}T{spec['time']}").replace(tzinfo=tz(cfg))
        post = {**spec, "hook": best.get("text", spec.get("hook")), "hook_formula": best.get("formula", spec.get("hook_formula")),
                "hook_score": best.get("score"), "hooks": out.get("hooks"), "caption": full_caption,
                "humanizer": {"score": rep["score"], "verdict": rep["verdict"], "fixes": rep["fixes"]},
                "scheduled_at": when.isoformat(), "status": "queued", "attempts": 0}
        d.mkdir(parents=True, exist_ok=True)
        if fmt == "carousel":
            for s in out["slides"]:
                for k in ("title", "body", "sub"):
                    if s.get(k):
                        s[k] = humanize(s[k])[0]
            post["slides"] = out["slides"]
            post["files"] = render.carousel(post, brand, handle, d)
            cover_title = out["slides"][0]["title"]
        else:
            for b in out["beats"]:
                b["text"] = humanize(b.get("text", ""))[0]
            post["beats"] = out["beats"]
            post["cover_text"] = out.get("cover_text")
            video, cover = render.reel(post, brand, handle, d)
            post["files"] = [video]
            post["cover"] = cover
            cover_title = post["cover_text"] or post["beats"][0]["text"]
        if cfg["schedule"].get("daily_story"):
            sf = render.story_card(cover_title, "new " + fmt, brand, handle, d / "story.jpg")
            post["story"] = {"file": sf, "scheduled_at": (when + timedelta(hours=2)).isoformat(), "status": "queued"}
        write_json(d / "post.json", post)
        made.append(d)
        log(f"generate: {d.name} ({fmt}, hook #{post['hook_formula']} score {post['hook_score']}, human {rep['score']})")
    return made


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


def weekly_report(cfg, plan_obj, items):
    outl = read_json(DATA / "outliers.json", {})
    lines = [f"# Week of {plan_obj['week_start']}", "",
             "Everything below is generated, rendered and scheduled. Nothing to do except the 10-minute comment round.", "",
             "## Scheduled posts", "", "| Day | Time | Format | Hook | Score |", "|---|---|---|---|---|"]
    for p in sorted(_queue_posts(), key=lambda x: x["scheduled_at"]):
        if p["date"] >= plan_obj["week_start"]:
            lines.append(f"| {p['date']} | {p['time']} | {p['format']} | #{p.get('hook_formula')} {p.get('hook')} | {p.get('hook_score')} |")
    lines += ["", "## Comment round (post these by hand, ~10 min)", ""]
    if items:
        for it in items:
            lines += [f"- **@{it['username']}** ({it.get('role')}) {it['permalink']}", f"  > {it['comment']}", ""]
    else:
        lines += ["_No readable accounts this week. Add Business/Creator handles to `competitors` in config/niche.yaml._", ""]
    if outl.get("outliers"):
        lines += ["## Swipe file (niche outliers)", "", "| x | Account | Hook | Your version |", "|---|---|---|---|"]
        for o in outl["outliers"][:6]:
            lines.append(f"| {o['multiple']}x | @{o['account']} | {(o.get('hook') or '')[:80]} | {o.get('your_version', '')} |")
    if outl.get("skipped"):
        lines += ["", "**Skipped accounts:** " + ", ".join(f"@{s['username']} ({s['reason'][:60]})" for s in outl["skipped"])]
    if plan_obj.get("notes"):
        lines += ["", f"_Planner notes: {plan_obj['notes']}_"]
    from . import pipeline_threads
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
        if p.get("status") in ("queued", "error") and p.get("attempts", 0) < 3 and datetime.fromisoformat(p["scheduled_at"]) <= t:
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
                if p["format"] == "carousel":
                    res = ig.publish_carousel([url(f) for f in p["files"]], p["caption"])
                else:
                    res = ig.publish_reel(url(p["files"][0]), p["caption"], url(p["cover"]) if p.get("cover") else None)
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
    return done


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
