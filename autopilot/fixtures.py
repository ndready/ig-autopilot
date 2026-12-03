"""Canned skill outputs used only in dry-run mode (AUTOPILOT_DRY=1), so the whole
pipeline can be tested end to end without API keys. Real runs never use these."""

TOPICS = [
    ("reel", "Pay yourself first", "Saving what's left never works because nothing is left", 2,
     "Stop saving what's left at the end of the month."),
    ("carousel", "The 5-blank budget", "A one-page budget anyone can fill in 10 minutes", 9,
     "Steal this 5-line budget. It took me two years."),
    ("reel", "Your first emergency fund", "Start with $500, not 6 months of expenses", 3,
     "Nobody tells you your first emergency fund is $500."),
    ("carousel", "Fix the 3 big bills", "Rent, car and phone beat cutting lattes", 22,
     "Cutting lattes won't save you. These 3 bills will."),
    ("reel", "Safe-to-spend number", "One number to check instead of your balance", 18,
     "This one number tells me what I can spend today."),
    ("carousel", "BNPL math", "What 4 easy payments really cost across a year", 6,
     "Here's what 'four easy payments' cost me in a year."),
]


def plan(slots):
    posts = []
    for i, s in enumerate(slots):
        fmt, topic, angle, fid, hook = TOPICS[i % len(TOPICS)]
        posts.append({"date": s["date"], "time": s["time"], "format": s["format"], "topic": topic,
                      "angle": angle, "pillar": ["paycheck_math", "spending_traps", "first_1000", "debt_basics", "guilt_free"][i % 5], "score": 80 + i, "hook_formula": fid,
                      "hook": hook, "source": "outlier remix" if fid in (9, 22) else "audience pain"})
    ideas = [{"idea": t[1] + ": " + t[2], "source": "outlier" if t[3] in (9, 22) else "reddit", "score": 80 + i,
              "demand": 24, "sendability": 24, "math": 16, "fit": 16} for i, t in enumerate(TOPICS)]
    return {"ideas": ideas, "posts": posts, "engage": [
        {"username": "humphreytalks", "role": "reach", "why": "same audience, big reach"},
        {"username": "thebudgetmom", "role": "reach", "why": "budgeting-first audience"},
        {"username": "moneywithkatie", "role": "peer", "why": "reply-friendly comment section"},
    ], "notes": "Two outlier hooks reused (#9, #22)."}


def carousel(spec):
    return {
        "hooks": [
            {"formula": spec.get("hook_formula", 9), "text": spec["hook"], "score": 84},
            {"formula": 5, "text": "Budgeting took me 2 hours. Now it's 10 minutes.", "score": 76},
            {"formula": 3, "text": "Nobody tells you a budget fits on one page.", "score": 68},
        ],
        "slides": [
            {"template": "cover", "kicker": "paycheck math", "hook": spec["hook"], "sub": "One page. Five blanks. Ten minutes on payday."},
            {"template": "step", "label": "why", "title": "Apps want ==every== coffee logged", "body": "You quit by week 3. A page takes 10 minutes."},
            {"template": "step", "label": "line 1", "title": "Write what lands", "math": ["Take-home [+$2,400]"]},
            {"template": "step", "label": "line 2", "title": "Bills leave first", "math": ["Rent [-$1,100]", "Phone + wifi [-$120]", "Car [-$280]", "= [-$1,500]"]},
            {"template": "step", "label": "line 3", "title": "Pay ==future you==", "math": ["Savings [-$200]"]},
            {"template": "step", "label": "line 4", "title": "Fun money, no guilt", "math": ["Fun [-$300]"]},
            {"template": "step", "label": "the trick", "title": "One number a day", "math": ["$400 / 30 days", "= about $13 a day"]},
            {"template": "table", "title": "Your whole page", "rows": [["Take-home", "[+$2,400]"], ["Bills", "[-$1,500]"], ["Savings", "[-$200]"], ["Fun", "[-$300]"]], "total": ["Left to spend", "[+$400]"]},
            {"template": "cta", "title": "Send this to the friend who quits budget apps", "body": "Examples, not advice."},
        ],
        "caption": "A budget doesn't need 40 categories. Mine has five.\n\nI kept quitting apps because they wanted every coffee logged. This page takes ten minutes on payday and that's it.\n\nIncome, fixed bills, savings first, fun money, and one safe-to-spend number for the rest of the month.\n\nNumbers are examples, not advice. Save this for your next payday.",
        "hashtags": ["#budgeting", "#moneytips", "#savingmoney", "#personalfinance"],
        "alt_text": "Carousel explaining a five-part one-page budget.",
    }


