"""
SoccerPai — Doğrulanmış Gerçek Kulüp Stadı ve Futbol Stok Fotoğraf Motoru

Rastgele/alakasız fotoğrafları ve AI karikatürlerini önlemek için:
- Her kulübün gerçek stadyumu için Wikimedia Commons araması + sıkı başlık doğrulaması yapar.
- Logo, harita, diyagram, bayrak gibi bitmap dışı/ikon içerikleri eler.
- İsteğe bağlı `PEXELS_API_KEY` varsa Pexels'ten temiz futbol stok fotoğrafları destekler.
- Yatay/kare fotoğrafları 1620x2880 (1.5x supersampled) 9:16 editoryal çerçeveye kırpmadan yerleştirir.
"""

import io
import logging
import os
from pathlib import Path
from typing import Optional

import requests
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from config import USER_AGENT

logger = logging.getLogger(__name__)

PEXELS_API_KEY = os.getenv("PEXELS_API_KEY", "").strip()

CLUB_STADIUM_QUERIES: dict[str, list[str]] = {
    "galatasaray": [
        "Rams Park",
        "Türk Telekom Stadyumu",
        "Ali Sami Yen Spor Kompleksi",
        "Nef Stadyumu",
    ],
    "fenerbahce": [
        "Şükrü Saracoğlu",
        "Ülker Stadyumu",
        "Fenerbahçe Şükrü Saracoğlu",
    ],
    "besiktas": [
        "Vodafone Park",
        "Tüpraş Stadyumu",
        "Beşiktaş Park",
    ],
    "trabzonspor": [
        "Şenol Güneş Spor Kompleksi",
        "Papara Park",
        "Akyazı Stadyumu",
    ],
    "milli_takim": [
        "Atatürk Olimpiyat Stadyumu",
        "Turkey national football team",
    ],
    "default": [
        "football stadium night",
        "UEFA Champions League stadium",
        "Istanbul football stadium",
    ],
}

CLUB_STADIUM_REQUIRED_TERMS: dict[str, list[str]] = {
    "galatasaray": ["rams park", "türk telekom", "turk telekom", "ali sami yen", "nef stad", "galatasaray"],
    "fenerbahce": ["şükrü saracoğlu", "sukru saracoglu", "ülker stad", "ulker stad", "fenerbahçe", "fenerbahce"],
    "besiktas": ["vodafone park", "tüpraş", "tupras", "beşiktaş", "besiktas", "inönü", "inonu"],
    "trabzonspor": ["şenol güneş", "senol gunes", "papara park", "akyazı", "akyazi", "trabzonspor"],
    "milli_takim": ["atatürk olimpiyat", "ataturk olimpiyat", "turkey national football", "milli takım"],
    "default": ["stadium", "stadyum", "arena", "football", "futbol", "pitch", "soccer"],
}

_EXCLUDED_TITLE_WORDS = (
    "logo",
    "map",
    "diagram",
    "flag",
    "coat of arms",
    "icon",
    "crest",
    "emblem",
    "badge",
    "chart",
    "kit",
    "jersey svg",
    "locator",
    "ticket",
    "restaurant",
    "store",
    "shop",
    "parking",
    "metro",
    "construction",
    "toilet",
)


def _is_valid_editorial_title(title: str, required_terms: list[str]) -> bool:
    low = title.lower()
    if any(bad in low for bad in _EXCLUDED_TITLE_WORDS):
        return False
    if not required_terms:
        return True
    return any(term.lower() in low for term in required_terms)


def fetch_wikimedia_verified_photo(
    queries: list[str],
    required_terms: list[str],
    out_img: Path,
    used_urls: set[str],
) -> Optional[Path]:
    """
    Wikimedia Commons üzerinden başlığı doğrulanmış gerçek HD fotoğraf indirir.
    Yalnızca JPEG/PNG, >=700x400, >35KB ve required_terms içeren gerçek fotoğrafları kabul eder.
    """
    for query in queries:
        try:
            resp = requests.get(
                "https://commons.wikimedia.org/w/api.php",
                headers={"User-Agent": USER_AGENT},
                params={
                    "action": "query",
                    "generator": "search",
                    "gsrnamespace": 6,
                    "gsrsearch": f"{query} filetype:bitmap",
                    "gsrlimit": 12,
                    "prop": "imageinfo",
                    "iiprop": "url|size|mime",
                    "iiurlwidth": 1400,
                    "format": "json",
                },
                timeout=14,
            )
            if resp.status_code != 200:
                continue
            pages = resp.json().get("query", {}).get("pages", {})
            for page in pages.values():
                title = str(page.get("title") or "")
                if not _is_valid_editorial_title(title, required_terms):
                    continue
                infos = page.get("imageinfo") or []
                if not infos:
                    continue
                info = infos[0]
                mime = (info.get("mime") or "").lower()
                if mime not in ("image/jpeg", "image/png"):
                    continue
                img_url = info.get("thumburl") or info.get("url")
                if not img_url or img_url in used_urls:
                    continue
                dl = requests.get(img_url, headers={"User-Agent": USER_AGENT}, timeout=15)
                if dl.status_code == 200 and len(dl.content) > 35_000:
                    im = Image.open(io.BytesIO(dl.content))
                    if im.size[0] >= 700 and im.size[1] >= 400:
                        im.convert("RGB").save(out_img, format="PNG")
                        used_urls.add(img_url)
                        logger.info(
                            "Doğrulanmış Wikimedia fotoğrafı (%s) -> %s (%dx%d)",
                            query,
                            title[:70],
                            im.size[0],
                            im.size[1],
                        )
                        return out_img
        except Exception as exc:
            logger.debug("Wikimedia fotoğraf araması hatası (%s): %s", query, exc)
    return None


