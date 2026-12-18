"""Daily TikTok episode: pick a topic -> write a 60-90s script -> independent fact-check -> lint.

Three separate model calls, so the checker never grades its own writing:
  1. topic   (web search) a timely Vietnamese money/economy question + the facts with sources
  2. script  the episode as beats: narration line + one on-screen scene per beat
  3. check   (web search) re-verifies every number and claim against sources, fixes or removes
"""
import json
import re

from .. import llm
from ..config import log
from .voice import speakable

SCENE_TYPES = {"hook", "stat", "bars", "compare", "stack", "list", "flow", "timeline", "doc", "takeaway"}
SYL_PER_SEC = 4.4  # measured on the AI voice at the configured speed

SEARCH = [{"type": "web_search_20250305", "name": "web_search", "max_uses": 8}]

SCENES_DOC = """
Scene types (field "scene" of each beat). Text fields accept ==accent==, ++good (green)++, --bad (red)--.
Keep on-screen text SHORT: titles <= 8 words, item titles <= 7 words. Numbers on screen use Vietnamese format (1.000; 2,5).
- hook:     {type, kicker, title, sub?, note?}                     opening question. note e.g. "Số minh họa"
- stat:     {type, kicker, value(number), display?(string shown at end, e.g. "1,93"), prefix?, unit?, label, delta?{dir:"up"|"down", text}, note?, source?}
- bars:     {type, kicker, title, items:[{label, value(number), display, hl?, tone?("up"|"down"), cue}] (2-5), note?, source?}
- compare:  {type, kicker, title, left:{label, value(string), desc, tone?("win"|"bad"), cue}, right:{...}, note?, source?}
- stack:    {type, kicker, title, parts:[{label, value(number), display, color?, cue}] (2-4), note?, source?}   parts of a whole
- list:     {type, kicker, title?, items:[{title, sub?, tone?("good"|"bad"), state?("dim"|"hidden"), cue}] (2-4)}
- flow:     {type, kicker, title?, steps:[{title, sub?, cue}] (2-4)}                cause -> effect chain
- timeline: {type, kicker, title, points:[{label, value, desc?, cue}] (2-5), source?}
- doc:      {type, kicker, source(publisher + date), title(document/article title), quote(short paraphrase, ==highlight==)}
- takeaway: {type, kicker, title, sub?, cta?}                                     last beat
"cue" = 1-3 words copied exactly from that beat's "say" text; the item appears when the voice says them.
"source" = short publisher name shown at the bottom (e.g. "BCTC Q3/2026 Novaland", "NHNN", "GSO").
"""

SYSTEM = """Bạn là biên tập viên kiêm nhà phân tích của một kênh TikTok tiếng Việt về kinh tế và tiền bạc.
Bạn làm việc TỰ ĐỘNG, không có ai để hỏi: không bao giờ đặt câu hỏi, tự quyết và làm tiếp.
Chỉ trả về MỘT đối tượng JSON, không văn xuôi, không code fence.

Kênh: {series}
Khán giả: {audience}
Mảng nội dung:
{pillars}
Luật bắt buộc:
{rules}
- Không bịa số liệu, không bịa trích dẫn. Số thật phải có nguồn URL thật bạn đã đọc.
- Giọng văn: nói như người thật kể chuyện, câu ngắn, đi thẳng vào vấn đề, không sáo rỗng, không "Xin chào các bạn".
"""


def _system(tcfg):
    return SYSTEM.format(series=tcfg.get("series", ""), audience=tcfg.get("audience", "").strip(),
                         pillars="\n".join("- " + p for p in tcfg.get("pillars", [])),
                         rules="\n".join("- " + r for r in tcfg.get("rules", [])))


def est_seconds(script):
    syl = sum(len(speakable(b["say"]).split()) for b in script.get("beats", []))
    return syl / SYL_PER_SEC + 0.25 * len(script.get("beats", [])) + 0.8


