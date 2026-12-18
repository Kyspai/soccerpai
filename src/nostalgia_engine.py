"""
SoccerPai — "Bu Oyuncu Şu An Ne Yapıyor?" (Süper Lig Nostalji & Efsaneler Motoru)

60+ efsane ve kült Süper Lig oyuncusu havuzundan sıradaki oyuncuyu seçer:
1. Türkçe & İngilizce Wikipedia + canlı Google News TR üzerinden 2026 güncel "şu an ne yapıyor?" bilgisini çeker.
2. Wikimedia Commons üzerinden YALNIZCA oyuncunun kendi adını taşıyan doğrulanmış gerçek HD fotoğrafları indirir.
3. Gemini senaryo motoruna tam biyografik kaynak paketi sunar.
"""

import html
import io
import logging
import re
import unicodedata
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import feedparser
import requests
from PIL import Image

from config import USER_AGENT

logger = logging.getLogger(__name__)

SUPER_LIG_NOSTALGIA_ROSTER: list[tuple[str, str, str]] = [
    ("Ryan Babel", "galatasaray", "Kasımpaşa, Beşiktaş ve Galatasaray"),
    ("Ricardo Quaresma", "besiktas", "Beşiktaş ve Kasımpaşa"),
    ("Felipe Melo", "galatasaray", "Galatasaray"),
    ("Wesley Sneijder", "galatasaray", "Galatasaray"),
    ("Alex de Souza", "fenerbahce", "Fenerbahçe"),
    ("Didier Drogba", "galatasaray", "Galatasaray"),
    ("Radamel Falcao", "galatasaray", "Galatasaray"),
    ("Bafétimbi Gomis", "galatasaray", "Galatasaray"),
    ("Mario Gómez", "besiktas", "Beşiktaş"),
    ("Moussa Sow", "fenerbahce", "Fenerbahçe"),
    ("Dirk Kuyt", "fenerbahce", "Fenerbahçe"),
    ("Nani", "fenerbahce", "Fenerbahçe ve Adana Demirspor"),
    ("Pepe", "besiktas", "Beşiktaş"),
    ("Dani Güiza", "fenerbahce", "Fenerbahçe"),
    ("Miloš Krasić", "fenerbahce", "Fenerbahçe"),
    ("Cassio Lincoln", "galatasaray", "Galatasaray"),
    ("Mário Jardel", "galatasaray", "Galatasaray"),
    ("Gheorghe Hagi", "galatasaray", "Galatasaray"),
    ("Milan Baroš", "galatasaray", "Galatasaray"),
    ("Harry Kewell", "galatasaray", "Galatasaray"),
    ("Emmanuel Eboué", "galatasaray", "Galatasaray"),
    ("Johan Elmander", "galatasaray", "Galatasaray"),
    ("Younès Belhanda", "galatasaray", "Galatasaray ve Adana Demirspor"),
    ("Sofiane Feghouli", "galatasaray", "Galatasaray ve Karagümrük"),
    ("Mesut Özil", "fenerbahce", "Fenerbahçe ve Başakşehir"),
    ("Robin van Persie", "fenerbahce", "Fenerbahçe"),
    ("Nicolas Anelka", "fenerbahce", "Fenerbahçe"),
    ("Roberto Carlos", "fenerbahce", "Fenerbahçe"),
    ("Diego Lugano", "fenerbahce", "Fenerbahçe"),
    ("Pierre van Hooijdonk", "fenerbahce", "Fenerbahçe"),
    ("Stephen Appiah", "fenerbahce", "Fenerbahçe"),
    ("Jay-Jay Okocha", "fenerbahce", "Fenerbahçe"),
    ("Mateja Kežman", "fenerbahce", "Fenerbahçe"),
    ("Josef de Souza", "besiktas", "Fenerbahçe ve Beşiktaş"),
    ("Talisca", "besiktas", "Beşiktaş ve Fenerbahçe"),
    ("Vincent Aboubakar", "besiktas", "Beşiktaş ve Hatayspor"),
    ("Atiba Hutchinson", "besiktas", "Beşiktaş"),
    ("Demba Ba", "besiktas", "Beşiktaş ve Başakşehir"),
    ("Manuel Fernandes", "besiktas", "Beşiktaş ve Kayserispor"),
    ("Guti", "besiktas", "Beşiktaş"),
    ("Simão Sabrosa", "besiktas", "Beşiktaş"),
    ("Hugo Almeida", "besiktas", "Beşiktaş"),
    ("Pascal Nouma", "besiktas", "Beşiktaş"),
    ("İlhan Mansız", "besiktas", "Beşiktaş"),
    ("Mario Balotelli", "default", "Adana Demirspor"),
    ("Lukas Podolski", "galatasaray", "Galatasaray ve Antalyaspor"),
    ("Henry Onyekuru", "galatasaray", "Galatasaray ve Adana Demirspor"),
    ("Garry Rodrigues", "galatasaray", "Galatasaray ve Fenerbahçe"),
    ("Anthony Nwakaeme", "trabzonspor", "Trabzonspor"),
    ("Marek Hamšík", "trabzonspor", "Trabzonspor"),
    ("Anastasios Bakasetas", "trabzonspor", "Alanyaspor ve Trabzonspor"),
    ("Burak Yılmaz", "besiktas", "Trabzonspor, Galatasaray, Beşiktaş"),
    ("Arda Turan", "galatasaray", "Galatasaray"),
    ("Volkan Demirel", "fenerbahce", "Fenerbahçe"),
    ("Gökhan Gönül", "fenerbahce", "Fenerbahçe ve Beşiktaş"),
    ("Emre Belözoğlu", "fenerbahce", "Galatasaray ve Fenerbahçe"),
    ("Tuncay Şanlı", "fenerbahce", "Fenerbahçe"),
    ("Nihat Kahveci", "besiktas", "Beşiktaş"),
    ("Sergen Yalçın", "besiktas", "Beşiktaş"),
    ("Hakan Şükür", "galatasaray", "Galatasaray"),
]


