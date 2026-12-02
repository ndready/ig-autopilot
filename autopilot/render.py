"""Renders carousel slides (1080x1350), story cards and faceless text reels (1080x1920)."""
import shutil
import subprocess
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .config import FONTS

W, H = 1080, 1350
SW, SH = 1080, 1920
M = 96  # margin


def _font(name, size, weight):
    f = ImageFont.truetype(str(FONTS / f"{name}.ttf"), size)
    try:
        axes = f.get_variation_axes()
        vals = []
        for a in axes:
            n = a["name"].decode() if isinstance(a["name"], bytes) else a["name"]
            if n.lower().startswith("weight"):
                vals.append(weight)
            elif n.lower().startswith("optical"):
                vals.append(min(a["maximum"], max(a["minimum"], size / 2)))
            else:
                vals.append(a["default"])
        f.set_variation_by_axes(vals)
    except Exception:
        pass
    return f


def head(size):
    return _font("Fraunces", size, 650)


def body(size, weight=430):
    return _font("Inter", size, weight)


def _wrap(draw, text, font, width):
    lines = []
    for para in (text or "").split("\n"):
        words, cur = para.split(), ""
        for w in words:
            t = (cur + " " + w).strip()
            if draw.textlength(t, font=font) <= width:
                cur = t
            else:
                if cur:
                    lines.append(cur)
                cur = w
        lines.append(cur)
    return lines


def _fit(draw, text, maker, width, max_h, start, minimum, spacing=1.12):
    size = start
    while size >= minimum:
        f = maker(size)
        lines = _wrap(draw, text, f, width)
        h = int(len(lines) * size * spacing)
        if h <= max_h:
            return f, lines, size
        size -= 4
    f = maker(minimum)
    return f, _wrap(draw, text, f, width), minimum


def _text(draw, xy, lines, font, size, fill, spacing=1.12):
    x, y = xy
    for ln in lines:
        draw.text((x, y), ln, font=font, fill=fill)
        y += int(size * spacing)
    return y


def _footer(d, brand, handle, color, w, h, right=None):
    f = body(30, 520)
    d.text((M, h - M - 10), f"@{handle}", font=f, fill=color)
    if right:
        tw = d.textlength(right, font=f)
        d.text((w - M - tw, h - M - 10), right, font=f, fill=color)


