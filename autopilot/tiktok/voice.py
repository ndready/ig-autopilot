"""Vietnamese voice-over for TikTok videos.

Providers (config tiktok.voice.provider, first one that works wins):
  elevenlabs  best quality; needs ELEVENLABS_API_KEY and a voice id (eleven_turbo_v2_5 / eleven_v3 speak Vietnamese)
  fpt         FPT.AI text-to-speech, natural Vietnamese voices; needs FPT_TTS_API_KEY
  edge        Microsoft Edge read-aloud voices (vi-VN-NamMinhNeural / HoaiMyNeural); free, no key, unofficial
  piper       offline CC-BY-4.0 voice (vi_VN-vais1000); always available, plainer sound; used as the fallback

Every line is synthesised separately, trimmed, and joined with a short gap, so we always know exactly when
each line starts and ends. Inside a line, word timings are spread by spoken syllables (Vietnamese
syllables are close to even in length), which is precise enough for word-highlighted captions.
"""
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

import requests

from ..config import log

SR = 24000
PIPER_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/vi/vi_VN/vais1000/medium/"
PIPER_FILES = ("vi_VN-vais1000-medium.onnx", "vi_VN-vais1000-medium.onnx.json")

# ------------------------------------------------------------------ numbers -> Vietnamese words
_D = "không một hai ba bốn năm sáu bảy tám chín".split()


def _under_1000(n, full):
    """Read 0..999. full=True pads hundreds ('không trăm') when a higher group exists."""
    h, t, u = n // 100, (n // 10) % 10, n % 10
    out = []
    if h or full:
        out += [_D[h], "trăm"]
    if t == 0:
        if u and (h or full):
            out += ["linh", _D[u]]
        elif u or not out:
            out.append(_D[u])
    elif t == 1:
        out.append("mười")
        if u:
            out.append("lăm" if u == 5 else _D[u])
    else:
        out += [_D[t], "mươi"]
        if u:
            out.append("mốt" if u == 1 else "tư" if u == 4 else "lăm" if u == 5 else _D[u])
    return out


def read_int(n):
    n = int(n)
    if n == 0:
        return "không"
    units = ["", "nghìn", "triệu", "tỷ"]
    groups = []
    while n:
        groups.append(n % 1000)
        n //= 1000
    words = []
    for i in range(len(groups) - 1, -1, -1):
        g = groups[i]
        if g == 0:
            continue
        words += _under_1000(g, full=i < len(groups) - 1)
        unit = units[i % 4] if i < 4 else units[i % 3 + 1]
        if unit:
            words.append(unit)
    return " ".join(words)


def read_number(s):
    """'1.000' -> một nghìn, '2,5' -> hai phẩy năm, '1.090,8' -> một nghìn không trăm chín mươi phẩy tám."""
    s = s.strip()
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", s) or re.fullmatch(r"\d+(,\d+)?", s):
        whole, _, dec = s.replace(".", "").partition(",")
    elif re.fullmatch(r"\d+\.\d+", s):  # English decimal slipped in: 2.5
        whole, _, dec = s.partition(".")
    else:
        whole, dec = re.sub(r"\D", "", s) or "0", ""
    out = read_int(whole)
    if dec:
        out += " phẩy " + (read_int(dec) if not dec.startswith("0") else " ".join(_D[int(c)] for c in dec))
    return out


_UNITS = {"tr": "triệu", "ty": "tỷ", "tỷ": "tỷ", "k": "nghìn", "%": "phần trăm", "đ": "đồng", "vnd": "đồng", "usd": "đô la"}


