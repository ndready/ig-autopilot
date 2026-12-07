"""Daily results report (Vietnamese), built at 20:30 Vietnam time and delivered at 21:00.

Pulls live numbers for everything we have published (Instagram, Threads, Facebook Page), compares
followers with the 1M roadmap (each platform), reviews today's posts, checks the pipeline's health,
and writes reports/daily-YYYY-MM-DD.md plus a short summary for the phone notification.
"""
import json
import math
import statistics
from datetime import date, datetime, timedelta

from . import llm, pipeline, pipeline_threads
from .config import DATA, REPORTS, log, now, read_json, tz, write_json

ROADMAP = [("2026-12-02", None), ("2026-12-16", 10_000), ("2026-12-30", 50_000), ("2027-01-27", 300_000), ("2027-03-03", 1_000_000)]
HIST = DATA / "daily_stats.json"


def target_for(day, start_value):
    """Follower target for a day: straight line between roadmap checkpoints (start = followers on day 0)."""
    pts = [(date.fromisoformat(d), (v if v else (start_value or 0))) for d, v in ROADMAP]
    if day <= pts[0][0]:
        return pts[0][1]
    for (d0, v0), (d1, v1) in zip(pts, pts[1:]):
        if day <= d1:
            f = (day - d0).days / max(1, (d1 - d0).days)
            return round(v0 + (v1 - v0) * f)
    return pts[-1][1]


def next_checkpoint(day):
    for d, v in ROADMAP[1:]:
        if date.fromisoformat(d) >= day:
            return d, v
    return ROADMAP[-1]


def _safe(fn, default=None):
    try:
        return fn()
    except Exception as e:
        log(f"daily: {getattr(fn, '__name__', 'step')} skipped: {e}")
        return default


def collect(cfg, ig, th):
    from .fb import FB
    t = now(cfg)
    ig_rows = _safe(lambda: pipeline.insights(cfg, ig), []) or read_json(DATA / "own_posts.json", {}).get("posts", [])
    prof = read_json(DATA / "profile.json", {})
    th_rows = _safe(lambda: pipeline_threads.insights(cfg, th), []) or read_json(DATA / "threads_posts.json", {}).get("posts", [])

    def th_followers():
        r = th._req("GET", f"{th._uid()}/threads_insights", metric="followers_count")
        d = (r.get("data") or [{}])[0]
        v = (d.get("total_value") or {}).get("value")
        if v is None:
            v = (d.get("values") or [{}])[-1].get("value")
        return v if v is not None else 0

    fb = FB(cfg)

    def fb_page():
        fb.page()
        return fb._req("GET", fb.page_id, fields="followers_count,fan_count,name,link")

    fbp = _safe(fb_page, {}) or {}

    def fb_views(vid):
        r = fb._req("GET", f"{vid}/video_insights", metric="blue_reels_play_count")
        return ((r.get("data") or [{}])[0].get("values") or [{}])[0].get("value")

    return {"t": t, "ig_rows": ig_rows, "ig_followers": prof.get("followers_count"), "ig_media": prof.get("media_count"),
            "th_rows": th_rows, "th_followers": _safe(th_followers), "fb": fbp,
            "fb_views": lambda vid: _safe(lambda: fb_views(vid))}


def _window(t):
    """Today's window: 21:00 yesterday -> now (Vietnam time), expressed in our timezone."""
    return t - timedelta(hours=24), t


