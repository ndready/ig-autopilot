"""Move every queued Instagram post (and queued Threads posts) onto the onepage.habits design system.

Carousels are converted to the system's templates (same facts and numbers, rewritten to its schema),
reels get the system's cover, frames and voice re-render, stories and captions follow the system.
Published posts are left alone.
"""
import json
from datetime import timedelta

from . import ds, llm, pipeline, pipeline_threads, quality
from .config import log, now, write_json
from .humanizer import humanize


def _convert_carousel(cfg, post):
    old = {k: post.get(k) for k in ("hook", "slides", "caption")}
    res = llm.run(cfg, "restyle-carousel", [("onepage-brand", []), ("copywriting", [])],
                  "Convert this existing carousel to the onepage.habits design system templates. Keep the topic, the facts and "
                  "every number; rewrite to the system's schema and voice. Order: cover (hook <= 10 words, ==highlight== one word, "
                  "optional kicker + sub), a step labelled 'why', 3-6 steps (at least two with `math` lines using [+$x]/[-$x], last "
                  "line starts with '='), one table (kicker 'screenshot this', 3-6 rows, total), cta (send/save line naming a "
                  "person; body includes 'Examples, not advice.'). 8-10 slides, max 25 words each.\n"
                  f"Existing: {json.dumps(old, ensure_ascii=False)[:9000]}\n"
                  "Return JSON: {\"slides\": [...], \"caption\"}",
                  fixture=lambda: {"slides": __import__("autopilot.fixtures", fromlist=["carousel"]).carousel(post)["slides"],
                                   "caption": post.get("caption", "")})
    res["slides"] = ds.normalize_slides(res.get("slides", []))
    ok, fails, rep = quality.check("carousel", res, None)
    if fails:
        log(f"restyle: {post['_dir'].name} gate notes {fails}")
    return res


def run(cfg):
    t = now(cfg)
    from .config import ROOT
    force = set((ROOT / "ops" / "restyle").read_text().split()) if (ROOT / "ops" / "restyle").exists() else set()
    feed = pipeline._feed(cfg)
    prev = None
    done = []
    for i, p in enumerate(feed):
        page = f"page {i + 1:02d}"
        if p.get("status") != "queued" or p["scheduled_at"] <= (t + timedelta(minutes=90)).isoformat():
            prev = p.get("ground") or prev
            continue
        g = ds.ground_for(i + 1, prev)
        prev = g
        d = p["_dir"]
        if p.get("design") == "onepage.habits" and p.get("ground") == g and p.get("page") == page and d.name not in force:
            continue  # already on the design system with the right slot
        p["ground"], p["page"], p["design"] = g, page, "onepage.habits"
        try:
            if p["format"] == "carousel":
                if not (p.get("slides") and p["slides"][0].get("template")):
                    res = _convert_carousel(cfg, p)
                    p["slides"] = res["slides"]
                    if res.get("caption"):
                        p["caption"] = humanize(res["caption"])[0]
                for f in d.glob("slide_*"):
                    f.unlink()
                p["files"], p["design_lint"] = ds.carousel(p, d, page)
                cover_title = next((x.get("hook") for x in p["slides"] if x.get("template") == "cover"), p.get("hook"))
            else:
                for b in p["beats"]:
                    b["line"] = ds.plain(b.get("line", ""))
                p.setdefault("cover_sub", "the math in 30 seconds")
                p["files"], p["cover"], p["voice"] = pipeline._render_reel(cfg, p, d)
                cover_title = p.get("cover_text") or p["beats"][0].get("text")
            p["caption"], p["hashtags"] = ds.caption(p.get("caption", ""), None, pipeline._last_hashtags(cfg))
            if p.get("story") and p["story"].get("status") == "queued":
                p["story"]["file"] = ds.story(cover_title, ds.ground_after(g), d / "story.jpg", p["format"]).name
            pipeline._save(p)
            done.append(d.name)
            log(f"restyle: {d.name} -> {g}, {page}")
        except Exception as e:
            import traceback
            log(f"restyle FAILED {d.name}: {e}\n{traceback.format_exc()[-1500:]}")
    # Threads: design-system rules for what is still queued
    n = 0
    for p in pipeline_threads._posts():
        if p.get("status") != "queued":
            continue
        ch = False
        if p.get("poll") and len(p["poll"]) > 2:
            p["poll"], ch = p["poll"][:2], True
        tags = ["Personal Finance", "Budgeting", "Money Tips", "Saving Money", "Debt"]
        if p.get("topic_tag") not in tags:
            p["topic_tag"], ch = tags[0], True
        if ch:
            pipeline_threads._save(p)
            n += 1
    log(f"restyle: {len(done)} Instagram posts, {n} Threads posts updated")
    write_json(pipeline.DATA / "restyle.json", {"at": t.isoformat(), "instagram": done, "threads_updated": n})
    return done