def lint(script, tcfg):
    """Problems that would break the render or the format. Empty list = OK."""
    errs = []
    beats = script.get("beats") or []
    if not 6 <= len(beats) <= 12:
        errs.append(f"need 6-12 beats, got {len(beats)}")
    for i, b in enumerate(beats, 1):
        sc = b.get("scene") or {}
        if not b.get("say", "").strip():
            errs.append(f"beat {i}: empty say")
        t = sc.get("type")
        if t not in SCENE_TYPES:
            errs.append(f"beat {i}: unknown scene type {t!r}")
            continue
        need = {"stat": ["value"], "bars": ["items"], "compare": ["left", "right"], "stack": ["parts"], "list": ["items"],
                "flow": ["steps"], "timeline": ["points"], "doc": ["source", "title"], "hook": ["title"], "takeaway": ["title"]}[t]
        for k in need:
            if not sc.get(k):
                errs.append(f"beat {i} ({t}): missing {k}")
        for k in ("items", "parts"):
            for it in sc.get(k) or []:
                if t in ("bars", "stack") and not isinstance(it.get("value"), (int, float)):
                    errs.append(f"beat {i} ({t}): value must be a number: {it}")
        if t == "stat" and not isinstance(sc.get("value"), (int, float)):
            errs.append(f"beat {i}: stat value must be a number")
    if beats and (beats[-1].get("scene") or {}).get("type") != "takeaway":
        errs.append("last beat must be a takeaway")
    v = tcfg.get("video", {})
    sec = est_seconds(script)
    if not v.get("min_seconds", 60) - 5 <= sec <= v.get("max_seconds", 90) + 3:
        errs.append(f"estimated length {sec:.0f}s, need {v.get('min_seconds', 60)}-{v.get('max_seconds', 90)}s "
                    f"(about {int(v.get('min_seconds', 60) * SYL_PER_SEC)}-{int(v.get('max_seconds', 90) * SYL_PER_SEC)} spoken syllables)")
    if not script.get("caption"):
        errs.append("missing caption")
    return errs


def topic(cfg, tcfg, history, today):
    recent = "\n".join(f"- {h['date']}: {h['topic']}" for h in history[-40:]) or "(chưa có)"
    user = f"""Hôm nay là {today}. Hãy chọn chủ đề cho tập hôm nay.

1. Dùng web search tìm tin kinh tế / doanh nghiệp / chính sách / thị trường Việt Nam trong 7 ngày qua
   (ưu tiên: báo cáo tài chính mới công bố, quyết định của NHNN/Bộ Tài chính, giá vàng, lãi suất, tỷ giá, luật mới có hiệu lực,
   doanh nghiệp lớn có biến động). Có thể chọn chủ đề cơ chế tiền bạc đời thường nếu tuần này không có tin đủ tốt.
2. Biến nó thành MỘT câu hỏi "vì sao / thực ra / điều gì xảy ra nếu" mà người xem tò mò, trả lời được trong 75 giây
   bằng 2-3 "mảnh ghép" logic. Câu hỏi phải gây bất ngờ (ví dụ: lãi nghìn tỷ mà vẫn thiếu tiền).
3. Không trùng các chủ đề đã làm:
{recent}
4. Đọc tận nơi ít nhất 2 nguồn gốc (trang chính thức, báo cáo, báo lớn) cho các con số sẽ dùng.

Trả về JSON:
{{"topic": "...", "question": "câu hỏi mở đầu", "pillar": "...", "why_now": "...",
  "pieces": ["mảnh ghép 1", "mảnh ghép 2", "mảnh ghép 3"],
  "facts": [{{"claim": "...", "number": "...", "source": "tên nguồn", "url": "https://...", "date": "YYYY-MM-DD"}}],
  "illustrative": "phần nào sẽ dùng số minh họa (nếu có) và vì sao"}}"""
    return llm.run(cfg, "tiktok-topic", [], user, system=_system(tcfg), max_tokens=6000, tools=SEARCH,
                   fixture=lambda: _fixture_topic())


def script(cfg, tcfg, brief, feedback=None):
    v = tcfg.get("video", {})
    lo, hi = v.get("min_seconds", 60), v.get("max_seconds", 90)
    user = f"""Viết kịch bản tập TikTok từ brief sau (chỉ dùng các facts trong brief, số khác phải là số minh họa và ghi rõ):
{json.dumps(brief, ensure_ascii=False, indent=1)}

Định dạng: video dọc {lo}-{hi} giây, giọng đọc AI, 7-10 beats. Mỗi beat = một câu/đoạn lời đọc + MỘT cảnh trên màn hình.
Tổng lời đọc khoảng {int(lo * SYL_PER_SEC)}-{int(hi * SYL_PER_SEC * 0.95)} âm tiết (tiếng Việt: 1 chữ = 1 âm tiết).
Cấu trúc:
- Beat 1 (hook, <= 4 giây đọc): đặt câu hỏi gây tò mò, có con số hoặc nghịch lý. Không chào hỏi.
- Beat 2: hé lộ câu trả lời ngắn hoặc con số gây sốc, hứa giải thích.
- Beat 3: "3 mảnh ghép" (list) để người xem biết lộ trình.
- Các beat giữa: mỗi mảnh ghép 1-2 beat, mỗi beat một hình trực quan (stat/bars/compare/stack/flow/timeline/doc), đổi kiểu cảnh liên tục.
- Beat áp chót: hệ quả cho túi tiền người xem.
- Beat cuối (takeaway): kết luận 1 câu đáng nhớ + gợi ý tập sau, sub = "Nội dung tham khảo, không phải lời khuyên đầu tư."
Lời đọc viết số bằng chữ số (9,17 triệu; 34%; 2026), câu ngắn, mỗi câu <= 20 chữ.
Mỗi cảnh có số liệu thật phải có "source"; số tự giả định thì note = "Số minh họa".
{SCENES_DOC}
Trả về JSON:
{{"topic": "...", "episode": "nhãn ngắn <= 6 chữ hiện ở góc video",
  "beats": [{{"say": "...", "scene": {{...}}}}],
  "caption": "caption TikTok 1-3 câu, có câu hỏi kéo bình luận, ghi 'không phải lời khuyên đầu tư' nếu nói về đầu tư",
  "hashtags": ["#...", "... 4-6 cái, tiếng Việt không dấu"],
  "sources": [{{"name": "...", "url": "..."}}]}}"""
    if feedback:
        user += "\n\nBản trước bị trả lại vì:\n" + "\n".join("- " + f for f in feedback) + "\nSửa hết các lỗi này."
    return llm.run(cfg, "tiktok-script", [], user, system=_system(tcfg), max_tokens=8000,
                   fixture=lambda: _fixture_script())


