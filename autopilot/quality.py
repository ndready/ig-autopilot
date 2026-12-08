"""Quality gate: every post must pass before it is rendered. Failures go back to the
model as rewrite instructions (max 2 rewrites); the best attempt is kept and flagged."""
import re

from .humanizer import humanize

CONTRAST = re.compile(r"\b(but|not|no|never|nobody|stop|instead|vs|actually|until|don't|isn't|won't|wrong|myth|why|before|one|two|three|four|five|ten|half|double)\b", re.I)
NUM = re.compile(r"\$?\d[\d,]*(?:\.\d+)?%?")
TICKER = re.compile(r"\$[A-Z]{1,5}\b")
FEEL = re.compile(r"\b(guilt\w*|lazy|broke|bad with money|allowed|fault|afraid|scared|stress\w*|panic|shame|tired|quit|"
                  r"nobody|everyone|honest|permission|deserve|enough|behind|ashamed|embarrass\w*|regret)\b", re.I)
SETUP = re.compile(r"^\s*(say\b|did you know|watch this|in today's|hey guys|imagine)", re.I)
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
    parts += [f"{(s.get(k) or {}).get('label', '')} {(s.get(k) or {}).get('value', '')} {(s.get(k) or {}).get('note', '')}"
              for k in ("left", "right") if isinstance(s.get(k), dict)]
    return _plain(" ".join(filter(None, parts)))


def _texts(fmt, out):
    if fmt == "carousel":
        slides = out.get("slides", [])
        body = " ".join(_slide_text(s) for s in slides)
        first = _plain(slides[0].get("hook") or slides[0].get("title")) if slides else ""
        return first, body
    beats = out.get("beats", [])
    return (_plain(beats[0].get("text")) if beats else ""), " ".join(_plain(b.get("line", "")) for b in beats)


def _toks(t):
    return {w for w in re.findall(r"[a-z$0-9]+", _plain(t).lower()) if len(w) > 2 and w not in STOP}


STOP = {"the", "and", "you", "your", "this", "that", "for", "with", "are", "but", "not", "its", "it's", "just", "what", "how"}


def too_similar(hook, recent, limit=0.5):
    """The recent hook this one copies (token overlap >= limit), or None."""
    a = _toks(hook)
    for r in recent or []:
        b = _toks(r)
        if a and b and len(a & b) / len(a | b) >= limit:
            return r
    return None


