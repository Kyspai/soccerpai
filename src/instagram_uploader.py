"""SoccerPai — Resmi Meta Instagram Graph API Reels Yükleyici."""

import logging
import os
import time
from typing import Optional

import requests

logger = logging.getLogger(__name__)
GRAPH_FB_BASE = "https://graph.facebook.com/v22.0"
GRAPH_IG_BASE = "https://graph.instagram.com/v22.0"


def _graph_base(token: str) -> str:
    return GRAPH_IG_BASE if token.startswith("IG") else GRAPH_FB_BASE


def upload_instagram_reel(video_url: str, caption: str, share_to_feed: bool = True) -> Optional[str]:
    ig_user_id = os.getenv("IG_USER_ID", "").strip()
    access_token = os.getenv("IG_ACCESS_TOKEN", "").strip()
    if not ig_user_id or not access_token or not video_url:
        logger.info("IG_* secrets veya video_url eksik; Instagram Reels atlandı.")
        return None

    base = _graph_base(access_token)
    resp = requests.post(
        f"{base}/{ig_user_id}/media",
        data={
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption[:2100],
            "share_to_feed": "true" if share_to_feed else "false",
            "access_token": access_token,
        },
        timeout=30,
    )
    if resp.status_code != 200:
        logger.error("Instagram Reels konteyner hatası (HTTP %d): %s", resp.status_code, resp.text[:300])
        return None

    creation_id = resp.json().get("id")
    if not creation_id:
        return None

    for _ in range(36):
        time.sleep(5)
        st = requests.get(
            f"{base}/{creation_id}",
            params={"fields": "status_code,status", "access_token": access_token},
            timeout=15,
        )
        if st.status_code != 200:
            continue
        code = str(st.json().get("status_code") or "").upper()
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            logger.error("Instagram Reels işleme hatası: %s", st.text[:250])
            return None
    else:
        logger.error("Instagram Reels işleme zaman aşımı.")
        return None

    pub = requests.post(
        f"{base}/{ig_user_id}/media_publish",
        data={"creation_id": creation_id, "access_token": access_token},
        timeout=30,
    )
    if pub.status_code != 200:
        logger.error("Instagram Reels yayınlama hatası (HTTP %d): %s", pub.status_code, pub.text[:300])
        return None

    media_id = pub.json().get("id")
    logger.info("Instagram Reels yayınlandı! Media ID: %s", media_id)
    return str(media_id) if media_id else None
