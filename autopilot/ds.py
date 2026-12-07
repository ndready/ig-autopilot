"""onepage.habits design system: every visual goes through the system's own renderer.

The kit in design/automation (brand.json, templates, copy bank) and design/fonts is a copy of the
OnePage.Habits design system artifact. Carousels, reel covers, stories and Threads images are rendered
by its Node + Playwright renderer (templates cover, step, table, cta, stat, hottake, reel_cover,
story_poll). Voiced reel frames are drawn in Python with the same colours, fonts, safe zones and
sparkle, so a reel looks like the rest of the feed.
"""
import json
import math
import os
import re
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .config import ROOT, log

KIT = ROOT / "design" / "automation"
BRAND = json.loads((KIT / "brand.json").read_text(encoding="utf-8"))
COPY = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (KIT / "copy").glob("*.json")}
FONTS = ROOT / "assets" / "fonts" / "ds"

C = {k: v["hex"] for k, v in BRAND["colors"].items()}
C["mist"] = BRAND["colors"]["mist"]["hex"]
# allowed pairs (README "Colour"): text / accent / highlight per ground
GROUNDS = {
    "cobalt": {"bg": C["cobalt"], "fg": C["paper"], "acc": C["lime"], "hl_bg": None, "hl_fg": C["lime"], "soft": (255, 255, 255, 184)},
    "lime": {"bg": C["lime"], "fg": C["ink"], "acc": C["cobalt"], "hl_bg": C["cobalt"], "hl_fg": C["paper"], "soft": (14, 14, 20, 178)},
    "paper": {"bg": C["paper"], "fg": C["ink"], "acc": C["cobalt"], "hl_bg": C["lime"], "hl_fg": C["ink"], "soft": (14, 14, 20, 158)},
    "ink": {"bg": C["ink"], "fg": C["paper"], "acc": C["lime"], "hl_bg": None, "hl_fg": C["lime"], "soft": (255, 255, 255, 168)},
}
# grid rhythm (README: ratio cobalt 35 / paper 35 / lime 15 / ink 15, never the same ground twice in a row).
# A 6-post cycle that also wraps cleanly: cobalt, paper, lime, cobalt, paper, ink.
RHYTHM = ["cobalt", "paper", "lime", "cobalt", "paper", "ink"]
DISCLAIMER = COPY["disclaimers"]["short"]


# ------------------------------------------------------------------ renderer bridge
def render_job(job, out_dir):
    """Render a design-system job with the kit's renderer. Returns JPEG paths (Instagram wants JPEG)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        jp = Path(tmp) / "job.json"
        jp.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
        png_dir = Path(tmp) / "png"
        r = subprocess.run(["node", str(KIT / "templates" / "render.mjs"), str(jp), str(png_dir)],
                           capture_output=True, text=True, timeout=300)
        rep = {}
        try:
            rep = json.loads((png_dir / "report.json").read_text())
        except Exception:
            pass
        if r.returncode not in (0, 2) or not rep.get("rendered"):
            raise RuntimeError(f"design renderer failed: {r.stderr[-600:] or r.stdout[-600:]}")
        errs = [l for l in rep.get("lint", []) if l.get("level") == "error"]
        if errs:
            log(f"ds: lint errors in {job.get('id')}: {errs}")
        out = []
        for i, f in enumerate(rep["rendered"], 1):
            im = Image.open(png_dir / f["file"]).convert("RGB")
            p = out_dir / f"{job.get('prefix', 'slide')}_{i:02d}.jpg"
            im.save(p, "JPEG", quality=93)
            out.append(p)
        return out, rep.get("lint", [])


def ground_for(n, prev=None):
    """Ground for the n-th post on the grid (1-based), never the same as the previous post's."""
    g = RHYTHM[(n - 1) % len(RHYTHM)]
    return RHYTHM[n % len(RHYTHM)] if g == prev else g


def ground_after(prev):
    """A ground different from `prev` (used for stories next to a post)."""
    return next(g for g in ("paper", "cobalt", "lime", "ink") if g != prev)


def _variants_for_carousel(items, ground):
    """Cover takes the post's ground; inner slides follow the system's paper notebook look."""
    steps = [i for i, it in enumerate(items) if it.get("template") == "step"]
    out = []
    for i, it in enumerate(items):
        t = it.get("template")
        if t == "cover":
            v = ground
        elif t == "step":
            k = steps.index(i)
            v = "ink" if (len(steps) >= 4 and k == len(steps) - 1) else ("paper" if k % 2 == 0 else "mist")
        elif t == "table":
            v = "paper" if ground != "paper" else "cobalt"
        elif t == "cta":
            v = "cobalt" if ground != "cobalt" else "lime"
        elif t == "stat":
            v = "ink" if ground != "ink" else "cobalt"
        elif t in ("bars", "big", "checklist", "versus", "split"):
            prev = out[-1]["variant"] if out else ground
            v = next(g for g in ("cobalt", "lime", "ink", "paper") if g != prev and not (g == "lime" and t == "versus"))
        else:
            v = ground
        prev = out[-1]["variant"] if out else None
        if v == prev and t != "cover":  # colour changes on every swipe
            allowed = BRAND["templates"].get(t, {}).get("variants", []) or ["paper", "cobalt", "lime", "ink"]
            v = next((g for g in ("paper", "cobalt", "ink", "lime", "mist") if g in allowed and g != prev), v)
        out.append({**it, "variant": it.get("variant") if it.get("variant") in BRAND["templates"].get(t, {}).get("variants", []) and it.get("lock") else v})
    return out


