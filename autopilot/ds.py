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
        else:
            v = ground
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


def reel_cover(hook, sub, ground, path):
    job = {"id": "reel-cover", "type": "reel", "items": [{"template": "reel_cover", "variant": ground, "hook": hook, "sub": sub or ""}],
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
    if step_label:
        d.text((x0, SAFE_TOP + 40), step_label, font=_f("hand", 52), fill=g["acc"])
    # headline (display, shrink to fit)
    hw = _runs(headline)
    if hw:
        f, lh = _fit_rich(d, hw, "disp", tw - 120, 560, 132, 72, 1.04)
        _draw_rich(d, hw, f, x0, SAFE_TOP + 120, tw - 120, lh, g, _money(ground))
    # live caption: 3-word chunk, current word lit
    if caption_words:
        fc = _f("bold", 76)
        cy = 1060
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
    reel_cover(post.get("cover_text") or beats[0].get("text", ""), post.get("cover_sub") or "", ground, cover)
    frames = [(cover, 0.0)]
    n = 0
    for bi, (b, tb) in enumerate(zip(beats, timing["beats"])):
        if bi == 0:
            continue  # the cover carries the hook beat
        words = tb["words"]
        label = b.get("label") or ("remember" if bi == len(beats) - 1 else f"step {bi}")
        for ci, chunk in enumerate(_chunks(words)):
            cw = [(i, words[i]["word"]) for i in chunk]
            for k, i in enumerate(chunk):
                start = tb["start"] if (ci == 0 and k == 0) else words[i]["start"]
                p = out / f"vf_{n:04d}.jpg"
                reel_frame(p, ground, page_label, label, b.get("text") or "", cw, i, min(1.0, start / total))
                frames.append((p, start))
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
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-i", str(wav),
           "-vf", f"scale={SW}:{SH},setsar=1,fps=30,format=yuv420p", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-shortest", "-movflags", "+faststart", str(video)]
    subprocess.run(cmd, check=True, cwd=str(out))
    for p, _ in frames[1:]:
        p.unlink()
    lst.unlink()
    return video.name, cover.name