@dataclass
class NostalgiaProfile:
    player_name: str
    club_key: str
    super_lig_hint: str
    wiki_summary: str
    recent_news: str


def pick_next_player(past_titles: list[str], forced_player: str = "") -> tuple[str, str, str]:
    """Henüz videosu yapılmamış sıradaki Süper Lig efsanesini seçer."""
    if forced_player.strip():
        low = forced_player.strip().lower()
        for name, club, hint in SUPER_LIG_NOSTALGIA_ROSTER:
            if low in name.lower():
                return name, club, hint
        return forced_player.strip(), "default", "Süper Lig"

    past_joined = " | ".join(past_titles).lower()
    for name, club, hint in SUPER_LIG_NOSTALGIA_ROSTER:
        if name.lower() not in past_joined:
            return name, club, hint
    return SUPER_LIG_NOSTALGIA_ROSTER[0]


def _fetch_wiki_extract(player_name: str, lang: str) -> str:
    try:
        resp = requests.get(
            f"https://{lang}.wikipedia.org/w/api.php",
            headers={"User-Agent": USER_AGENT},
            params={
                "action": "query",
                "prop": "extracts",
                "exintro": False,
                "explaintext": True,
                "exchars": 2200,
                "redirects": 1,
                "titles": player_name,
                "format": "json",
            },
            timeout=12,
        )
        if resp.status_code != 200:
            return ""
        pages = resp.json().get("query", {}).get("pages", {})
        for p in pages.values():
            ext = str(p.get("extract") or "").strip()
            if len(ext) > 120:
                return ext[:1800]
    except Exception:
        pass
    return ""


def _fetch_recent_player_news(player_name: str) -> str:
    """Google News TR üzerinden oyuncunun 2025-2026 güncel haber başlıklarını çeker."""
    try:
        q = urllib.parse.quote(f'"{player_name}" futbol OR şimdi OR yeni OR emekli')
        url = f"https://news.google.com/rss/search?q={q}&hl=tr&gl=TR&ceid=TR:tr"
        resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=12)
        if resp.status_code != 200:
            return ""
        parsed = feedparser.parse(resp.content)
        lines = []
        for entry in parsed.entries[:6]:
            t = str(getattr(entry, "title", "") or "").strip()
            pub = str(getattr(entry, "published", "") or "").strip()
            if t:
                lines.append(f"- {t} ({pub[:16]})")
        return "\n".join(lines)
    except Exception:
        return ""


def research_player(player_name: str, club_key: str, super_lig_hint: str) -> NostalgiaProfile:
    tr_wiki = _fetch_wiki_extract(player_name, "tr")
    en_wiki = _fetch_wiki_extract(player_name, "en")
    wiki = f"TR Wikipedia:\n{tr_wiki[:1200]}\n\nEN Wikipedia:\n{en_wiki[:1000]}".strip()
    news = _fetch_recent_player_news(player_name)
    logger.info("Nostalji araştırması tamamlandı: %s (wiki=%d kr, güncel haber=%d kr)", player_name, len(wiki), len(news))
    return NostalgiaProfile(
        player_name=player_name,
        club_key=club_key,
        super_lig_hint=super_lig_hint,
        wiki_summary=wiki,
        recent_news=news,
    )