def normalize_slides(slides):
    """Make every slide a valid design-system item (template inferred when missing or unknown)."""
    out = []
    n = len(slides)
    for i, x in enumerate(slides):
        it = dict(x)
        t = it.get("template") or it.get("layout") or it.get("kind")
        if t not in BRAND["templates"]:
            t = "cover" if i == 0 else "cta" if i == n - 1 else "table" if it.get("rows") else "step"
        it["template"] = t
        if t == "cover" and not it.get("hook"):
            it["hook"] = it.get("title", "")
        if t == "step" and not it.get("title"):
            it["title"] = it.get("hook") or it.get("label") or ""
        if t == "step" and it.get("lines") and not it.get("math"):
            it["math"] = it["lines"]
        if t == "table" and not it.get("rows"):
            it["template"] = "step"
        for k in ("layout", "kind", "n"):
            it.pop(k, None)
        out.append(it)
    return out


def carousel(post, out_dir, page_label):
    post["slides"] = normalize_slides(post["slides"])
    items = [dict(x) for x in post["slides"]]
    for it in items:
        it.pop("variant", None)
    items = _variants_for_carousel(items, post.get("ground", "cobalt"))
    if not any(re.search(r"example|not advice", json.dumps(it), re.I) for it in items):
        items[-1]["body"] = ((items[-1].get("body") or "") + " " + DISCLAIMER).strip()
    job = {"id": post.get("id", "carousel"), "type": "carousel", "channel": "instagram", "pillar": post.get("pillar"),
           "defaults": {"page": page_label}, "items": items, "prefix": "slide"}
    files, lint = render_job(job, out_dir)
    return [f.name for f in files], lint


def reel_cover(hook, sub, ground, path, kicker=""):
    job = {"id": "reel-cover", "type": "reel", "items": [{"template": "reel_cover", "variant": ground, "hook": hook, "sub": sub or "",
                                                          "kicker": kicker or ""}],
           "prefix": "cover"}
    with tempfile.TemporaryDirectory() as tmp:
        files, _ = render_job(job, tmp)
        Image.open(files[0]).save(path, "JPEG", quality=93)
    return path


def story(hook, ground, path, kind="reel"):
    sub = "new reel on the page ↓" if kind == "reel" else "new page on the feed ↓"
    return reel_cover(hook, sub, ground, path)


def hottake(text, tag, ground, path):
    job = {"id": "hottake", "type": "single", "items": [{"template": "hottake", "variant": ground, "text": text, "tag": tag}],
           "prefix": "hottake"}
    with tempfile.TemporaryDirectory() as tmp:
        files, _ = render_job(job, tmp)
        Image.open(files[0]).save(path, "JPEG", quality=93)
    return path


# ------------------------------------------------------------------ voiced reel frames (PIL, same system)
SW, SH = 1080, 1920
PAD = 96
SAFE_TOP, SAFE_BOTTOM = 260, 1500


def _f(kind, size):
    name = {"disp": "Rubik-Italic-900.ttf", "bold": "Rubik-Regular-700.ttf", "text": "Rubik-Regular-500.ttf",
            "hand": "PatrickHand.ttf"}[kind]
    return ImageFont.truetype(str(FONTS / name), size)


def plain(s):
    """Strip brand markup for speech and measuring."""
    return re.sub(r"\[([+-])([^\]]+)\]", r"\1\2", str(s or "")).replace("==", "").replace("**", "").replace("\\n", " ")


def _sparkle(d, cx, cy, r, color):
    pts = []
    for k in range(8):
        a = math.pi / 4 * k - math.pi / 2
        rr = r if k % 2 == 0 else r * 0.28
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    d.polygon(pts, fill=color)


def _runs(s):
    """Split markup into runs: (text, style) where style in plain|hl|in|out|bold."""
    out = []
    for m in re.finditer(r"==(.+?)==|\[\+([^\]]+)\]|\[-([^\]]+)\]|\*\*(.+?)\*\*|([^=\[*]+|[=\[*])", str(s or "")):
        if m.group(1):
            out.append((m.group(1), "hl"))
        elif m.group(2):
            out.append(("+" + m.group(2), "in"))
        elif m.group(3):
            out.append(("−" + m.group(3), "out"))
        elif m.group(4):
            out.append((m.group(4), "bold"))
        else:
            out.append((m.group(5), "plain"))
    words = []
    for text, st in out:
        for w in re.split(r"(\s+)", text.replace("\\n", " ")):
            if w and not w.isspace():
                if words and re.fullmatch(r"[.,!?;:)]+", w):
                    words[-1] = (words[-1][0] + w, words[-1][1])  # keep punctuation on its word
                else:
                    words.append((w, st))
    return words


