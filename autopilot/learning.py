"""Weekly learning loop: rank last posts, remix winners, retire losing hook formulas,
flag ad candidates, and write the one-page scorecard."""
import statistics
from datetime import datetime, timedelta

from .config import DATA, log, now, read_json, write_json

LEARN = DATA / "learning.json"


def _num(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _rates(p):
    reach = _num(p.get("reach")) or _num(p.get("views"))
    shares, saved = _num(p.get("shares")), _num(p.get("saved"))
    r = {"reach": reach, "views": _num(p.get("views")), "shares": shares, "saved": saved,
         "share_save_rate": round((shares + saved) / reach, 4) if reach else 0.0,
         "follows_per_1k": round(_num(p.get("follows")) * 1000 / reach, 2) if reach and p.get("follows") is not None else None}
    if p.get("ig_reels_avg_watch_time") and p.get("duration"):
        r["watch_pct"] = round(_num(p["ig_reels_avg_watch_time"]) / 1000 / _num(p["duration"]), 3)
    return r


def run(cfg):
    st = read_json(LEARN, {"strikes": {}, "banned": {}, "followers": []})
    t = now(cfg)
    own = read_json(DATA / "own_posts.json", {}).get("posts", [])
    prof = read_json(DATA / "profile.json", {})
    if prof.get("followers_count") is not None:
        st["followers"] = (st.get("followers", []) + [{"date": t.date().isoformat(), "ig": prof["followers_count"]}])[-60:]
    cutoff = t - timedelta(hours=48)
    rows = []
    for p in own:
        try:
            ts = datetime.fromisoformat(p["timestamp"].replace("+0000", "+00:00"))
        except Exception:
            continue
        if ts > cutoff or ts < t - timedelta(days=21):
            continue
        rows.append({**{k: p.get(k) for k in ("id", "permalink", "format", "hook_formula", "hook", "caption", "media_product_type")}, **_rates(p)})
    rows.sort(key=lambda r: r["share_save_rate"], reverse=True)
    n = len(rows)
    k = max(1, round(n * 0.2)) if n >= 3 else 0
    winners, losers = rows[:k], rows[-k:] if k else []
    # strikes for losing formulas, reset for formulas that were not in the bottom group
    lose_f = {r["hook_formula"] for r in losers if r.get("hook_formula")}
    for f in list(st["strikes"]):
        if int(f) not in lose_f:
            st["strikes"][f] = 0
    for f in lose_f:
        st["strikes"][str(f)] = st["strikes"].get(str(f), 0) + 1
        if st["strikes"][str(f)] >= 3:
            st["banned"][str(f)] = (t + timedelta(weeks=4)).date().isoformat()
            st["strikes"][str(f)] = 0
    st["banned"] = {f: until for f, until in st["banned"].items() if until >= t.date().isoformat()}
    views = [r["views"] for r in rows if r["views"]]
    med = statistics.median(views) if views else 0
    st["ad_candidates"] = [{"permalink": r["permalink"], "views": r["views"], "multiple": round(r["views"] / med, 1)}
                           for r in rows if med and r["views"] >= 3 * med]
    st["remix"] = [{k2: r.get(k2) for k2 in ("format", "hook_formula", "hook", "permalink")} | {"caption": (r.get("caption") or "")[:160]}
                   for r in winners]
    st["scorecard"] = {
        "week": t.date().isoformat(), "posts_ranked": n,
        "median_reel_views": statistics.median([r["views"] for r in rows if (r.get("media_product_type") == "REELS")] or [0]),
        "share_save_rate": round(sum(r["shares"] + r["saved"] for r in rows) / (sum(r["reach"] for r in rows) or 1), 4),
        "followers_ig": prof.get("followers_count"),
        "followers_ig_week_delta": _delta(st["followers"], 7),
    }
    st["winners"], st["losers"] = winners, losers
    write_json(LEARN, st)
    log(f"learning: ranked {n}, remix {len(winners)}, banned {list(st['banned'])}")
    return st


def _delta(series, days):
    if len(series) < 2:
        return None
    last = series[-1]
    target = (datetime.fromisoformat(last["date"]) - timedelta(days=days)).date().isoformat()
    prev = next((s for s in reversed(series[:-1]) if s["date"] <= target), series[0])
    return last["ig"] - prev["ig"]


def banned_formulas():
    return [int(f) for f in read_json(LEARN, {}).get("banned", {})]


def report_lines():
    st = read_json(LEARN, {})
    sc = st.get("scorecard")
    if not sc:
        return []
    pct = lambda v: f"{v * 100:.1f}%" if isinstance(v, (int, float)) else "n/a"
    lines = ["", "## Scorecard", "",
             f"- Followers IG: **{sc.get('followers_ig')}** ({'+' if (sc.get('followers_ig_week_delta') or 0) >= 0 else ''}{sc.get('followers_ig_week_delta')} this week)",
             f"- Median reel views: **{int(sc.get('median_reel_views') or 0)}** (week-4 target 1,000)",
             f"- (Sends + saves) / reach: **{pct(sc.get('share_save_rate'))}** (target 1.5%, then 2%)", ""]
    if st.get("winners"):
        lines += ["**Winners (remixed into next week):**"] + [f"- {pct(w['share_save_rate'])} {w.get('format')} #{w.get('hook_formula')} {(w.get('hook') or '')[:70]} {w.get('permalink')}" for w in st["winners"]]
    if st.get("losers"):
        lines += ["", "**Losers:**"] + [f"- {pct(w['share_save_rate'])} {w.get('format')} #{w.get('hook_formula')} {(w.get('hook') or '')[:70]}" for w in st["losers"]]
    if st.get("banned"):
        lines += ["", f"**Hook formulas paused:** {', '.join('#' + f + ' until ' + u for f, u in st['banned'].items())}"]
    if st.get("ad_candidates"):
        lines += ["", "**Ad candidates (3x median views, your call):**"] + [f"- {a['multiple']}x {a['permalink']}" for a in st["ad_candidates"]]
    return lines