def build(cfg, data):
    t = data["t"]
    w0, w1 = _window(t)
    ig_by = {r.get("id"): r for r in data["ig_rows"]}
    th_by = {r.get("id"): r for r in data["th_rows"]}
    today = t.date()

    # posts published in the last 24h, with live metrics
    posts = []
    for p in pipeline._queue_posts():
        pub = p.get("published") or {}
        if p.get("account", cfg["account"]["handle"]) != cfg["account"]["handle"] or not pub.get("at"):
            continue
        at = datetime.fromisoformat(pub["at"])
        if not (w0 <= at <= w1):
            continue
        m = ig_by.get(pub.get("id"), {})
        posts.append({"channel": "Instagram", "format": p["format"] + (" (trial)" if p.get("trial") else ""), "style": p.get("style"),
                      "hook": p.get("hook"), "link": pub.get("permalink"), "views": m.get("views") or m.get("reach"),
                      "likes": m.get("like_count"), "comments": m.get("comments_count"), "shares": m.get("shares"),
                      "saves": m.get("saved"), "follows": m.get("follows"), "editor": (p.get("editor") or {}).get("overall"),
                      "watch_s": _secs(m.get("ig_reels_avg_watch_time")), "length_s": _secs((p.get("voice") or {}).get("duration"), ms=False)})
        st = p.get("story") or {}
        if st.get("status") == "published" and w0 <= datetime.fromisoformat(st["published"]["at"]) <= w1:
            posts.append({"channel": "Instagram", "format": "story", "hook": p.get("hook"), "link": None})
        fbp = (p.get("facebook") or {})
        if fbp.get("status") == "published" and w0 <= datetime.fromisoformat(fbp["published"]["at"]) <= w1:
            posts.append({"channel": "Facebook", "format": "reel", "hook": p.get("hook"), "link": fbp["published"].get("permalink"),
                          "views": data["fb_views"](fbp["published"].get("id"))})
    for p in pipeline_threads._posts():
        pub = p.get("published") or {}
        if not pub.get("at") or not (w0 <= datetime.fromisoformat(pub["at"]) <= w1):
            continue
        if pub.get("permalink") and f"@{cfg['account']['handle']}/" not in pub["permalink"]:
            continue  # posted from the previous account
        m = th_by.get(pub.get("id"), {})
        posts.append({"channel": "Threads", "format": p.get("style") or p.get("pillar"), "hook": (p.get("text") or "").split("\n")[0][:90],
                      "link": pub.get("permalink"), "views": m.get("views"), "likes": m.get("likes"), "comments": m.get("replies"),
                      "shares": (m.get("reposts") or 0) + (m.get("shares") or 0), "editor": (p.get("editor") or {}).get("overall")})

    # planned vs published today (Vietnam day)
    planned = {"Instagram": 0, "Threads": 0}
    for p in pipeline._feed(cfg):
        if w0.isoformat() <= p["scheduled_at"] <= w1.isoformat():
            planned["Instagram"] += 1
    for p in pipeline_threads._posts():
        if p.get("status") != "cancelled" and w0.isoformat() <= p["scheduled_at"] <= w1.isoformat():
            planned["Threads"] += 1
    failed = [p["_dir"].name for p in pipeline._queue_posts() if p.get("status") == "error"] + \
             [p["_file"].name for p in pipeline_threads._posts() if p.get("status") == "error"]

    # followers vs roadmap
    hist = read_json(HIST, {})
    yday = hist.get((today - timedelta(days=1)).isoformat(), {})
    start = hist.get(ROADMAP[0][0], {})
    fol = {"Instagram": data["ig_followers"], "Threads": data["th_followers"], "Facebook": (data["fb"] or {}).get("followers_count")}
    goals = {}
    for k in ("Instagram", "Threads"):
        cur = fol[k] or 0
        tgt = target_for(today, start.get(k) or 0)
        cp_d, cp_v = next_checkpoint(today)
        days_left = max(1, (date.fromisoformat(cp_d) - today).days)
        need_per_day = max(0, math.ceil((cp_v - cur) / days_left))
        goals[k] = {"now": fol[k], "delta": (cur - yday.get(k, cur)) if fol[k] is not None and yday.get(k) is not None else None,
                    "target_today": tgt, "pct_of_target": round(100 * cur / tgt, 1) if tgt else None,
                    "checkpoint": f"{cp_v:,} by {cp_d}", "need_per_day": need_per_day,
                    "pct_of_1m": round(100 * cur / 1_000_000, 3)}
    hist[today.isoformat()] = {k: v for k, v in fol.items() if v is not None}
    hist[today.isoformat()]["posts"] = len(posts)
    write_json(HIST, hist)

    # 7-day totals
    def tot(rows, key, days=7):
        cut = (t - timedelta(days=days)).strftime("%Y-%m-%d")
        return sum((r.get(key) or 0) for r in rows if (r.get("timestamp") or "") >= cut)
    cut7 = (t - timedelta(days=7)).strftime("%Y-%m-%d")
    watch = [_secs(r.get("ig_reels_avg_watch_time")) for r in data["ig_rows"]
             if r.get("media_product_type") == "REELS" and (r.get("timestamp") or "") >= cut7
             and r.get("ig_reels_avg_watch_time") and (r.get("views") or 0) > 0]
    week = {"Instagram": {"views": tot(data["ig_rows"], "views"), "shares": tot(data["ig_rows"], "shares"), "saves": tot(data["ig_rows"], "saved"),
                          "follows": tot(data["ig_rows"], "follows"),
                          "watch_median_s": round(statistics.median(watch), 1) if watch else None, "reels_with_watch": len(watch)},
            "Threads": {"views": tot(data["th_rows"], "views"), "replies": tot(data["th_rows"], "replies"), "reposts": tot(data["th_rows"], "reposts")}}

    # pipeline health
    horizon = (t + timedelta(days=7)).isoformat()
    cover_ig = sum(1 for p in pipeline._feed(cfg) if p.get("status") == "queued" and t.isoformat() < p["scheduled_at"] <= horizon)
    cover_th = sum(1 for p in pipeline_threads._posts() if p.get("status") == "queued" and t.isoformat() < p["scheduled_at"] <= horizon)
    kp = read_json(DATA / "keeper.json", {})
    st = read_json(DATA / "selftest.json", {})
    health = {"queued_next_7d": {"Instagram": cover_ig, "Threads": cover_th}, "failed": failed,
              "keeper": {k: kp.get(k) for k in ("at", "fresh_ideas", "filled_ig", "filled_threads")} | {"replaced": len(kp.get("replaced", []))},
              "selftest": {"at": st.get("at"), "ok": st.get("ok")}}
    return {"date": today.isoformat(), "generated": t.isoformat(), "posts": posts, "planned": planned, "goals": goals,
            "facebook": {"followers": fol["Facebook"], "name": (data["fb"] or {}).get("name")}, "week": week, "health": health}