def _draw_rich(d, words, font, x, y, maxw, lh, g, money):
    """Word-wrap styled words; returns bottom y."""
    line, lines = [], []
    space = d.textlength(" ", font=font)
    width = 0
    for w, st in words:
        ww = d.textlength(w, font=font)
        if line and width + space + ww > maxw:
            lines.append(line)
            line, width = [], 0
        line.append((w, st, ww))
        width += (space if len(line) > 1 else 0) + ww
    if line:
        lines.append(line)
    for ln in lines:
        cx = x
        for w, st, ww in ln:
            col = g["fg"]
            if st == "hl":
                if g["hl_bg"]:
                    d.rectangle([cx - 6, y + font.size * 0.08, cx + ww + 6, y + font.size * 1.0], fill=g["hl_bg"])
                    col = g["hl_fg"]
                else:
                    col = g["hl_fg"]
            elif st == "in":
                col = money["in"]
            elif st == "out":
                col = money["out"]
            d.text((cx, y), w, font=font, fill=col)
            cx += ww + space
        y += lh
    return y, len(lines)


def _money(ground):
    return {"cobalt": {"in": "#7CF2B8", "out": "#FFB0A6"}, "ink": {"in": "#7CF2B8", "out": "#FF8A7E"},
            "lime": {"in": "#0B7A47", "out": "#C42A1C"}, "paper": {"in": "#0B7F4A", "out": C["money_out"]}}[ground]


def _fit_rich(d, words, kind, maxw, maxh, hi, lo, lh_k):
    for sz in range(hi, lo - 1, -4):
        f = _f(kind, sz)
        tmp = Image.new("RGB", (10, 10))
        y, n = _draw_rich(ImageDraw.Draw(tmp), words, f, 0, 0, maxw, int(sz * lh_k), GROUNDS["paper"], _money("paper"))
        if y <= maxh:
            return f, int(sz * lh_k)
    f = _f(kind, lo)
    return f, int(lo * lh_k)


def reel_frame(path, ground, page_label, step_label, headline, caption_words, active, progress):
    """One frame of a voiced reel: notebook page label, display headline, live caption with the spoken word lit."""
    g = GROUNDS[ground]
    im = Image.new("RGB", (SW, SH), g["bg"])
    d = ImageDraw.Draw(im, "RGBA")
    # ruled paper on light grounds, like the feed
    if ground == "paper":
        for yy in range(SAFE_TOP - 40, SH, 64):
            d.line([0, yy, SW, yy], fill=(35, 64, 255, 30), width=2)
        d.line([150, 0, 150, SH], fill=(255, 77, 61, 70), width=3)
    x0 = PAD + (72 if ground == "paper" else 0)
    tw = SW - x0 - PAD
    # sparkles in empty space (one large, one small)
    _sparkle(d, SW - 150, SAFE_TOP + 4, 50, g["acc"])
    _sparkle(d, SW - 230, SAFE_BOTTOM - 150, 20, g["acc"])
    # page label + counter (hand)
    d.text((x0, SAFE_TOP - 40), page_label, font=_f("hand", 46), fill=g["acc"])
    if step_label and step_label.lower().strip() not in plain(headline).lower():
        d.text((x0, SAFE_TOP + 40), step_label, font=_f("hand", 52), fill=g["acc"])
    # headline (display, shrink to fit; fills the page instead of leaving it empty)
    hw = _runs(headline)
    yend = SAFE_TOP + 120
    if hw:
        f, lh = _fit_rich(d, hw, "disp", tw - 60, 640, 168, 76, 1.02)
        yend, _ = _draw_rich(d, hw, f, x0, SAFE_TOP + 120, tw - 60, lh, g, _money(ground))
    # live caption: 3-word chunk, current word lit
    if caption_words:
        fc = _f("bold", 76)
        cy = min(1250, max(1060, yend + 70))
        words = []
        for k, w in caption_words:
            words.append((plain(w), "hl" if k == active else "plain"))
        _draw_rich(d, words, fc, x0, cy, tw, 96, g, _money(ground))
    # progress + handle (inside the safe zone)
    d.rectangle([x0, SAFE_BOTTOM - 70, SW - PAD, SAFE_BOTTOM - 64], fill=g["soft"])
    d.rectangle([x0, SAFE_BOTTOM - 70, x0 + int((SW - PAD - x0) * max(0, min(1, progress))), SAFE_BOTTOM - 64], fill=g["acc"])
    fh = _f("text", 30)
    d.text((x0, SAFE_BOTTOM - 30), "@onepage", font=fh, fill=g["soft"])
    sx = x0 + d.textlength("@onepage", font=fh) + 18
    _sparkle(d, sx, SAFE_BOTTOM - 14, 14, g["acc"])
    d.text((sx + 18, SAFE_BOTTOM - 30), "habits", font=fh, fill=g["soft"])
    im.save(path, "JPEG", quality=90)
    return path