def check(cfg, tcfg, sc, brief):
    user = f"""Bạn là người kiểm chứng độc lập (fact-checker). Kịch bản dưới đây sắp được đăng lên TikTok.
Kiểm từng con số và từng khẳng định trong "say" và trong "scene" (kể cả nhãn, chú thích):
- Số thật: dùng web search mở nguồn gốc, xác nhận đúng số, đúng đơn vị, đúng kỳ (quý/năm), đúng chủ thể.
- Phép tính (tổng, %, chênh lệch): tự tính lại.
- Số minh họa: phải có note "Số minh họa" trên cảnh đó và lời đọc không được nói như thể là số thật.
- Không khuyến nghị mua/bán tài sản cụ thể, không hứa lợi nhuận, không gây hoang mang sai sự thật.
Nếu sai: sửa cả "say" lẫn "scene" cho đúng (giữ nguyên cấu trúc, cue phải vẫn khớp lời đọc). Nếu không kiểm chứng được: bỏ hoặc đổi thành số minh họa.
Brief gốc (nguồn người viết đã dùng):
{json.dumps(brief, ensure_ascii=False)}
Kịch bản:
{json.dumps(sc, ensure_ascii=False)}

Trả về JSON: {{"verdict": "pass" | "fixed" | "reject", "checked": [{{"claim": "...", "status": "ok|fixed|removed|illustrative", "source": "url"}}],
  "notes": "...", "script": {{...kịch bản cuối cùng, đầy đủ, cùng schema...}}}}
"reject" chỉ khi chủ đề sai từ gốc và không cứu được."""
    return llm.run(cfg, "tiktok-check", [], user, system=_system(tcfg), max_tokens=12000, tools=SEARCH,
                   fixture=lambda: {"verdict": "pass", "checked": [], "notes": "dry-run", "script": sc})


def episode(cfg, tcfg, history, today):
    """Returns (script, report dict). Raises if no publishable script could be made."""
    brief = topic(cfg, tcfg, history, today)
    log(f"tiktok topic: {brief.get('topic')}")
    sc, errs = None, None
    for attempt in range(3):
        sc = script(cfg, tcfg, brief, feedback=errs)
        errs = lint(sc, tcfg)
        if not errs:
            break
        log(f"tiktok script lint (try {attempt + 1}): {errs}")
    if errs:
        raise RuntimeError(f"script never passed lint: {errs}")
    chk = check(cfg, tcfg, sc, brief)
    if chk.get("verdict") == "reject":
        raise RuntimeError(f"fact-check rejected the episode: {chk.get('notes')}")
    final = chk.get("script") or sc
    errs = lint(final, tcfg)
    if errs:  # the checker's edits broke the format: ask the writer to repair once, keeping the checked facts
        log(f"tiktok post-check lint: {errs}")
        final = script(cfg, tcfg, {**brief, "checked_script": final, "facts_checked": chk.get("checked")}, feedback=errs)
        if lint(final, tcfg):
            raise RuntimeError(f"script broke after fact-check: {lint(final, tcfg)}")
    final["est_seconds"] = round(est_seconds(final), 1)
    return final, {"brief": brief, "check": {k: chk.get(k) for k in ("verdict", "checked", "notes")}}


# ------------------------------------------------------------------ dry-run fixtures
def _fixture_topic():
    return {"topic": "Vay 1 tỷ mua nhà trả bao nhiêu", "question": "Vay 1 tỷ, trả lại bao nhiêu?", "pillar": "Cơ chế",
            "pieces": ["Lãi ưu đãi", "Lãi thả nổi", "Dư nợ giảm dần"], "facts": [], "illustrative": "toàn bộ"}


def _fixture_script():
    from pathlib import Path
    p = Path(__file__).resolve().parents[2] / "design" / "tiktok" / "examples" / "vay-mua-nha.json"
    return json.loads(p.read_text(encoding="utf-8"))