def fetch_pexels_football_photo(
    query: str,
    out_img: Path,
    used_urls: set[str],
) -> Optional[Path]:
    """İsteğe bağlı PEXELS_API_KEY varsa temiz futbol stok fotoğrafı indirir."""
    if not PEXELS_API_KEY or not query:
        return None
    try:
        resp = requests.get(
            "https://api.pexels.com/v1/search",
            headers={"Authorization": PEXELS_API_KEY, "User-Agent": USER_AGENT},
            params={"query": query, "per_page": 8},
            timeout=14,
        )
        if resp.status_code != 200:
            return None
        for photo in resp.json().get("photos", []):
            src = photo.get("src") or {}
            img_url = src.get("large2x") or src.get("large") or src.get("original")
            if not img_url or img_url in used_urls:
                continue
            alt = str(photo.get("alt") or "")
            dl = requests.get(img_url, headers={"User-Agent": USER_AGENT}, timeout=15)
            if dl.status_code == 200 and len(dl.content) > 35_000:
                im = Image.open(io.BytesIO(dl.content))
                if im.size[0] >= 700 and im.size[1] >= 400:
                    im.convert("RGB").save(out_img, format="PNG")
                    used_urls.add(img_url)
                    logger.info("Doğrulanmış Pexels futbol fotoğrafı (%s) -> %s", query, alt[:60])
                    return out_img
    except Exception as exc:
        logger.debug("Pexels fotoğraf araması hatası (%s): %s", query, exc)
    return None


def fetch_club_stadium_photos(
    club_key: str,
    work_dir: Path,
    count: int = 3,
    used_urls: Optional[set[str]] = None,
) -> list[Path]:
    """Kulüp temasına göre en fazla `count` adet gerçek stadyum/atmosfer fotoğrafı toplar."""
    if used_urls is None:
        used_urls = set()
    queries = CLUB_STADIUM_QUERIES.get(club_key, CLUB_STADIUM_QUERIES["default"])
    required = CLUB_STADIUM_REQUIRED_TERMS.get(club_key, CLUB_STADIUM_REQUIRED_TERMS["default"])

    photos: list[Path] = []
    for idx in range(count):
        out_img = work_dir / f"stadium_{club_key}_{idx:02d}.png"
        got = fetch_wikimedia_verified_photo(queries, required, out_img, used_urls)
        if not got and club_key != "default":
            # Kulüp stadı tükenirse genel büyük stadyum / futbol atmosferi fotoğraflarından tamamla
            got = fetch_wikimedia_verified_photo(
                CLUB_STADIUM_QUERIES["default"],
                CLUB_STADIUM_REQUIRED_TERMS["default"],
                out_img,
                used_urls,
            )
        if not got and PEXELS_API_KEY:
            got = fetch_pexels_football_photo(f"{club_key} football stadium", out_img, used_urls)
        if got:
            photos.append(got)
        else:
            break
    return photos


def _parse_hex_rgb(hex_color: str) -> tuple[int, int, int]:
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) == 6:
        try:
            return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))
        except ValueError:
            pass
    return (245, 158, 11)


def prepare_wide_editorial_frame(
    src_img: Path,
    out_img: Path,
    accent_hex: str = "#F59E0B",
) -> Path:
    """
    Gerçek fotoğrafları kırpıp bozmadan 1620x2880 (1.5x supersampled) 9:16
    keskin kenarlı editoryal spor dergisi plakasına yerleştirir:
    - Arkada koyu mat (%22 parlaklık) bulanık atmosfer zemini
    - Ortada fotoğrafın TAMAMI (0px mimari köşe, ince #F4F1EA + kulüp rengi hairline)
    """
    cw, ch = 1620, 2880
    im = Image.open(src_img).convert("RGB")
    im = ImageEnhance.Contrast(im).enhance(1.06)
    iw, ih = im.size
    aspect = iw / float(max(1, ih))
    accent_rgb = _parse_hex_rgb(accent_hex)

    if aspect >= 0.78:
        scale_bg = max(cw / iw, ch / ih)
        bg = im.resize((int(iw * scale_bg), int(ih * scale_bg)), Image.Resampling.LANCZOS)
        left = (bg.width - cw) // 2
        top = (bg.height - ch) // 2
        bg = bg.crop((left, top, left + cw, top + ch))
        bg = bg.filter(ImageFilter.GaussianBlur(radius=48))
        bg = ImageEnhance.Brightness(bg).enhance(0.22)

        max_fw = int(cw * 0.90)
        max_fh = int(ch * 0.54)
        fit_scale = min(max_fw / iw, max_fh / ih)
        fw, fh = max(1, int(iw * fit_scale)), max(1, int(ih * fit_scale))
        fg = im.resize((fw, fh), Image.Resampling.LANCZOS)

        px = (cw - fw) // 2
        py = int(ch * 0.47) - fh // 2

        draw = ImageDraw.Draw(bg)
        # Keskin 0px mimari baskı çerçevesi + kulüp renginde sol/alt vurgu şeridi
        draw.rectangle(
            [(px - 10, py - 10), (px + fw + 10, py + fh + 10)],
            fill=(14, 16, 20),
            outline=(244, 241, 234),
            width=2,
        )
        draw.rectangle(
            [(px - 10, py - 10), (px + 2, py + fh + 10)],
            fill=accent_rgb,
        )
        bg.paste(fg, (px, py))
        bg.save(out_img, format="PNG")
    else:
        scale = max(cw / iw, ch / ih)
        rs = im.resize((int(iw * scale), int(ih * scale)), Image.Resampling.LANCZOS)
        left = (rs.width - cw) // 2
        top = (rs.height - ch) // 2
        rs.crop((left, top, left + cw, top + ch)).save(out_img, format="PNG")

    return out_img
