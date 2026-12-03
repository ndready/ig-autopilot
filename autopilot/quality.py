"""Quality gate: every post must pass before it is rendered. Failures go back to the
model as rewrite instructions (max 2 rewrites); the best attempt is kept and flagged."""
import re

from .humanizer import humanize

CONTRAST = re.compile(r"\b(but|not|no|never|nobody|stop|instead|vs|actually|until|don't|isn't|won't|wrong|myth|why|before|one|two|three|four|five|ten|half|double)\b", re.I)
NUM = re.compile(r"\$?\d[\d,]*(?:\.\d+)?%?")
TICKER = re.compile(r"\$[A-Z]{1,5}\b")
ADVICE = re.compile(r"\b(guaranteed|risk[- ]free|you should (buy|invest)|buy (this|these) stock|financial advice)\b", re.I)


def _syllables(word):
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 0
    groups = re.findall(r"[aeiouy]+", w)
    n = len(groups)
    if w.endswith("e") and n > 1 and not w.endswith("le"):
        n -= 1
    return max(1, n)


def grade(text):
    """Flesch-Kincaid grade level (rough, good enough for a gate)."""
    sents = [s for s in re.split(r"[.!?\n]+", text) if s.strip()]
    words = re.findall(r"[A-Za-z']+", text)
    if not sents or not words:
        return 0.0
    syl = sum(_syllables(w) for w in words)
    return round(0.39 * len(words) / len(sents) + 11.8 * syl / len(words) - 15.59, 1)


def _plain(x):
    return re.sub(r"\[([+-])([^\]]+)\]", r"\1\2", str(x or "")).replace("==", "").replace("**", "").replace("\\n", " ")


def _slide_text(s):
    parts = [s.get(k) for k in ("hook", "kicker", "label", "title", "sub", "body", "number", "statement", "stat", "note")]
    parts += [str(x) for x in (s.get("math") or []) + (s.get("items") or []) + (s.get("lines") or [])]
    parts += [" ".join(map(str, r)) for r in (s.get("rows") or [])] + [" ".join(map(str, s.get("total") or []))]
    parts += [f"{b.get('label')} {b.get('value')}" for b in (s.get("bars") or [])]
    return _plain(" ".join(filter(None, parts)))


def _texts(fmt, out):
    if fmt == "carousel":
        slides = out.get("slides", [])
        body = " ".join(_slide_text(s) for s in slides)
        first = _plain(slides[0].get("hook") or slides[0].get("title")) if slides else ""
        return first, body
    beats = out.get("beats", [])
    return (_plain(beats[0].get("text")) if beats else ""), " ".join(_plain(b.get("line", "")) for b in beats)


def check(fmt, out, hook=None, max_grade=6.5):
    """Returns (ok, failures list, report dict)."""
    first, body = _texts(fmt, out)
    hook = _plain(hook or first or "")
    fails = []
    words = len(hook.split())
    if words > 10:
        fails.append(f"Hook has {words} words; keep it to 10 or fewer.")
    if not (NUM.search(hook) or CONTRAST.search(hook)):
        fails.append("Hook needs a number or a contrast (but/not/never/nobody/stop/instead...).")
    nums = NUM.findall(body)
    if len(nums) < 2:
        fails.append("Include at least one worked calculation with real example numbers (2+ numbers).")
    g = grade(body)
    if g > max_grade:
        fails.append(f"Reading level is grade {g}; rewrite in shorter sentences and plainer words (grade 6 or lower).")
    hum = humanize(body)[1]
    if (hum.get("score") or 0) < 65:
        fails.append(f"Reads machine-written (humanizer {hum.get('score')}/100): cut filler words, vary sentence length, use 'you'.")
    if TICKER.search(body + " " + out.get("caption", "")) or ADVICE.search(body + " " + out.get("caption", "")):
        fails.append("Remove stock tickers, guarantees and direct investment advice.")
    if fmt == "reel":
        spoken = len(body.split())
        if spoken < 75:
            fails.append(f"Voice-over is {spoken} words; write 80-115 words (30-45 seconds).")
        if spoken > 125:
            fails.append(f"Voice-over is {spoken} words; cut to 80-115 words (30-45 seconds).")
        for b in out.get("beats", []):
            v = b.get("visual") or {}
            if v.get("type") in ("quiz", "reveal") and v.get("answer") not in (v.get("options") or []):
                fails.append("Quiz: the answer must be one of the options.")
                break
            if v.get("type") in ("receipt", "checklist") and not 2 <= len(v.get("items") or []) <= 6:
                fails.append("Receipt/checklist visuals need 2-6 items.")
                break
        for b in out.get("beats", [])[1:]:  # beat 1 is the hook (max 10 words, checked above)
            if len(_plain(b.get("text")).split()) > 8:
                fails.append("Every on-screen headline must be 8 words or fewer.")
                break
    if fmt == "carousel":
        tpl = [s.get("template") for s in out.get("slides", [])]
        if tpl and (tpl[0] != "cover" or tpl[-1] != "cta" or "table" not in tpl):
            fails.append("Carousel must be: cover first, a table ('screenshot this') before the end, cta last.")
        if sum(1 for s in out.get("slides", []) if s.get("math")) < 1:
            fails.append("At least one step slide needs `math` lines with example $ numbers.")
        long = [i for i, s in enumerate(out.get("slides", []), 1) if len(_slide_text(s).split()) > 30]
        if long:
            fails.append(f"Slides {long} have more than 30 words; max 25 per slide.")
        if not 8 <= len(out.get("slides", [])) <= 10:
            fails.append(f"Use 8-10 slides (now {len(out.get('slides', []))}).")
    report = {"grade": g, "hook_words": words, "numbers": len(nums), "humanizer": hum.get("score"), "fails": fails}
    return (not fails), fails, report
