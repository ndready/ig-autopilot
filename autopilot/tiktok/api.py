"""TikTok Content Posting API (open.tiktokapis.com v2) + token storage.

Two ways to post (config tiktok.publish.mode):
  inbox   video lands in the creator's TikTok inbox as a draft; they open the notification and tap Post.
          Works as soon as the app is approved for video.upload, no posting audit needed.
  direct  video is posted straight to the profile (scope video.publish). Until TikTok's Content Posting
          audit passes, TikTok forces these posts to private ("SELF_ONLY"), so keep `inbox` until then.

Tokens: an access token lives 24h, a refresh token up to a year. The bootstrap comes from the one-time
`tiktok-auth` workflow (authorization code -> tokens) or the TIKTOK_REFRESH_TOKEN secret. Every refresh
returns a refresh token that we store encrypted in data/tiktok_token.enc (key derived from
TIKTOK_CLIENT_SECRET), so nobody has to paste tokens again.
"""
import base64
import hashlib
import json
import os
import time
from pathlib import Path

import requests

from ..config import DATA, DRY, log, read_json, write_json

API = "https://open.tiktokapis.com/v2"
AUTH_URL = "https://www.tiktok.com/v2/auth/authorize/"
TOKEN_FILE = DATA / "tiktok_token.enc"
SCOPES = "user.info.basic,video.upload,video.publish"


class TikTokError(RuntimeError):
    pass


def _env(n):
    return (os.environ.get(n) or "").strip()


def _fernet():
    from cryptography.fernet import Fernet
    seed = _env("TIKTOK_CLIENT_SECRET") + "|tiktok-token-v1"
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(seed.encode()).digest()))


def configured():
    return bool(_env("TIKTOK_CLIENT_KEY") and _env("TIKTOK_CLIENT_SECRET") and (TOKEN_FILE.exists() or _env("TIKTOK_REFRESH_TOKEN")))


def authorize_url(redirect_uri, state="mo-xe-90s"):
    from urllib.parse import urlencode
    return AUTH_URL + "?" + urlencode({"client_key": _env("TIKTOK_CLIENT_KEY"), "scope": SCOPES, "response_type": "code",
                                       "redirect_uri": redirect_uri, "state": state})


def _token_call(data):
    r = requests.post(f"{API}/oauth/token/", data={"client_key": _env("TIKTOK_CLIENT_KEY"),
                                                   "client_secret": _env("TIKTOK_CLIENT_SECRET"), **data},
                      headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=60)
    j = r.json()
    if r.status_code >= 400 or "access_token" not in j:
        raise TikTokError(f"token: {j.get('error')}: {j.get('error_description') or j}")
    return j


def _save(j):
    payload = {"refresh_token": j["refresh_token"], "access_token": j["access_token"],
               "access_expires": int(time.time()) + int(j.get("expires_in", 86400)) - 300,
               "refresh_expires": int(time.time()) + int(j.get("refresh_expires_in", 31536000)),
               "open_id": j.get("open_id"), "scope": j.get("scope")}
    write_json(TOKEN_FILE, {"saved": int(time.time()), "open_id": j.get("open_id"), "scope": j.get("scope"),
                            "refresh_expires": payload["refresh_expires"],
                            "token": _fernet().encrypt(json.dumps(payload).encode()).decode()})
    return payload


def exchange_code(code, redirect_uri):
    """One-time: authorization code from the callback page -> stored tokens."""
    j = _token_call({"code": code.strip(), "grant_type": "authorization_code", "redirect_uri": redirect_uri})
    p = _save(j)
    log(f"tiktok: authorized open_id={p['open_id']} scope={p['scope']}")
    return p