def check(fmt, out, hook=None, max_grade=6.5, recent=None):
    """Returns (ok, failures list, report dict). `recent`: hooks already used (novelty check)."""
    first, body = _texts(fmt, out)
    hook = _plain(hook or first or "")
    fails = []
    words = len(hook.split())
    if words > 10:
        fails.append(f"Hook has {words} words; keep it to 10 or fewer.")
    if not (NUM.search(hook) or CONTRAST.search(hook) or FEEL.search(hook)):
        fails.append("Hook needs a feeling, a contrast (but/not/never/nobody/stop/instead...) or one number.")
    hook_nums = NUM.findall(hook)
    if len(hook_nums) > 2:
        fails.append(f"Hook has {len(hook_nums)} numbers ({', '.join(hook_nums)}); a viewer can't do math in 1 second. "
                     "Keep ONE number (two only as an A-vs-B contrast) and lead with the feeling or the scene.")
    if SETUP.match(hook):
        fails.append("Hook opens with a setup ('Say...', 'Did you know', 'Watch this'). Open on the feeling or the punchline.")
    twin = too_similar(hook, recent)
    if twin:
        fails.append(f"Hook is too close to a recent post ('{twin}'). Find a fresh angle and fresh words.")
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
        if spoken < 22:
            fails.append(f"Voice-over is {spoken} words; write 22-38 words (10-18 seconds).")
        if spoken > 42:
            fails.append(f"Voice-over is {spoken} words; cut to 22-38 words (10-18 seconds). Short beats long: viewers leave at ~2.5s.")
        nb = len(out.get("beats", []))
        if not 3 <= nb <= 4:
            fails.append(f"Use 3-4 beats (now {nb}): hook, the turn shown on screen, the payoff.")
        b0 = out.get("beats") or [{}]
        if len(_plain(b0[0].get("line")).split()) > 12:
            fails.append("Beat 1 must be the hook in one breath (12 spoken words max); move any setup out.")
        for b in out.get("beats", []):
            v = b.get("visual") or {}
            if v.get("type") in ("quiz", "reveal") and v.get("answer") not in (v.get("options") or []):
                fails.append("Quiz: the answer must be one of the options.")
                break
            if v.get("type") in ("receipt", "checklist") and not 2 <= len(v.get("items") or []) <= 6:
                fails.append("Receipt/checklist visuals need 2-6 items.")
                break
        beats = out.get("beats", [])
        mid = beats[1:-1]
        vis = [(b.get("visual") or {}).get("type") for b in mid if (b.get("visual") or {}).get("type") not in (None, "headline")]
        if len(vis) < max(1, len(mid)):
            fails.append(f"Only {len(vis)} of {len(mid)} middle beats SHOW something. Give every middle beat a `visual` "
                         "(receipt, quiz+reveal, versus, flip, count, checklist, bars, split, growth).")
        if len(mid) >= 2 and len(set(vis) - {"reveal"}) < 2 and "quiz" not in vis:
            fails.append("Use 2 different visual types in the middle beats, so the screen keeps changing.")
        for b in mid:
            v = b.get("visual") or {}
            if v.get("type") in ("bars", "split", "growth"):
                its = v.get("items") or v.get("points") or []
                if not 2 <= len(its) <= 5 or not all(isinstance(i, list) and len(i) >= 2 and NUM.search(str(i[1])) for i in its):
                    fails.append(f"{v['type']} visual needs 2-5 items like [\"label\", \"$1,200\"].")
                    break
        for b in beats[1:]:  # beat 1 is the hook (max 10 words, checked above)
            if len(_plain(b.get("text")).split()) > 8:
                fails.append("Every on-screen headline must be 8 words or fewer.")
                break
    if fmt == "carousel":
        tpl = [s.get("template") for s in out.get("slides", [])]
        if tpl and (tpl[0] != "cover" or tpl[-1] != "cta" or "table" not in tpl):
            fails.append("Carousel must be: cover first, a table ('screenshot this') before the end, cta last.")
        if sum(1 for s in out.get("slides", []) if s.get("math") or s.get("items") or s.get("number") or s.get("rows")) < 2:
            fails.append("At least two slides must carry the numbers visually (math, bars, big, split, table).")
        vis_t = [t for t in tpl if t in ("bars", "big", "split", "versus", "checklist", "table")]
        if len(vis_t) < 4:
            fails.append(f"Only {len(vis_t)} visual slides; use at least 4 of bars/big/split/versus/checklist/table.")
        if any(a == b == "step" for a, b in zip(tpl, tpl[1:])):
            fails.append("Two `step` slides in a row; turn one into a visual slide (bars, big, split, versus, checklist).")
        long = [i for i, s in enumerate(out.get("slides", []), 1) if len(_slide_text(s).split()) > 30]
        if long:
            fails.append(f"Slides {long} have more than 30 words; max 25 per slide.")
        if not 8 <= len(out.get("slides", [])) <= 10:
            fails.append(f"Use 8-10 slides (now {len(out.get('slides', []))}).")
    report = {"grade": g, "hook_words": words, "numbers": len(nums), "humanizer": hum.get("score"), "fails": fails}
    return (not fails), fails, report


THREADS_NEVER = [
    (re.compile(r"^\s*say\b", re.I | re.M), "Opens a line with 'Say...'. Open on the feeling or the punchline instead."),
    (re.compile(r"open your (bank|banking|card) app", re.I), "Step-by-step instruction ('Open your bank app'). Threads is a conversation: end on a stance."),
    (re.compile(r"send this to", re.I), "'Send this to...' CTA. On Threads end with a stance or a 3-word question."),
]


def threads_lint(text):
    """Deterministic checks for a Threads post. Returns a list of problems (empty = fine)."""
    t = text or ""
    fails = [msg for rx, msg in THREADS_NEVER if rx.search(t)]
    money = re.findall(r"\$\d[\d,]*(?:\.\d+)?", t)
    if len(money) > 2:
        fails.append(f"{len(money)} dollar amounts; keep one (two only as an A-vs-B contrast). No worked examples on Threads.")
    if len(t) > 300:
        fails.append(f"{len(t)} characters; keep it to 1-3 short lines (under 300, ideally 60-220).")
    if len([l for l in t.split("\n") if l.strip()]) > 4:
        fails.append("More than 4 lines; Threads posts here are 1-3 short lines.")
    first = next((l for l in t.split("\n") if l.strip()), "")
    if len(NUM.findall(first)) > 2:
        fails.append("First line is a calculation. Lead with the feeling or the belief-flip, then the number.")
    return fails