def caption(post_caption, cta, hashtags_used=None):
    """IG caption per captions.json: hook, 1-2 lines, one CTA, disclaimer, 3-5 niche hashtags (rotated)."""
    pool = COPY["captions"]["hashtags"]["pool"]
    body = re.sub(r"\n*(Numbers are examples, not advice\.?|Examples, not advice\.?)\s*", "\n", post_caption or "").strip()
    body = re.sub(r"(\s#\w+)+\s*$", "", body).strip()
    if cta and cta.lower()[:20] not in body.lower():
        body += "\n" + cta
    last = set(hashtags_used or [])
    tags = [t for t in pool if t not in last][:4] or pool[:4]
    return f"{body}\n{DISCLAIMER}\n{' '.join(tags)}", tags


def reel_voiced(post, out_dir, timing, wav, ground, page_label):
    """Voiced reel in the design system. Beat 1 is the reel_cover (the hook holds still, same as the
    thumbnail); later beats are notebook frames with the spoken word lit. Returns (video, cover)."""
    import shutil
    from .render import _chunks
    out = Path(out_dir)
    beats = post["beats"]
    total = timing["duration"]
    cover = out / "cover.jpg"
    reel_cover(post.get("cover_text") or beats[0].get("text", ""), post.get("cover_sub") or "", ground, cover,
               kicker=post.get("series") or "")
    frames = [(cover, 0.0)]
    # the hook beat must not be a frozen frame (viewers leave at ~2.7s): slow punch-in on the cover until beat 2
    hook_end = timing["beats"][1]["start"] if len(timing.get("beats") or []) > 1 else total
    try:
        im = Image.open(cover).convert("RGB")
        W, H = im.size
        steps = max(1, min(45, int(hook_end / 0.08)))
        for k in range(1, steps):
            sc = 1 + 0.07 * _ease(k / steps)
            cw, ch = int(W / sc), int(H / sc)
            x0, y0 = (W - cw) // 2, (H - ch) // 2
            hp = out / f"hz_{k:03d}.jpg"
            im.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.LANCZOS).save(hp, "JPEG", quality=90)
            frames.append((hp, round(k * hook_end / steps, 3)))
    except Exception as e:  # never block a reel over motion
        print(f"[ds] hook punch-in skipped: {e}")
    # colour cut on every beat: each beat gets its own ground, never the same as the one before
    seq, prev = [], ground
    for k in range(len(beats)):
        g_k = ground if k == 0 else BEAT_RHYTHM[(BEAT_RHYTHM.index(prev) + 1) % len(BEAT_RHYTHM)]
        seq.append(g_k)
        prev = g_k
    n = 0
    for bi, (b, tb) in enumerate(zip(beats, timing["beats"])):
        if bi == 0:
            continue  # the cover carries the hook beat
        words = tb["words"]
        label = b.get("label") or ("remember" if bi == len(beats) - 1 else f"step {bi}")
        t0, t1 = tb["start"], tb["end"]
        kind = (b.get("visual") or {}).get("type", "headline")
        n_items = len((b.get("visual") or {}).get("items") or [])
        # timeline of changes: every spoken word, plus the visual's own motion
        events = {round(w["start"], 3) for w in words} | {round(t0, 3)}
        if kind == "count":
            events |= {round(t0 + k * 0.1, 3) for k in range(7)}
        if kind == "quiz":
            events |= {round(t0 + k, 3) for k in range(1, 3)}
        if kind == "flip":
            events.add(round(t0 + float((b.get("visual") or {}).get("flip_at", 1.6)), 3))
        if kind in ("receipt", "checklist") and n_items:
            span = (t1 - t0) * 0.7
            events |= {round(t0 + span * k / n_items, 3) for k in range(n_items)}
        chunks = _chunks(words)
        for ev in sorted(e for e in events if t0 <= e < t1):
            wi = max([i for i, w in enumerate(words) if w["start"] <= ev] or [0])
            ch = next((c for c in chunks if wi in c), chunks[0] if chunks else [])
            cw = [(i, words[i]["word"]) for i in ch]
            shown = None
            if kind in ("receipt", "checklist") and n_items:
                shown = 1 + int((ev - t0) / max(0.01, (t1 - t0) * 0.7 / n_items))
            p = out / f"vf_{n:04d}.jpg"
            visual_frame(p, seq[bi], page_label, label, b, cw, wi, min(1.0, ev / total), ev - t0, shown)
            frames.append((p, ev))
            n += 1
    lst = out / "frames.txt"
    rows = []
    for j, (p, s) in enumerate(frames):
        e = frames[j + 1][1] if j + 1 < len(frames) else total
        rows.append(f"file '{p.name}'\nduration {max(0.04, e - s):.3f}")
    rows.append(f"file '{frames[-1][0].name}'")
    lst.write_text("\n".join(rows) + "\n")
    video = out / "reel.mp4"
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg not found")
    try:  # soft pop on every beat cut, mixed under the voice
        wav = _with_pops(Path(wav), [tb["start"] for tb in timing["beats"][1:]], out / "mix.wav")
    except Exception as e:  # never block a reel over sound effects
        print(f"[ds] pops skipped: {e}")
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-i", str(wav),
           "-vf", f"scale={SW}:{SH},setsar=1,fps=30,format=yuv420p", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-shortest", "-movflags", "+faststart", str(video)]
    subprocess.run(cmd, check=True, cwd=str(out))
    for p, _ in frames[1:]:
        p.unlink()
    lst.unlink()
    (out / "mix.wav").unlink(missing_ok=True)
    return video.name, cover.name


