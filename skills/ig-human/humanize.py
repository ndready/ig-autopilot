#!/usr/bin/env python3
"""
humanize.py - strip the machine fingerprint from a draft and score it.

  python3 humanize.py draft.txt            # cleaned text + report
  python3 humanize.py - < draft.txt        # stdin
  python3 humanize.py draft.txt --json     # machine-readable
  python3 humanize.py draft.txt --check    # score only, exit 1 if FAIL

Local heuristics only. It cannot promise what any AI detector says; it
removes the things they all key on: invisible characters, em dashes,
stock vocabulary, uniform sentence length and bait closers.
"""
import argparse, json, os, re, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
LEX = json.load(open(os.path.join(HERE, "slop.json"), encoding="utf-8"))
PASS = 75


def _case_like(src, rep):
    if not rep:
        return rep
    return rep[0].upper() + rep[1:] if src[:1].isupper() else rep


def clean(text):
    fixes = []
    for ch in LEX["invisible"]:
        if ch in text:
            fixes.append(f"invisible U+{ord(ch):04X} x{text.count(ch)}")
            text = text.replace(ch, "")
    for ch in LEX["spaces"]:
        if ch in text:
            fixes.append(f"odd space U+{ord(ch):04X}")
            text = text.replace(ch, " ")
    # em dash between words -> comma; at line start -> keep list dash
    if "—" in text:
        fixes.append(f"em dash x{text.count(chr(0x2014))}")
        text = re.sub(r"\s*—\s*", ", ", text)
    for k, v in LEX["punctuation"].items():
        if k != "—" and k in text:
            text = text.replace(k, v)
    for phrase in sorted(LEX["replace"], key=len, reverse=True):
        pat = re.compile(r"\b" + re.escape(phrase) + r"\b", re.IGNORECASE)
        if pat.search(text):
            fixes.append(f"'{phrase}'")
            text = pat.sub(lambda m: _case_like(m.group(0), LEX["replace"][phrase]), text)
    for closer in LEX["bait_closers"]:
        if closer.lower() in text.lower():
            fixes.append(f"bait closer '{closer}'")
            text = re.sub(re.escape(closer), "", text, flags=re.IGNORECASE)
    text = re.sub(r"[ \t]+([,.!?])", r"\1", text)
    text = re.sub(r",\s*,", ",", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text, fixes


def score(text):
    sents = [s.strip() for s in re.split(r"[.!?\n]+", text) if len(s.split()) > 2]
    words = re.findall(r"[A-Za-z']+", text)
    nw = max(len(words), 1)
    checks = {}
    # 1 burstiness: human writing varies sentence length
    if len(sents) >= 3:
        lens = [len(s.split()) for s in sents]
        cv = statistics.pstdev(lens) / max(statistics.mean(lens), 1)
        checks["rhythm"] = min(100, round(cv / 0.6 * 100))
    else:
        checks["rhythm"] = 70
    # 2 concreteness: numbers, money, names
    concrete = len(re.findall(r"\$?\d[\d,.]*%?", text)) + len(re.findall(r"(?<!^)(?<![.!?]\s)\b[A-Z][a-z]{2,}", text))
    checks["concrete"] = min(100, round(concrete / max(len(sents), 1) * 70))
    # 3 vocabulary
    hits = sum(len(re.findall(r"\b" + re.escape(p) + r"\b", text, re.IGNORECASE)) for p in LEX["replace"])
    checks["vocabulary"] = max(0, 100 - hits * 25)
    # 4 typography
    typo = sum(text.count(c) for c in LEX["invisible"] + ["—"])
    checks["typography"] = max(0, 100 - typo * 30)
    # 5 voice: contractions and pronouns
    contr = len(re.findall(r"\b\w+'(?:s|t|re|ve|ll|d|m)\b", text, re.IGNORECASE))
    pron = len(re.findall(r"\b(i|me|my|we|our|you|your)\b", text, re.IGNORECASE))
    checks["voice"] = min(100, round((contr * 2 + pron) / nw * 600))
    opener_pen = any(text.strip().lower().startswith(o.lower()) for o in LEX["banned_openers"])
    total = round(statistics.mean(checks.values())) - (15 if opener_pen else 0)
    return {"score": max(0, total), "checks": checks, "banned_opener": opener_pen,
            "verdict": "PASS" if total >= PASS else "FAIL"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    raw = sys.stdin.read() if a.path == "-" else open(a.path, encoding="utf-8").read()
    out, fixes = clean(raw)
    rep = score(out)
    if a.json:
        print(json.dumps({"text": out, "fixes": fixes, **rep}, ensure_ascii=False, indent=2))
    elif a.check:
        print(f"{rep['verdict']} {rep['score']}  {rep['checks']}")
    else:
        print(out)
        print("\n---")
        print(f"humanizer: {len(fixes)} artefacts stripped, human score {rep['score']} {rep['verdict']}")
        for k, v in rep["checks"].items():
            print(f"  {k:<11}{v}")
    if a.check and rep["verdict"] == "FAIL":
        sys.exit(1)


if __name__ == "__main__":
    main()
