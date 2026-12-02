"""Facebook Page client: cross-posts each Instagram reel to the linked Page as a Facebook Reel.

Uses the Page access token (IG_ACCESS_TOKEN is the Page token of the Page linked to the IG account,
or FB_PAGE_TOKEN if set). Needs pages_manage_posts + pages_read_engagement (+ publish_video).
"""
import os
import time

import requests

from .config import DRY, log


class FBError(RuntimeError):
    pass


class FB:
    def __init__(self, cfg):
        self.v = cfg["automation"].get("graph_version", "v25.0")
        self.base = f"https://graph.facebook.com/{self.v}"
        self.token = os.environ.get("FB_PAGE_TOKEN") or os.environ.get("IG_ACCESS_TOKEN", "dry-token")
        self.page_id = os.environ.get("FB_PAGE_ID") or (cfg.get("facebook") or {}).get("page_id")
        self.calls = []

    def _req(self, method, path, **params):
        if DRY:
            self.calls.append((method, path, params))
            if path == "me":
                return {"id": "dry-page", "name": "Dry Page"}
            if "video_reels" in path and params.get("upload_phase") == "start":
                return {"video_id": "dryvid", "upload_url": "https://rupload.facebook.com/video-upload/dry"}
            return {"success": True, "id": "dry", "permalink_url": "/dry"}
        params["access_token"] = self.token
        r = requests.request(method, f"{self.base}/{path}", params=params if method == "GET" else None,
                             data=params if method != "GET" else None, timeout=90)
        j = r.json()
        if "error" in j:
            raise FBError(f"{path}: {j['error'].get('message')} (code {j['error'].get('code')})")
        return j

    def page(self):
        """Resolve the Page linked to the IG account. If the token is a user token, switch to that Page's token."""
        if DRY:
            me = self._req("GET", "me")
            self.page_id = self.page_id or me["id"]
            return me
        try:
            me = self._req("GET", "me", fields="id,name,link,category")
            self.page_id = self.page_id or me.get("id")
            me["token_type"] = "page"
            return me
        except FBError as e:
            if "nonexisting field" not in str(e) and "User" not in str(e):
                raise
        ig_id = os.environ.get("IG_USER_ID")
        pages = self._req("GET", "me/accounts", fields="id,name,link,access_token,tasks,instagram_business_account",
                          limit=100).get("data", [])
        pick = [p for p in pages if (p.get("instagram_business_account") or {}).get("id") == ig_id] or \
               [p for p in pages if p.get("id") == self.page_id]
        if not pick:
            raise FBError(f"user token; no Page linked to IG {ig_id} among {[p.get('name') for p in pages]}")
        pg = pick[0]
        self.page_id, self.token = pg["id"], pg["access_token"]
        return {"id": pg["id"], "name": pg["name"], "link": pg.get("link", ""), "tasks": pg.get("tasks"),
                "token_type": "user -> page"}

    def start_reel(self):
        """Opens an upload session only (nothing is posted). Proves the token can post reels to the Page."""
        if not getattr(self, "_resolved", False):
            self.page()
            self._resolved = True
        return self._req("POST", f"{self.page_id}/video_reels", upload_phase="start")

    def publish_reel(self, video_url, description):
        s = self.start_reel()
        vid, up = s["video_id"], s["upload_url"]
        if not DRY:
            r = requests.post(up, headers={"Authorization": f"OAuth {self.token}", "file_url": video_url}, timeout=120)
            if r.status_code >= 400 or not r.json().get("success"):
                raise FBError(f"upload: {r.status_code} {r.text[:200]}")
        self._req("POST", f"{self.page_id}/video_reels", upload_phase="finish", video_id=vid,
                  video_state="PUBLISHED", description=description)
        # wait until Facebook has processed it, then fetch the link
        for _ in range(30):
            st = self._req("GET", vid, fields="status,permalink_url")
            ph = ((st.get("status") or {}).get("video_status") or "")
            if DRY or ph in ("ready", "published") or st.get("permalink_url"):
                link = st.get("permalink_url") or ""
                return {"id": vid, "permalink": ("https://www.facebook.com" + link) if link.startswith("/") else link}
            if ph == "error":
                raise FBError(f"video {vid}: {st.get('status')}")
            time.sleep(10)
        log(f"fb: video {vid} still processing")
        return {"id": vid, "permalink": ""}
