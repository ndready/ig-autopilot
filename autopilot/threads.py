"""Threads API client (graph.threads.net) + token storage that survives the 60-day expiry.

Token flow: the THREADS_ACCESS_TOKEN secret bootstraps it. Every weekly run
refreshes the token (allowed once it is 24h old, before it expires) and stores
the new one encrypted in data/threads_token.enc, keyed from IG_ACCESS_TOKEN,
so no one has to paste a token again. If the secret is replaced by a newer
token, the secret wins.
"""
import base64
import hashlib
import json
import os
import random
import time

import requests

from .config import DATA, DRY, log, read_json, write_json

BASE = "https://graph.threads.net/v1.0"
TOKEN_FILE = DATA / "threads_token.enc"


class ThreadsError(RuntimeError):
    pass


# ---------------- token storage ----------------
def _fernet():
    from cryptography.fernet import Fernet
    seed = os.environ.get("IG_ACCESS_TOKEN", "dry") + "|threads-token-v1"
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(seed.encode()).digest()))


def _h(s):
    return hashlib.sha256((s or "").encode()).hexdigest()[:16]


def load_token():
    secret = os.environ.get("THREADS_ACCESS_TOKEN", "")
    if DRY:
        return "dry-threads-token"
    stored = read_json(TOKEN_FILE, None)
    if stored and stored.get("bootstrap") == _h(secret):
        try:
            return _fernet().decrypt(stored["token"].encode()).decode()
        except Exception as e:  # key changed (IG token replaced): fall back to the secret
            log(f"threads token file unreadable ({type(e).__name__}), using secret")
    return secret


def save_token(token):
    secret = os.environ.get("THREADS_ACCESS_TOKEN", "")
    write_json(TOKEN_FILE, {"bootstrap": _h(secret), "saved": int(time.time()),
                            "token": _fernet().encrypt(token.encode()).decode()})


# ---------------- client ----------------
class Threads:
    def __init__(self, cfg):
        self.cfg = cfg
        self.token = load_token()
        self.uid = None
        self.calls = []

    def _req(self, method, path, **params):
        if DRY:
            self.calls.append((method, path, params))
            return _fake(method, path, params)
        params["access_token"] = self.token
        url = path if path.startswith("http") else f"{BASE}/{path}"
        for attempt in range(3):
            r = requests.request(method, url, params=params if method == "GET" else None,
                                 data=params if method != "GET" else None, timeout=60)
            if r.status_code >= 500:
                time.sleep(5 * (attempt + 1))
                continue
            j = r.json()
            if "error" in j:
                raise ThreadsError(f"{path}: {j['error'].get('message')} (code {j['error'].get('code')})")
            return j
        raise ThreadsError(f"{path}: server error {r.status_code}")

    def me(self):
        j = self._req("GET", "me", fields="id,username")
        self.uid = j["id"]
        return j

    def _uid(self):
        return self.uid or self.me()["id"]

    def _publish(self, creation_id, wait_media=True):
        # Meta: wait until the container is FINISHED before publishing (text posts too, or code 24)
        if wait_media:
            for _ in range(30):
                st = self._req("GET", creation_id, fields="status,error_message")
                if st.get("status") == "FINISHED":
                    break
                if st.get("status") in ("ERROR", "EXPIRED"):
                    raise ThreadsError(f"container {creation_id}: {st.get('error_message')}")
                time.sleep(0 if DRY else 5)
        for attempt in range(4):
            try:
                res = self._req("POST", f"{self._uid()}/threads_publish", creation_id=creation_id)
                break
            except ThreadsError as e:
                if "code 24" not in str(e) or attempt == 3:
                    raise
                time.sleep(0 if DRY else 10 * (attempt + 1))  # not ready yet
        info = self._req("GET", res["id"], fields="permalink")
        return {"id": res["id"], "permalink": info.get("permalink")}

    def post(self, text, topic_tag=None, poll=None, image_url=None, reply_to=None):
        p = {"text": text[:500]}
        if topic_tag:
            p["topic_tag"] = topic_tag.replace(".", "").replace("&", "and")[:50]
        if poll:
            keys = ["option_a", "option_b", "option_c", "option_d"]
            p["poll_attachment"] = json.dumps({k: o[:25] for k, o in zip(keys, poll[:4])})
        if reply_to:
            p["reply_to_id"] = reply_to
        if self.cfg.get("threads", {}).get("made_with_ai"):
            p["is_made_with_ai"] = "true"
        if image_url:
            p.update(media_type="IMAGE", image_url=image_url)
        else:
            p["media_type"] = "TEXT"
        c = self._req("POST", f"{self._uid()}/threads", **p)["id"]
        return self._publish(c)

    def my_posts(self, limit=50):
        return self._req("GET", f"{self._uid()}/threads",
                         fields="id,text,timestamp,permalink,media_type,is_reply", limit=limit).get("data", [])

    def insights(self, media_id):
        try:
            res = self._req("GET", f"{media_id}/insights", metric="views,likes,replies,reposts,quotes,shares")
        except ThreadsError:
            return {}
        out = {}
        for d in res.get("data", []):
            v = (d.get("values") or [{}])[0].get("value")
            out[d["name"]] = v if v is not None else d.get("total_value", {}).get("value")
        return out

    def replies(self, media_id):
        return self._req("GET", f"{media_id}/replies",
                         fields="id,text,username,timestamp", reverse="false").get("data", [])

    def refresh_token(self):
        if DRY:
            return "dry-threads-token"
        j = self._req("GET", "https://graph.threads.net/refresh_access_token", grant_type="th_refresh_token")
        tok = j["access_token"]
        save_token(tok)
        self.token = tok
        days = int(j.get("expires_in", 0)) // 86400
        log(f"threads token refreshed, valid {days} days")
        return days


_rng = random.Random(11)


def _fake(method, path, params):
    if method == "POST":
        return {"id": str(_rng.randint(10**16, 10**17))}
    f = params.get("fields", "")
    if path == "me":
        return {"id": "dry-threads-user", "username": "nd.ready"}
    if f.startswith("status"):
        return {"status": "FINISHED"}
    if f == "permalink":
        return {"permalink": f"https://www.threads.com/@nd.ready/post/DRY{path[-5:]}"}
    if path.endswith("/threads"):
        return {"data": [{"id": f"th{i}", "text": t, "timestamp": f"2026-11-{28 - i:02d}T16:00:00+0000",
                          "permalink": f"https://www.threads.com/@nd.ready/post/th{i}", "media_type": "TEXT_POST",
                          "is_reply": False} for i, t in enumerate([
            "Three $25 pay-later plans are one $75 bill nobody budgeted for.",
            "What's the one subscription you'd keep if you could only keep one?",
            "Cutting lattes won't fix your month. Your 3 biggest bills will.",
            "Paid monthly or every two weeks?"])]}
    if path.endswith("/insights"):
        return {"data": [{"name": m, "values": [{"value": _rng.randint(0, 400 if m == "views" else 30)}]}
                         for m in params["metric"].split(",")]}
    if path.endswith("/replies"):
        return {"data": [
            {"id": f"{path}-r1", "text": "Netflix, no contest", "username": "kai.saves", "timestamp": "2026-12-01T16:10:00+0000"},
            {"id": f"{path}-r2", "text": "Follow for follow?", "username": "promo_bot_77", "timestamp": "2026-12-01T16:12:00+0000"},
        ]}
    return {}