def carousel(post, brand, handle, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    slides = post["slides"]
    files = []
    n = len(slides)
    for i, s in enumerate(slides, 1):
        kind = s.get("kind", "body")
        if s.get("layout") in ("cover", "cta"):
            kind = s["layout"]
        dark = kind in ("cover", "cta")
        bg, fg = (brand["ink"], brand["paper"]) if dark else (brand["paper"], brand["ink"])
        img = Image.new("RGB", (W, H), bg)
        d = ImageDraw.Draw(img)
        tw = W - 2 * M
        if kind == "cover":
            d.rectangle([M, M + 20, M + 120, M + 32], fill=brand["accent"])
            f, lines, sz = _fit(d, s["title"], head, tw, 700, 128, 64, 1.06)
            y = _text(d, (M, 300), lines, f, sz, fg, 1.06)
            if s.get("sub"):
                fb, lb, szb = _fit(d, s["sub"], lambda z: body(z, 450), tw, 220, 46, 32, 1.3)
                _text(d, (M, y + 50), lb, fb, szb, brand["soft"], 1.3)
            _footer(d, brand, handle, brand["soft"], W, H, "swipe  →")
        elif kind == "cta":
            f, lines, sz = _fit(d, s["title"], head, tw, 420, 96, 56, 1.08)
            y = _text(d, (M, 360), lines, f, sz, fg, 1.08)
            d.rectangle([M, y + 40, M + 120, y + 52], fill=brand["accent"])
            if s.get("body"):
                fb, lb, szb = _fit(d, s["body"], lambda z: body(z, 450), tw, 360, 44, 30, 1.35)
                _text(d, (M, y + 100), lb, fb, szb, brand["soft"], 1.35)
            _footer(d, brand, handle, brand["soft"], W, H, "save this")
        else:
            badge = f"{i - 1}/{n - 2}"
            fbad = body(34, 650)
            bw = d.textlength(badge, font=fbad) + 48
            d.rounded_rectangle([M, M, M + bw, M + 66], radius=33, fill=brand["accent"])
            d.text((M + 24, M + 13), badge, font=fbad, fill=brand["paper"])
            _layout(d, s, brand, fg, tw)
            # progress bar
            d.rectangle([M, H - M - 60, W - M, H - M - 56], fill=brand["soft"])
            d.rectangle([M, H - M - 60, M + int((W - 2 * M) * i / n), H - M - 56], fill=brand["accent"])
            _footer(d, brand, handle, brand["ink"], W, H)
        p = out / f"slide_{i:02d}.png"
        img.save(p, optimize=True)
        files.append(p.name)
    # carousel API wants JPEG-friendly images; PNG is accepted for image_url but JPEG is safest
    jpgs = []
    for fn in files:
        im = Image.open(out / fn).convert("RGB")
        jp = fn.replace(".png", ".jpg")
        im.save(out / jp, quality=92)
        jpgs.append(jp)
        (out / fn).unlink()
    return jpgs


def _num(v):
    m = re.search(r"-?\d[\d,]*\.?\d*", str(v))
    return float(m.group(0).replace(",", "")) if m else 0.0


def _layout(d, s, brand, fg, tw):
    """Body slide layouts from the creative-design skill: text, big_number, compare, steps, checklist, math."""
    lay = s.get("layout") or "text"
    top, bottom = M + 120, H - M - 120
    title = s.get("title", "")
    if lay == "big_number" and s.get("number"):
        f, lines, sz = _fit(d, str(s["number"]), lambda z: head(z), tw, 360, 260, 120, 1.0)
        y = top + 80
        if title:
            ft, lt, szt = _fit(d, title, lambda z: body(z, 600), tw, 160, 48, 34, 1.25)
            y = _text(d, (M, top + 40), lt, ft, szt, fg, 1.25) + 40
        y = _text(d, (M, y), lines, f, sz, brand["accent"], 1.0)
        if s.get("label"):
            fl, ll, szl = _fit(d, s["label"], lambda z: body(z, 600), tw, 200, 56, 36, 1.25)
            y = _text(d, (M, y + 30), ll, fl, szl, fg, 1.25)
        if s.get("body"):
            fb, lb, szb = _fit(d, s["body"], lambda z: body(z, 430), tw, 260, 42, 30, 1.4)
            _text(d, (M, y + 40), lb, fb, szb, fg, 1.4)
        return
    if lay == "compare" and s.get("bars"):
        bars = s["bars"][:3]
        y = top + 20
        if title:
            f, lines, sz = _fit(d, title, head, tw, 300, 84, 48, 1.08)
            y = _text(d, (M, y), lines, f, sz, fg, 1.08) + 60
        mx = max(_num(b.get("value")) for b in bars) or 1
        bh = min(150, (bottom - y - 40) // len(bars) - 70)
        fv = head(min(84, bh))
        vw = max(d.textlength(str(b.get("value")), font=fv) for b in bars) + 30
        for k, b in enumerate(bars):
            fl = body(40, 600)
            d.text((M, y), str(b.get("label", ""))[:40], font=fl, fill=fg)
            y += 58
            wbar = max(40, int((tw - vw) * _num(b.get("value")) / mx))
            col = brand["accent"] if _num(b.get("value")) == mx else brand["soft"]
            d.rounded_rectangle([M, y, M + wbar, y + bh], radius=18, fill=col)
            d.text((M + wbar + 24, y + (bh - min(84, bh)) // 2 - 6), str(b.get("value")), font=fv, fill=fg)
            y += bh + 44
        return
    if lay in ("steps", "checklist") and s.get("items"):
        items = [str(x) for x in s["items"]][:5]
        y = top + 20
        if title:
            f, lines, sz = _fit(d, title, head, tw, 300, 84, 48, 1.08)
            y = _text(d, (M, y), lines, f, sz, fg, 1.08) + 56
        room = min(190, (bottom - y) // len(items))
        fi = body(min(48, max(34, room // 3)), 500)
        for k, it in enumerate(items, 1):
            cy = y + 6
            if lay == "steps":
                d.ellipse([M, cy, M + 64, cy + 64], fill=brand["accent"])
                fn_ = body(34, 700)
                tx = str(k)
                d.text((M + 32 - d.textlength(tx, font=fn_) / 2, cy + 12), tx, font=fn_, fill=brand["paper"])
            else:
                d.rounded_rectangle([M, cy, M + 60, cy + 60], radius=12, outline=brand["accent"], width=6)
                d.line([M + 14, cy + 32, M + 26, cy + 44, M + 48, cy + 16], fill=brand["accent"], width=7)
            lines = _wrap(d, it, fi, tw - 100)
            _text(d, (M + 96, cy + 4), lines[:2], fi, fi.size, fg, 1.25)
            y += room
        return
    if lay == "math" and s.get("lines"):
        rows = [str(x) for x in s["lines"]][:5]
        y = top + 20
        if title:
            f, lines, sz = _fit(d, title, head, tw, 300, 84, 48, 1.08)
            y = _text(d, (M, y), lines, f, sz, fg, 1.08) + 70
        sz_ = min(96, (bottom - y) // (len(rows) + 1))
        while sz_ > 40 and max(d.textlength(r, font=head(sz_)) for r in rows) > tw:
            sz_ -= 4
        fr = head(sz_)
        for k, r in enumerate(rows):
            last = k == len(rows) - 1
            if last:
                y += 18
                d.rectangle([M, y - 10, W - M, y - 4], fill=fg)
                y += 22
            d.text((M, y), r, font=fr, fill=brand["accent"] if last else fg)
            y += int(fr.size * 1.3)
        return
    # text (default)
    f, lines, sz = _fit(d, title, head, tw, 420, 104, 54, 1.08)
    th = int(len(lines) * sz * 1.08)
    lb = None
    bh = 0
    if s.get("body"):
        fb, lb, szb = _fit(d, s["body"], lambda z: body(z, 430), tw, 560, 56, 32, 1.4)
        bh = 56 + int(len(lb) * szb * 1.4)
    y = max(top, top + (bottom - top - th - bh) // 2 - 40)
    y = _text(d, (M, y), lines, f, sz, fg, 1.08)
    if lb:
        _text(d, (M, y + 56), lb, fb, szb, fg, 1.4)


def story_card(title, kicker, brand, handle, path):
    img = Image.new("RGB", (SW, SH), brand["ink"])
    d = ImageDraw.Draw(img)
    tw = SW - 2 * M
    fk = body(40, 600)
    d.text((M, 380), kicker.upper(), font=fk, fill=brand["accent"])
    f, lines, sz = _fit(d, title, head, tw, 900, 120, 64, 1.06)
    y = _text(d, (M, 470), lines, f, sz, brand["paper"], 1.06)
    d.rectangle([M, y + 50, M + 120, y + 62], fill=brand["accent"])
    fb = body(40, 480)
    d.text((M, y + 110), "New on the feed. Tap the profile.", font=fb, fill=brand["soft"])
    d.text((M, SH - 260), f"@{handle}", font=body(36, 560), fill=brand["soft"])
    img.save(path, quality=92)
    return Path(path).name


def _reel_frame(text, brand, handle, path, first=False, cta=False):
    bg = brand["accent"] if cta else (brand["ink"] if first else brand["paper"])
    fg = brand["paper"] if (first or cta) else brand["ink"]
    img = Image.new("RGB", (SW, SH), bg)
    d = ImageDraw.Draw(img)
    tw = SW - 2 * M
    maker = head if (first or cta) else (lambda z: _font("Fraunces", z, 560))
    f, lines, sz = _fit(d, text, maker, tw, 900, 124 if first else 104, 60, 1.08)
    block = int(len(lines) * sz * 1.08)
    y0 = (SH - block) // 2 - 80  # keep clear of the bottom UI overlay
    _text(d, (M, y0), lines, f, sz, fg, 1.08)
    d.text((M, 300), f"@{handle}", font=body(34, 560), fill=brand["soft"] if (first or cta) else brand["accent"])
    img.save(path, quality=92)


def reel(post, brand, handle, out_dir):
    """Faceless text reel: one card per beat with crossfades. Returns (video, cover)."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    beats = post["beats"]
    frames, durs = [], []
    for i, b in enumerate(beats):
        p = out / f"beat_{i:02d}.jpg"
        _reel_frame(b.get("text") or b.get("line", ""), brand, handle, p,
                    first=(i == 0), cta=(i == len(beats) - 1 and b.get("cta", True)))
        frames.append(p)
        nxt = beats[i + 1]["t"] if i + 1 < len(beats) else beats[i]["t"] + 4
        durs.append(max(2.2, float(nxt) - float(b["t"])))
    cover = out / "cover.jpg"
    _reel_frame(post.get("cover_text") or beats[0].get("text", ""), brand, handle, cover, first=True)
    video = out / "reel.mp4"
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg not found")
    fade = 0.35
    cmd = ["ffmpeg", "-y", "-v", "error"]
    for p, dur in zip(frames, durs):
        cmd += ["-loop", "1", "-t", f"{dur + fade:.2f}", "-i", str(p)]
    cmd += ["-f", "lavfi", "-t", f"{sum(durs) + fade:.2f}", "-i", "anullsrc=r=44100:cl=stereo"]
    parts, offset = [], 0.0
    for i in range(len(frames)):
        parts.append(f"[{i}:v]scale={SW}:{SH},setsar=1,fps=30,format=yuv420p[v{i}]")
    last = "v0"
    for i in range(1, len(frames)):
        offset += durs[i - 1]
        parts.append(f"[{last}][v{i}]xfade=transition=fade:duration={fade}:offset={offset:.2f}[x{i}]")
        last = f"x{i}"
    cmd += ["-filter_complex", ";".join(parts), "-map", f"[{last}]", "-map", f"{len(frames)}:a",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(video)]
    subprocess.run(cmd, check=True)
    for p in frames:
        p.unlink()
    return video.name, cover.name


# ------------------------------------------------------------------ voiced reels
TEMPLATES = ("ink", "paper", "accent", "soft", "card", "bar")


def _palette(brand, template):
    if template == "soft":
        return {"bg": brand["soft"], "head": brand["ink"], "cap": brand["ink"], "hi": brand["accent"], "dim": brand["ink"]}
    if template == "card":  # headline on a paper card over ink
        return {"bg": brand["ink"], "head": brand["ink"], "cap": brand["paper"], "hi": brand["accent"], "dim": brand["soft"],
                "card": brand["paper"]}
    if template == "bar":  # accent bar down the left edge, accent headline
        return {"bg": brand["paper"], "head": brand["accent"], "cap": brand["ink"], "hi": brand["ink"], "dim": brand["ink"],
                "bar": brand["accent"]}
    if template == "ink":
        return {"bg": brand["ink"], "head": brand["paper"], "cap": brand["paper"], "hi": brand["accent"], "dim": brand["soft"]}
    if template == "accent":
        return {"bg": brand["accent"], "head": brand["paper"], "cap": brand["paper"], "hi": brand["ink"], "dim": brand["soft"]}
    return {"bg": brand["paper"], "head": brand["ink"], "cap": brand["ink"], "hi": brand["accent"], "dim": brand["accent"]}


def _chunks(words, size=3):
    """Group words into caption chunks of up to `size`, breaking after punctuation."""
    out, cur = [], []
    for i, w in enumerate(words):
        cur.append(i)
        if len(cur) >= size or w["word"][-1:] in ".,!?;:":
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def _voiced_frame(path, pal, handle, headline, chunk_words, active, progress, step_label):
    img = Image.new("RGB", (SW, SH), pal["bg"])
    d = ImageDraw.Draw(img)
    # progress bar (retention cue) + handle
    d.rectangle([0, 0, SW, 14], fill=pal["dim"])
    d.rectangle([0, 0, int(SW * progress), 14], fill=pal["hi"])
    d.text((M, 250), f"@{handle}", font=body(34, 560), fill=pal["dim"])
    if step_label:
        f = body(34, 600)
        tw = d.textlength(step_label, font=f)
        d.text((SW - M - tw, 250), step_label, font=f, fill=pal["dim"])
    # headline: readable with sound off
    f, lines, sz = _fit(d, headline, head, SW - 2 * M - (60 if pal.get("card") else 0), 560, 128, 64, 1.06)
    text_h = int(len(lines) * sz * 1.06)
    if pal.get("bar") and headline:
        d.rectangle([0, 410, 22, 430 + text_h], fill=pal["bar"])
    if pal.get("card") and headline:
        d.rounded_rectangle([M - 30, 380, SW - M + 30, min(1020, 430 + text_h + 60)], 36, fill=pal["card"])
        _text(d, (M + 30, 430), lines, f, sz, pal["head"], 1.06)
    else:
        _text(d, (M, 420), lines, f, sz, pal["head"], 1.06)
    # spoken caption chunk, current word highlighted
    fc = body(76, 760)
    x, y = M, 1060
    for i, w in chunk_words:
        word = w["word"]
        tw = d.textlength(word + " ", font=fc)
        if x + tw > SW - M:
            x, y = M, y + 96
        if i == active:
            pad = 10
            d.rounded_rectangle([x - pad, y - 4, x + d.textlength(word, font=fc) + pad, y + 92], 14, fill=pal["hi"])
            d.text((x, y), word, font=fc, fill=pal["bg"])
        else:
            d.text((x, y), word, font=fc, fill=pal["cap"])
        x += tw
    img.save(path, quality=90)


def reel_voiced(post, brand, handle, out_dir, timing, wav, template="ink"):
    """Voiced reel: headline per beat + word-by-word captions synced to the voice-over.

    timing: output of voice.synth(). Returns (video, cover)."""
    out = Path(out_dir)
    pal = _palette(brand, template)
    beats = post["beats"]
    total = timing["duration"]
    frames = []  # (path, start)
    n = 0
    for bi, (b, tb) in enumerate(zip(beats, timing["beats"])):
        headline = b.get("text") or ""
        label = f"{bi + 1}/{len(beats)}" if 0 < bi < len(beats) - 1 else ""
        words = tb["words"]
        first_start = 0.0 if bi == 0 else tb["start"]
        for ci, chunk in enumerate(_chunks(words)):
            cw = [(i, words[i]) for i in chunk]
            for k, i in enumerate(chunk):
                start = words[i]["start"]
                if bi == 0 and ci == 0 and k == 0:
                    start = 0.0  # hook on screen from the first frame
                elif ci == 0 and k == 0:
                    start = first_start
                p = out / f"vf_{n:04d}.jpg"
                _voiced_frame(p, pal, handle, headline, cw, i, min(1.0, start / total), label)
                frames.append((p, start))
                n += 1
    cover = out / "cover.jpg"
    _voiced_frame(cover, pal, handle, post.get("cover_text") or beats[0].get("text", ""), [], -1, 0.0, "")
    # concat list with exact durations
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
           "-vf", f"scale={SW}:{SH},setsar=1,fps=30,format=yuv420p",
           "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-shortest", "-movflags", "+faststart", str(video)]
    subprocess.run(cmd, check=True, cwd=str(out))
    for p, _ in frames:
        p.unlink()
    lst.unlink()
    return video.name, cover.name
