"""Clean access tokens pasted into secrets (stray spaces, newlines, quotes, 'Bearer ', 'access_token=')."""
import os
import re


def clean(raw):
    t = (raw or "").strip().strip('"\'').strip()
    if "access_token=" in t:
        t = t.split("access_token=", 1)[1].split("&", 1)[0]
    if t.lower().startswith("bearer "):
        t = t[7:]
    return re.sub(r"\s+", "", t)


def get(*names, default="dry-token"):
    for n in names:
        v = clean(os.environ.get(n))
        if v:
            return v
    return default


def shape(name):
    """Non-secret description of a secret, for diagnostics."""
    raw = os.environ.get(name)
    if raw is None:
        return f"{name}: not set"
    t = clean(raw)
    bad = sorted({c for c in t if not (c.isalnum() or c in "_-|")})
    return (f"{name}: len {len(raw)} raw / {len(t)} clean, starts {t[:4]!r}, "
            f"whitespace/quotes stripped={len(raw) != len(t)}, odd chars={bad or 'none'}")
