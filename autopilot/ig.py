"""Instagram Graph API client (Instagram API with Facebook Login).

Only official endpoints: content publishing, own insights, own comments,
and Business Discovery for public Business/Creator accounts.
"""
import json
import os

from . import tokens
import random
import time

import requests

from .config import DRY, log


class IGError(RuntimeError):
    pass


class IG:
    def __init__(self, cfg):
        self.v = cfg["automation"].get("graph_version", "v25.0")
        self.base = f"https://graph.facebook.com/{self.v}"
        self.user = os.environ.get("IG_USER_ID", "dry-user")
        self.token = tokens.get("IG_ACCESS_TOKEN")
        self.calls = []  # dry-run record

    # ---------- transport ----------
    def _req(self, method, path, _retry=True, **params):
        if DRY:
            self.calls.append((method, path, params))
            return _fake(method, path, params)
        params["access_token"] = self.token
        url = f"{self.base}/{path}"
        for attempt in range(3):
            r = requests.request(method, url, params=params if method == "GET" else None,
                                 data=params if method != "GET" else None, timeout=60)
            if r.status_code >= 500:
                if not _retry:  # a publish call may have gone through: never send it twice
                    raise IGError(f"{path}: server error {r.status_code} (not retried)")
                time.sleep(5 * (attempt + 1))
                continue
            j = r.json()
            if "error" in j:
                raise IGError(f"{path}: {j['error'].get('message')} (code {j['error'].get('code')})")
            return j
        raise IGError(f"{path}: server error {r.status_code}")

    def _wait(self, container, timeout=600):
        t0 = time.time()
        while True:
            st = self._req("GET", container, fields="status_code,status")
            code = st.get("status_code")
            if code == "FINISHED":
                return
            if code in ("ERROR", "EXPIRED"):
                raise IGError(f"container {container}: {st.get('status')}")
            if time.time() - t0 > timeout:
                raise IGError(f"container {container}: timed out")
            time.sleep(0 if DRY else 8)

    def _publish(self, container, caption=None):
        self._wait(container)
        try:
            res = self._req("POST", f"{self.user}/media_publish", _retry=False, creation_id=container)
        except IGError as e:
            # 2026-12-06: media_publish answered "request limit reached" although the post went live, and the
            # retry posted the same carousel 3 times. Ask the container whether it was published before failing.
            try:
                st = self._req("GET", container, fields="status_code").get("status_code")
            except IGError:
                st = None
            found = self.find_published(caption) if (st == "PUBLISHED" and caption) else None
            if found:
                log(f"ig: media_publish errored ({e}) but the post is live: {found.get('permalink')}")
                return found
            if st == "PUBLISHED":
                raise IGError(f"{e} [container already PUBLISHED; not retrying]") from e
            raise
        mid = res["id"]
        try:
            info = self._req("GET", mid, fields="permalink")
        except IGError:  # the post is live; a missing permalink must not trigger a re-post
            info = {}
        return {"id": mid, "permalink": info.get("permalink")}

    def find_published(self, caption, since=None):
        """Our own recent post with this caption (published, maybe by an attempt that reported an error)."""
        if not caption or DRY:
            return None
        key = " ".join(caption.split())[:120]
        try:
            media = self.my_media(12)
        except IGError:
            return None
        for m in media:
            if since and (m.get("timestamp") or "") < since:
                continue
            if " ".join((m.get("caption") or "").split())[:120] == key:
                return {"id": m["id"], "permalink": m.get("permalink")}
        return None

    # ---------- publishing ----------
    def publish_carousel(self, image_urls, caption):
        kids = []
        for u in image_urls[:10]:
            kids.append(self._req("POST", f"{self.user}/media", image_url=u, is_carousel_item="true")["id"])
        for k in kids:
            self._wait(k)
        c = self._req("POST", f"{self.user}/media", media_type="CAROUSEL", children=",".join(kids), caption=caption)["id"]
        return self._publish(c, caption)

    def publish_image(self, image_url, caption):
        c = self._req("POST", f"{self.user}/media", image_url=image_url, caption=caption)["id"]
        return self._publish(c, caption)

    def reel_container(self, video_url, caption, cover_url=None, trial=False):
        """Create (but do not publish) a reel container. trial=True: shown to non-followers first and
        auto-shared with followers if it performs (graduation_strategy SS_PERFORMANCE)."""
        p = dict(media_type="REELS", video_url=video_url, caption=caption, share_to_feed="true")
        if cover_url:
            p["cover_url"] = cover_url
        if trial:
            p["trial_params"] = json.dumps({"graduation_strategy": "SS_PERFORMANCE"})
        return self._req("POST", f"{self.user}/media", **p)["id"]

    def publish_reel(self, video_url, caption, cover_url=None, trial=False):
        c = self.reel_container(video_url, caption, cover_url, trial)
        res = self._publish(c, caption)
        res["trial"] = trial
        return res

    def publish_story(self, image_url):
        c = self._req("POST", f"{self.user}/media", media_type="STORIES", image_url=image_url)["id"]
        return self._publish(c)

    # ---------- reading ----------
    def profile(self):
        return self._req("GET", self.user, fields="username,name,biography,website,followers_count,follows_count,media_count")

    def my_media(self, limit=30):
        return self._req("GET", f"{self.user}/media",
                         fields="id,caption,media_type,media_product_type,timestamp,permalink,like_count,comments_count",
                         limit=limit).get("data", [])

    def insights(self, media_id, product_type):
        metrics = ["reach", "saved", "shares", "views", "total_interactions", "follows", "profile_visits"]
        if product_type == "REELS":
            metrics = ["reach", "saved", "shares", "views", "total_interactions", "ig_reels_avg_watch_time"]
        try:
            res = self._req("GET", f"{media_id}/insights", metric=",".join(metrics))
        except IGError:
            res = {"data": []}
            for m in metrics:  # some metrics are not available on some media types
                try:
                    res["data"] += self._req("GET", f"{media_id}/insights", metric=m)["data"]
                except IGError:
                    pass
        return {d["name"]: (d.get("values") or [{}])[0].get("value", d.get("total_value", {}).get("value")) for d in res.get("data", [])}

    def discover(self, username, limit=25):
        f = (f"business_discovery.username({username})"
             f"{{username,followers_count,media_count,media.limit({limit})"
             f"{{id,caption,like_count,comments_count,timestamp,media_type,media_product_type,permalink}}}}")
        return self._req("GET", self.user, fields=f)["business_discovery"]

    def comments(self, media_id):
        return self._req("GET", f"{media_id}/comments",
                         fields="id,text,username,timestamp,replies{username}", limit=50).get("data", [])

    def reply(self, comment_id, message):
        return self._req("POST", f"{comment_id}/replies", message=message)


