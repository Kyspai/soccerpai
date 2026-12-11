import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output_videos"
WORK_DIR = BASE_DIR / "tmp_work"

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite").strip()
DRY_RUN = os.getenv("DRY_RUN", "false").strip().lower() in ("1", "true", "yes")
USER_AGENT = "SoccerPaiBot/1.0 (+https://github.com/Kyspai/soccerpai)"

# Türkiye'nin en hızlı spor/futbol RSS kaynakları
FOOTBALL_FEEDS = [
    ("NTV Spor", "https://www.ntvspor.net/rss"),
    ("TRT Spor", "https://www.trtspor.com.tr/rss/futbol.rss"),
    ("TRT Spor Genel", "https://www.trtspor.com.tr/sondakika.rss"),
    ("Fanatik", "https://www.fanatik.com.tr/rss/futbol"),
    ("Fotomaç", "https://www.fotomac.com.tr/rss/futbol.xml"),
    ("Sporx", "https://www.sporx.com/rss/futbol.xml"),
    ("AA Spor", "https://www.aa.com.tr/tr/rss/default?cat=spor"),
]