def reel(spec):
    return {
        "hooks": [
            {"formula": spec.get("hook_formula", 2), "text": spec["hook"], "score": 82},
            {"formula": 12, "text": "\"I'll save what's left.\" There's never anything left.", "score": 71},
            {"formula": 19, "text": "Do this before your next payday.", "score": 58},
        ],
        "beats": [
            {"t": 0, "line": "Stop saving what's left at the end of the month.", "text": spec["hook"]},
            {"t": 3, "line": "Because at the end of the month, there is nothing left. There never is. Rent, food, one dinner out, and it's gone.", "text": "There's never anything left"},
            {"t": 9, "line": "So flip the order. Say you take home $2,400. The day it lands, move $200 to savings first.", "text": "Payday: $200 moves first"},
            {"t": 15, "line": "That's $2,400 minus $200. You now live on $2,200, and you never even see the rest.", "text": "$2,400 - $200 = $2,200"},
            {"t": 21, "line": "Then spend the rest however you want. No guilt, no tracking every coffee.", "text": "Spend the rest. No guilt."},
            {"t": 26, "line": "Do that for a year and you have $2,400 saved without trying. Send this to the friend who always says next month.", "text": "Send this to that friend", "cta": True},
        ],
        "cover_text": "Stop saving what's left",
        "caption": "Saving what's left at the end of the month never works, because nothing is left.\n\nFlip the order. The day you're paid, move savings first, even $50. Then spend the rest without the guilt.\n\nNumbers are examples, not advice. Follow for one money habit a day.",
        "hashtags": ["#savingmoney", "#budgetingtips", "#moneyhabits"],
    }


def viral(outliers):
    out = []
    for o in outliers:
        out.append({"id": o["id"], "formula_id": 9, "formula": "The Steal", "hook": o["caption"][:90],
                    "hook_score": 78, "why_it_worked": "Concrete asset + time cost makes it save-worthy.",
                    "your_version": "Steal this 5-line budget. It took me two years of broke Fridays."})
    return {"outliers": out}


def comments(items):
    return {"comments": [{"username": it["username"], "comment": "Same here: the day I moved savings to payday, the end-of-month panic stopped."} for it in items]}


def replies(items):
    out = []
    for c in items:
        t = c["text"].lower()
        if "promote" in t:
            out.append({"id": c["id"], "tag": "SPAM", "reply": None})
        elif "tracker" in t:
            out.append({"id": c["id"], "tag": "LEAD", "reply": f"It's the first link in my bio, @{c['username']}. Are you paid monthly or weekly?"})
        elif "?" in t:
            out.append({"id": c["id"], "tag": "QUESTION", "reply": "Yes. Do the savings move every payday instead of monthly, same rule, smaller amounts."})
        else:
            out.append({"id": c["id"], "tag": "CRITIC", "reply": "Fair, NYC rent breaks 50/30/20. Use the order, not the percentages: savings first, then rent, then the rest."})
    return {"replies": out}


def audit(_):
    return {
        "report_md": "## Works\n- Reels with #2 Negative Command hooks: above median views (directional, 3 posts)\n\n## Stop\n- Hooks with no number\n\n## Try\n- Carousels with a template slide on Tue/Thu",
        "rules": ["Every hook carries a number or a named thing.", "Keep reels under 20 seconds.", "One template slide in every carousel."],
        "profile": {"score": 46, "rewrites": {"name_field": "Your Name | Budgeting basics", "bio": "Save your first $1k on a normal salary\nOne-page system, no spreadsheets\nFree tracker below"}},
    }
