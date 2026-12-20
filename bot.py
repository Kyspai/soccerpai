"""
SoccerPai — 7/24 Türk Futbolu YouTube Shorts + Instagram Reels Otomasyonu

Günde 3 prime-time yayın:
- 12:30 TR -> transfer  : Güncel Transfer & Kulüp Gündemi
- 17:30 TR -> matchday  : Maç Önü / Takım Gündemi & Taktik
- 22:30 TR -> nostalgia : "Bu Oyuncu Şu An Ne Yapıyor?" Süper Lig Efsaneleri Belgeseli
"""

import json
import logging
import os
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone

from config import DATA_DIR, DRY_RUN, OUTPUT_DIR, WORK_DIR
from src.football_fetcher import enrich_story, fetch_football_stories, find_tonight_big4_match
from src.nostalgia_engine import pick_next_player, research_player
from src.qa_hotfix import run_video_qa_and_hotfix, upload_youtube_with_hotfix
from src.queue_manager import mark_queued_published, pop_next_queued_video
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
    if explicit in ("transfer", "matchday", "match_preview", "nostalgia"):
        return explicit
    if explicit == "night":
        return "nostalgia"
    # Günde 1 prime-time (19:12 TR): önce bu akşam Büyük-4/Avrupa devi maçı varsa match_preview, yoksa nostalgia
    return "matchday"


