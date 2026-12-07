"""Independent editor pass + learned playbook.

review(): a second model call, with no stake in the draft, scores it on a fixed rubric. Drafts below the
bar get one rewrite with the editor's notes. review_threads(): the same for a week of Threads posts in one
call (weak ones are rewritten in place). playbook(): weekly, turns our own winners/losers and the editor's
most common notes into <= 12 rules that every writing prompt reads (data/playbook.md).
"""
import json
import statistics

from . import llm
from .config import DATA, log, now, read_json, write_json

DIMS = ("hook", "scroll_stop", "talkability", "usefulness", "specificity", "clarity", "originality", "shareability", "stakes", "accuracy")
IG_DIMS = DIMS + ("visual",)
PASS_OVERALL, PASS_MIN, PASS_ACCURACY, PASS_HOOK = 8.5, 7, 9, 8
PASS_STOP = 8  # scroll_stop: since 2026-12-08 (our reels lose viewers at ~2.7s; feeling-first Threads won)
EDITOR_SKILLS = [("copywriting", []), ("creative-design", [])]

RUBRIC = (
    "Score 1-10 on each: hook (stops a tired thumb in 1 second), "
    "scroll_stop (a stranger gets line one in ONE second WITHOUT doing math: it names a feeling they have, a thing "
    "they own or do, or a clear contradiction; a hook with 3+ numbers or a 'Say you...' setup scores 4 or less), "
    "talkability (would someone reply 'this is me', 'no way' or tag a friend? it takes the reader's side or says "
    "something a little bold; a correct but bland lesson scores 5 or less; the same template as other posts - same "
    "opener, same CTA - scores low), usefulness (reader can act today), "
    "specificity (worked $ example, concrete nouns, no vague words), clarity (grade 6, one idea), "
    "originality (not the 100th generic money tip; a fresh angle or number), shareability (clear reason to send "
    "or save, names who to send it to), stakes (the number is big enough to feel: a yearly, 10-year or lifetime total, "
    "a surprising gap, not a trivial $8 - said in one number, not a chain of math), accuracy (every calculation is correct, numbers consistent everywhere, "
    "no financial-advice language, no invented facts). Be strict: 8 means genuinely good, 10 is rare. "
    "Then give up to 5 concrete notes, each a fix the writer can apply (quote the weak line, say what to write instead)."
)


VISUAL_RUBRIC = (" Also score visual (1-10): would the screen hold a sound-off viewer? Every beat/slide SHOWS the idea "
                 "(receipt, bars, split, growth, quiz, versus, flip, count, checklist, table), the visuals vary, nothing is a "
                 "wall of text, the cover reads in 1 second. Reels: 3-4 beats and 10-18 seconds; a 6-step lesson scores low.")


def _verdict(r, dims=DIMS):
    sc = r.get("scores") or {}
    vals = [int(sc.get(d, 0) or 0) for d in dims]
    r["overall"] = round(statistics.mean(vals), 1) if vals else 0
    r["pass"] = (r["overall"] >= PASS_OVERALL and min(vals) >= PASS_MIN and int(sc.get("accuracy", 0) or 0) >= PASS_ACCURACY
                 and int(sc.get("hook", 0) or 0) >= PASS_HOOK and int(sc.get("scroll_stop", 0) or 0) >= PASS_STOP
                 and not r.get("lint"))
    return r


def _log(kind, r):
    lg = read_json(DATA / "editor_log.json", [])
    lg.append({"kind": kind, "overall": r.get("overall"), "pass": r.get("pass"), "notes": (r.get("notes") or [])[:5]})
    write_json(DATA / "editor_log.json", lg[-300:])


def review(cfg, fmt, out, spec):
    draft = {k: out.get(k) for k in ("hooks", "beats", "slides", "caption")}
    res = llm.run(cfg, f"editor-{fmt}", EDITOR_SKILLS,
                  f"You are the senior editor. Review this Instagram {fmt} draft before it is published.\n"
                  f"Brief: {json.dumps(spec, ensure_ascii=False)}\nDraft: {json.dumps(draft, ensure_ascii=False)[:9000]}\n\n"
                  + RUBRIC + VISUAL_RUBRIC + "\nReturn JSON: {\"scores\": {" + ", ".join(f'"{d}"' for d in IG_DIMS) + "}, \"notes\": [...]}",
                  fixture=lambda: {"scores": {d: 9 for d in IG_DIMS}, "notes": []}, max_tokens=5000)
    r = _verdict(res, IG_DIMS)
    _log(fmt, r)
    return r