# ------------------------------------------------------------------ format library: per-beat visuals
# Each reel beat may carry a `visual` that matches what the beat says. All drawn in the design system.
#   headline (default) | receipt | quiz | reveal | versus | flip | count | checklist
BEAT_RHYTHM = ("cobalt", "paper", "lime", "ink")


def _with_pops(wav, times, out_path):
    """Mix a short soft 'pop' under the voice at each time (seconds). Returns the new wav path."""
    import wave
    import numpy as np
    with wave.open(str(wav)) as w:
        sr, ch, sw, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        raw = w.readframes(n)
    if sw != 2:
        return wav
    a = np.frombuffer(raw, dtype=np.int16).astype(np.float32).reshape(-1, ch)
    t = np.arange(int(sr * 0.09)) / sr
    pop = (np.sin(2 * np.pi * (520 + 900 * np.exp(-t * 60)) * t) * np.exp(-t * 45)) * 0.16 * 32767
    for s0 in times:
        i = int(s0 * sr)
        if 0 <= i < len(a):
            j = min(len(a), i + len(pop))
            a[i:j] += pop[: j - i, None]
    a = np.clip(a, -32768, 32767).astype(np.int16)
    with wave.open(str(out_path), "wb") as w:
        w.setnchannels(ch); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(a.tobytes())
    return out_path


def _num(s):
    m = re.search(r"-?[\d,]+(\.\d+)?", plain(str(s)))
    return float(m.group(0).replace(",", "")) if m else 0.0


def _count_text(target, frac):
    """target like '$1,825' shown at frac (0-1) of its value, keeping the prefix/suffix."""
    target = plain(str(target))
    m = re.search(r"-?[\d,]+(\.\d+)?", target)
    if not m:
        return target
    cur = float(m.group(0).replace(",", "")) * frac
    fmt = f"{cur:,.0f}" if "." not in m.group(0) else f"{cur:,.2f}"
    return target[:m.start()] + fmt + target[m.end():]


VISUALS = ("headline", "receipt", "quiz", "reveal", "versus", "flip", "count", "checklist", "bars", "split", "growth")


def _base(ground, page_label, step_label):
    g = GROUNDS[ground]
    im = Image.new("RGB", (SW, SH), g["bg"])
    d = ImageDraw.Draw(im, "RGBA")
    if ground == "paper":
        for yy in range(SAFE_TOP - 40, SH, 64):
            d.line([0, yy, SW, yy], fill=(35, 64, 255, 30), width=2)
        d.line([150, 0, 150, SH], fill=(255, 77, 61, 70), width=3)
    x0 = PAD + (72 if ground == "paper" else 0)
    d.text((x0, SAFE_TOP - 40), page_label, font=_f("hand", 46), fill=g["acc"])
    if step_label:
        d.text((x0, SAFE_TOP + 40), step_label, font=_f("hand", 52), fill=g["acc"])
    return im, d, g, x0


def _finish(im, d, g, x0, ground, caption_words, active, progress, path, caption_y=1300):
    if caption_words:
        words = [(plain(w), "hl" if k == active else "plain") for k, w in caption_words]
        _draw_rich(d, words, _f("bold", 64), x0, caption_y, SW - x0 - PAD, 80, g, _money(ground))
    d.rectangle([x0, SAFE_BOTTOM - 70, SW - PAD, SAFE_BOTTOM - 64], fill=g["soft"])
    d.rectangle([x0, SAFE_BOTTOM - 70, x0 + int((SW - PAD - x0) * max(0, min(1, progress))), SAFE_BOTTOM - 64], fill=g["acc"])
    fh = _f("text", 30)
    d.text((x0, SAFE_BOTTOM - 30), "@onepage", font=fh, fill=g["soft"])
    sx = x0 + d.textlength("@onepage", font=fh) + 18
    _sparkle(d, sx, SAFE_BOTTOM - 14, 14, g["acc"])
    d.text((sx + 18, SAFE_BOTTOM - 30), "habits", font=fh, fill=g["soft"])
    im.save(path, "JPEG", quality=90)
    return path


def _money_text(v):
    s = str(v)
    return s if s.startswith("[") else s


