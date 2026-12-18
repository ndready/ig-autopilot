"""Claude API wrapper. Each task runs one ig-agent skill unattended and returns JSON."""
import json
import os
import re
import time

import requests
import yaml

from .config import DATA, DRY, SKILLS, log

API = "https://api.anthropic.com/v1/messages"


def _skill_text(name, extras=()):
    d = SKILLS / name
    parts = [(d / "SKILL.md").read_text(encoding="utf-8")]
    for rel in extras:
        p = (d / rel).resolve()
        parts.append(f"\n--- reference file {rel} ---\n" + p.read_text(encoding="utf-8"))
    return "\n".join(parts)


def system_prompt(cfg, skills):
    """skills: list of (skill_name, [extra reference files])."""
    blocks = [
        "You are running Instagram skills in UNATTENDED AUTOPILOT mode for the account below. "
        "There is no human to ask: never ask questions, make the best call and keep going. "
        "Never invent personal results, clients or statistics for the account owner. "
        "Write the way the voice section says. Return ONLY one JSON object, no prose, no code fences.",
        "=== NICHE PROFILE (config/niche.yaml) ===\n"
        + yaml.safe_dump({k: cfg[k] for k in ("account", "audience", "voice", "offer")}, allow_unicode=True, sort_keys=False),
    ]
    for name, extras in skills:
        blocks.append(f"=== SKILL: {name} ===\n" + _skill_text(name, extras))
    pb = DATA / "playbook.md"
    if pb.exists():
        blocks.append("=== PLAYBOOK (learned from our own results; follow it) ===\n" + pb.read_text(encoding="utf-8"))
    return "\n\n".join(blocks)


def _extract_json(text):
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            raise
        return json.loads(m.group(0))


def run(cfg, task, skills, user, fixture=None, max_tokens=8000, tools=None, system=None):
    """Run one task. In dry-run, returns fixture() instead of calling the API.
    `system` replaces the Instagram system prompt (used by the TikTok pipeline)."""
    if DRY:
        log(f"llm[{task}] dry-run fixture")
        return fixture() if fixture else {}
    key = os.environ["ANTHROPIC_API_KEY"]
    body = {
        "model": cfg["automation"].get("model", "claude-sonnet-5-5"),
        "max_tokens": max_tokens,
        "system": system or system_prompt(cfg, skills),
        "messages": [{"role": "user", "content": user}],
    }
    if tools:
        body["tools"] = tools
    headers = {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
    last = None
    for attempt in range(6):
        r = requests.post(API, headers=headers, json=body, timeout=300)
        if r.status_code in (429, 500, 502, 503, 529):
            last = r.text
            time.sleep(10 * (attempt + 1))
            continue
        if r.status_code >= 400:
            raise RuntimeError(f"llm[{task}] HTTP {r.status_code}: {r.text[:500]}")
        j = r.json()
        if j.get("stop_reason") == "pause_turn":  # server tool (web search) still working: let it continue
            body["messages"] = body["messages"][:1] + [{"role": "assistant", "content": j["content"]}]
            last = "pause_turn"
            continue
        text = "".join(b.get("text", "") for b in j["content"] if b.get("type") == "text")
        if j.get("stop_reason") == "max_tokens" and body["max_tokens"] < 32000:
            body["max_tokens"] = min(32000, body["max_tokens"] * 2)  # cut off: retry with more room
            last = f"cut off at max_tokens (blocks: {[b.get('type') for b in j['content']]}, {len(text)} chars)"
            log(f"llm[{task}] {last}, retrying with {body['max_tokens']}")
            continue
        if not text.strip():
            last = f"empty reply, stop_reason={j.get('stop_reason')}, blocks={[b.get('type') for b in j['content']]}"
            log(f"llm[{task}] {last}")
            continue
        try:
            out = _extract_json(text)
            log(f"llm[{task}] ok")
            return out
        except json.JSONDecodeError:
            last = text[:500]
            body["messages"] = body["messages"][:1] + [
                {"role": "assistant", "content": text},
                {"role": "user", "content": "That was not valid JSON. Return the same content as one valid JSON object only."},
            ]
    raise RuntimeError(f"llm[{task}] failed: {last}")