def run() -> int:
    slot = _resolve_slot()
    forced_player = os.getenv("PLAYER_NAME", "").strip()
    if forced_player:
        slot = "nostalgia"
    logger.info("SoccerPai otomasyonu başlatıldı (SLOT=%s, DRY_RUN=%s)", slot, DRY_RUN)

    past = _load_history()
    nostalgia_profile = None

    # Önce kuyrukta (GitHub Release: video-queue) bu slot için hazır Flow videosu varsa onu al
    if not forced_player:
        queued = pop_next_queued_video(slot, OUTPUT_DIR)
        if queued:
            v_path = queued["video_path"]
            extra_tags = "#nostalji #efsane #süperlig #futbol #reels #soccerpai" if slot == "nostalgia" else "#futbol #süperlig #galatasaray #fenerbahçe #beşiktaş #reels #soccerpai"
            (OUTPUT_DIR / "latest_meta.json").write_text(
                json.dumps(
                    {
                        "title": queued["title"],
                        "caption": f"{queued['title'].replace('#Shorts', '').strip()} ⚽🔥\n\n{queued['description']}\n\n{extra_tags}",
                        "video_file": v_path.name,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            logger.info("Kuyruktaki hazır Flow videosu yayınlanıyor: %s", queued["title"])
            if not DRY_RUN and has_youtube_credentials():
                yt_url = upload_youtube_short(
                    video_path=v_path,
                    title=queued["title"],
                    description=queued["description"],
                    tags=queued["tags"],
                    privacy_status="public",
                )
                if yt_url:
                    mark_queued_published(queued["id"], yt_url=yt_url)
                    past.append(f"QUEUE: {queued['title']}")
                    _save_history(past)
            else:
                logger.info("DRY_RUN veya YT_* secrets eksik — kuyruk videosu önizleme olarak hazırlandı.")
            return 0

    if slot == "nostalgia":
        player_name, club_key, league_hint = pick_next_player(past, forced_player=forced_player)
        nostalgia_profile = research_player(player_name, club_key, league_hint)
        source_context = (
            f"Oyuncu: {nostalgia_profile.player_name}\n"
            f"Süper Lig Kulübü: {nostalgia_profile.super_lig_hint}\n\n"
            f"Biyografi & Kariyer (Wikipedia):\n{nostalgia_profile.wiki_summary}\n\n"
            f"2025-2026 Güncel Haberler:\n{nostalgia_profile.recent_news or 'Güncel ekstra haber yok; Wikipedia bilgisine dayan.'}"
        )
        history_key = f"NOSTALGIA: {player_name}"
        logger.info("Nostalji modu -> Seçilen oyuncu: %s (%s)", player_name, club_key)
    else:
        stories = fetch_football_stories(limit_per_feed=12)
        today_tr = (datetime.now(timezone.utc) + timedelta(hours=3)).strftime("%Y-%m-%d")
        preview = find_tonight_big4_match(stories) if slot in ("matchday", "match_preview") else None
        preview_key = f"PREVIEW {today_tr}: {preview.match_label}" if preview else ""

        if preview and preview_key not in past:
            slot = "match_preview"
            club_key = preview.club_key
            history_key = preview_key
            source_context = preview.build_context()
            logger.info("MAÇ ÖNÜ ANALİZİ MODU AKTİF -> %s (%s, %s)", preview.match_label, preview.competition, preview.kickoff_tr)
        elif os.getenv("SLOT_MODE", "auto").strip().lower() == "auto":
            # Bu akşam büyük maç yoksa en çok izlenen format olan Nostalji'ye geç
            slot = "nostalgia"
            player_name, club_key, league_hint = pick_next_player(past, forced_player="")
            nostalgia_profile = research_player(player_name, club_key, league_hint)
            source_context = (
                f"Oyuncu: {nostalgia_profile.player_name}\n"
                f"Süper Lig Kulübü: {nostalgia_profile.super_lig_hint}\n\n"
                f"Biyografi & Kariyer (Wikipedia):\n{nostalgia_profile.wiki_summary}\n\n"
                f"2025-2026 Güncel Haberler:\n{nostalgia_profile.recent_news or 'Güncel ekstra haber yok; Wikipedia bilgisine dayan.'}"
            )
            history_key = f"NOSTALGIA: {player_name}"
            logger.info("Bu akşam büyük maç yok -> Prime-time Nostalji seçildi: %s (%s)", player_name, club_key)
        else:
            if slot == "match_preview":
                logger.info("Bugün için yeni Büyük-4 akşam maçı bulunamadı; güncel futbol gündemine geçiliyor.")
                slot = "matchday"
            candidates = [s for s in stories if not _is_duplicate_topic(s.title, past)]
            if not candidates:
                logger.info("Yeni futbol haberi bulunamadı.")
                return 0
            chosen = enrich_story(candidates[0])
            club_key = chosen.club_key
            history_key = chosen.title
            logger.info("Seçilen futbol haberi [puan=%.1f | kulüp=%s]: %s", chosen.score, club_key, chosen.title)
            source_context = (
                f"Kulüp / Tema: {club_key}\n"
                f"Kaynak: {chosen.source}\n"
                f"Başlık: {chosen.title}\n"
                f"Özet: {chosen.summary}\n"
                f"Detay: {chosen.article_text[:1300]}"
            )

    out_mp4 = OUTPUT_DIR / f"soccerpai_{slot}.mp4"
    pkg = build_football_short(
        source_context=source_context,
        club_key=club_key,
        slot_mode=slot,
        work_dir=WORK_DIR,
        out_mp4=out_mp4,
        nostalgia_profile=nostalgia_profile,
    )

    # Yükleme öncesi QA kapısı + otomatik FFmpeg hotfix (süre >45.5s, düşük ses, bozuk codec/ölçek onarımı)
    qa = run_video_qa_and_hotfix(pkg.video_path, max_viral_duration=45.5)
    if not qa.passed:
        logger.error("Video QA kapısından geçemedi: %s", "; ".join(qa.errors))
        return 1
    if qa.warnings:
        logger.warning("Video QA uyarıları: %s", "; ".join(qa.warnings))

    logger.info("=" * 60)
    logger.info("Başlık: %s", pkg.title)
    logger.info("Süre: %.1f sn", pkg.total_duration)
    logger.info("Dosya: %s", pkg.video_path)
    logger.info("=" * 60)

    # Instagram Reels çapraz yayın metadata'sı
    extra_tags = "#nostalji #efsane #süperlig #futbol #reels #soccerpai" if slot == "nostalgia" else "#futbol #süperlig #galatasaray #fenerbahçe #beşiktaş #reels #soccerpai"
    (OUTPUT_DIR / "latest_meta.json").write_text(
        json.dumps(
            {
                "title": pkg.title,
                "caption": f"{pkg.title.replace('#Shorts', '').strip()} ⚽🔥\n\n{pkg.description}\n\n{extra_tags}",
                "video_file": pkg.video_path.name,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    # Robotik anlık API yorumu YouTube spam/0-view frenini tetiklediği için devre dışı bırakıldı
    first_comment = ""

    if not DRY_RUN and has_youtube_credentials():
        yt_url = upload_youtube_with_hotfix(
            upload_youtube_short,
            video_path=pkg.video_path,
            title=pkg.title,
            description=pkg.description,
            tags=pkg.tags,
            privacy_status="public",
            first_comment=first_comment,
        )
        if yt_url:
            past.append(history_key)
            _save_history(past)
    else:
        logger.info("DRY_RUN veya YT_* secrets eksik — video önizleme artifact'ı olarak üretildi.")

    if WORK_DIR.exists():
        shutil.rmtree(WORK_DIR, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(run())