def _ease(t):  # cubic-out (design system count-up)
    return 1 - (1 - max(0.0, min(1.0, t))) ** 3


def visual_frame(path, ground, page_label, step_label, beat, caption_words, active, progress, t_in_beat=9.0, n_shown=None):
    """Draw one frame for a beat's visual. t_in_beat: seconds since the beat started (motion);
    n_shown: how many list items are visible (receipt/checklist build line by line)."""
    v = beat.get("visual") or {}
    kind = v.get("type") or "headline"
    if kind == "headline" or kind not in VISUALS:
        return reel_frame(path, ground, page_label, step_label, beat.get("text") or "", caption_words, active, progress)
    im, d, g, x0 = _base(ground, page_label, step_label)
    tw = SW - x0 - PAD
    mon = _money(ground)
    top = SAFE_TOP + 130
    if kind in ("receipt", "checklist"):
        items = v.get("items") or []
        shown = len(items) if n_shown is None else max(1, min(len(items), n_shown))
        title = v.get("title") or beat.get("text") or ""
        f, lh = _fit_rich(d, _runs(title), "disp", tw, 230, 96, 60, 1.04)
        y, _ = _draw_rich(d, _runs(title), f, x0, top, tw, lh, g, mon)
        # paper receipt card (always white, ink text) for receipts; panel for checklists
        card_bg = C["paper"] if kind == "receipt" else ((255, 255, 255, 26) if ground in ("cobalt", "ink") else C["mist"])
        cy0 = y + 30
        rows_h = 86 * len(items) + (120 if (kind == "receipt" and v.get("total")) else 0) + 60
        d.rounded_rectangle([x0 - 10, cy0, SW - PAD + 10, cy0 + rows_h], 28, fill=card_bg)
        ink = C["ink"] if kind == "receipt" or ground in ("paper", "lime") else C["paper"]
        fh = _f("hand", 58)
        yy = cy0 + 30
        for k, it in enumerate(items[:shown]):
            label, val = (it + [""])[:2] if isinstance(it, list) else (str(it), "")
            if kind == "checklist":
                d.rounded_rectangle([x0 + 20, yy + 8, x0 + 70, yy + 58], 10, outline=g["acc"] if kind != "receipt" else C["cobalt"], width=6)
                d.line([x0 + 32, yy + 34, x0 + 44, yy + 47, x0 + 62, yy + 20], fill=g["acc"], width=7)
                _draw_rich(d, _runs(label), fh, x0 + 96, yy, tw - 110, 70, {**g, "fg": ink}, mon)
            else:
                d.text((x0 + 30, yy), plain(label)[:28], font=fh, fill=ink)
                vw = [(w, st) for w, st in _runs(val)]
                if vw:
                    txt = " ".join(w for w, _ in vw)
                    col = mon["in"] if vw[0][1] == "in" else mon["out"] if vw[0][1] == "out" else ink
                    if kind == "receipt":
                        col = "#0B7F4A" if vw[0][1] == "in" else C["money_out"] if vw[0][1] == "out" else ink
                    d.text((SW - PAD - 20 - d.textlength(txt, font=fh), yy), txt, font=fh, fill=col)
                if len(it) > 2 and it[2] == "cut":
                    d.line([x0 + 24, yy + 36, SW - PAD - 14, yy + 36], fill=C["money_out"], width=6)
            yy += 86
        if kind == "receipt" and v.get("total") and shown >= len(items):
            d.line([x0 + 24, yy + 10, SW - PAD - 14, yy + 10], fill=C["ink"], width=5)
            d.line([x0 + 24, yy + 20, SW - PAD - 14, yy + 20], fill=C["ink"], width=5)
            lab, val = (v["total"] + [""])[:2]
            fb = _f("disp", 66)
            d.text((x0 + 30, yy + 34), plain(lab), font=fb, fill=C["ink"])
            txt = plain(val)
            d.text((SW - PAD - 20 - d.textlength(txt, font=fb), yy + 34), txt, font=fb,
                   fill="#0B7F4A" if str(val).startswith("[+") else C["money_out"] if str(val).startswith("[-") else C["cobalt"])
        return _finish(im, d, g, x0, ground, caption_words, active, progress, path, caption_y=max(1300, cy0 + rows_h + 40))
    if kind in ("quiz", "reveal"):
        q = v.get("question") or beat.get("text") or ""
        f, lh = _fit_rich(d, _runs(q), "disp", tw - 100, 420, 112, 64, 1.04)
        y, _ = _draw_rich(d, _runs(q), f, x0, top, tw - 100, lh, g, mon)
        opts = v.get("options") or []
        ans = v.get("answer")
        fo = _f("bold", 52)
        y += 40
        for k, o in enumerate(opts[:3]):
            hit = kind == "reveal" and str(o) == str(ans)
            bg = (C["lime"] if ground != "lime" else C["cobalt"]) if hit else (C["mist"] if ground == "paper" else C["paper"])
            fg = C["ink"] if not (hit and ground == "lime") else C["paper"]
            d.rounded_rectangle([x0, y, SW - PAD, y + 110], 30, fill=bg)
            d.rounded_rectangle([x0, y + 104, SW - PAD, y + 114], 6, fill=(0, 0, 0, 46))
            d.text((x0 + 40, y + 24), f"{'ABC'[k]}  {plain(o)}"[:30], font=fo, fill=fg)
            if hit:
                _sparkle(d, SW - PAD - 60, y + 55, 30, C["cobalt"] if ground != "lime" else C["lime"])
            y += 140
        if kind == "quiz":
            # countdown ring: 3-2-1 over the beat (one motion per frame), top right in empty space
            secs = max(1, 3 - int(t_in_beat))
            cx, cy = SW - PAD - 80, SAFE_TOP + 40
            d.ellipse([cx - 80, cy - 80, cx + 80, cy + 80], outline=g["acc"], width=10)
            fc = _f("disp", 110)
            d.text((cx - d.textlength(str(secs), font=fc) / 2, cy - 70), str(secs), font=fc, fill=g["acc"])
        return _finish(im, d, g, x0, ground, caption_words, active, progress, path)
    if kind == "versus":
        L, R = v.get("left") or {}, v.get("right") or {}
        mid = SW // 2
        y0, y1 = top - 10, 1180
        d.rounded_rectangle([x0 - 10, y0, mid - 14, y1], 30, fill=C["cobalt"] if ground != "cobalt" else C["ink"])
        d.rounded_rectangle([mid + 14, y0, SW - PAD + 10, y1], 30, fill=C["lime"] if ground != "lime" else C["paper"])
        for side, (bx0, bx1), fg, acc in ((L, (x0 + 20, mid - 40), C["paper"], C["lime"]), (R, (mid + 40, SW - PAD - 10), C["ink"], C["cobalt"])):
            d.text((bx0, y0 + 150), plain(side.get("label", ""))[:16], font=_f("hand", 54), fill=acc)
            val = plain(side.get("value", ""))
            fv = _f("disp", 120)
            while fv.size > 56 and d.textlength(val, font=fv) > bx1 - bx0:
                fv = _f("disp", fv.size - 6)
            d.text((bx0, y0 + 240), val, font=fv, fill=fg)
            fn = _f("text", 40)
            line, yy = "", y0 + 420
            for w in plain(side.get("note", "")).split():
                if d.textlength((line + " " + w).strip(), font=fn) > bx1 - bx0:
                    d.text((bx0, yy), line, font=fn, fill=fg)
                    yy, line = yy + 52, w
                else:
                    line = (line + " " + w).strip()
            if line:
                d.text((bx0, yy), line, font=fn, fill=fg)
        fvs = _f("disp", 72)
        vy = y0 + 70
        d.ellipse([mid - 64, vy - 64, mid + 64, vy + 64], fill=g["bg"])
        d.text((mid - d.textlength("vs", font=fvs) / 2, vy - 46), "vs", font=fvs, fill=g["acc"])
        return _finish(im, d, g, x0, ground, caption_words, active, progress, path)
    if kind == "flip":
        myth, fact = v.get("myth", ""), v.get("fact", "")
        show_fact = t_in_beat >= float(v.get("flip_at", 1.6))
        d.text((x0, top), "myth", font=_f("hand", 60), fill=g["acc"])
        fm = _f("disp", 84)
        y, _ = _draw_rich(d, _runs(myth), fm, x0, top + 80, tw, 92, {**g, "fg": g["soft"] if show_fact else g["fg"]}, mon)
        if show_fact:
            d.line([x0, top + 80 + 46, x0 + tw * 0.92, y - 40], fill=C["money_out"], width=10)
            d.text((x0, y + 40), "math", font=_f("hand", 60), fill=g["acc"])
            ff, lh = _fit_rich(d, _runs(fact), "disp", tw, 420, 104, 60, 1.04)
            _draw_rich(d, _runs(fact), ff, x0, y + 120, tw, lh, g, mon)
        return _finish(im, d, g, x0, ground, caption_words, active, progress, path)
    if kind == "count":
        target = plain(v.get("number", ""))
        m = re.search(r"-?[\d,]+(\.\d+)?", target)
        shown = target
        if m:
            num = float(m.group(0).replace(",", ""))
            cur = num * _ease(t_in_beat / 0.6)
            fmt = f"{cur:,.0f}" if "." not in m.group(0) else f"{cur:,.2f}"
            shown = target[:m.start()] + fmt + target[m.end():]
        fn = _f("disp", 260)
        while fn.size > 100 and d.textlength(shown, font=fn) > tw:
            fn = _f("disp", fn.size - 10)
        d.text((x0, top + 60), shown, font=fn, fill=g["acc"])
        lab = v.get("label") or beat.get("text") or ""
        fl, lh = _fit_rich(d, _runs(lab), "disp", tw, 300, 84, 52, 1.04)
        _draw_rich(d, _runs(lab), fl, x0, top + 60 + fn.size + 40, tw, lh, g, mon)
        _sparkle(d, SW - 150, SAFE_TOP + 4, 50, g["acc"])
        return _finish(im, d, g, x0, ground, caption_words, active, progress, path)
    if kind in ("bars", "split", "growth"):
        items = [it for it in (v.get("items") or v.get("points") or []) if isinstance(it, (list, tuple)) and len(it) >= 2][:5]
        title = v.get("title") or beat.get("text") or ""
        f, lh = _fit_rich(d, _runs(title), "disp", tw, 300, 104, 60, 1.04)
        y, _ = _draw_rich(d, _runs(title), f, x0, top, tw, lh, g, mon)
        y += 50
        grow = _ease(t_in_beat / 0.9)
        vals = [_num(it[1]) for it in items] or [1]
        vmax = max(vals) or 1
        palette = [g["acc"], g["fg"], C["cobalt"] if ground != "cobalt" else C["paper"], C["money_out"], g["soft"]]
        fl, fv = _f("hand", 54), _f("disp", 64)
        if kind == "bars":
            for k, it in enumerate(items):
                frac = max(0.0, min(1.0, grow * 1.6 - k * 0.3))
                d.text((x0, y), plain(it[0])[:26], font=fl, fill=g["fg"])
                bw = int((tw - 20) * (vals[k] / vmax) * frac)
                d.rounded_rectangle([x0, y + 74, x0 + max(24, bw), y + 174], 24, fill=palette[k % 3])
                txt = _count_text(it[1], frac)
                tx = x0 + max(24, bw) + 20
                if tx + d.textlength(txt, font=fv) > SW - PAD:
                    tx = x0 + 24
                    col = C["ink"] if palette[k % 3] in (C["lime"], C["paper"], C["mist"]) else C["paper"]
                else:
                    col = g["fg"]
                d.text((tx, y + 88), txt, font=fv, fill=col)
                y += 230
            return _finish(im, d, g, x0, ground, caption_words, active, progress, path, caption_y=max(1300, y + 20))
        if kind == "split":
            total = sum(vals) or 1
            bx, bh = x0, 170
            cols = {"cobalt": [C["lime"], C["paper"], "#FF8A7E", C["ink"]],
                    "paper": [C["cobalt"], C["lime"], C["money_out"], C["ink"]],
                    "lime": [C["cobalt"], C["ink"], C["money_out"], C["paper"]],
                    "ink": [C["lime"], C["cobalt"], "#FF8A7E", C["paper"]]}[ground]
            for k, it in enumerate(items):
                frac = max(0.0, min(1.0, grow * 1.6 - k * 0.3))
                w_k = int(tw * vals[k] / total * frac)
                if w_k > 4:
                    d.rounded_rectangle([bx, y, bx + w_k, y + bh], 18, fill=cols[k % len(cols)])
                bx += int(tw * vals[k] / total)
            y += bh + 60
            for k, it in enumerate(items):
                d.rounded_rectangle([x0, y + 14, x0 + 44, y + 58], 10, fill=cols[k % len(cols)])
                d.text((x0 + 70, y), plain(it[0])[:22], font=fl, fill=g["fg"])
                txt = plain(it[1])
                d.text((SW - PAD - d.textlength(txt, font=fv), y - 4), txt, font=fv, fill=g["fg"])
                y += 92
            return _finish(im, d, g, x0, ground, caption_words, active, progress, path, caption_y=max(1300, y + 20))
        # growth: columns rise one by one, the last value counts up big
        n_it = max(1, len(items))
        gap = 26
        cw_ = (tw - gap * (n_it - 1)) // n_it
        base_y = 1180
        hmax = base_y - y - 170
        for k, it in enumerate(items):
            frac = max(0.0, min(1.0, grow * 1.8 - k * 0.35))
            h = int(hmax * (vals[k] / vmax) * frac)
            cx0 = x0 + k * (cw_ + gap)
            d.rounded_rectangle([cx0, base_y - max(12, h), cx0 + cw_, base_y], 18,
                                fill=g["acc"] if k == n_it - 1 else {"lime": C["ink"], "paper": C["mist"]}.get(ground, (255, 255, 255, 70)))
            fx = _f("hand", 46)
            lab = plain(it[0])[:10]
            d.text((cx0 + (cw_ - d.textlength(lab, font=fx)) / 2, base_y + 14), lab, font=fx, fill=g["fg"])
            if frac > 0.05:
                vt = _count_text(it[1], frac)
                fvv = _f("disp", 50)
                while fvv.size > 30 and d.textlength(vt, font=fvv) > cw_ + gap:
                    fvv = _f("disp", fvv.size - 4)
                d.text((cx0 + (cw_ - d.textlength(vt, font=fvv)) / 2, base_y - max(12, h) - fvv.size - 14), vt, font=fvv, fill=g["fg"])
        return _finish(im, d, g, x0, ground, caption_words, active, progress, path, caption_y=1300)
    return reel_frame(path, ground, page_label, step_label, beat.get("text") or "", caption_words, active, progress)
