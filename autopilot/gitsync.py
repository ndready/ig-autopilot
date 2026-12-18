"""Checkpoint long jobs to git as they go, so a late push conflict never throws away hours of work."""
import os
import subprocess

from .config import ROOT, log


def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


def checkpoint(msg):
    if not os.environ.get("GITHUB_ACTIONS"):
        return False
    _git("add", "-A", "data", "queue", "queue_threads", "queue_tiktok", "reports")
    if _git("diff", "--cached", "--quiet").returncode == 0:
        return True
    _git("commit", "-q", "-m", msg)
    for _ in range(4):
        r = _git("pull", "-q", "--rebase", "-X", "theirs")  # in a rebase 'theirs' = this job's commit
        if r.returncode != 0:
            _git("rebase", "--abort")
            continue
        if _git("push", "-q").returncode == 0:
            return True
    log(f"gitsync: checkpoint push failed: {r.stderr[-300:]}")
    return False
