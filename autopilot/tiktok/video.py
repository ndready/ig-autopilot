"""Script JSON -> voice -> timeline -> MP4 (design/tiktok/render.mjs)."""
import json
import subprocess
from pathlib import Path

from ..config import ROOT, log, write_json
from . import voice

KIT = ROOT / "design" / "tiktok"


def timeline(script, synth, tcfg):
    beats = []
    for b, v in zip(script["beats"], synth["beats"]):
        beats.append({"start": v["start"], "end": v["end"], "words": v["words"], "say": b["say"], "scene": b["scene"]})
    return {
        "meta": {"series": tcfg.get("series", ""), "episode": script.get("episode") or script.get("topic", ""),
                 "handle": tcfg.get("handle", "")},
        "duration": synth["duration"],
        "beats": beats,
    }


def build(script, out_dir, tcfg, fps=30):
    """Render one video. Returns (mp4 path, info dict)."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    wav = out / "voice.wav"
    syn = voice.synth([b["say"] for b in script["beats"]], wav, tcfg.get("voice", {}))
    tl = timeline(script, syn, tcfg)
    write_json(out / "timeline.json", tl)
    mp4 = out / "video.mp4"
    r = subprocess.run(["node", str(KIT / "render.mjs"), str(out / "timeline.json"), str(wav), str(mp4), "--fps", str(fps)],
                       capture_output=True, text=True, timeout=3600)
    if r.returncode != 0 or not mp4.exists():
        raise RuntimeError(f"tiktok render failed: {r.stderr[-800:]}")
    log(r.stderr.strip().splitlines()[-1])
    stills = out / "stills"
    picks = [round(b["start"] + min(2.0, (b["end"] - b["start"]) * 0.8), 2) for b in tl["beats"]]
    subprocess.run(["node", str(KIT / "render.mjs"), str(out / "timeline.json"), "-", str(stills), "--stills", ",".join(map(str, picks))],
                   capture_output=True, text=True, timeout=600)
    cover = out / "cover.jpg"
    first = sorted(stills.glob("still_*.png"), key=lambda p: float(p.stem.split("_")[1]))
    if first:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(first[0]), "-q:v", "3", str(cover)], check=False)
    wav.unlink(missing_ok=True)  # the mp4 has the audio; keep the repo light
    return mp4, {"duration": syn["duration"], "voice": syn["provider"], "stills": [p.name for p in first]}
