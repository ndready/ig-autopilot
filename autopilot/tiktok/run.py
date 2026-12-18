"""TikTok CLI: python -m autopilot tiktok make|publish|auth|render|status

  make                    today's episode: topic -> script -> fact-check -> voice -> video (queue_tiktok/<date>/)
  publish                 send ready episodes to TikTok (inbox draft or direct post); without TikTok keys they
                          stay 'manual' and the workflow posts a download link
  auth --code C           one-time: exchange the code shown on the callback page for tokens
  render --script F       render any script JSON (testing, or after hand-editing a script)
"""
import json
import os
from pathlib import Path

import yaml

from ..config import DATA, ROOT, log, now, read_json, write_json
from . import api, brain, video

QUEUE = ROOT / "queue_tiktok"
HISTORY = DATA / "tiktok" / "history.json"
LATEST = DATA / "tiktok" / "latest.json"


def load():
    with open(ROOT / "config" / "tiktok.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def redirect_uri(cfg):
    return cfg["automation"]["media_base_url"].rstrip("/") + "/tiktok/callback.html"


def _gh_output(k, v):
    f = os.environ.get("GITHUB_OUTPUT")
    if f:
        with open(f, "a") as fh:
            fh.write(f"{k}={v}\n")


def caption_text(sc):
    tags = " ".join(sc.get("hashtags", [])[:6])
    return (sc.get("caption", "").strip() + ("\n\n" + tags if tags else "")).strip()


def today_vn(cfg, tcfg):
    from zoneinfo import ZoneInfo
    return now(cfg).astimezone(ZoneInfo(tcfg.get("schedule", {}).get("timezone", "Asia/Ho_Chi_Minh"))).date().isoformat()


def make(cfg, tcfg, force=False, new=False):
    """force: render today's video again from queue_tiktok/<day>/script.json (keeps hand edits).
    new: throw today's episode away and write a fresh one (new topic)."""
    today = today_vn(cfg, tcfg)
    d = QUEUE / today
    post = read_json(d / "post.json", None)
    if post and post.get("status") in ("ready", "sent_inbox", "published", "manual") and not (force or new):
        log(f"tiktok: {today} already made ({post['status']})")
        _gh_output("dir", str(d))
        return d
    history = read_json(HISTORY, [])
    if (d / "script.json").exists() and not new:  # re-render (after an edit or a failed render)
        sc = read_json(d / "script.json", {})
        report = read_json(d / "check.json", {"check": {}})
        errs = brain.lint(sc, tcfg)
        if errs:
            log(f"tiktok: script warnings: {errs}")
        log(f"tiktok: re-rendering {today} from its script")
    else:
        sc, report = brain.episode(cfg, tcfg, history, today)
        d.mkdir(parents=True, exist_ok=True)
        write_json(d / "script.json", sc)
        write_json(d / "check.json", report)
        history.append({"date": today, "topic": sc.get("topic")})
        write_json(HISTORY, history[-200:])
    mp4, info = video.build(sc, d, tcfg, fps=tcfg.get("video", {}).get("fps", 30))
    cap = caption_text(sc)
    (d / "caption.txt").write_text(cap + "\n", encoding="utf-8")
    post = {"date": today, "topic": sc.get("topic"), "episode": sc.get("episode"), "status": "ready",
            "duration": info["duration"], "voice": info["voice"], "verdict": report["check"].get("verdict"),
            "caption": cap, "sources": sc.get("sources", []), "video": "video.mp4"}
    write_json(d / "post.json", post)
    log(f"tiktok: made {d} ({info['duration']:.0f}s, voice {info['voice']}, check {post['verdict']})")
    _gh_output("dir", str(d))
    return d


def publish(cfg, tcfg):
    mode = tcfg.get("publish", {}).get("mode", "inbox")
    for d in sorted(QUEUE.glob("*/post.json")):
        post = read_json(d, {})
        if post.get("status") != "ready":
            continue
        mp4 = d.parent / "video.mp4"
        if not mp4.exists():
            post.update(status="error", error="video.mp4 missing on this runner")
            write_json(d, post)
            continue
        if not api.configured():
            post["status"] = "manual"
            post["note"] = "TikTok chưa kết nối: tải video và đăng tay"
            write_json(d, post)
            log(f"tiktok: {post['date']} manual (no TikTok keys yet)")
            continue
        try:
            tt = api.TikTok()
            if mode == "direct":
                pid, privacy = tt.direct_post(mp4, post["caption"], tcfg["publish"].get("privacy", "PUBLIC_TO_EVERYONE"),
                                              ai=tcfg["publish"].get("disclose_ai", True))
                st = tt.status(pid)
                post.update(status="published" if st.get("status") == "PUBLISH_COMPLETE" else "error",
                            publish_id=pid, privacy=privacy, tiktok_status=st)
                if privacy == "SELF_ONLY":
                    post["note"] = "Đăng ở chế độ riêng tư vì app chưa qua audit: mở TikTok đổi sang Công khai"
            else:
                pid = tt.send_to_inbox(mp4)
                st = tt.status(pid)
                post.update(status="sent_inbox" if st.get("status") != "FAILED" else "error", publish_id=pid, tiktok_status=st)
                post["note"] = "Đã gửi vào hộp thư TikTok: mở thông báo, dán caption, bấm Đăng"
        except Exception as e:
            post.update(status="manual", error=str(e)[:500], note="Gửi TikTok lỗi: tải video và đăng tay")
            log(f"tiktok: publish failed: {e}")
        write_json(d, post)
    latest = sorted(QUEUE.glob("*/post.json"))
    if latest:
        write_json(LATEST, read_json(latest[-1], {}))


STATUS_VI = {"sent_inbox": "Đã gửi vào hộp nháp TikTok", "published": "Đã đăng", "manual": "Chờ đăng tay",
             "ready": "Đã dựng, chưa gửi", "error": "Lỗi"}


def issue_body(repo):
    """Markdown for the daily GitHub issue: what to post, where to get the file, what was checked."""
    posts = sorted(QUEUE.glob("*/post.json"))
    if not posts:
        return "Chưa có video TikTok nào."
    p = read_json(posts[-1], {})
    d = posts[-1].parent
    day = p.get("date")
    chk = read_json(d / "check.json", {}).get("check", {})
    url = f"https://github.com/{repo}/releases/download/tiktok-{day}/mo-xe-90s-{day}.mp4"
    lines = [f"**Trạng thái:** {p.get('note') or STATUS_VI.get(p.get('status'), p.get('status'))}",
             f"**Chủ đề:** {p.get('topic')}",
             f"**Thời lượng:** {p.get('duration', 0):.0f} giây · **Giọng:** {p.get('voice')}"
             + (" ⚠️ giọng dự phòng offline, nên nghe lại trước khi đăng" if p.get("voice") == "piper" else ""),
             "", f"**Tải video:** {url}", "", "**Caption (dán khi đăng):**", "```", p.get("caption", ""), "```", "",
             f"**Kiểm chứng số liệu:** {chk.get('verdict', '?')}" + (f": {chk.get('notes')}" if chk.get("notes") else "")]
    for c in (chk.get("checked") or [])[:12]:
        lines.append(f"- [{c.get('status')}] {c.get('claim')}" + (f" ({c.get('source')})" if c.get("source") else ""))
    if p.get("sources"):
        lines += ["", "**Nguồn:**"] + [f"- [{s.get('name')}]({s.get('url')})" for s in p["sources"]]
    if p.get("error"):
        lines += ["", f"Lỗi gửi TikTok: `{p['error'][:300]}`"]
    lines += ["", f"Kịch bản: `queue_tiktok/{day}/script.json` (sửa rồi chạy lại workflow với force để dựng lại)."]
    return "\n".join(lines)


def main(argv, cfg):
    import argparse
    ap = argparse.ArgumentParser(prog="autopilot tiktok")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make")
    m.add_argument("--force", action="store_true", help="render again from today's script.json")
    m.add_argument("--new", action="store_true", help="new topic and script for today")
    sub.add_parser("publish")
    a = sub.add_parser("auth")
    a.add_argument("--code", default=os.environ.get("TIKTOK_AUTH_CODE", ""))
    sub.add_parser("auth-url")
    i = sub.add_parser("issue")
    i.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", "ndready/ig-autopilot"))
    r = sub.add_parser("render")
    r.add_argument("--script", required=True)
    r.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    tcfg = load()
    if args.cmd == "make":
        make(cfg, tcfg, args.force, args.new)
    elif args.cmd == "publish":
        publish(cfg, tcfg)
    elif args.cmd == "auth":
        if not args.code:
            raise SystemExit("missing --code")
        p = api.exchange_code(args.code, redirect_uri(cfg))
        print(f"authorized: open_id {p['open_id']}, scope {p['scope']}")
    elif args.cmd == "auth-url":
        print(api.authorize_url(redirect_uri(cfg)))
    elif args.cmd == "issue":
        print(issue_body(args.repo))
    elif args.cmd == "render":
        sc = json.loads(Path(args.script).read_text(encoding="utf-8"))
        out = Path(args.out or Path(args.script).parent)
        errs = brain.lint(sc, tcfg)
        if errs:
            log(f"lint warnings: {errs}")
        mp4, info = video.build(sc, out, tcfg)
        print(mp4, info)
