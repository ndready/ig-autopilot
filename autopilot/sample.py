"""Test run: build 1 reel + 1 carousel to the current bar into reports/samples/ (never queued, never posted)."""
from . import keeper, pipeline
from .config import ROOT, log, now


def run(cfg):
    import shutil
    out = ROOT / "reports" / "samples"
    shutil.rmtree(out, ignore_errors=True)  # one test set at a time
    out.mkdir(parents=True, exist_ok=True)
    keeper.rescore(cfg)
    ideas = sorted(keeper.fresh(), key=lambda i: -(i.get("score") or 0))[:2]
    day = now(cfg).date().isoformat()
    specs = []
    for k, (idea, fmt) in enumerate(zip(ideas, ("reel", "carousel"))):
        specs.append({"date": day, "time": f"0{k}:00", "format": fmt, "trial": True, "topic": idea["idea"][:70],
                      "angle": idea.get("angle") or idea["idea"], "pillar": idea.get("pillar"), "style": idea.get("style"),
                      "hook": idea["idea"][:80], "source": idea.get("source"), "why_now": idea.get("why_now")})
    real_q = pipeline.QUEUE
    pipeline.QUEUE = out  # build into the samples folder, outside the posting queue
    try:
        made = pipeline.generate(cfg, {"posts": specs})
    finally:
        pipeline.QUEUE = real_q
    log(f"sample: built {[m.name for m in made]}")
