"""
SoccerPai — 7/24 Türk Futbolu YouTube Shorts + Instagram Reels Otomasyonu

Günde 3 prime-time yayın:
- 12:30 TR -> Transfer & Kulüp Gündemi
- 17:30 TR -> Maç Önü / Muhtemel 11 & Taktik
- 22:30 TR -> Maç Sonu / Gece Özeti
"""

import json
import logging
import os
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone

from config import DATA_DIR, DRY_RUN, OUTPUT_DIR, WORK_DIR
from src.football_fetcher import enrich_story, fetch_football_stories
from src.video_engine import build_football_short
from src.youtube_uploader import has_youtube_credentials, upload_youtube_short

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("soccerpai")

STATE_FILE = DATA_DIR / "posted_videos.json"


def _title_tokens(text: str) -> set[str]:
    stop = {"ve", "ile", "için", "bir", "bu", "da", "de", "son", "dakika", "haber", "yeni", "açıkladı", "futbol"}
    return {w for w in re.findall(r"[a-zçğıöşü0-9]{4,}", text.lower()) if w not in stop}


def _is_duplicate_topic(title: str, past_titles: list[str]) -> bool:
    if title in past_titles:
        return True
    cur = _title_tokens(title)
    if not cur:
        return False
    for prev in past_titles[-50:]:
        pt = _title_tokens(prev)
        if pt and (len(cur & pt) / float(min(len(cur), len(pt)))) >= 0.45:
            return True
    return False


def _load_history() -> list[str]:
    if not STATE_FILE.exists():
        return []
    try:
        return list(json.loads(STATE_FILE.read_text(encoding="utf-8")).get("titles", []))
    except Exception:
        return []


def _save_history(titles: list[str]) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps({"titles": titles[-300:]}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _resolve_slot() -> str:
    explicit = os.getenv("SLOT_MODE", "auto").strip().lower()
    if explicit in ("transfer", "matchday", "night"):
        return explicit
    tr_hour = (datetime.now(timezone.utc) + timedelta(hours=3)).hour
    if tr_hour < 15:
        return "transfer"
    if tr_hour < 20:
        return "matchday"
    return "night"


def run() -> int:
    slot = _resolve_slot()
    logger.info("SoccerPai otomasyonu başlatıldı (SLOT=%s, DRY_RUN=%s)", slot, DRY_RUN)

    past = _load_history()
    stories = fetch_football_stories(limit_per_feed=12)
    candidates = [s for s in stories if not _is_duplicate_topic(s.title, past)]
    if not candidates:
        logger.info("Yeni futbol haberi bulunamadı.")
        return 0

    chosen = enrich_story(candidates[0])
    logger.info("Seçilen futbol haberi [puan=%.1f | kulüp=%s]: %s", chosen.score, chosen.club_key, chosen.title)

    source_context = (
        f"Kulüp / Tema: {chosen.club_key}\n"
        f"Kaynak: {chosen.source}\n"
        f"Başlık: {chosen.title}\n"
        f"Özet: {chosen.summary}\n"
        f"Detay: {chosen.article_text[:1300]}"
    )

    out_mp4 = OUTPUT_DIR / f"soccerpai_{slot}.mp4"
    pkg = build_football_short(source_context, chosen.club_key, slot, WORK_DIR, out_mp4)

    logger.info("=" * 60)
    logger.info("Başlık: %s", pkg.title)
    logger.info("Süre: %.1f sn", pkg.total_duration)
    logger.info("Dosya: %s", pkg.video_path)
    logger.info("=" * 60)

    # Instagram Reels çapraz yayın metadata'sı
    (OUTPUT_DIR / "latest_meta.json").write_text(
        json.dumps(
            {
                "title": pkg.title,
                "caption": f"{pkg.title.replace('#Shorts', '').strip()} ⚽🔥\n\n{pkg.description}\n\n#futbol #süperlig #galatasaray #fenerbahçe #beşiktaş #reels #soccerpai",
                "video_file": pkg.video_path.name,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    if not DRY_RUN and has_youtube_credentials():
        yt_url = upload_youtube_short(
            video_path=pkg.video_path,
            title=pkg.title,
            description=pkg.description,
            tags=pkg.tags,
            privacy_status="public",
        )
        if yt_url:
            past.append(chosen.title)
            _save_history(past)
    else:
        logger.info("DRY_RUN veya YT_* secrets eksik — video önizleme artifact'ı olarak üretildi.")

    if WORK_DIR.exists():
        shutil.rmtree(WORK_DIR, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(run())