def speakable(text):
    """Text as it should be spoken: numbers, %, units and symbols written out."""
    t = text.replace("==", "").replace("++", "").replace("--", " ")
    t = re.sub(r"[“”\"«»]", "", t)
    t = re.sub(r"(\d)\s*-\s*(\d)", r"\1 đến \2", t)  # 6-8% -> 6 đến 8%
    t = t.replace("≈", "khoảng ").replace("~", "khoảng ").replace("+", " cộng ").replace("×", " nhân ").replace("→", ", ")
    t = re.sub(r"\$\s?(\d[\d.,]*)", lambda m: m.group(1) + " đô la", t)

    def num(m):
        n, unit = m.group(1), (m.group(2) or "").lower()
        words = read_number(n)
        if unit:
            words += " " + _UNITS.get(unit, unit)
        return words

    t = re.sub(r"(\d[\d.,]*\d|\d)(?:\s*(tr\b|tỷ\b|ty\b|k\b|%|đ\b|vnd\b|usd\b))?", num, t, flags=re.I)
    t = re.sub(r"/\s*(tháng|năm|ngày)", r" một \1", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def syllables(word):
    """Spoken syllable count of one caption word (numbers expand: '11,67' -> 5)."""
    s = speakable(word)
    return max(1, len([w for w in s.split() if re.search(r"\w", w)]))


# ------------------------------------------------------------------ providers
def _to_wav(src, dst):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-ac", "1", "-ar", str(SR), str(dst)], check=True)


def _elevenlabs(text, out, vcfg):
    key = os.environ.get("ELEVENLABS_API_KEY")
    voice = os.environ.get("ELEVENLABS_VOICE_ID") or vcfg.get("elevenlabs_voice_id")
    if not key or not voice:
        raise RuntimeError("ELEVENLABS_API_KEY / voice id not set")
    r = requests.post(f"https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=mp3_44100_128",
                      headers={"xi-api-key": key, "content-type": "application/json"},
                      json={"text": text, "model_id": vcfg.get("elevenlabs_model", "eleven_turbo_v2_5"), "language_code": "vi",
                            "voice_settings": {"stability": 0.45, "similarity_boost": 0.8, "style": 0.25, "speed": vcfg.get("speed", 1.05)}},
                      timeout=120)
    if r.status_code >= 400:
        raise RuntimeError(f"elevenlabs HTTP {r.status_code}: {r.text[:300]}")
    mp3 = out.with_suffix(".mp3")
    mp3.write_bytes(r.content)
    _to_wav(mp3, out)


def _fpt(text, out, vcfg):
    key = os.environ.get("FPT_TTS_API_KEY")
    if not key:
        raise RuntimeError("FPT_TTS_API_KEY not set")
    r = requests.post("https://api.fpt.ai/hmi/tts/v5", data=text.encode("utf-8"), timeout=60,
                      headers={"api-key": key, "voice": vcfg.get("fpt_voice", "leminh"), "speed": str(vcfg.get("fpt_speed", 0))})
    j = r.json()
    url = j.get("async")
    if not url:
        raise RuntimeError(f"fpt: {j}")
    for _ in range(30):  # the mp3 appears at the async URL a few seconds later
        time.sleep(2)
        a = requests.get(url, timeout=60)
        if a.status_code == 200 and len(a.content) > 1000:
            mp3 = out.with_suffix(".mp3")
            mp3.write_bytes(a.content)
            _to_wav(mp3, out)
            return
    raise RuntimeError("fpt: audio never became ready")


def _edge(text, out, vcfg):
    import asyncio

    import edge_tts

    rate = vcfg.get("edge_rate", "+8%")

    async def go():
        mp3 = out.with_suffix(".mp3")
        await edge_tts.Communicate(text, vcfg.get("edge_voice", "vi-VN-NamMinhNeural"), rate=rate).save(str(mp3))
        return mp3

    _to_wav(asyncio.run(go()), out)


def piper_dir():
    return Path(os.environ.get("PIPER_DIR", Path.home() / ".cache" / "piper"))


_piper = None


def _piper_voice(text, out, vcfg):
    global _piper
    import wave

    from piper import PiperVoice, SynthesisConfig
    d = piper_dir()
    if not (d / PIPER_FILES[0]).exists():
        d.mkdir(parents=True, exist_ok=True)
        for f in PIPER_FILES:
            r = requests.get(PIPER_URL + f, timeout=300)
            r.raise_for_status()
            (d / f).write_bytes(r.content)
    if _piper is None:
        _piper = PiperVoice.load(str(d / PIPER_FILES[0]))
    raw = out.with_suffix(".raw.wav")
    with wave.open(str(raw), "wb") as w:
        _piper.synthesize_wav(text, w, syn_config=SynthesisConfig(length_scale=vcfg.get("piper_length", 0.92)))
    _to_wav(raw, out)


PROVIDERS = {"elevenlabs": _elevenlabs, "fpt": _fpt, "edge": _edge, "piper": _piper_voice}


# ------------------------------------------------------------------ public
def _read(path):
    import numpy as np
    import soundfile as sf
    a, sr = sf.read(str(path), dtype="float32")
    if a.ndim > 1:
        a = a.mean(axis=1)
    assert sr == SR
    return np.asarray(a)


def _trim(a, thr=0.012):
    import numpy as np
    idx = np.where(np.abs(a) > thr)[0]
    if not len(idx):
        return a
    lo, hi = max(0, idx[0] - int(0.03 * SR)), min(len(a), idx[-1] + int(0.06 * SR))
    return a[lo:hi]


def synth(lines, out_wav, vcfg):
    """Speak each line in order -> one wav. Returns {provider, duration, beats:[{start,end,words:[{w,s,e}]}]}."""
    import numpy as np
    import soundfile as sf

    order = [vcfg.get("provider", "edge")] + [p for p in vcfg.get("fallback", ["edge", "piper"]) if p != vcfg.get("provider")]
    gap = vcfg.get("gap", 0.22)
    lead_in = vcfg.get("lead_in", 0.25)
    last_err = None
    for prov in order:
        try:
            chunks, beats, t = [np.zeros(int(lead_in * SR), dtype="float32")], [], lead_in
            with tempfile.TemporaryDirectory() as tmp:
                for i, line in enumerate(lines):
                    p = Path(tmp) / f"l{i:02d}.wav"
                    PROVIDERS[prov](speakable(line), p, vcfg)
                    a = _trim(_read(p))
                    dur = len(a) / SR
                    words = line.split()
                    weights = [syllables(w) + (0.8 if re.search(r"[.,!?;:…]$", w) else 0) for w in words]
                    tot, cur, ws = sum(weights) or 1, t, []
                    for w, k in zip(words, weights):
                        d = dur * k / tot
                        ws.append({"w": w, "s": round(cur, 3), "e": round(cur + d * 0.92, 3)})
                        cur += d
                    beats.append({"start": round(t, 3), "end": round(t + dur, 3), "words": ws})
                    chunks += [a, np.zeros(int(gap * SR), dtype="float32")]
                    t += dur + gap
            chunks.append(np.zeros(int(0.6 * SR), dtype="float32"))
            sf.write(str(out_wav), np.concatenate(chunks), SR)
            total = t + 0.6
            log(f"tiktok voice: {prov}, {len(lines)} lines, {total:.1f}s")
            return {"provider": prov, "duration": round(total, 3), "beats": beats}
        except Exception as e:  # try the next provider
            last_err = e
            log(f"tiktok voice: {prov} failed: {str(e)[:200]}")
    raise RuntimeError(f"no voice provider worked: {last_err}")