def _normalize_ascii(text: str) -> str:
    """Türkçe ve Slav/Avrupa diakritiklerini (Özil, Şükür, Krasić, Hamšík, Baroš, Gómez, Kežman) ASCII'ye indirger."""
    tr_map = str.maketrans({"ı": "i", "İ": "i", "ł": "l", "Ł": "l", "đ": "d", "Đ": "d"})
    decomposed = unicodedata.normalize("NFKD", text.translate(tr_map))
    return decomposed.encode("ascii", "ignore").decode("ascii").lower()


def _is_safe_commons_license(extmeta: dict) -> tuple[bool, str]:
    """Yalnızca ticari kullanıma açık CC0 / Public Domain / CC-BY (NC/ND hariç) lisanslara izin verir."""
    if not isinstance(extmeta, dict) or not extmeta:
        return False, "missing-extmetadata"

    non_free = str((extmeta.get("NonFree") or {}).get("value") or "").strip().lower()
    if non_free == "true":
        return False, "non-free"

    short_name = str((extmeta.get("LicenseShortName") or {}).get("value") or "").strip()
    lic_code = str((extmeta.get("License") or {}).get("value") or "").strip()
    lic_low = f"{short_name} {lic_code}".lower()

    if not lic_low.strip():
        return False, "empty-license"

    forbidden = ("-nc", "by-nc", "non-commercial", "noncommercial", "-nd", "by-nd", "no-deriv", "noderiv", "non-free", "fair use", "all rights reserved")
    if any(tok in lic_low for tok in forbidden):
        return False, short_name or lic_code

    allowed = (
        "cc0" in lic_low
        or "cc-zero" in lic_low
        or "public domain" in lic_low
        or lic_code.lower().startswith("pd")
        or short_name.lower().startswith("pd")
        or "cc by" in lic_low
        or "cc-by" in lic_low
    )
    return allowed, short_name or lic_code


def _format_commons_attribution(extmeta: dict, lic_label: str) -> str:
    """Wikimedia Commons extmetadata'dan temiz CC atıf satırı üretir."""
    raw_artist = str((extmeta.get("Artist") or {}).get("value") or "")
    artist = html.unescape(re.sub(r"<[^>]+>", " ", raw_artist))
    artist = re.sub(r"\s+", " ", artist).strip()
    if len(artist) > 64:
        artist = artist[:61].rstrip() + "..."
    if not artist:
        artist = "Wikimedia Commons"
    lic = lic_label.strip() or "CC"
    return f"Fotoğraf: {artist} ({lic}) / Wikimedia Commons"


def fetch_verified_player_photos(player_name: str, work_dir: Path, max_photos: int = 3) -> list[tuple[Path, str]]:
    """
    Wikimedia Commons'tan YALNIZCA dosya başlığında oyuncunun soyadını/adını taşıyan
    ve lisansı CC0 / Public Domain / CC-BY (NC/ND hariç) olarak doğrulanan gerçek HD fotoğrafları indirir.
    Her öğe `(photo_path, attribution_str)` çifti olarak döner.
    """
    surname = re.sub(r"[^a-z]", "", _normalize_ascii(player_name.split()[-1]))
    if len(surname) < 3:
        surname = re.sub(r"[^a-z]", "", _normalize_ascii(player_name))

    ascii_name = _normalize_ascii(player_name)
    search_queries = [player_name]
    if ascii_name != player_name.lower():
        search_queries.append(ascii_name)

    saved: list[tuple[Path, str]] = []
    used: set[str] = set()
    try:
        for query_name in search_queries:
            if len(saved) >= max_photos:
                break
            resp = requests.get(
                "https://commons.wikimedia.org/w/api.php",
                headers={"User-Agent": USER_AGENT},
                params={
                    "action": "query",
                    "generator": "search",
                    "gsrnamespace": 6,
                    "gsrsearch": f'"{query_name}" filetype:bitmap',
                    "gsrlimit": 15,
                    "prop": "imageinfo",
                    "iiprop": "url|size|mime|extmetadata",
                    "iiurlwidth": 1200,
                    "format": "json",
                },
                timeout=15,
            )
            if resp.status_code != 200:
                continue
            pages = resp.json().get("query", {}).get("pages", {})
            for page in pages.values():
                title_raw = str(page.get("title") or "")
                title_norm = _normalize_ascii(title_raw)
                if surname not in title_norm:
                    continue
                infos = page.get("imageinfo") or []
                if not infos:
                    continue
                info = infos[0]
                if (info.get("mime") or "").lower() not in ("image/jpeg", "image/png"):
                    continue
                extmeta = info.get("extmetadata") or {}
                ok_lic, lic_label = _is_safe_commons_license(extmeta)
                if not ok_lic:
                    logger.debug("Güvensiz/kısıtlı lisans reddedildi (%s): %s [%s]", player_name, title_raw[:50], lic_label)
                    continue
                url = info.get("thumburl") or info.get("url")
                if not url or url in used:
                    continue
                try:
                    dl = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=15)
                    if dl.status_code == 200 and len(dl.content) > 25_000:
                        im = Image.open(io.BytesIO(dl.content)).convert("RGB")
                        if im.size[0] >= 500 and im.size[1] >= 400:
                            out = work_dir / f"player_photo_{len(saved):02d}.png"
                            im.save(out, format="PNG")
                            used.add(url)
                            attribution = _format_commons_attribution(extmeta, lic_label)
                            saved.append((out, attribution))
                            logger.info(
                                "Doğrulanmış oyuncu fotoğrafı indirildi (%s, lisans=%s): %s | %s",
                                player_name,
                                lic_label,
                                title_raw[:60],
                                attribution,
                            )
                            if len(saved) >= max_photos:
                                break
                except Exception:
                    continue
    except Exception as exc:
        logger.debug("Oyuncu fotoğrafı alınamadı (%s): %s", player_name, exc)
    return saved


