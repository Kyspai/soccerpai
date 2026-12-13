"""SoccerPai — YouTube Data API v3 Otomatik Shorts Yükleyici."""

import logging
import os
from pathlib import Path
from typing import Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

logger = logging.getLogger(__name__)
TOKEN_URI = "https://oauth2.googleapis.com/token"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def has_youtube_credentials() -> bool:
    return bool(
        os.getenv("YT_CLIENT_ID", "").strip()
        and os.getenv("YT_CLIENT_SECRET", "").strip()
        and os.getenv("YT_REFRESH_TOKEN", "").strip()
    )


def upload_youtube_short(
    video_path: Path,
    title: str,
    description: str,
    tags: list[str],
    privacy_status: str = "public",
    first_comment: str = "",
) -> Optional[str]:
    if not has_youtube_credentials():
        logger.info("YT_* secrets tanımlı değil; YouTube yüklemesi atlandı.")
        return None

    creds = Credentials(
        token=None,
        refresh_token=os.getenv("YT_REFRESH_TOKEN", "").strip(),
        token_uri=TOKEN_URI,
        client_id=os.getenv("YT_CLIENT_ID", "").strip(),
        client_secret=os.getenv("YT_CLIENT_SECRET", "").strip(),
    )
    creds.refresh(Request())
    youtube = build("youtube", "v3", credentials=creds)

    body = {
        "snippet": {
            "title": title[:95],
            "description": description[:4500],
            "tags": tags[:15],
            "categoryId": "17",  # 17 = Sports
            "defaultLanguage": "tr",
            "defaultAudioLanguage": "tr",
        },
        "status": {
            "privacyStatus": privacy_status,
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(str(video_path), mimetype="video/mp4", resumable=True, chunksize=4 * 1024 * 1024)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        _, response = request.next_chunk()

    vid_id = response.get("id")
    if vid_id:
        url = f"https://youtube.com/shorts/{vid_id}"
        logger.info("YouTube Shorts yayınlandı! URL: %s", url)
        if first_comment.strip():
            try:
                youtube.commentThreads().insert(
                    part="snippet",
                    body={
                        "snippet": {
                            "videoId": vid_id,
                            "topLevelComment": {
                                "snippet": {"textOriginal": first_comment.strip()[:500]}
                            },
                        }
                    },
                ).execute()
                logger.info("Otomatik ilk yorum gönderildi: %s", first_comment.strip())
            except Exception as exc:
                logger.warning("Otomatik ilk yorum atılamadı (youtube.force-ssl izni gerekebilir): %s", exc)
        return url
    return None
