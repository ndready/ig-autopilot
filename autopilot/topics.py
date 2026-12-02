"""Topic sources for the weekly plan: seasonal calendar + real questions from Reddit.
Competitor outliers and our own winners come from outliers.json / learning.json."""
import re
import xml.etree.ElementTree as ET

import requests

from .config import log

SEASONAL = {
    1: ["new-year budget reset", "January bills after holiday spending", "no-spend month challenges"],
    2: ["US tax refund: what to do with it", "Valentine's spending without guilt", "W-4 check after a new job"],
    3: ["tax season basics for first-time filers", "spring cleaning your subscriptions", "quarter check-in on savings"],
    4: ["US tax deadline (April 15)", "what a refund really is", "emergency fund for car repairs"],
    5: ["summer travel budget", "graduation: first paycheck habits", "wedding season costs"],
    6: ["mid-year money check", "summer plans on a budget", "first apartment costs"],
    7: ["Prime Day and sale traps", "mid-year subscription audit", "summer bills (AC, travel)"],
    8: ["back-to-school costs", "student loan basics", "fall budget reset"],
    9: ["autumn bills", "car insurance shopping", "Q4 savings sprint"],
    10: ["holiday budget planning early", "open enrollment (US benefits)", "Halloween and impulse buys"],
    11: ["Black Friday and Cyber Monday traps", "holiday gift budget", "buy-now-pay-later at checkout"],
    12: ["holiday spending and BNPL", "year-end money review", "January bill shock prevention"],
}

SUBS = ["personalfinance", "povertyfinance", "Frugal", "budget"]
UA = {"User-Agent": "ig-autopilot/1.0 (topic research; contact via github ndready/ig-autopilot)"}


def seasonal(month):
    return SEASONAL.get(month, [])


def reddit_questions(limit=12):
    """Top posts of the week from money subreddits via public RSS. Best-effort: [] on failure."""
    out = []
    for sub in SUBS:
        try:
            r = requests.get(f"https://www.reddit.com/r/{sub}/top/.rss?t=week&limit=10", headers=UA, timeout=20)
            if r.status_code != 200:
                log(f"topics: r/{sub} {r.status_code}")
                continue
            root = ET.fromstring(r.content)
            ns = {"a": "http://www.w3.org/2005/Atom"}
            for e in root.findall("a:entry", ns)[:10]:
                title = (e.findtext("a:title", default="", namespaces=ns) or "").strip()
                if title and not re.search(r"\b(weekly|thread|megathread|discussion)\b", title, re.I):
                    out.append({"sub": sub, "title": title[:160]})
        except Exception as e:  # never block planning on Reddit
            log(f"topics: r/{sub} failed: {e}")
    return out[:limit * len(SUBS)]


def web_research(cfg, start):
    """Weekly: what US money questions are hot right now (news, deadlines, rate changes, viral debates).
    Uses Claude's web search tool; returns [] if it is not available."""
    from . import llm
    try:
        res = llm.run(cfg, "research", [("ig-viral", [])],
                      f"Research the week of {start.isoformat()} for a US personal-finance 'money habits' account "
                      "(budgeting, paychecks, debt, saving, everyday spending; no investing tips). Search the web for: "
                      "money news people will talk about this week, deadlines and seasonal money events, price or rate "
                      "changes that hit everyday budgets, and money debates going viral on social media. "
                      "Return 8-12 content ideas. Each: the idea, why now (one line), a worked $ angle, and the source URL. "
                      "Only use facts you found; skip anything you cannot source.\n"
                      "Return JSON: {\"ideas\": [{\"idea\", \"why_now\", \"angle\", \"source\"}]}",
                      fixture=lambda: {"ideas": [{"idea": "Holiday return windows close", "why_now": "January returns",
                                                  "angle": "$180 of gifts you can still return", "source": "https://example.com"}]},
                      max_tokens=6000, tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": 6}])
        return res.get("ideas", [])[:12]
    except Exception as e:  # research must never block the week
        log(f"topics: web research skipped: {e}")
        return []
