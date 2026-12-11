"""
SoccerPai — Türk Futbolu Haber & Gündem Tarayıcısı

Süper Lig, Büyük 3'lü (GS / FB / BJK), Trabzonspor, Milli Takım, Avrupa Kupaları
ve transfer gündemini canlı RSS kaynaklarından çeker, viral potansiyele göre puanlar
ve kulüp temasını (renk paleti) otomatik belirler.
"""

import logging
import re
from dataclasses import dataclass
from typing import Optional

import feedparser
import requests
from bs4 import BeautifulSoup

from config import FOOTBALL_FEEDS, USER_AGENT

logger = logging.getLogger(__name__)

# Kulüp renk temaları (Primary, Secondary, Accent, Display Name)
CLUB_THEMES = {
    "galatasaray": ("#A90432", "#FDB912", "#FDE047", "GALATASARAY"),
    "fenerbahce": ("#0A1F44", "#FFED00", "#38BDF8", "FENERBAHÇE"),
    "besiktas": ("#111317", "#E5E7EB", "#EF4444", "BEŞİKTAŞ"),
    "trabzonspor": ("#7A1228", "#38BDF8", "#FACC15", "TRABZONSPOR"),
    "milli_takim": ("#C8102E", "#FFFFFF", "#F59E0B", "A MİLLİ TAKIM"),
    "default": ("#064E3B", "#10B981", "#F59E0B", "SOCCERPAI"),
}

_CLUB_KEYWORDS = {
    "galatasaray": ("galatasaray", "cimbom", "aslan", "okan buruk", "rams park", "ali sami yen", "osimhen", "torreira", "sarı-kırmızılı"),
    "fenerbahce": ("fenerbahçe", "fenerbahce", "kanarya", "şükrü saracoğlu", "ülker stadyumu", "sarı-lacivertli"),
    "besiktas": ("beşiktaş", "besiktas", "kara kartal", "siyah-beyazlı", "tüpraş stadyumu", "vodafone park", "inönü"),
    "trabzonspor": ("trabzonspor", "bordo-mavili", "papara park", "şenol güneş", "akyazı"),
    "milli_takim": ("milli takım", "ay-yıldız", "a milli", "montella", "arda güler", "kenan yıldız", "hakan çalhanoğlu", "euro 2028", "dünya kupası"),
}

_HIGH_VIRAL_KW = (
    "transfer", "imza", "bomba", "anlaştı", "resmen", "muhtemel 11", "ilk 11", "kadro",
    "derbi", "şampiyonlar ligi", "avrupa ligi", "konferans ligi", "puan durumu",
    "hakem", "var", "penaltı", "kırmızı kart", "sakatlık", "son dakika", "rekor",
    "milyon euro", "bonservis", "teklif", "ayrılık", "fesih", "yeni hoca",
)

_NON_FOOTBALL_BLOCK = (
    "basketbol", "voleybol", "tenis", "formula 1", "motogp", "nba", "euroleague",
    "boks", "güreş", "halter", "yüzme", "atletizm", "hentbol", "espor", "satranç",
)


@dataclass
class FootballStory:
    title: str
    summary: str
    url: str
    source: str
    club_key: str
    score: float
    article_text: str = ""


def detect_club(text: str) -> str:
    low = text.lower()
    for club_key, kws in _CLUB_KEYWORDS.items():
        if any(k in low for k in kws):
            return club_key
    return "default"


def _is_football_only(text: str) -> bool:
    low = text.lower()
    if any(bad in low for bad in _NON_FOOTBALL_BLOCK):
        return False
    return True


def _score_story(title: str, summary: str, club_key: str) -> float:
    low = f"{title} {summary}".lower()
    score = 10.0
    if club_key in ("galatasaray", "fenerbahce", "besiktas"):
        score += 18.0
    elif club_key in ("milli_takim", "trabzonspor"):
        score += 14.0
    for kw in _HIGH_VIRAL_KW:
        if kw in low:
            score += 6.0
    if re.search(r"\d+\s*(milyon|euro|avro|gol|asist|puan)", low):
        score += 5.0
    return score


def _clean_html(raw: str) -> str:
    if not raw:
        return ""
    return re.sub(r"\s+", " ", BeautifulSoup(raw, "html.parser").get_text(" ")).strip()


def fetch_football_stories(limit_per_feed: int = 12) -> list[FootballStory]:
    """Canlı Türk futbolu RSS akışlarından haberleri çeker, yalnızca futbolu tutar ve puanlar."""
    stories: list[FootballStory] = []
    seen_titles: set[str] = set()

    for source_name, feed_url in FOOTBALL_FEEDS:
        try:
            resp = requests.get(feed_url, headers={"User-Agent": USER_AGENT}, timeout=12)
            if resp.status_code != 200:
                continue
            parsed = feedparser.parse(resp.content)
            for entry in parsed.entries[:limit_per_feed]:
                title = _clean_html(getattr(entry, "title", ""))
                summary = _clean_html(getattr(entry, "summary", "") or getattr(entry, "description", ""))
                url = str(getattr(entry, "link", "") or "").strip()
                if not title or len(title) < 18 or title.lower() in seen_titles:
                    continue
                combined = f"{title} {summary}"
                if not _is_football_only(combined):
                    continue
                club_key = detect_club(combined)
                score = _score_story(title, summary, club_key)
                seen_titles.add(title.lower())
                stories.append(
                    FootballStory(
                        title=title,
                        summary=summary[:500],
                        url=url,
                        source=source_name,
                        club_key=club_key,
                        score=score,
                    )
                )
        except Exception as exc:
            logger.warning("RSS okunamadı (%s): %s", source_name, exc)

    stories.sort(key=lambda s: s.score, reverse=True)
    logger.info("Toplam %d futbol haberi toplandı.", len(stories))
    return stories


def enrich_story(story: FootballStory) -> FootballStory:
    """Haber metninin detay paragraflarını çeker (senaryo bilgi uydurmasın diye)."""
    if not story.url:
        return story
    try:
        resp = requests.get(story.url, headers={"User-Agent": USER_AGENT}, timeout=12)
        if resp.status_code != 200:
            return story
        soup = BeautifulSoup(resp.text, "html.parser")
        paras = [
            re.sub(r"\s+", " ", p.get_text(" ")).strip()
            for p in soup.find_all("p")
            if len(p.get_text(" ").strip()) >= 45
        ]
        story.article_text = " ".join(paras[:10])[:1800]
    except Exception as exc:
        logger.debug("Haber detayı alınamadı (%s): %s", story.url, exc)
    return story