# ---------- dry-run fakes ----------
_rng = random.Random(7)


def _fake(method, path, params):
    if method == "POST":
        if path.endswith("/media") or path.endswith("/media_publish") or path.endswith("/replies"):
            return {"id": str(_rng.randint(10**16, 10**17))}
    f = params.get("fields", "")
    if "status_code" in f:
        return {"status_code": "FINISHED"}
    if f == "permalink":
        return {"permalink": f"https://www.instagram.com/p/DRY{path[-6:]}/"}
    if f.startswith("business_discovery"):
        user = f.split("(")[1].split(")")[0]
        base = _rng.randint(300, 3000)
        media = []
        for i in range(20):
            mult = 9 if i == 3 else (5 if i == 11 else _rng.uniform(0.6, 1.5))
            media.append({
                "id": f"{user}-{i}", "like_count": int(base * mult), "comments_count": int(base * mult / 30),
                "timestamp": f"2026-11-{28 - i:02d}T15:00:00+0000",
                "media_type": "VIDEO" if i % 2 else "CAROUSEL_ALBUM",
                "media_product_type": "REELS" if i % 2 else "FEED",
                "permalink": f"https://www.instagram.com/p/{user[:4]}{i}/",
                "caption": _FAKE_CAPTIONS[(i + len(user)) % len(_FAKE_CAPTIONS)],
            })
        return {"business_discovery": {"username": user, "followers_count": base * 120, "media_count": 400, "media": {"data": media}}}
    if path.endswith("/media"):
        return {"data": [{"id": f"own{i}", "caption": _FAKE_CAPTIONS[i % len(_FAKE_CAPTIONS)],
                          "media_type": "VIDEO" if i % 2 else "CAROUSEL_ALBUM",
                          "media_product_type": "REELS" if i % 2 else "FEED",
                          "timestamp": f"2026-11-{25 - i:02d}T17:00:00+0000",
                          "permalink": f"https://www.instagram.com/p/own{i}/",
                          "like_count": 20 + i * 7, "comments_count": i} for i in range(10)]}
    if path.endswith("/insights"):
        return {"data": [{"name": m, "values": [{"value": _rng.randint(50, 2000)}]} for m in params["metric"].split(",")]}
    if path.endswith("/comments"):
        return {"data": [
            {"id": "c1", "text": "TRACKER", "username": "sam.saves", "timestamp": "2026-11-30T12:00:00+0000"},
            {"id": "c2", "text": "Does this work if I'm paid weekly?", "username": "lena_k", "timestamp": "2026-11-30T12:05:00+0000"},
            {"id": "c3", "text": "Promote it on @growthpage_xyz", "username": "growthpage_xyz", "timestamp": "2026-11-30T12:06:00+0000"},
            {"id": "c4", "text": "50/30/20 never worked for me in NYC rent lol", "username": "dev.money", "timestamp": "2026-11-30T12:10:00+0000"},
        ]}
    if "biography" in f:
        return {"username": "your.handle", "name": "Your Name", "biography": "", "website": "", "followers_count": 312, "follows_count": 80, "media_count": 10}
    return {}


_FAKE_CAPTIONS = [
    "Steal this 3-line budget. It took me two years of broke Fridays to get it this simple.",
    "Nobody tells you your first emergency fund should be $500, not 6 months.",
    "In this video I'm going to show you my morning routine",
    "Stop saving what's left at the end of the month. Do this instead.",
    "I tracked every coffee for 90 days. Here's what happened.",
    "50/30/20 vs zero-based budgeting. Only one survives a bad month.",
]
