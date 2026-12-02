"""Publish one queued post of every format on every connected channel, right now (asked for by the owner).

Instagram: reel, trial reel (falls back to a normal reel if refused), carousel, story.
Facebook Page: reel (cross-post of the Instagram reel).
Threads: one post per pillar (money_math, take, question, poll, bridge).
Results go to data/publish_test.json.
"""
from datetime import timedelta

from . import pipeline, pipeline_threads
from .config import DATA, log, now, write_json


def run(cfg, ig, th):
    t = now(cfg)
    me = cfg["account"]["handle"]
    q = sorted([p for p in pipeline._queue_posts() if p.get("status") == "queued" and p.get("account", me) == me],
               key=lambda p: p["scheduled_at"])
    picks = []
    done_labels = {p["test_run"]["label"] for p in pipeline._queue_posts()
                   if isinstance(p.get("test_run"), dict) and p.get("status") == "published"}
    for label, ok in (("reel", lambda p: p["format"] == "reel" and not p.get("trial")),
                      ("trial reel", lambda p: p["format"] == "reel" and p.get("trial")),
                      ("carousel", lambda p: p["format"] == "carousel")):
        p = None if label in done_labels else next((x for x in q if ok(x)), None)
        if p:
            p["test_run"] = {"label": label, "was_scheduled_at": p["scheduled_at"]}
            p["scheduled_at"] = (t - timedelta(minutes=1)).isoformat()
            if p.get("story"):
                p["story"]["scheduled_at"] = (t - timedelta(minutes=1)).isoformat()
            pipeline._save(p)
            picks.append(p["_dir"].name)
    log(f"publish-test: Instagram picks {picks}")
    for _ in range(8):  # one feed post per round; stories and the Facebook cross-post follow
        if not (pipeline.publish(cfg, ig) + pipeline.crosspost_facebook(cfg, force=True)):
            break

    tq = sorted([p for p in pipeline_threads._posts() if p.get("status") == "queued"], key=lambda p: p["scheduled_at"])
    seen = set()
    for p in pipeline_threads._posts():  # a pillar already posted by an earlier test run counts as done
        if isinstance(p.get("test_run"), dict) and p.get("status") == "published":
            seen.add(p.get("pillar"))
        elif isinstance(p.get("test_run"), dict) and p.get("status") == "error":
            p.update(attempts=0, status="queued")
            pipeline_threads._save(p)
            seen.add(p.get("pillar"))
    for p in tq:
        if p.get("pillar") in seen:
            continue
        seen.add(p.get("pillar"))
        p["test_run"] = {"label": p.get("pillar"), "was_scheduled_at": p["scheduled_at"]}
        p["scheduled_at"] = (t - timedelta(minutes=1)).isoformat()
        pipeline_threads._save(p)
    log(f"publish-test: Threads pillars {sorted(seen)}")
    for _ in range(6):
        if not pipeline_threads.publish(cfg, th):
            break

    out = []
    for p in pipeline._queue_posts():
        if isinstance(p.get("test_run"), dict):
            out.append({"channel": "instagram", "format": p["test_run"]["label"], "status": p.get("status"),
                        "link": (p.get("published") or {}).get("permalink"), "error": p.get("error"),
                        "trial_fallback": p.get("trial_fallback")})
            if p.get("story"):
                out.append({"channel": "instagram", "format": "story", "status": p["story"].get("status"),
                            "link": (p["story"].get("published") or {}).get("permalink"), "error": p["story"].get("error")})
            if p["format"] == "reel":
                f = p.get("facebook") or {}
                out.append({"channel": "facebook", "format": "reel", "status": f.get("status", "not tried"),
                            "link": (f.get("published") or {}).get("permalink"), "error": f.get("error")})
    for p in pipeline_threads._posts():
        if isinstance(p.get("test_run"), dict):
            out.append({"channel": "threads", "format": p["test_run"]["label"], "status": p.get("status"),
                        "link": (p.get("published") or {}).get("permalink"), "error": p.get("error")})
    write_json(DATA / "publish_test.json", {"at": now(cfg).isoformat(), "results": out})
    for r in out:
        log(f"publish-test {r['channel']} {r['format']}: {r['status']} {r.get('link') or r.get('error') or ''}")
    return all(r["status"] == "published" for r in out)
