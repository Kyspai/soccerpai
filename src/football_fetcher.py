"""
SoccerPai — Türk Futbolu Haber & Gündem Tarayıcısı

Süper Lig, Büyük 3'lü (GS / FB / BJK), Trabzonspor, Milli Takım, Avrupa Kupaları
ve transfer gündemini canlı RSS kaynaklarından çeker, viral potansiyele göre puanlar
ve kulüp temasını (renk paleti) otomatik belirler.
"""

import calendar
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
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
    "euro_giant": ("#0F172A", "#F59E0B", "#38BDF8", "AVRUPA FUTBOLU"),
    "default": ("#064E3B", "#10B981", "#F59E0B", "SOCCERPAI"),
}

_CLUB_KEYWORDS = {
    "galatasaray": ("galatasaray", "cimbom", "aslan", "okan buruk", "rams park", "ali sami yen", "osimhen", "torreira", "sarı-kırmızılı"),
    "fenerbahce": ("fenerbahçe", "fenerbahce", "kanarya", "şükrü saracoğlu", "ülker stadyumu", "sarı-lacivertli"),
    "besiktas": ("beşiktaş", "besiktas", "kara kartal", "siyah-beyazlı", "tüpraş stadyumu", "vodafone park", "inönü"),
    "trabzonspor": ("trabzonspor", "bordo-mavili", "papara park", "şenol güneş", "akyazı"),
    "milli_takim": ("milli takım", "ay-yıldız", "a milli", "montella", "arda güler", "kenan yıldız", "hakan çalhanoğlu", "euro 2028", "dünya kupası"),
    "euro_giant": ("real madrid", "barcelona", "manchester city", "liverpool", "arsenal", "chelsea", "manchester united", "bayern münih", "bayern munich", "psg", "juventus", "inter", "milan", "el clasico", "premier lig", "la liga"),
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

_SEO_SPAM_BLOCK = (
    "bugün kimin maçı var", "kimin maçı var", "maç programı", "hangi kanalda",
    "ne zaman saat kaçta", "saat kaçta hangi kanalda", "canlı izle", "şifresiz izle",
    "canlı skor", "iddaa oranları", "maç özetleri izle", "canlı yayın izle",
)

_TR_MONTHS = {
    "ocak": 1, "şubat": 2, "mart": 3, "nisan": 4, "mayıs": 5, "haziran": 6,
    "temmuz": 7, "ağustos": 8, "eylül": 9, "ekim": 10, "kasım": 11, "aralık": 12,
}

_BIG4_ESPN_PATTERNS = {
    "galatasaray": ("galatasaray",),
    "fenerbahce": ("fenerbahce", "fenerbahçe"),
    "besiktas": ("besiktas", "beşiktaş"),
    "trabzonspor": ("trabzonspor",),
}

_BORING_CORP_KW = (
    "fifa'dan", "fifa ", "tff yönetim", "tff'den", "dev fon", "milyon dolarlık fon",
    "bütçe", "genel kurul", "kongre", "sponsorluk anlaşması", "akademide", "altyapı projesi",
    "toplantı yapıldı", "ziyaret etti", "taziye", "doğum günü", "başsağlığı",
)

_EURO_GIANTS = (
    "real madrid", "barcelona", "atletico madrid", "atlético madrid",
    "manchester city", "liverpool", "arsenal", "chelsea", "manchester united",
    "bayern munich", "bayern münchen", "borussia dortmund",
    "paris saint-germain", "psg",
    "inter", "internazionale", "ac milan", "juventus", "napoli",
)

_TURKISH_STAR_EURO_CLUBS = ("real madrid", "juventus", "inter", "internazionale")

_ESPN_LEAGUES = (
    ("tur.1", "Trendyol Süper Lig"),
    ("uefa.champions", "UEFA Şampiyonlar Ligi"),
    ("uefa.europa", "UEFA Avrupa Ligi"),
    ("uefa.europa.conf", "UEFA Konferans Ligi"),
    ("eng.1", "Premier Lig"),
    ("esp.1", "La Liga"),
    ("ita.1", "Serie A"),
    ("ger.1", "Bundesliga"),
    ("tur.cup", "Ziraat Türkiye Kupası"),
)


@dataclass
class MatchPreview:
    club_key: str
    home_team: str
    away_team: str
    kickoff_tr: str
    competition: str
    venue: str
    home_abbr: str = ""
    away_abbr: str = ""
    home_form: str = ""
    away_form: str = ""
    home_record: str = ""
    away_record: str = ""
    related_stories: list["FootballStory"] = field(default_factory=list)

    @property
    def match_label(self) -> str:
        return f"{self.home_team} - {self.away_team}"

    def build_context(self) -> str:
        lines = [
            f"MAÇ ÖNÜ ANALİZİ (BU AKŞAM): {self.home_team} ({self.home_abbr}) vs {self.away_team} ({self.away_abbr})",
            f"Turnuva: {self.competition}",
            f"Maç Saati: {self.kickoff_tr}",
            f"Stadyum: {self.venue or 'Bilinmiyor'}",
            f"Odak Kulüp: {self.club_key}",
        ]
        if self.home_form or self.away_form:
            lines.append(f"Son 5 Maç Formu (G=Galibiyet, B=Beraberlik, M=Mağlubiyet): {self.home_abbr} [{self.home_form or '-'}] | {self.away_abbr} [{self.away_form or '-'}]")
        if self.home_record or self.away_record:
            lines.append(f"Sezon Karnesi (G-B-M): {self.home_team} ({self.home_record or '-'}) | {self.away_team} ({self.away_record or '-'})")
        if self.related_stories:
            lines.append("\nBugünkü Güncel Maç Önü Haberleri (Sakatlar / Kamp Kadrosu / Muhtemel 11 / Form):")
            for st in self.related_stories[:3]:
                detail = st.article_text[:700] if st.article_text else st.summary[:400]
                lines.append(f"- [{st.source}] {st.title}: {detail}")
        return "\n".join(lines)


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


def _is_seo_spam(title: str) -> bool:
    low = title.lower()
    if any(spam in low for spam in _SEO_SPAM_BLOCK):
        return True
    return False


def _has_stale_month_reference(title: str, now_tr: datetime) -> bool:
    """Başlıkta içinde bulunduğumuz aydan uzak eski bir ay adı geçiyorsa (ör. Aralık'ta '31 Mayıs') ele."""
    low = title.lower()
    cur_m = now_tr.month
    allowed = {cur_m, (cur_m % 12) + 1, ((cur_m - 2) % 12) + 1}
    for m_name, m_num in _TR_MONTHS.items():
        if re.search(rf"\b\d{{1,2}}\s+{m_name}\b", low) and m_num not in allowed:
            return True
    return False


def _is_fresh_entry(entry: object, now_utc: datetime, max_age_hours: int = 24) -> bool:
    parsed_tm = getattr(entry, "published_parsed", None) or getattr(entry, "updated_parsed", None)
    if not parsed_tm:
        return True
    try:
        pub_dt = datetime.fromtimestamp(calendar.timegm(parsed_tm), tz=timezone.utc)
        age_hours = (now_utc - pub_dt).total_seconds() / 3600.0
        if age_hours > max_age_hours:
            return False
    except Exception:
        return True
    return True


def _score_story(title: str, summary: str, club_key: str) -> float:
    low = f"{title} {summary}".lower()
    score = 10.0
    if club_key in ("galatasaray", "fenerbahce", "besiktas"):
        score += 18.0
    elif club_key in ("milli_takim", "trabzonspor"):
        score += 14.0
    elif club_key == "euro_giant":
        score += 15.0
    for kw in _HIGH_VIRAL_KW:
        if kw in low:
            score += 6.0
    if re.search(r"\d+\s*(milyon|euro|avro|gol|asist|puan)", low):
        score += 5.0
    # Kurumsal FIFA / TFF fon, kongre, bütçe, ziyaret haberlerini sertçe aşağı it
    if any(bk in low for bk in _BORING_CORP_KW):
        score -= 22.0
    return score


def _clean_html(raw: str) -> str:
    if not raw:
        return ""
    return re.sub(r"\s+", " ", BeautifulSoup(raw, "html.parser").get_text(" ")).strip()


def fetch_football_stories(limit_per_feed: int = 12, max_age_hours: int = 24) -> list[FootballStory]:
    """Canlı Türk futbolu RSS akışlarından son 24 saatlik haberleri çeker, SEO spam'i eler ve puanlar."""
    stories: list[FootballStory] = []
    seen_titles: set[str] = set()
    now_utc = datetime.now(timezone.utc)
    now_tr = now_utc + timedelta(hours=3)

    for source_name, feed_url in FOOTBALL_FEEDS:
        try:
            resp = requests.get(feed_url, headers={"User-Agent": USER_AGENT}, timeout=12)
            if resp.status_code != 200:
                continue
            parsed = feedparser.parse(resp.content)
            for entry in parsed.entries[:limit_per_feed]:
                if not _is_fresh_entry(entry, now_utc, max_age_hours=max_age_hours):
                    continue
                title = _clean_html(getattr(entry, "title", ""))
                summary = _clean_html(getattr(entry, "summary", "") or getattr(entry, "description", ""))
                url = str(getattr(entry, "link", "") or "").strip()
                if not title or len(title) < 18 or title.lower() in seen_titles:
                    continue
                if _is_seo_spam(title) or _has_stale_month_reference(title, now_tr):
                    logger.debug("Eski/SEO spam haber elendi: %s", title)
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
    logger.info("Toplam %d güncel futbol haberi toplandı (son %ds).", len(stories), max_age_hours)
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


def _tr_abbr(raw_abbr: str, team_name: str) -> str:
    low = team_name.lower()
    if "beşiktaş" in low or "besiktas" in low:
        return "BJK"
    if "galatasaray" in low:
        return "GS"
    if "fenerbahçe" in low or "fenerbahce" in low:
        return "FB"
    if "trabzonspor" in low:
        return "TS"
    clean = re.sub(r"[^A-Za-z]", "", raw_abbr or "").upper()[:3]
    return clean or team_name[:3].upper()


def _tr_form(raw_form: str) -> str:
    mapping = {"W": "G", "D": "B", "L": "M", "G": "G", "B": "B", "M": "M"}
    letters = [mapping[ch] for ch in str(raw_form or "").upper() if ch in mapping]
    return "".join(letters[-5:])


def _match_big4_key(team_name: str) -> Optional[str]:
    low = team_name.lower()
    for key, pats in _BIG4_ESPN_PATTERNS.items():
        if any(p in low for p in pats):
            return key
    return None


def _is_euro_giant(team_name: str) -> bool:
    low = team_name.lower()
    # "Inter Miami" gibi MLS/alakasız takımları karıştırma
    if "miami" in low:
        return False
    return any(g in low for g in _EURO_GIANTS)


def _has_turkish_star_club(team_name: str) -> bool:
    low = team_name.lower()
    if "miami" in low:
        return False
    return any(g in low for g in _TURKISH_STAR_EURO_CLUBS)


def find_tonight_big4_match(stories: list[FootballStory]) -> Optional[MatchPreview]:
    """
    Bugün (TR saatine göre) Beşiktaş, Fenerbahçe, Galatasaray, Trabzonspor
    VEYA Avrupa'nın dev kulüplerinin (Real Madrid, Barcelona, Man City, Liverpool,
    Arsenal, Bayern, PSG, Inter, Juventus vb.) henüz başlamamış maçı varsa
    ESPN canlı fikstür API'sinden doğrular ve öncelik sırasıyla MatchPreview döndürür.
    Öncelik: Süper Lig Büyük-4 Derbisi > Türk Takımı Avrupa > Türk Büyük-4 Lig > Avrupa Devleri Kapışması > Türk Yıldızlı Avrupa Devi > Avrupa Devi.
    """
    now_tr = datetime.now(timezone.utc) + timedelta(hours=3)
    today_ymd = now_tr.strftime("%Y%m%d")
    candidates: list[tuple[int, MatchPreview]] = []

    for slug, comp_name in _ESPN_LEAGUES:
        url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard?dates={today_ymd}"
        try:
            resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=8)
            if resp.status_code != 200:
                continue
            data = resp.json()
            for ev in data.get("events", []):
                state = (((ev.get("status") or {}).get("type") or {}).get("state") or "").lower()
                if state == "post":
                    continue  # Zaten bitmiş maçı maç önü yapma
                comp = (ev.get("competitions") or [{}])[0]
                competitors = comp.get("competitors") or []
                if len(competitors) < 2:
                    continue
                home_c = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0])
                away_c = next((c for c in competitors if c.get("homeAway") == "away"), competitors[1])
                home_name = ((home_c.get("team") or {}).get("displayName") or "").strip()
                away_name = ((away_c.get("team") or {}).get("displayName") or "").strip()

                home_key = _match_big4_key(home_name)
                away_key = _match_big4_key(away_name)
                home_euro = _is_euro_giant(home_name)
                away_euro = _is_euro_giant(away_name)

                if not (home_key or away_key or home_euro or away_euro):
                    continue

                # Maç başlama saati (UTC -> TR +3)
                kickoff_tr = "Bu akşam"
                raw_date = ev.get("date") or ""
                try:
                    dt_utc = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
                    dt_tr = dt_utc.astimezone(timezone(timedelta(hours=3)))
                    kickoff_tr = dt_tr.strftime("%H:%M TSİ")
                except Exception:
                    pass

                venue = ((comp.get("venue") or {}).get("fullName") or "").strip()
                home_rec = ((home_c.get("records") or [{}])[0].get("summary") or "") if home_c.get("records") else ""
                away_rec = ((away_c.get("records") or [{}])[0].get("summary") or "") if away_c.get("records") else ""
                home_abbr = _tr_abbr((home_c.get("team") or {}).get("abbreviation", ""), home_name)
                away_abbr = _tr_abbr((away_c.get("team") or {}).get("abbreviation", ""), away_name)
                home_form = _tr_form(home_c.get("form", ""))
                away_form = _tr_form(away_c.get("form", ""))

                # Öncelik:
                # 120: Süper Lig Büyük-4 Derbisi
                # 100: Türk Büyük-4 Avrupa Kupası
                # 90:  Türk Büyük-4 Lig/Kupa
                # 85:  Avrupa Devleri Kapışması (2 dev birden, ör. Real-Barca / City-Arsenal)
                # 75:  Türk Yıldızlı Avrupa Devi (Real Madrid / Juventus / Inter)
                # 65:  Tek Avrupa Devi (UCL / Premier Lig / La Liga / Serie A / Bundesliga)
                if home_key and away_key:
                    prio = 120
                elif (home_key or away_key) and slug.startswith("uefa."):
                    prio = 100
                elif home_key or away_key:
                    prio = 90
                elif home_euro and away_euro:
                    prio = 85
                elif _has_turkish_star_club(home_name) or _has_turkish_star_club(away_name):
                    prio = 75
                else:
                    prio = 65

                club_key = home_key or away_key or "euro_giant"
                candidates.append(
                    (
                        prio,
                        MatchPreview(
                            club_key=club_key,
                            home_team=home_name,
                            away_team=away_name,
                            kickoff_tr=kickoff_tr,
                            competition=comp_name,
                            venue=venue,
                            home_abbr=home_abbr,
                            away_abbr=away_abbr,
                            home_form=home_form,
                            away_form=away_form,
                            home_record=home_rec,
                            away_record=away_rec,
                        ),
                    )
                )
        except Exception as exc:
            logger.debug("ESPN fikstür okunamadı (%s): %s", slug, exc)

    if not candidates:
        logger.info("Bugün için (%s) Büyük-4 veya Avrupa devi maçı bulunamadı.", today_ymd)
        return None

    candidates.sort(key=lambda x: x[0], reverse=True)
    chosen = candidates[0][1]

    # Bugünkü taze RSS haberlerinden bu maçla ilgili en alakalı 3 haberi bul ve zenginleştir
    preview_kws = ("muhtemel 11", "kamp kadrosu", "ilk 11", "maç önü", "maç öncesi", "deplasman", "konuk", "derbi", "sakat", "cezalı", "hazırlık", "sınav")
    home_tok = chosen.home_team.lower().split()[0]
    away_tok = chosen.away_team.lower().split()[0]
    scored_rel: list[tuple[int, FootballStory]] = []
    for st in stories:
        low = f"{st.title} {st.summary}".lower()
        rel = 0
        if st.club_key == chosen.club_key or home_tok in low or away_tok in low:
            rel += 10
        if home_tok in low and away_tok in low:
            rel += 15
        if any(k in low for k in preview_kws):
            rel += 8
        if rel >= 10:
            scored_rel.append((rel, st))

    scored_rel.sort(key=lambda x: x[0], reverse=True)
    for _, st in scored_rel[:3]:
        chosen.related_stories.append(enrich_story(st))

    logger.info(
        "BU AKŞAM BÜYÜK-4 MAÇI BULUNDU: %s (%s, %s) | %d ilgili haber eklendi.",
        chosen.match_label, chosen.competition, chosen.kickoff_tr, len(chosen.related_stories),
    )
    return chosen