def fetch_scene_specific_photo(
    scene_query: str,
    required_player: str,
    work_dir: Path,
    out_name: str,
    used_urls: set[str],
) -> Optional[tuple[Path, str]]:
    """
    Sahneye özel 'Oyuncu + Kulüp' (ör. 'Didier Drogba Galatasaray', 'Mbaye Diagne Kasimpasa')
    araması yapar; boş stat yerine oyuncunun o kulüp formalı gerçek fotoğrafını önceliklendirir.
    """
    raw_q = (scene_query or "").strip()
    if not raw_q:
        return None

    ascii_q = _normalize_ascii(raw_q)
    surname = ""
    if required_player:
        surname = re.sub(r"[^a-z]", "", _normalize_ascii(required_player.split()[-1]))
        if len(surname) < 3:
            surname = re.sub(r"[^a-z]", "", _normalize_ascii(required_player))

    # Sorgudaki kulüp/anahtar kelimeleri puanla (hem soyadı hem kulüp geçen fotoğraf 1. öncelik!)
    q_tokens = [t for t in re.findall(r"[a-z]{4,}", ascii_q) if t not in ("football", "soccer", "match", "player", "futbol")]

    try:
        resp = requests.get(
            "https://commons.wikimedia.org/w/api.php",
            headers={"User-Agent": USER_AGENT},
            params={
                "action": "query",
                "generator": "search",
                "gsrnamespace": 6,
                "gsrsearch": f"{ascii_q} filetype:bitmap",
                "gsrlimit": 14,
                "prop": "imageinfo",
                "iiprop": "url|size|mime|extmetadata",
                "iiurlwidth": 1200,
                "format": "json",
            },
            timeout=15,
        )
        if resp.status_code != 200:
            return None
        pages = resp.json().get("query", {}).get("pages", {})
        ranked: list[tuple[int, str, dict, str]] = []
        for page in pages.values():
            title_raw = str(page.get("title") or "")
            infos = page.get("imageinfo") or []
            if not infos:
                continue
            info = infos[0]
            if (info.get("mime") or "").lower() not in ("image/jpeg", "image/png"):
                continue
            extmeta = info.get("extmetadata") or {}
            ok_lic, lic_label = _is_safe_commons_license(extmeta)
            if not ok_lic:
                continue
            url = info.get("thumburl") or info.get("url")
            if not url or url in used_urls:
                continue
            desc = str((extmeta.get("ImageDescription") or {}).get("value") or "")
            haystack = _normalize_ascii(f"{title_raw} {desc}")
            if surname and surname not in haystack:
                continue
            score = sum(10 for tok in q_tokens if tok in haystack)
            if surname and surname in _normalize_ascii(title_raw):
                score += 8
            if score >= 8:
                ranked.append((score, url, extmeta, lic_label))

        ranked.sort(key=lambda x: x[0], reverse=True)
        for score, url, extmeta, lic_label in ranked[:5]:
            try:
                dl = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=15)
                if dl.status_code == 200 and len(dl.content) > 25_000:
                    im = Image.open(io.BytesIO(dl.content)).convert("RGB")
                    if im.size[0] >= 500 and im.size[1] >= 400:
                        out = work_dir / out_name
                        im.save(out, format="PNG")
                        used_urls.add(url)
                        attr = _format_commons_attribution(extmeta, lic_label)
                        logger.info("Sahneye özel kulüp/oyuncu fotoğrafı bulundu (puan=%d, '%s'): %s", score, raw_q, attr)
                        return (out, attr)
            except Exception:
                continue
    except Exception as exc:
        logger.debug("Sahneye özel fotoğraf araması başarısız (%s): %s", raw_q, exc)
    return None