def review_threads(cfg, items):
    """items: list of dicts with text/pillar/poll. Returns the list with weak posts rewritten."""
    if not items:
        return items
    from .quality import threads_lint
    brief = [{"i": i, "pillar": it.get("pillar"), "text": it.get("text"), "poll": it.get("poll"),
              "lint": threads_lint(it.get("text"))} for i, it in enumerate(items)]
    res = llm.run(cfg, "editor-threads", EDITOR_SKILLS + [("ig-threads", [])],
                  "You are the senior editor for our Threads account. Review every post below.\n" + RUBRIC +
                  f"\nA post passes with an average >= {PASS_OVERALL}, nothing below {PASS_MIN}, hook >= {PASS_HOOK}, scroll_stop >= {PASS_STOP}, "
                  f"accuracy >= {PASS_ACCURACY}, and an empty `lint` list (lint problems are automatic fails: fix every one). "
                  "For every post that does NOT pass, also write `rewrite`: the improved post (1-3 short lines, <= 280 chars, "
                  "feeling or belief-flip first, at most one number, no 'Say...', no step-by-step, no 'Send this to', same pillar, "
                  "same poll options unless they are weak, no hashtags). Keep passing posts unchanged (no rewrite).\n"
                  f"Posts: {json.dumps(brief, ensure_ascii=False)}\n"
                  "Return JSON: {\"reviews\": [{\"i\", \"scores\": {...}, \"notes\": [...], \"rewrite\": \"...\" or null, "
                  "\"poll\": [...] or null}]}",
                  fixture=lambda: {"reviews": [{"i": i, "scores": {d: 9 for d in DIMS}, "notes": []} for i in range(len(items))]},
                  max_tokens=16000)
    n_fix = 0
    for rv in res.get("reviews", []):
        i = rv.get("i")
        if not isinstance(i, int) or not 0 <= i < len(items):
            continue
        rv["lint"] = brief[i]["lint"]
        r = _verdict(rv)
        _log("threads", r)
        items[i]["editor"] = {"overall": r["overall"], "pass": r["pass"], "notes": (r.get("notes") or [])[:3]}
        if not r["pass"] and rv.get("rewrite"):
            items[i]["text"] = rv["rewrite"]
            left = threads_lint(rv["rewrite"])
            if left:
                items[i]["editor"]["lint"] = left
            if rv.get("poll") and items[i].get("pillar") == "poll":
                items[i]["poll"] = rv["poll"]
            items[i]["editor"]["rewritten"] = True
            n_fix += 1
    log(f"editor: threads reviewed {len(items)}, rewrote {n_fix}")
    return items


def playbook(cfg):
    """Weekly: our own evidence -> short rules for every writer prompt."""
    learn = read_json(DATA / "learning.json", {})
    tp = read_json(DATA / "threads_posts.json", {}).get("posts", [])
    tp = sorted([p for p in tp if p.get("views") is not None], key=lambda p: p.get("views") or 0, reverse=True)
    notes = [n for e in read_json(DATA / "editor_log.json", [])[-150:] for n in (e.get("notes") or [])]
    evidence = {
        "instagram_winners": [{k: w.get(k) for k in ("hook", "format", "share_save_rate", "views")} for w in learn.get("winners", [])][:8],
        "instagram_reels_watch_time": sorted(
            [{"hook": p.get("hook"), "views": p.get("views"), "avg_watch_seconds": round((p.get("ig_reels_avg_watch_time") or 0) / 1000, 1)}
             for p in read_json(DATA / "own_posts.json", {}).get("posts", [])
             if p.get("media_product_type") == "REELS" and p.get("ig_reels_avg_watch_time") and (p.get("views") or 0) > 0],
            key=lambda x: -x["avg_watch_seconds"])[:16],
        "instagram_losers": [{k: w.get(k) for k in ("hook", "format", "share_save_rate", "views")} for w in learn.get("losers", [])][:8],
        "threads_top": [{k: p.get(k) for k in ("text", "views", "replies")} for p in tp[:8]],
        "threads_bottom": [{k: p.get(k) for k in ("text", "views", "replies")} for p in tp[-8:]] if len(tp) > 8 else [],
        "editor_notes_recent": notes[-60:],
    }
    if not any(evidence.values()):
        log("playbook: no evidence yet")
        return None
    res = llm.run(cfg, "playbook", [("copywriting", [])],
                  "From the evidence below (our own results and our editor's recurring notes), write the playbook our "
                  "writers must follow next week: at most 12 rules, each one line, concrete and testable (e.g. 'Put the $ "
                  "result in the first 3 seconds'), split into KEEP DOING / STOP DOING / TRY THIS WEEK. Only claim a pattern "
                  "the evidence shows; with little data, lean on the editor notes and say 'early signal'. Judge reels by average watch "
                  "time first (the first 2 seconds decide reach), Threads by replies and views. The brand skill's scroll-stop rules "
                  "(feeling first, number second, max 2 numbers in a hook, short reels, no 'Say...' openers on Threads) are fixed: "
                  "add to them, never contradict them unless the evidence clearly does.\n"
                  f"Evidence: {json.dumps(evidence, ensure_ascii=False)[:12000]}\n"
                  "Return JSON: {\"keep\": [...], \"stop\": [...], \"try\": [...]}",
                  fixture=lambda: {"keep": ["Worked $ example in every post"], "stop": ["Vague hooks"], "try": ["Number in first 3 words"]},
                  max_tokens=3000)
    md = [f"# Playbook (updated {now(cfg).date().isoformat()}, from our own results)", ""]
    for k, title in (("keep", "KEEP DOING"), ("stop", "STOP DOING"), ("try", "TRY THIS WEEK")):
        if res.get(k):
            md += [f"## {title}"] + [f"- {x}" for x in res[k][:5]] + [""]
    (DATA / "playbook.md").write_text("\n".join(md), encoding="utf-8")
    log(f"playbook: {sum(len(res.get(k, [])) for k in ('keep', 'stop', 'try'))} rules")
    return res
