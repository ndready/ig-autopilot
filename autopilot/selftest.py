"""Live end-to-end checks. Creates IG and Threads containers to prove publishing would work,
but never calls media_publish / threads_publish, so nothing goes public."""
import os

from . import tokens
import time

import requests

from . import pipeline, pipeline_threads, voice
from .config import DATA, DRY, log, now, write_json
from .ig import IG
from .threads import Threads


def _check(results, name, fn):
    t0 = time.time()
    try:
        detail = fn()
        results.append({"check": name, "ok": True, "detail": str(detail)[:300], "secs": round(time.time() - t0, 1)})
    except Exception as e:  # report every failure, keep going
        results.append({"check": name, "ok": False, "detail": f"{type(e).__name__}: {e}"[:300], "secs": round(time.time() - t0, 1)})
    r = results[-1]
    log(f"selftest {'PASS' if r['ok'] else 'FAIL'} {name}: {r['detail']}")


def run(cfg, ig: IG):
    res = []
    handle = cfg["account"]["handle"].lower()
    base = cfg["automation"]["media_base_url"].rstrip("/")
    q = [p for p in pipeline._queue_posts() if p.get("status") == "queued"]
    reel = next((p for p in sorted(q, key=lambda p: p["scheduled_at"]) if p["format"] == "reel"), None)
    car = next((p for p in q if p["format"] == "carousel"), None)

    def queue():
        tq = [p for p in pipeline_threads._posts() if p.get("status") == "queued"]
        nxt = min((p["scheduled_at"] for p in q), default=None)
        nth = min((p["scheduled_at"] for p in tq), default=None)
        if not q or not tq:
            raise RuntimeError(f"queue empty: IG {len(q)}, Threads {len(tq)}")
        return (f"IG queued {len(q)} ({sum(1 for p in q if p.get('trial'))} trial), next {nxt}; "
                f"Threads queued {len(tq)}, next {nth}")
    _check(res, "queue", queue)

    def ig_account():
        p = ig.profile()
        if (p.get("username") or "").lower() != handle and not DRY:
            raise RuntimeError(f"token is for @{p.get('username')}, config says @{handle}")
        return f"@{p.get('username')} followers {p.get('followers_count')} media {p.get('media_count')}"
    _check(res, "token shape (no secret shown)", lambda: tokens.shape("IG_ACCESS_TOKEN") + " | " + tokens.shape("FB_PAGE_TOKEN"))
    _check(res, "instagram token + account", ig_account)

    def pages():
        if not reel:
            raise RuntimeError("no queued reel to check")
        u = f"{base}/queue/{reel['_dir'].name}/{reel['files'][0]}"
        if DRY:
            return u
        r = requests.head(u, timeout=30, allow_redirects=True)
        if r.status_code != 200:
            raise RuntimeError(f"{r.status_code} {u}")
        return f"200 {u} ({int(r.headers.get('content-length', 0)) // 1024} KB)"
    _check(res, "media hosting (GitHub Pages)", pages)

    def trial_container():
        u = f"{base}/queue/{reel['_dir'].name}/{reel['files'][0]}"
        cov = f"{base}/queue/{reel['_dir'].name}/{reel['cover']}" if reel.get("cover") else None
        c = ig.reel_container(u, "selftest - not published", cov, trial=True)
        ig._wait(c)
        return f"trial reel container {c} FINISHED (not published)"
    _check(res, "instagram trial reel upload", trial_container)
    if not res[-1]["ok"]:
        res[-1]["warn"] = True  # publish falls back to a normal reel, so this does not block posting

        def normal_container():
            u = f"{base}/queue/{reel['_dir'].name}/{reel['files'][0]}"
            c = ig.reel_container(u, "selftest - not published", None, trial=False)
            ig._wait(c)
            return f"reel container {c} FINISHED (not published); trial slots will post as normal reels"
        _check(res, "instagram reel upload (fallback)", normal_container)

    def carousel_item():
        if not car:
            return "no queued carousel, skipped"
        u = f"{base}/queue/{car['_dir'].name}/{car['files'][0]}"
        c = ig._req("POST", f"{ig.user}/media", image_url=u, is_carousel_item="true")["id"]
        ig._wait(c)
        return f"carousel slide container {c} FINISHED (not published)"
    _check(res, "instagram carousel upload", carousel_item)

    from .fb import FB
    fb = FB(cfg)

    def fb_page():
        me = fb.page()
        fb._resolved = True
        return f"Page '{me.get('name')}' id {me.get('id')} ({me.get('token_type')}) tasks {me.get('tasks')} {me.get('link', '')}"
    _check(res, "facebook page (token)", fb_page)

    def fb_reel_permission():
        s = fb.start_reel()
        return f"reel upload session {s.get('video_id')} opened (nothing posted)"
    _check(res, "facebook reel posting permission", fb_reel_permission)

    th = Threads(cfg)

    def threads_account():
        me = th.me()
        return f"@{me.get('username')}"
    _check(res, "threads token + account", threads_account)

    def threads_container():
        c = th._req("POST", f"{th._uid()}/threads", media_type="TEXT", text="selftest - not published")["id"]
        return f"text container {c} created (not published)"
    _check(res, "threads post container", threads_container)

    def claude():
        if DRY:
            return "dry"
        r = requests.post("https://api.anthropic.com/v1/messages", timeout=60, headers={
            "x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json={"model": cfg["automation"]["model"], "max_tokens": 5, "messages": [{"role": "user", "content": "Say OK"}]})
        if r.status_code != 200:
            raise RuntimeError(f"{r.status_code} {r.text[:200]}")
        return f"{cfg['automation']['model']} replied"
    _check(res, "claude api", claude)

    def tts():
        if not voice.available():
            raise RuntimeError("Kokoro model not available, reels would fall back to silent text")
        out = DATA / "_selftest.wav"
        t = voice.synth(["Pay yourself first, even if it is just $20."], out)
        out.unlink(missing_ok=True)
        return f"voice ok, {t['duration']:.1f}s"
    _check(res, "voice-over (Kokoro TTS)", tts)

    ok = all(r["ok"] or r.get("warn") for r in res)
    write_json(DATA / "selftest.json", {"at": now(cfg).isoformat(), "ok": ok, "results": res})
    return ok
