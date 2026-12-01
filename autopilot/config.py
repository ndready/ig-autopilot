"""Paths, config loading and small shared helpers."""
import json
import os
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

ROOT = Path(os.environ.get("AUTOPILOT_ROOT", Path(__file__).resolve().parent.parent))
SKILLS = ROOT / "skills"
DATA = ROOT / "data"
QUEUE = ROOT / "queue"
REPORTS = ROOT / "reports"
FONTS = ROOT / "assets" / "fonts"

DRY = os.environ.get("AUTOPILOT_DRY", "") == "1"


def load_config():
    with open(ROOT / "config" / "niche.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def tz(cfg):
    return ZoneInfo(cfg["schedule"]["timezone"])


def now(cfg):
    fake = os.environ.get("AUTOPILOT_NOW")  # ISO string, for tests
    if fake:
        return datetime.fromisoformat(fake).astimezone(tz(cfg))
    return datetime.now(tz(cfg))


def read_json(path, default):
    p = Path(path)
    if not p.exists():
        return default
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def write_json(path, obj):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def slug(text, n=40):
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:n].rstrip("-") or "post"


def log(msg):
    print(f"[autopilot] {msg}", flush=True)
