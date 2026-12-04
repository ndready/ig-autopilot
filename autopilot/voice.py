"""Voice-over for reels: Kokoro TTS (Apache-2.0, runs on CPU, no API key).

Model files live in $KOKORO_DIR (default ~/.cache/kokoro). The setup action downloads
and caches them. If the model is missing or synthesis fails, callers fall back to a
silent text reel, so a TTS problem never blocks publishing.
"""
import os
import re
from pathlib import Path

from .config import log

MODEL_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
FILES = ("kokoro-v1.0.onnx", "voices-v1.0.bin")
_engine = None


def model_dir():
    return Path(os.environ.get("KOKORO_DIR", Path.home() / ".cache" / "kokoro"))


def available():
    d = model_dir()
    if not all((d / f).exists() for f in FILES):
        return False
    try:
        import kokoro_onnx  # noqa: F401
        import soundfile  # noqa: F401
    except ImportError:
        return False
    return True


def _kokoro():
    global _engine
    if _engine is None:
        from kokoro_onnx import Kokoro
        d = model_dir()
        _engine = Kokoro(str(d / FILES[0]), str(d / FILES[1]))
    return _engine


_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def _num_words(n):
    n = int(n)
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10] + ("" if n % 10 == 0 else "-" + _ONES[n % 10])
    if n < 1000:
        return _ONES[n // 100] + " hundred" + ("" if n % 100 == 0 else " " + _num_words(n % 100))
    if n < 1_000_000:
        return _num_words(n // 1000) + " thousand" + ("" if n % 1000 == 0 else " " + _num_words(n % 1000))
    return str(n)


def speakable(text):
    """Turn '$2,400' and '15%' into words so the voice never reads symbols wrongly."""
    t = text.replace("’", "'")

    def money(m):
        whole = m.group(1).replace(",", "")
        cents = m.group(2)
        s = _num_words(whole) + (" dollar" if whole == "1" else " dollars")
        if cents and int(cents):
            s += " and " + _num_words(cents) + " cents"
        return s

    t = re.sub(r"\$(\d[\d,]*)(?:\.(\d{2}))?k\b", lambda m: _num_words(m.group(1).replace(",", "")) + " thousand dollars", t)
    t = re.sub(r"\$(\d[\d,]*)(?:\.(\d{2}))?", money, t)
    t = re.sub(r"(\d+(?:\.\d+)?)\s?%", lambda m: m.group(1) + " percent", t)
    t = re.sub(r"\b(\d{1,3}(?:,\d{3})+)\b", lambda m: _num_words(m.group(1).replace(",", "")), t)
    t = re.sub(r"\s*[–—]\s*", ", ", t)
    return t


def synth(lines, out_wav, voice="af_heart", speed=1.14, gap=0.18):
    """Speak each line in order. Returns per-line timings and per-word timings.

    Word timings inside a line are spread by character length (punctuation adds a
    small pause), which is accurate enough for 2-4 word caption chunks.
    """
    import numpy as np
    import soundfile as sf

    k = _kokoro()
    audio, beats, t = [], [], 0.0
    sr = 24000
    for line in lines:
        spoken = speakable(line)
        samples, sr = k.create(spoken, voice=voice, speed=speed, lang="en-us")
        dur = len(samples) / sr
        # trim leading/trailing near-silence so captions line up with speech
        mag = np.abs(samples)
        idx = np.where(mag > 0.02)[0]
        lead = (idx[0] / sr) if len(idx) else 0.0
        tail = (dur - idx[-1] / sr) if len(idx) else 0.0
        words = line.split()
        weights = [len(re.sub(r"[^\w$%]", "", w)) + 2 + (3 if re.search(r"[.,!?;:]$", w) else 0) for w in words]
        span = max(0.1, dur - lead - tail)
        total = sum(weights) or 1
        cursor = t + lead
        wt = []
        for w, wgt in zip(words, weights):
            d = span * wgt / total
            wt.append({"word": w, "start": round(cursor, 3), "end": round(cursor + d, 3)})
            cursor += d
        beats.append({"line": line, "start": round(t, 3), "end": round(t + dur, 3), "words": wt})
        audio.append(samples)
        audio.append(np.zeros(int(gap * sr), dtype=samples.dtype))
        t += dur + gap
    sf.write(str(out_wav), np.concatenate(audio), sr)
    log(f"voice: {len(lines)} lines, {t:.1f}s")
    return {"duration": round(t, 3), "beats": beats}
