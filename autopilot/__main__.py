"""ig-autopilot CLI.

  python -m autopilot weekly [--start today|YYYY-MM-DD]   insights -> viral -> plan -> generate -> engage -> report
  python -m autopilot due                                  prints true/false (is anything due to publish?)
  python -m autopilot publish                              publish what is due (max 1 feed post per run)
  python -m autopilot reply                                reply to new comments on our own posts
  python -m autopilot audit                                monthly audit + profile score + learnings
  python -m autopilot render --post queue/X/post.json      re-render one post from its JSON
  python -m autopilot remix                                daily: a clear Threads winner becomes the next trial reel
  python -m autopilot selftest                             live checks; creates containers but never publishes

Set AUTOPILOT_DRY=1 to run everything with fake API responses (no keys needed).
"""
import argparse
import os
import sys
from datetime import date

from . import pipeline, pipeline_threads, render
from .config import load_config, log, now, read_json, write_json
from .ig import IG
from .threads import Threads


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "tiktok":  # TikTok channel has its own sub-commands (autopilot/tiktok/run.py)
        from .tiktok import run as tiktok_run
        return tiktok_run.main(argv[1:], load_config())
    ap = argparse.ArgumentParser(prog="autopilot")
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("weekly")
    w.add_argument("--start", default=None, help="'today' or YYYY-MM-DD (default: next Monday)")
    w.add_argument("--skip-viral", action="store_true")
    sub.add_parser("due")
    sub.add_parser("publish")
    sub.add_parser("reply")
    sub.add_parser("threads-reply")
    tw = sub.add_parser("threads-week")
    tw.add_argument("--start", default=None, help="'today' or YYYY-MM-DD (default: next Monday)")
    sub.add_parser("audit")
    sub.add_parser("remix")
    sub.add_parser("selftest")
    sub.add_parser("publish-test")
    sub.add_parser("restyle")
    sub.add_parser("keeper")
    sub.add_parser("daily")
    sub.add_parser("sample")
    up = sub.add_parser("upgrade")
    up.add_argument("--limit", type=int, default=12)
    up.add_argument("--threads", action="store_true")
    up.add_argument("--fill", action="store_true")
    up.add_argument("--weak-only", action="store_true")
    r = sub.add_parser("render")
    r.add_argument("--post", required=True)
    a = ap.parse_args(argv)

    cfg = load_config()
    ig = IG(cfg)

    if a.cmd == "weekly":
        start = None
        if a.start == "today":
            start = now(cfg).date()
        elif a.start:
            start = date.fromisoformat(a.start)
        if start is None:
            nxt, _ = pipeline.week_slots(cfg)
            from .config import REPORTS
            if (REPORTS / f"week-{nxt}.md").exists():
                log(f"weekly: week of {nxt} already planned, nothing to do")
                return
        try:
            pipeline.insights(cfg, ig)
        except Exception as e:  # a brand-new account has nothing to read yet
            log(f"insights skipped: {e}")
        try:
            from . import learning
            learning.run(cfg)
        except Exception as e:
            log(f"learning skipped: {e}")
        if not a.skip_viral:
            try:
                pipeline.viral(cfg, ig)
            except Exception as e:  # never block the week's content on niche research
                log(f"viral skipped: {e}")
        th = Threads(cfg) if cfg.get("threads", {}).get("enabled") else None
        if th:
            for step in (lambda: pipeline_threads.insights(cfg, th), th.refresh_token):
                try:
                    step()
                except Exception as e:  # never block the week on Threads housekeeping
                    log(f"threads step skipped: {e}")
        for name, step in (("timing", lambda: __import__("autopilot.timing", fromlist=["run"]).run(cfg)),
                           ("playbook", lambda: __import__("autopilot.editor", fromlist=["playbook"]).playbook(cfg))):
            try:
                step()
            except Exception as e:  # learning steps never block the week
                log(f"{name} skipped: {e}")
        plan = pipeline.plan(cfg, start)
        pipeline.generate(cfg, plan)
        if th:
            pipeline_threads.week(cfg, start)
        items = pipeline.engage(cfg, plan)
        try:
            collab = pipeline.collabs(cfg, plan)
        except Exception as e:
            log(f"collabs skipped: {e}")
            collab = []
        path = pipeline.weekly_report(cfg, plan, items, collab)
        _gh_output("report", str(path))
    elif a.cmd == "due":
        d = bool(pipeline.due(cfg)) or bool(pipeline_threads.due(cfg)) or pipeline.facebook_due(cfg)
        print("true" if d else "false")
        _gh_output("due", "true" if d else "false")
    elif a.cmd == "publish":
        done = pipeline.publish(cfg, ig) if pipeline.due(cfg) else pipeline.crosspost_facebook(cfg)
        if pipeline_threads.due(cfg):
            done += pipeline_threads.publish(cfg, Threads(cfg))
        _gh_output("published", ",".join(done))
    elif a.cmd == "reply":
        pipeline.reply(cfg, ig)
    elif a.cmd == "threads-week":
        start = None
        if a.start == "today":
            start = now(cfg).date()
        elif a.start:
            start = date.fromisoformat(a.start)
        th = Threads(cfg)
        log(f"threads account: @{th.me().get('username')}")
        try:
            pipeline_threads.insights(cfg, th)
        except Exception as e:
            log(f"threads insights skipped: {e}")
        pipeline_threads.week(cfg, start)
    elif a.cmd == "remix":
        try:
            pipeline_threads.insights(cfg, Threads(cfg))
        except Exception as e:
            log(f"threads insights skipped: {e}")
        pipeline.remix_threads(cfg)
    elif a.cmd == "daily":
        from . import daily
        daily.run(cfg, ig, Threads(cfg))
    elif a.cmd == "sample":
        from . import sample
        sample.run(cfg)
    elif a.cmd == "upgrade":
        from . import upgrade
        upgrade.run(cfg, a.limit, a.threads, a.fill, a.weak_only)
    elif a.cmd == "keeper":
        from . import keeper
        keeper.run(cfg)
    elif a.cmd == "restyle":
        from . import restyle
        restyle.run(cfg)
    elif a.cmd == "publish-test":
        from . import publish_test
        if not publish_test.run(cfg, ig, Threads(cfg)):
            return 1
    elif a.cmd == "selftest":
        from . import selftest
        ok = selftest.run(cfg, ig)
        if not ok:
            return 1
    elif a.cmd == "threads-reply":
        pipeline_threads.reply(cfg, Threads(cfg))
    elif a.cmd == "audit":
        path = pipeline.audit(cfg, ig)
        _gh_output("report", str(path))
    elif a.cmd == "render":
        post = read_json(a.post, None)
        d = os.path.dirname(a.post)
        if post["format"] == "carousel":
            from pathlib import Path
            from . import ds
            post["files"], post["design_lint"] = ds.carousel(post, Path(d), post.get("page", "page 01"))
        else:
            from pathlib import Path
            post["files"], post["cover"], post["voice"] = pipeline._render_reel(cfg, post, Path(d))
        write_json(a.post, post)
        log(f"rendered {a.post}")


def _gh_output(k, v):
    f = os.environ.get("GITHUB_OUTPUT")
    if f:
        with open(f, "a") as fh:
            fh.write(f"{k}={v}\n")


if __name__ == "__main__":
    sys.exit(main())
