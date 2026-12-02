"""Learn our own best posting hours, weekly.

Each post's result is scored against the median of its platform (views, or reach), then grouped by the
posting slot it went out in (nearest scheduled time). When a slot we do not use has clearly beaten one
we do use (>= 3 posts each, 1.25x vs 0.8x of median), we swap them. At most one swap per platform per
week, so the schedule moves steadily and we keep learning. The research defaults stay as candidates.
Result: data/timing.json, read by the IG, Threads and Facebook schedulers.
"""
import statistics
from datetime import datetime

from .config import DATA, log, now, read_json, tz, write_json

MIN_POSTS = 3
WIN, LOSE = 1.25, 0.8


def _local(ts, cfg):
    return datetime.fromisoformat(ts.replace("+0000", "+00:00")).astimezone(tz(cfg))


def _nearest(hm, cands):
    m = int(hm[:2]) * 60 + int(hm[3:])
    return min(cands, key=lambda c: abs(int(c[:2]) * 60 + int(c[3:]) - m))


def _scores(rows, cfg, metric):
    vals = [r.get(metric) or 0 for r in rows if r.get(metric)]
    med = statistics.median(vals) if vals else 0
    out = []
    for r in rows:
        if not r.get("timestamp") or not med:
            continue
        out.append((_local(r["timestamp"], cfg).strftime("%H:%M"), (r.get(metric) or 0) / med))
    return out


def _by_slot(scored, cands):
    g = {}
    for hm, s in scored:
        g.setdefault(_nearest(hm, cands), []).append(s)
    return {c: {"n": len(v), "score": round(statistics.median(v), 2)} for c, v in g.items()}


def _swap(current, cands, stats):
    """Swap the weakest used slot for the strongest unused one, if the data clearly says so."""
    used = [c for c in current if stats.get(c, {}).get("n", 0) >= MIN_POSTS and stats[c]["score"] <= LOSE]
    free = [c for c in cands if c not in current and stats.get(c, {}).get("n", 0) >= MIN_POSTS and stats[c]["score"] >= WIN]
    if not used or not free:
        return current, None
    worst = min(used, key=lambda c: stats[c]["score"])
    best = max(free, key=lambda c: stats[c]["score"])
    return [best if c == worst else c for c in current], f"{worst} -> {best}"


def run(cfg):
    t = now(cfg)
    old = read_json(DATA / "timing.json", {})
    out = {"updated": t.isoformat(), "changes": []}

    # Instagram: candidates = research default reel + trial times (and anything learned before)
    r = cfg["schedule"].get("reels", {})
    ig_old = old.get("instagram", {})
    reel_t = ig_old.get("times") or r.get("times", [])
    trial_t = ig_old.get("trial_times") or r.get("trial_times", [])
    cands = sorted(set(r.get("times", []) + r.get("trial_times", []) + reel_t + trial_t + ["07:30", "15:00", "21:30"]))
    own = [p for p in read_json(DATA / "own_posts.json", {}).get("posts", [])
           if (p.get("media_product_type") or p.get("format", "")).upper() in ("REELS", "REEL")]
    st = _by_slot(_scores(own, cfg, "views" if any(p.get("views") for p in own) else "reach"), cands)
    reel_t, ch = _swap(reel_t, cands, st)
    if ch:
        out["changes"].append(f"Instagram reels: {ch}")
    out["instagram"] = {"times": reel_t, "trial_times": [c for c in trial_t if c not in reel_t] or trial_t, "slots": st}

    # Threads
    th = cfg.get("threads", {})
    th_old = old.get("threads", {})
    times = th_old.get("times") or th.get("times", [])
    ramp = th_old.get("ramp_times") or th.get("ramp_times", [])
    cands = sorted(set(th.get("times", []) + th.get("ramp_times", []) + times + ramp))
    tp = read_json(DATA / "threads_posts.json", {}).get("posts", [])
    st = _by_slot(_scores(tp, cfg, "views"), cands)
    times, ch = _swap(times, cands, st)
    if ch:
        out["changes"].append(f"Threads: {ch}")
    out["threads"] = {"times": sorted(times), "ramp_times": sorted(set(ramp) | set(times)), "slots": st}

    # Facebook keeps research defaults until Page insights are wired in
    out["facebook"] = old.get("facebook", {})
    write_json(DATA / "timing.json", out)
    log(f"timing: {out['changes'] or 'no change (not enough data yet)'}")
    return out


def report_lines(cfg):
    d = read_json(DATA / "timing.json", {})
    if not d:
        return []
    lines = ["## Posting times", ""]
    ig = d.get("instagram", {})
    lines.append(f"- Instagram reels {', '.join(ig.get('times', []))} · trial reels {', '.join(ig.get('trial_times', []))} (US Eastern)")
    lines.append(f"- Threads {', '.join(d.get('threads', {}).get('times', []))}")
    lines.append(f"- Facebook {', '.join((d.get('facebook') or {}).get('times') or cfg.get('facebook', {}).get('times', []))}")
    lines.append(f"- This week: {'; '.join(d.get('changes') or ['no change yet, waiting for at least 3 posts per time slot'])}")
    return lines + [""]