def access_token():
    if DRY:
        return "dry-tiktok-token"
    stored = read_json(TOKEN_FILE, None)
    tok = None
    if stored:
        try:
            tok = json.loads(_fernet().decrypt(stored["token"].encode()).decode())
        except Exception as e:
            log(f"tiktok token file unreadable ({type(e).__name__}); using TIKTOK_REFRESH_TOKEN")
    if tok and tok.get("access_expires", 0) > time.time():
        return tok["access_token"]
    refresh = (tok or {}).get("refresh_token") or _env("TIKTOK_REFRESH_TOKEN")
    if not refresh:
        raise TikTokError("no TikTok token yet: run the 'tiktok-auth' workflow once")
    p = _save(_token_call({"grant_type": "refresh_token", "refresh_token": refresh}))
    days = (p["refresh_expires"] - time.time()) / 86400
    log(f"tiktok: access token refreshed (refresh token valid {days:.0f} more days)")
    return p["access_token"]


class TikTok:
    def __init__(self):
        self.token = access_token()

    def _post(self, path, body):
        if DRY:
            log(f"tiktok dry-run POST {path}")
            return {"publish_id": "dry-publish", "upload_url": "https://dry", "privacy_level_options": ["SELF_ONLY"],
                    "creator_username": "dry", "max_video_post_duration_sec": 600, "status": "SEND_TO_USER_INBOX"}
        for attempt in range(3):
            r = requests.post(f"{API}{path}", headers={"Authorization": f"Bearer {self.token}",
                                                       "Content-Type": "application/json; charset=UTF-8"},
                              data=json.dumps(body, ensure_ascii=False).encode("utf-8"), timeout=60)
            if r.status_code >= 500 or r.status_code == 429:
                time.sleep(10 * (attempt + 1))
                continue
            j = r.json()
            err = j.get("error") or {}
            if err.get("code") not in (None, "ok"):
                raise TikTokError(f"{path}: {err.get('code')}: {err.get('message')} (log_id {err.get('log_id')})")
            return j.get("data") or {}
        raise TikTokError(f"{path}: HTTP {r.status_code}")

    def _upload(self, url, path):
        if DRY:
            return
        data = Path(path).read_bytes()
        n = len(data)
        r = requests.put(url, data=data, timeout=600,
                         headers={"Content-Type": "video/mp4", "Content-Length": str(n), "Content-Range": f"bytes 0-{n - 1}/{n}"})
        if r.status_code not in (200, 201):
            raise TikTokError(f"upload: HTTP {r.status_code} {r.text[:300]}")

    @staticmethod
    def _source(path):
        n = Path(path).stat().st_size if not DRY or Path(path).exists() else 1
        if n > 64 * 1024 * 1024:
            raise TikTokError("video over 64 MB: chunked upload not implemented")
        return {"source": "FILE_UPLOAD", "video_size": n, "chunk_size": n, "total_chunk_count": 1}

    def creator_info(self):
        return self._post("/post/publish/creator_info/query/", {})

    def send_to_inbox(self, video_path):
        d = self._post("/post/publish/inbox/video/init/", {"source_info": self._source(video_path)})
        self._upload(d["upload_url"], video_path)
        log(f"tiktok: uploaded to inbox, publish_id={d['publish_id']}")
        return d["publish_id"]

    def direct_post(self, video_path, title, privacy, ai=True, cover_ms=1000):
        info = self.creator_info()
        opts = info.get("privacy_level_options") or []
        if privacy not in opts:
            log(f"tiktok: privacy {privacy} not allowed for this app/account (options {opts}); using {opts[0] if opts else 'SELF_ONLY'}")
            privacy = opts[0] if opts else "SELF_ONLY"
        post_info = {"title": title[:2200], "privacy_level": privacy, "disable_duet": False, "disable_comment": False,
                     "disable_stitch": False, "video_cover_timestamp_ms": cover_ms}
        if ai:
            post_info["is_aigc"] = True
        d = self._post("/post/publish/video/init/", {"post_info": post_info, "source_info": self._source(video_path)})
        self._upload(d["upload_url"], video_path)
        log(f"tiktok: direct post started, publish_id={d['publish_id']} privacy={privacy}")
        return d["publish_id"], privacy

    def status(self, publish_id, wait=True):
        for _ in range(30 if wait else 1):
            d = self._post("/post/publish/status/fetch/", {"publish_id": publish_id})
            st = d.get("status")
            if st in ("PUBLISH_COMPLETE", "SEND_TO_USER_INBOX", "FAILED") or not wait:
                return d
            time.sleep(0 if DRY else 10)
        return d
