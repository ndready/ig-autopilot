"""One-off quality upgrade of the queue (2026-12-04: more compelling content; 2026-12-08: feeling-first, short reels).

Instagram: every queued reel/carousel more than 2h out is rebuilt with the new brief (visual in every beat,
colour cut per beat, stakes, curiosity gap, novelty check, stricter editor). A post whose topic repeats an
earlier one switches to a fresh idea from the bank. Threads: queued posts get the stricter editor pass and are
rewritten in place when they miss the bar. Usage: python -m autopilot upgrade [--limit N] [--threads]
"""
from datetime import timedelta

from . import gitsync, keeper, pipeline, quality
from .config import DATA, log, now, read_json, write_json

TAG = "scroll-stop-2026-12-08"  # previous: quality-upgrade-2026-12-04


def _new_bar(p):
    """Built to the current content standard already."""
    return int(p.get("bar") or 0) >= pipeline.BAR


def _ig(cfg, limit, weak_only=False):
    t = now(cfg)
    soon = (t + timedelta(hours=2)).isoformat()
    todo = [p for p in pipeline._feed(cfg)
            if p.get("status") == "queued" and p["scheduled_at"] > soon and not _new_bar(p)]
    if weak_only:  # v1 reels (visual beats, ~7.0-7.3) are kept; redo carousels (new templates) and the weakest reels
        todo = [p for p in todo if p.get("format") == "carousel" or ((p.get("editor") or {}).get("overall") or 0) < 7.0]
    todo = todo[:limit]
    ideas = sorted(keeper.fresh(), key=lambda i: -(i.get("score") or 0))
    seen_topics, done = [], []
    for p in todo:
        same = quality.too_similar(p.get("topic") or "", seen_topics, limit=0.4)
        idea = ideas.pop(0) if (same and ideas) else None
        log(f"upgrade: {p['_dir'].name}" + (f" (topic repeats '{same}', new idea)" if idea else ""))
        try:
            new = keeper.regenerate(cfg, p, "quality upgrade: more visual, bigger stakes", idea)
        except Exception as e:  # keep going; the old post stays queued
            log(f"upgrade: failed {p['_dir'].name}: {e}")
            continue
        if new and ((read_json(new / "post.json", {}).get("editor") or {}).get("overall") or 0) < 7.5 and ideas:
            # the topic itself is too small: switch to the best fresh idea and build once more
            alt = ideas.pop(0)
            nxt = read_json(new / "post.json", {})
            nxt["_dir"] = new
            log(f"upgrade: {new.name} scored low, switching topic to '{alt['idea'][:60]}'")
            try:
                new2 = keeper.regenerate(cfg, nxt, "topic too small", alt)
                if new2:
                    new = new2
                    keeper.mark_used([alt["idea"]])
            except Exception as e:
                log(f"upgrade: topic switch failed: {e}")
        if new:
            np_ = read_json(new / "post.json", {})
            np_["upgrade"] = TAG
            write_json(new / "post.json", np_)
            seen_topics.append(np_.get("topic") or "")
            gitsync.checkpoint(f"upgrade: {new.name}")
            if idea:
                keeper.mark_used([idea["idea"]])
            done.append(new.name)
    return done


def _threads(cfg):
    from . import editor, pipeline_threads as pt
    t = now(cfg)
    soon = (t + timedelta(hours=1)).isoformat()
    files = sorted(pt.TQUEUE.glob("*.json"))
    items = []
    for f in files:
        it = read_json(f, {})
        if it.get("status") == "queued" and it.get("scheduled_at", "") > soon and it.get("upgrade") != TAG:
            items.append((f, it))
    n_rw = 0
    for k in range(0, len(items), 15):
        batch = items[k:k + 15]
        reviewed = editor.review_threads(cfg, [dict(it) for _, it in batch])
        for (f, old), new in zip(batch, reviewed):
            new["upgrade"] = TAG
            if (new.get("editor") or {}).get("rewritten"):
                n_rw += 1
            write_json(f, new)
    log(f"upgrade: threads reviewed {len(items)}, rewrote {n_rw}")
    gitsync.checkpoint("upgrade: threads review")
    return len(items), n_rw


def run(cfg, limit=12, threads=False, fill=False, weak_only=False):
    rep = read_json(DATA / "upgrade.json", {"runs": []})
    done = _ig(cfg, limit, weak_only)  # soonest posts first
    if fill:  # then the new cadence: Threads (quick), then the empty IG slots of the next 7 days, built to the new bar
        from . import pipeline_threads
        try:
            pipeline_threads.week(cfg, now(cfg).date())
        except Exception as e:
            log(f"upgrade: threads fill failed: {e}")
        tr = _threads(cfg) if threads else None
        keeper.run(cfg)
    else:
        tr = _threads(cfg) if threads else None
    rep["runs"].append({"at": now(cfg).isoformat(), "ig_rebuilt": done, "threads": tr})
    left = [p["_dir"].name for p in pipeline._feed(cfg)
            if p.get("status") == "queued" and not _new_bar(p) and p["scheduled_at"] > (now(cfg) + timedelta(hours=2)).isoformat()]
    rep["ig_left"] = left
    write_json(DATA / "upgrade.json", rep)
    log(f"upgrade: rebuilt {len(done)} IG posts, {len(left)} left")