def _secs(v, ms=True):
    """Milliseconds (Instagram's ig_reels_avg_watch_time) or seconds -> seconds with one decimal."""
    if v is None:
        return None
    try:
        return round(float(v) / (1000 if ms else 1), 1)
    except (TypeError, ValueError):
        return None


def _n(v):
    return "—" if v is None else (f"{v:,}" if isinstance(v, (int, float)) else str(v))


def render_md(cfg, rep):
    g = rep["goals"]
    status = lambda x: ("✅ đúng tiến độ" if (x.get("pct_of_target") or 0) >= 100 else "⚠️ chậm hơn lộ trình") if x.get("now") is not None else "—"
    pub = {}
    for p in rep["posts"]:
        k = "story" if p.get("format") == "story" else p["channel"]
        pub[k] = pub.get(k, 0) + 1
    L = [f"# Báo cáo ngày {rep['date']}", "",
         "## So với mục tiêu 1M (mỗi nền tảng)", "",
         "| | Follower | +/− hôm nay | Mục tiêu hôm nay | Đạt | Mốc kế tiếp | Cần/ngày | Trạng thái |", "|---|---|---|---|---|---|---|---|"]
    for k in ("Instagram", "Threads"):
        x = g[k]
        L.append(f"| {k} | {_n(x['now'])} | {_n(x['delta'])} | {_n(x['target_today'])} | {_n(x['pct_of_target'])}% | {x['checkpoint']} | {_n(x['need_per_day'])} | {status(x)} |")
    L += [f"| Facebook (phụ) | {_n(rep['facebook']['followers'])} | | | | | | |", ""]
    L += ["## Đã đăng 24 giờ qua", "",
          f"Instagram {pub.get('Instagram', 0)}/{rep['planned']['Instagram']} bài theo lịch (+{pub.get('story', 0)} story) · Threads {pub.get('Threads', 0)}/{rep['planned']['Threads']} · Facebook {pub.get('Facebook', 0)} reel", "",
          "| Kênh | Format | Nội dung | Xem | Xem TB (giây) | Thích | Bình luận | Chia sẻ | Lưu | Điểm biên tập |", "|---|---|---|---|---|---|---|---|---|---|"]
    for p in rep["posts"]:
        hook = (p.get("hook") or "").replace("|", "/").replace("==", "")[:60]
        link = f"[{hook}]({p['link']})" if p.get("link") else hook
        ws = p.get("watch_s")
        wcell = "—" if ws is None else (f"{ws}/{p['length_s']}" if p.get("length_s") else f"{ws}")
        L.append(f"| {p['channel']} | {p.get('format')} | {link} | {_n(p.get('views'))} | {wcell} | {_n(p.get('likes'))} | {_n(p.get('comments'))} | "
                 f"{_n(p.get('shares'))} | {_n(p.get('saves'))} | {_n(p.get('editor'))} |")
    w = rep["week"]
    L += ["", "## 7 ngày gần nhất", "",
          f"- Instagram: {_n(w['Instagram']['views'])} lượt xem · {_n(w['Instagram']['shares'])} chia sẻ · {_n(w['Instagram']['saves'])} lưu · {_n(w['Instagram']['follows'])} follow từ bài",
          f"- Reel: thời gian xem trung bình (trung vị) {_n(w['Instagram'].get('watch_median_s'))} giây trên {_n(w['Instagram'].get('reels_with_watch'))} reel "
          "(mục tiêu > 5 giây; dưới 3 giây là người xem lướt qua ngay ở hook)",
          f"- Threads: {_n(w['Threads']['views'])} lượt xem · {_n(w['Threads']['replies'])} trả lời · {_n(w['Threads']['reposts'])} repost", ""]
    h = rep["health"]
    L += ["## Sức khỏe hệ thống", "",
          f"- Hàng đợi 7 ngày tới: Instagram {h['queued_next_7d']['Instagram']} bài · Threads {h['queued_next_7d']['Threads']} bài",
          f"- Bài lỗi chưa đăng: {', '.join(h['failed']) or 'không có'}",
          f"- Keeper gần nhất: {h['keeper'].get('at') or '—'} · kho ý tưởng {_n(h['keeper'].get('fresh_ideas'))} · thay {_n(h['keeper'].get('replaced'))} bài yếu",
          f"- Kiểm tra kết nối gần nhất: {h['selftest'].get('at') or '—'} ({'đạt' if h['selftest'].get('ok') else 'cần xem'})", ""]
    if rep.get("review"):
        L += ["## Đánh giá và việc ngày mai", ""] + [f"- {x}" for x in rep["review"]] + [""]
    return "\n".join(L)


