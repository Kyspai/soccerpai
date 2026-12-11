"""
SoccerPai — Google Flow / Ön-Hazırlanmış Video Kuyruk Yöneticisi

Hazırlanan MP4 videolarını git geçmişini şişirmeden GitHub Releases (`video-queue`)
altında depolar ve `data/video_queue.json` üzerinden yayın saati geldiğinde sırayla
YouTube Shorts + Instagram Reels olarak yayınlar. Kuyruk boşsa canlı üretim motoru devralır.
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import requests

from config import DATA_DIR, USER_AGENT

logger = logging.getLogger(__name__)

QUEUE_FILE = DATA_DIR / "video_queue.json"


def _load_queue_data() -> dict:
    if not QUEUE_FILE.exists():
        return {"items": []}
    try:
        data = json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("items"), list):
            return data
    except Exception as exc:
        logger.warning("video_queue.json okunamadı: %s", exc)
    return {"items": []}


def _save_queue_data(data: dict) -> None:
    QUEUE_FILE.parent.mkdir(parents=True, exist_ok=True)
    QUEUE_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def pop_next_queued_video(
    slot: str,
    out_dir: Path,
    repo: str = "Kyspai/soccerpai",
) -> Optional[dict]:
    """
    `data/video_queue.json` içinde `status == "pending"` olan ve verilen `slot`
    (veya `"any"`) ile eşleşen ilk hazır videoyu GitHub Release (`video-queue`) üzerinden indirir.
    """
    data = _load_queue_data()
    norm_slot = "nostalgia" if slot in ("night", "nostalgia") else slot

    for item in data.get("items", []):
        if not isinstance(item, dict):
            continue
        if str(item.get("status") or "").lower() != "pending":
            continue
        item_slot = str(item.get("slot") or "nostalgia").strip().lower()
        if item_slot == "night":
            item_slot = "nostalgia"
        if item_slot not in (norm_slot, "any"):
            continue

        filename = str(item.get("filename") or "").strip()
        if not filename:
            continue
        dl_url = str(item.get("url") or "").strip() or (
            f"https://github.com/{repo}/releases/download/video-queue/{filename}"
        )

        out_dir.mkdir(parents=True, exist_ok=True)
        dest_mp4 = out_dir / filename
        try:
            logger.info("Kuyruktaki Flow videosu indiriliyor: %s -> %s", item.get("id") or filename, dl_url)
            resp = requests.get(dl_url, headers={"User-Agent": USER_AGENT}, timeout=60)
            if resp.status_code == 200 and len(resp.content) > 100_000:
                dest_mp4.write_bytes(resp.content)
                return {
                    "id": str(item.get("id") or filename),
                    "title": str(item.get("title") or "Süper Lig Efsanesi! #Shorts").strip(),
                    "description": str(
                        item.get("description")
                        or "Yarın hangi eski yıldızı anlatalım? Yorumda yaz! #futbol #süperlig #shorts"
                    ).strip(),
                    "tags": list(item.get("tags") or ["futbol", "süper lig", "nostalji", "shorts", "soccerpai"]),
                    "video_path": dest_mp4,
                    "filename": filename,
                    "slot": item_slot,
                }
            logger.warning("Kuyruk videosu indirilemedi (HTTP %d, %d B).", resp.status_code, len(resp.content))
        except Exception as exc:
            logger.warning("Kuyruk videosu indirme hatası (%s): %s", filename, exc)

    return None


def mark_queued_published(item_id: str, yt_url: str = "") -> None:
    """Kuyruktan yayınlanan videoyu `published` olarak işaretler."""
    data = _load_queue_data()
    changed = False
    for item in data.get("items", []):
        if isinstance(item, dict) and str(item.get("id") or item.get("filename") or "") == item_id:
            item["status"] = "published"
            item["published_at"] = datetime.now(timezone.utc).isoformat()
            if yt_url:
                item["yt_url"] = yt_url
            changed = True
            break
    if changed:
        _save_queue_data(data)
        logger.info("Kuyruk videosu 'published' olarak güncellendi: %s", item_id)