def review(cfg, rep):
    res = llm.run(cfg, "daily-review", [("onepage-brand", []), ("format-library", [])],
                  "Bạn là trưởng nhóm tăng trưởng của onepage.habits. Dựa trên số liệu hôm nay dưới đây, viết 3-5 gạch đầu dòng "
                  "BẰNG TIẾNG VIỆT, ngắn, cụ thể: (1) tiến độ so với mục tiêu 1M của IG và Threads, nói thẳng nếu đang chậm; "
                  "(2) bài/format nào hiệu quả nhất và vì sao (reel: xét thời gian xem trung bình `watch_s` trước, mục tiêu > 5 giây; "
                  "Threads: xét trả lời và lượt xem; sau đó chia sẻ, lưu; không dựa vào lượt thích); "
                  "(3) bài nào kém và rút ra gì; (4) hệ thống sẽ đổi gì ngày mai (format, giờ, chủ đề). Với tài khoản mới và ít "
                  "dữ liệu, nói rõ đó là tín hiệu sớm. Không bịa số.\n"
                  f"Số liệu: {json.dumps({k: rep[k] for k in ('goals', 'posts', 'planned', 'week', 'health')}, ensure_ascii=False, default=str)[:12000]}\n"
                  "Return JSON: {\"bullets\": [...], \"push\": \"một câu tóm tắt <= 160 ký tự cho thông báo điện thoại\"}",
                  fixture=lambda: {"bullets": ["Tín hiệu sớm: tài khoản mới, chưa đủ dữ liệu."], "push": "Hôm nay: đăng đủ lịch, theo dõi tiếp."},
                  max_tokens=3000)
    return res.get("bullets", []), res.get("push", "")


def run(cfg, ig, th):
    data = collect(cfg, ig, th)
    rep = build(cfg, data)
    bullets, push = _safe(lambda: review(cfg, rep), ([], "")) or ([], "")
    rep["review"] = bullets
    md = render_md(cfg, rep)
    REPORTS.mkdir(parents=True, exist_ok=True)
    path = REPORTS / f"daily-{rep['date']}.md"
    path.write_text(md, encoding="utf-8")
    g = rep["goals"]
    wm = rep["week"]["Instagram"].get("watch_median_s")
    summary = (f"onepage.habits {rep['date']}: IG {_n(g['Instagram']['now'])} follower ({_n(g['Instagram']['pct_of_target'])}% mục tiêu hôm nay), "
               f"Threads {_n(g['Threads']['now'])} ({_n(g['Threads']['pct_of_target'])}%). Đăng {len(rep['posts'])} bài."
               + (f" Reel xem TB {wm}s." if wm is not None else "") + f" {push}")[:400]
    write_json(DATA / "daily_summary.json", {"date": rep["date"], "summary": summary, "report": f"reports/{path.name}", "data": rep})
    log(f"daily: {path.name} - {summary}")
    return path
