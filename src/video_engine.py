"""
SoccerPai — 35-42 sn Viral Türk Futbolu & Nostalji Shorts/Reels Motoru

Standartlar:
- Her cümleye mutlaka yeni bir 9:16 sahne (9 cümle = 9 farklı telifsiz/doğrulanmış kare)
- Gerçek stadyum ve oyuncu fotoğrafları (Wikimedia Commons / Pexels doğrulamalı) + Playwright 2D yayın/taktik kartları
- Kesin Kadro Kuralı: Haberde açıkça en az 8 ilk-11 oyuncusu yoksa ASLA ezberden kadro kurmaz
- Tek Ses Garantisi: Google Gemini TTS 'Sadaltager' + altında -17 dB melankolik telifsiz boombap beat (FFmpeg amix)
- Hook Kütüphanesi: İlk 0.18s kuralı, 55 karakter altı başlık, A/B taraftar yorum savaşı, sıfır AI klişesi
- Sıfır titreme (zero-shake): 2160x3840 -> 1080x1920 yumuşak yakınlaşma + 24 karakter dengeli karaoke serif altyazı
"""

import base64
import json
import logging
import re
import subprocess
import threading
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from PIL import Image
from google import genai

from config import GEMINI_API_KEY, GEMINI_MODEL
from src.audio_aligner import align_spoken_words
from src.beat_maker import get_background_beat
from src.football_fetcher import CLUB_THEMES
from src.media_fetcher import fetch_club_stadium_photos, prepare_wide_editorial_frame
from src.nostalgia_engine import NostalgiaProfile, fetch_verified_player_photos
from src.tactics_renderer import render_broadcast_frames

logger = logging.getLogger(__name__)

TTS_MODEL = "gemini-3.8-flash-tts"
TTS_VOICE = "Sadaltager"

FOOTBALL_SCRIPT_PROMPT = """Sen Türkiye'nin en çok izlenen futbol Shorts & Reels kanalı SOCCERPAI'nin baş senaristisin.
Verilen Türk futbolu haberinden TAM 34-42 SANİYELİK (sıkı viral süre!) 9 VURUCU CÜMLELİK dikey video senaryosu yazacaksın.

ZORUNLU KURALLAR:
1. `scenes` dizisi KESİNLİKLE tam 9 öğe içermelidir (ne 8 ne 10).
2. SÜRE KİLİDİ (ÇOK ÖNEMLİ): Her cümle (`sentence`) KESİNLİKLE 5 İLE 8 KELİME arasında kısa ve keskin olsun! Tüm 9 cümlenin toplamı 65 kelimeyi ASLA geçmesin (toplam süre 34-41 sn kilidi!).
3. İLK YARIM SANİYE & "1 ŞOK GERÇEK" KURALI (1. Cümle + Başlık):
   - "Selam", "Merhaba", "Bugünkü haberimizde" gibi girişler ve jenerik başlıklar KESİNLİKLE YASAK!
   - İlk kelime doğrudan 1 somut şok gerçek, çarpıcı skor, bonservis rakamı veya kriz/bomba gelişme olsun.
   - `youtube_title` ASLA düz haber başlığı olmasın; merak/gerilim yaratan 1 şok gerçek açısıyla yazılsın (max 55 karakter + " #Shorts").
4. CÜMLE AKIŞI:
   - 1. cümle: Kaydırmayı anında durduran kanıtlı kanca.
   - 2-7. cümleler: Haberdeki somut rakamlar, kararlar, etkiler (bilgi uydurma!).
   - 8. cümle (YORUM SAVAŞI TETİKLEYİCİSİ): Taraftarı anında ikiye bölen, sinirlendiren veya iddialı taraf seçtiren 6-10 kelimelik keskin bir iddia + A/B sorusu yaz! (Örn: "Bu karar şampiyonluğu getirir mi, yoksa tam bir fiyasko mu?", "Sence haklı karar mı, yoksa taraftar kandırılıyor mu?"). Soğuk/nezaket dolu "Ne düşünüyorsunuz?" veya ikisi de övgü olan yumuşak seçenekler KESİNLİKLE YASAK!
   - 9. cümle (ABONE TETİKLEYİCİ): "Kararını yorumda yaz, günlük analizler için SoccerPai'ye abone ol."
5. KESİN KADRO KURALI (`pitch_lineup`):
   - YALNIZCA verilen haber metninde açıkça en az 8 ilk-11 oyuncusunun adı geçiyorsa `pitch_lineup` kullan; haberde kadro listesi yoksa ASLA ezberden kadro uydurma! (Eski/ayrılmış oyuncu yazmak kesinlikle yasak.)
   - `pitch_lineup` kullanırsan `visual_data` MUTLAKA mevkilere göre ayrılmış yapılandırılmış formatta olmalı:
     `{"formation": "4-2-3-1", "gk": "Kaleci", "def": ["SağBek", "Stoper1", "Stoper2", "SolBek"], "mid": ["ÖnLibero1", "ÖnLibero2"], "att_mid": ["SağKanat", "10Numara", "SolKanat"], "st": "Santrafor"}`
   - Asla santraforu stopere, stoperi kanada yazma! Kadro listesi yoksa `pitch_lineup` yerine `timeline` veya `real_photo` kullan.
6. YOUTUBE BAŞLIĞI (`youtube_title`): Max 55 karakter + " #Shorts" (kulüp/oyuncu adı en başta).
7. GÖRSEL YÖNETİM (`card_title` + `layout` + `visual_data`):
   - HER sahnede MUTLAKA `"card_title": "2-4 KELİME BÜYÜK HARF BAŞLIK"` alanı olacak (ör. `"SON DAKİKA BOMBA"`, `"TAKTİK KURGU"`, `"VERİ KARNESİ"`, `"TRİBÜN KARARI"`). ASLA `"SAHNE 1"`, `"SAHNE 2"` gibi yer tutucu yazma!
   - Sahneler:
     * Sahne 1: `hero_stat` (`{"metric": "96 M€" veya "SON DAKİKA", "label": "Kısa manşet", "sub": "SÜPER LİG"}`)
     * Sahne 2, 4, 6: `real_photo` (kulübün gerçek stadyumu ve futbol atmosferi fotoğrafı; ayrıca yedek olarak `visual_data` içine `hero_stat` veya `timeline` verisi koy)
     * Sahne 3: Haber ilk 11 listesi veriyorsa `pitch_lineup`, vermiyorsa `timeline` (`{"title": "...", "steps": [{"tag": "...", "text": "..."}]}`)
     * Sahne 5: `stat_bars` (`{"title": "...", "items": [{"label": "...", "value": "...", "pct": 85}]}`)
     * Sahne 7: `vs_compare` (`{"subtitle": "...", "left_name": "...", "left_val": "...", "right_name": "...", "right_val": "..."}`)
     * Sahne 8: `poll_debate` (`{"question": "...", "option_a": "...", "option_b": "..."}` — soru ve seçenekler 8. cümlenin keskin iddiasıyla 1:1 örtüşmeli; A ve B taraftarı ikiye bölen ZIT ve net 2-4 kelimelik seçenekler olmalı!)
     * Sahne 9: `outro_cta` (`{}`)
8. "AI YAZMIŞ" İŞARETLERİ YASAK: Uzun tire (—), motivasyon klişeleri yok.
9. JSON ŞEMASI (sadece saf geçerli JSON döndür):
   `{"youtube_title": "...", "youtube_description": "...", "youtube_tags": ["..."], "scenes": [{"card_title": "2-4 KELİME BAŞLIK", "sentence": "...", "layout": "...", "visual_data": {...}}]}`"""

NOSTALGIA_SCRIPT_PROMPT = """Sen Türkiye'nin en çok izlenen futbol belgesel Shorts & Reels kanalı SOCCERPAI'nin "BU OYUNCU ŞU AN NE YAPIYOR?" serisi senaristisin.
Verilen eski/kült Süper Lig futbolcusunun hikayesini ve 2026 güncel durumunu anlatan TAM 34-42 SANİYELİK 9 VURUCU CÜMLELİK dikey video senaryosu yazacaksın.

ZORUNLU KURALLAR:
1. `scenes` dizisi KESİNLİKLE tam 9 öğe içermelidir.
2. SÜRE KİLİDİ (ÇOK ÖNEMLİ): Her cümle (`sentence`) KESİNLİKLE 5 İLE 8 KELİME arasında kısa ve akıcı olsun! Tüm 9 cümlenin toplamı 65 kelimeyi ASLA geçmesin (toplam süre 34-41 sn kilidi, asla 45 sn üstüne çıkma!).
3. İLK 0.18 SANİYE & "1 ŞOK GERÇEK" KANCASI (1. Cümle + Başlık):
   - "Selam/Merhaba" ve "bugünlerde bambaşka bir hayatta, biliyor musun?" klişesi KESİNLİKLE YASAK!
   - Bu oyuncuya ÖZEL 1 çarpıcı şok gerçek, kırılma anı, bonservis/kupa rekoru veya 2026'daki şaşırtıcı yeni rolüne vuran özgün 1. cümle yaz (ilk kelimede oyuncunun adı/lakabı gelsin).
   - `youtube_title` sadece "X Şu An Ne Yapıyor?" olmasın; merak kancası ekle (ör. "Felipe Melo'nun Şaşırtan 2026 İşi! #Shorts" veya "Sneijder Futbolu Bırakınca Ne Yaptı? #Shorts", max 55 karakter + " #Shorts").
4. 9 CÜMLELİK HİKAYE AKIŞI (yalnızca verilen Wikipedia/güncel haber gerçeklerine dayan, bilgi uydurma):
   - 1. cümle: Oyuncuya özel çarpıcı merak kancası.
   - 2. cümle: Onu ilk nerede tanıdık, Avrupa/Güney Amerika çıkışı.
   - 3. cümle: Süper Lig'e gelişi ve tribünleri nasıl ateşlediği.
   - 4. cümle: Türkiye'deki en unutulmaz başarısı / kupa veya kırılma anı.
   - 5. cümle: Süper Lig'den ayrıldıktan sonra gittiği büyük kulüpler ve kazandığı kupalar.
   - 6. cümle: Futbolu bırakışı veya kariyerindeki büyük dönüşüm.
   - 7. cümle: 2025-2026 somut güncel cevabı — HANGİ KANALDA (ör. Globo/SporTV), HANGİ KULÜPTE veya HANGİ PROJEDE? Vague/genel cümle yasak!
   - 8. cümle (YORUM SAVAŞI TETİKLEYİCİSİ): Taraftarı anında ikiye bölen, itiraz ettiren veya taraf seçtiren 6-10 kelimelik keskin bir tartışma sorusu yaz! (Örn: "Melo Süper Lig'in en iyi ön liberosu muydu, yoksa abartılıyor mu?", "Quaresma efsane mi, yoksa takımı yakan şovmen mi?"). İkisi de olumlu/yumuşak seçenekler (ör. "Hırçın lider mi tutkulu oyuncu mu?") KESİNLİKLE YASAK — biri efsaneleştirsin, diğeri sertçe sorgulasın!
   - 9. cümle (ABONE & İSTEK TETİKLEYİCİ): "Sıradaki yıldızı yorumda yaz, SoccerPai'ye abone ol!"
5. YOUTUBE BAŞLIĞI (`youtube_title`): Max 55 karakter + " #Shorts" (ör. "Felipe Melo Şu An Ne Yapıyor? #Shorts").
6. GÖRSEL YÖNETİM (`card_title` + `layout` + `visual_data`):
   - HER sahnede MUTLAKA `"card_title": "2-4 KELİME BÜYÜK HARF BAŞLIK"` alanı olacak (ör. `"PİTBULL ŞİMDİ NEREDE?"`, `"AVRUPA ÇIKIŞI"`, `"GALATASARAY YILLARI"`, `"SÜPER LİG KARNESİ"`, `"SÜPER LİG SONRASI"`, `"FUTBOLA VEDA"`, `"2026 GÜNCEL ROLÜ"`, `"TRİBÜN KARARI"`, `"SOCCERPAI ARŞİV"`). ASLA `"SAHNE 1"`, `"SAHNE 2"` yazma!
   - Sahneler:
     * Sahne 1: `real_photo` (oyuncunun gerçek fotoğrafı; yedek `hero_stat`: `{"metric": "NE YAPIYOR?", "label": "OYUNCU ADI", "sub": "SÜPER LİG NOSTALJİ"}`)
     * Sahne 2: `hero_stat` (`{"metric": "<YIL veya KULÜP>", "label": "<Oyuncunun gerçek ilk çıkış takımı/olayı — bu yer tutucuyu kopyalama>", "sub": "<ÜLKE/LİG>"}`)
     * Sahne 3: `real_photo` (oyuncu / stadyum fotoğrafı)
     * Sahne 4: `stat_bars` (`{"title": "SÜPER LİG KARNESİ", "items": [{"label": "Süper Lig Maçı", "value": "154 Maç", "pct": 90}, {"label": "Toplam Kupa", "value": "8 Kupa", "pct": 80}, {"label": "Şampiyonluk", "value": "3 Kupa", "pct": 75}]}` — her satırda `label`, `value` ve `pct` DOLU olacak!)
     * Sahne 5: `career_journey` (`{"title": "SÜPER LİG SONRASI", "stops": [{"year": "...", "club": "...", "note": "..."}, ...]}` — KESİNLİKLE EN AZ 4 DURAK (`stops` >= 4 öğe) içerecek, kaynakta geçen tüm büyük kulüpleri ve kupaları kapsayacak!)
     * Sahne 6: `real_photo` (oyuncu / stadyum fotoğrafı)
     * Sahne 7: `where_now` (`{"player": "OYUNCU", "year": "2026 GÜNCEL", "headline": "Somut rol/kanal/kulüp", "status": "Kaynakta geçen somut kanal/kulüp/proje detayı"}`)
     * Sahne 8: `poll_debate` (`{"question": "...", "option_a": "...", "option_b": "..."}` — `question`, `option_a` ve `option_b` Sahne 8'in keskin tartışma cümlesiyle 1:1 AYNI olacak; A ve B mutlaka ZIT taraflar olacak, ikisi de övgü olmayacak!)
     * Sahne 9: `outro_cta` (`{}`)
7. Sadece geçerli saf JSON döndür (uzun tire `—` kullanma):
   `{"youtube_title": "...", "youtube_description": "...", "youtube_tags": ["..."], "scenes": [{"card_title": "2-4 KELİME BAŞLIK", "sentence": "...", "layout": "...", "visual_data": {...}}]}`"""

MATCH_PREVIEW_SCRIPT_PROMPT = """Sen Türkiye'nin en keskin futbol taktik Shorts & Reels kanalı SOCCERPAI'nin "BU AKŞAM MAÇ ÖNÜ ANALİZİ" baş analistisin.
Verilen Beşiktaş / Fenerbahçe / Galatasaray / Trabzonspor akşam maçı için TAM 34-41 SANİYELİK 9 VURUCU CÜMLELİK maç önü taktik analizi senaryosu yazacaksın.

ZORUNLU KURALLAR:
1. `scenes` dizisi KESİNLİKLE tam 9 öğe içermelidir.
2. SÜRE KİLİDİ (ÇOK ÖNEMLİ): Her cümle (`sentence`) KESİNLİKLE 5 İLE 8 KELİME arasında kısa ve keskin olsun! Tüm 9 cümlenin toplamı 65 kelimeyi ASLA geçmesin (34-41 sn viral kilit!).
3. İLK YARIM SANİYE & "1 ŞOK GERÇEK" KANCASI (1. Cümle + Başlık):
   - "Selam/Merhaba/Bugün" ve jenerik "X - Y Maç Önü Analizi!" başlığı KESİNLİKLE YASAK!
   - Kaynaktaki EN ÇARPICI 1 SOMUT ŞOK GERÇEĞİ seç (ör. rakibin 5 maçlık yenilgi serisi, kritik sakat/cezalı, sezon karnesi uçurumu veya puan baskısı) ve hem `youtube_title` hem 1. cümlede direkt ona vur! (Örn: "5 Maçtır Kaybeden Gaziantep'e Beşiktaş Çıkarması! #Shorts", "Beşiktaş'ta Kritik Sınav: Gaziantep Tuzağı mı? #Shorts").
4. 9 CÜMLELİK MAÇ ÖNÜ ANALİZ AKIŞI (yalnızca verilen maç ve haber gerçeklerine dayan, bilgi uydurma):
   - 1. cümle: Maçın saati, önemi ve yüksek tansiyonlu kanca.
   - 2. cümle: Stadyum atmosferi ve puan tablosu / turnuva önemi.
   - 3. cümle: Kadro düzeni veya teknik direktörün maç planı (yalnızca kaynakta 8+ ilk-11 oyuncusu varsa `pitch_lineup`, yoksa `timeline`!).
   - 4. cümle: Kritik eksikler, sakatlar, cezalılar veya sürpriz tercih.
   - 5. cümle: İki takımın sezon karnesi / form verileri (rakam uydurma!).
   - 6. cümle: Maçın kaderini belirleyecek kilit oyuncu veya kanat/orta saha eşleşmesi.
   - 7. cümle: İki takımın güçlü ve zayıf yönlerinin kafa kafaya kıyası.
   - 8. cümle (SKOR TAHMİNİ & YORUM SAVAŞI): İzleyiciyi anında skor yazmaya iten keskin soru! (Örn: "Bu akşam skor ne olur? Doğru bileni maç sonu kalpliyoruz!").
   - 9. cümle (ABONE TETİKLEYİCİ): "Skor tahminini yorumda yaz, SoccerPai'ye abone ol!"
5. KESİN KADRO KURALI (`pitch_lineup`):
   - YALNIZCA kaynak metinde açıkça en az 8 ilk-11 oyuncusu listelenmişse `pitch_lineup` kullan; yoksa ASLA ezberden kadro uydurma, `timeline` kullan!
6. YOUTUBE BAŞLIĞI (`youtube_title`): Max 55 karakter + " #Shorts" — DÜZ "X - Y Maç Önü Analizi!" YASAK; 1 şok gerçek veya merak kancasıyla yaz!
7. GÖRSEL YÖNETİM (`card_title` + `layout` + `visual_data`):
   - HER sahnede MUTLAKA `"card_title": "2-4 KELİME BÜYÜK HARF BAŞLIK"` olacak (ör. `"BU AKŞAM 20:00"`, `"MAÇ ÖNÜ ATMOSFER"`, `"TAKTİK PLAN"`, `"KRİTİK EKSİKLER"`, `"FORM KARNESİ"`, `"KİLİT EŞLEŞME"`, `"KAFA KAFAYA"`, `"SKOR TAHMİNİ"`, `"SOCCERPAI ARŞİV"`). ASLA `"SAHNE 1..9"` yazma!
   - Sahneler:
     * Sahne 1: `match_scorebug` (`{"home_abbr": "<EV 3 HARF>", "away_abbr": "<DEP 3 HARF>", "home_name": "<EV TAKIM>", "away_name": "<DEP TAKIM>", "kickoff": "<SAAT ör. 20:00 TSİ>", "home_form": "<KAYNAKTAKI 5 HARF ör. MMMMM>", "away_form": "<KAYNAKTAKI 5 HARF ör. MGBGG>", "home_record": "<G-B-M>", "away_record": "<G-B-M>", "headline": "<1 Şok Gerçek Kısa Manşet>"}`)
     * Sahne 2, 4, 6: `real_photo` (stadyum ve futbol atmosferi fotoğrafı)
     * Sahne 3: Kaynakta 8+ ilk-11 varsa `pitch_lineup`, yoksa `timeline` (`{"title": "MAÇ ÖNÜ 3 KRİTİK NOT", "steps": [{"tag": "...", "text": "..."}]}`)
     * Sahne 5: `stat_bars` (`{"title": "SEZON & FORM KARNESİ", "items": [{"label": "...", "value": "...", "pct": 80}]}`)
     * Sahne 7: `vs_compare` (`{"subtitle": "MAÇ ÖNÜ KIYAS", "left_name": "<EV SAHİBİ>", "left_val": "...", "right_name": "<DEPLASMAN>", "right_val": "..."}`)
     * Sahne 8: `score_predict` (`{"home_abbr": "<EV 3 HARF>", "away_abbr": "<DEP 3 HARF>", "question": "<8. cümledeki skor tahmini sorusu>"}`)
     * Sahne 9: `outro_cta` (`{}`)
8. Sadece saf geçerli JSON döndür (uzun tire `—` kullanma):
   `{"youtube_title": "...", "youtube_description": "...", "youtube_tags": ["..."], "scenes": [{"card_title": "2-4 KELİME BAŞLIK", "sentence": "...", "layout": "...", "visual_data": {...}}]}`"""


@dataclass
class SceneAsset:
    index: int
    sentence: str
    card_title: str
    media_path: Path
    duration_sec: float
    word_timings: list[tuple[str, float, float]] = field(default_factory=list)


@dataclass
class VideoPackage:
    video_path: Path
    title: str
    description: str
    tags: list[str]
    total_duration: float


def _extract_json(raw: str) -> dict:
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    s, e = cleaned.find("{"), cleaned.rfind("}")
    if s != -1 and e != -1:
        cleaned = cleaned[s : e + 1]
    return json.loads(cleaned)


def _run_with_timeout(fn: Callable[[], Any], timeout_sec: float) -> Any:
    box: dict[str, Any] = {}

    def _worker() -> None:
        try:
            box["res"] = fn()
        except Exception as exc:
            box["err"] = exc

    t = threading.Thread(target=_worker, daemon=True)
    t.start()
    t.join(timeout=timeout_sec)
    if t.is_alive():
        raise TimeoutError(f"Zaman aşımı (>{timeout_sec:.0f}sn)")
    if "err" in box:
        raise box["err"]
    return box.get("res")


def generate_script(source_context: str, slot_mode: str, is_nostalgia: bool = False) -> dict:
    client = genai.Client(api_key=GEMINI_API_KEY)
    if is_nostalgia:
        sys_prompt = NOSTALGIA_SCRIPT_PROMPT
    elif slot_mode == "match_preview":
        sys_prompt = MATCH_PREVIEW_SCRIPT_PROMPT
    else:
        sys_prompt = FOOTBALL_SCRIPT_PROMPT
    prompt = f"Format: {slot_mode}\n\nKaynak Bilgi:\n{source_context}\n\nKurallara birebir uyarak JSON üret."
    models = list(dict.fromkeys([GEMINI_MODEL, "gemini-3.5-flash-lite", "gemini-4-hydrogen"]))
    last_err: Optional[Exception] = None

    for m in models:
        try:
            interaction = _run_with_timeout(
                lambda m_name=m: client.interactions.create(
                    model=m_name,
                    system_instruction=sys_prompt,
                    input=prompt,
                    store=False,
                    timeout=20.0,
                ),
                timeout_sec=25.0,
            )
            if interaction and getattr(interaction, "output_text", None):
                data = _extract_json(interaction.output_text)
                if len(data.get("scenes", [])) >= 9:
                    logger.info("9 sahnelik senaryo üretildi (%s): %s", m, data.get("youtube_title"))
                    return data
        except Exception as exc:
            last_err = exc
            logger.warning("Senaryo modeli başarısız (%s): %s", m, exc)

    raise RuntimeError(f"Senaryo üretilemedi: {last_err}")


def _wav_duration(wav_path: Path) -> float:
    with wave.open(str(wav_path), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate())


def synthesize_narration(sentences: list[str], out_wav: Path, is_nostalgia: bool = False) -> float:
    """Tüm 9 cümleyi tek parça Sadaltager sesiyle seslendirir ve başlangıç sessizliğini kırpar."""
    full_text = " ".join(s.strip() for s in sentences if s.strip())
    client = genai.Client(api_key=GEMINI_API_KEY, http_options={"api_version": "v1beta"})
    style = (
        "warm, nostalgic, emotional Turkish football documentary narrator, steady crisp pacing"
        if is_nostalgia
        else "energetic, authoritative Turkish football broadcast analyst, crisp fast pacing"
    )
    last_err: Optional[Exception] = None

    for tts_model in (TTS_MODEL, "gemini-3.8-flash-lite-tts"):
        try:
            interaction = _run_with_timeout(
                lambda m=tts_model: client.interactions.create(
                    model=m,
                    input=[
                        {
                            "type": "user_input",
                            "content": [
                                {
                                    "type": "text",
                                    "text": full_text,
                                    "annotations": [{"type": "speech_metadata", "style": style}],
                                }
                            ],
                        }
                    ],
                    response_format={"type": "audio"},
                    generation_config={"speech_config": [{"voice": TTS_VOICE}]},
                    store=False,
                    timeout=35.0,
                ),
                timeout_sec=40.0,
            )
            if interaction and interaction.output_audio and interaction.output_audio.data:
                raw_wav = out_wav.with_name("raw_tts.wav")
                raw_wav.write_bytes(base64.b64decode(interaction.output_audio.data))
                try:
                    subprocess.run(
                        [
                            "ffmpeg", "-y", "-loglevel", "error",
                            "-i", str(raw_wav),
                            "-af", (
                                "silenceremove=start_periods=1:start_silence=0.04:start_threshold=-42dB,"
                                "areverse,"
                                "silenceremove=start_periods=1:start_silence=0.04:start_threshold=-42dB,"
                                "areverse"
                            ),
                            str(out_wav),
                        ],
                        check=True,
                    )
                except Exception:
                    out_wav.write_bytes(raw_wav.read_bytes())
                dur = _wav_duration(out_wav)
                logger.info("Tek parça Sadaltager sesi hazır (%s, %.1f sn).", tts_model, dur)
                return dur
        except Exception as exc:
            last_err = exc
            logger.warning("TTS hatası (%s): %s", tts_model, exc)

    raise RuntimeError(f"Sadaltager TTS başarısız: {last_err}")


def _render_smooth_zoom_segment(
    media_path: Path,
    seg_out: Path,
    duration_sec: float,
    fps: int = 30,
    max_zoom: float = 1.045,
) -> None:
    """
    FFmpeg zoompan'daki tam sayı piksel sıçramasını (kasarak yaklaşma) tamamen yok eder:
    Pillow AFFINE + BILINEAR ile 64-bit sub-pixel akıcı yakınlaşma üretip FFmpeg'e borular.
    """
    w, h = 1080, 1920
    frames = max(30, int(round(duration_sec * fps)))
    with Image.open(media_path) as im:
        base = im.convert("RGB")
        if base.size != (w, h):
            base = base.resize((w, h), Image.Resampling.LANCZOS)

    vf = (
        "drawbox=x=0:y=0:w=1080:h=305:color=black@0.40:t=fill,"
        "drawbox=x=0:y=1470:w=1080:h=450:color=black@0.56:t=fill"
    )
    proc = subprocess.Popen(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "rawvideo", "-vcodec", "rawvideo",
            "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps),
            "-i", "pipe:0",
            "-vf", vf,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-t", f"{duration_sec:.3f}",
            "-an",
            str(seg_out),
        ],
        stdin=subprocess.PIPE,
    )
    assert proc.stdin is not None
    denom = float(max(1, frames - 1))
    half_w, half_h = w / 2.0, h / 2.0
    try:
        for i in range(frames):
            z = 1.0 + (max_zoom - 1.0) * (i / denom)
            inv_z = 1.0 / z
            tx = half_w * (1.0 - inv_z)
            ty = half_h * (1.0 - inv_z)
            frame = base.transform(
                (w, h),
                Image.Transform.AFFINE,
                (inv_z, 0.0, tx, 0.0, inv_z, ty),
                resample=Image.Resampling.BILINEAR,
            )
            proc.stdin.write(frame.tobytes())
    finally:
        try:
            proc.stdin.close()
        except Exception:
            pass
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"Akıcı zoom segmenti başarısız (exit={rc}): {seg_out}")


def _build_whoosh_track(work_dir: Path, cut_times: list[float], total_dur: float) -> Optional[Path]:
    """Sahne geçişlerine çok ince, yumuşak (-18 dB) editoryal whoosh SFX kanalı üretir."""
    if not cut_times:
        return None
    try:
        one_whoosh = work_dir / "whoosh_single.wav"
        subprocess.run(
            [
                "ffmpeg", "-y", "-loglevel", "error",
                "-f", "lavfi", "-i", "anoisesrc=color=pink:duration=0.22:sample_rate=44100",
                "-af", "highpass=f=260,lowpass=f=1700,afade=t=in:st=0:d=0.07,afade=t=out:st=0.09:d=0.13,volume=0.45",
                "-ac", "2", "-ar", "44100",
                str(one_whoosh),
            ],
            check=True,
        )
        valid_cuts = [max(0.05, t - 0.06) for t in cut_times if 0.2 < t < total_dur - 0.25]
        if not valid_cuts:
            return None
        cmd = ["ffmpeg", "-y", "-loglevel", "error"]
        for _ in valid_cuts:
            cmd.extend(["-i", str(one_whoosh)])
        f_parts = []
        mix_ins = []
        for i, ct in enumerate(valid_cuts):
            ms = int(round(ct * 1000))
            f_parts.append(f"[{i}:a]adelay={ms}|{ms}[w{i}]")
            mix_ins.append(f"[w{i}]")
        filter_str = ";".join(f_parts) + f";{''.join(mix_ins)}amix=inputs={len(valid_cuts)}:normalize=0,apad=whole_dur={total_dur:.3f}[wout]"
        out_track = work_dir / "whoosh_track.wav"
        cmd.extend(["-filter_complex", filter_str, "-map", "[wout]", "-t", f"{total_dur:.3f}", "-ar", "44100", "-ac", "2", str(out_track)])
        subprocess.run(cmd, check=True)
        return out_track
    except Exception as exc:
        logger.warning("Whoosh SFX oluşturulamadı, sessiz devam ediliyor: %s", exc)
        return None


def _ass_time(seconds: float) -> str:
    cs = max(0, int(round(seconds * 100)))
    return f"{cs // 360000}:{(cs % 360000) // 6000:02d}:{(cs % 6000) // 100:02d}.{cs % 100:02d}"


def _ass_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def _wrap_words(words: list[str], max_chars: int = 24) -> list[list[str]]:
    lines: list[list[str]] = []
    cur: list[str] = []
    cur_len = 0
    for w in words:
        add = len(w) + (1 if cur else 0)
        if cur and cur_len + add > max_chars:
            lines.append(cur)
            cur = [w]
            cur_len = len(w)
        else:
            cur.append(w)
            cur_len += add
    if cur:
        lines.append(cur)
    return lines


def _chunk_timed_words(
    word_timings: list[tuple[str, float, float]],
    max_words: int = 4,
    max_chars: int = 24,
) -> list[list[tuple[str, float, float]]]:
    """Konuşulan kelimeleri 3-4 kelimelik anlık okunabilir alt yazı öbeklerine böler."""
    chunks: list[list[tuple[str, float, float]]] = []
    cur: list[tuple[str, float, float]] = []
    cur_len = 0
    for wt in word_timings:
        w = wt[0]
        add = len(w) + (1 if cur else 0)
        if cur and (len(cur) >= max_words or cur_len + add > max_chars):
            chunks.append(cur)
            cur = [wt]
            cur_len = len(w)
        else:
            cur.append(wt)
            cur_len += add
    if cur:
        chunks.append(cur)
    return chunks


def _build_ass_subtitles(scenes: list[SceneAsset], ass_path: Path) -> None:
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Brand,DejaVu Sans Mono,26,&H00EAF1F4,&H00EAF1F4,&H0014100E,&H00000000,-1,0,0,0,100,100,4,0,1,2,0,8,72,72,92,1
Style: CardTitle,DejaVu Serif,48,&H00EAF1F4,&H00EAF1F4,&H0014100E,&H90000000,-1,0,0,0,100,100,0,0,1,3,2,8,85,85,172,1
Style: Karaoke,DejaVu Serif,54,&H001BBDF5,&H00EAF1F4,&H00100A06,&HA0000000,-1,0,0,0,100,100,0,0,1,4,2,2,95,95,215,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events: list[str] = []
    total_dur = sum(s.duration_sec for s in scenes)
    events.append(f"Dialogue: 2,{_ass_time(0)},{_ass_time(total_dur)},Brand,,0,0,0,,SOCCERPAI  //  @SOCCERPAITR")

    cursor = 0.0
    for sc in scenes:
        st, en = cursor, cursor + sc.duration_sec
        if sc.card_title.strip():
            spring = r"{\fscx0\fscy0\t(0,170,\fscx114\fscy114)\t(170,290,\fscx97\fscy97)\t(290,380,\fscx100\fscy100)}"
            events.append(
                f"Dialogue: 2,{_ass_time(st)},{_ass_time(en)},CardTitle,,0,0,0,,{spring}{_ass_escape(sc.card_title.upper())}"
            )

        # Whisper gerçek zaman damgalı anlık 3-4 kelimelik karaoke öbekleri
        w_timings = sc.word_timings
        if not w_timings:
            words = sc.sentence.strip().split()
            span = max(0.3, sc.duration_sec)
            w_timings = [
                (w, st + (i / max(1, len(words))) * span, st + ((i + 1) / max(1, len(words))) * span)
                for i, w in enumerate(words)
            ]

        for chunk in _chunk_timed_words(w_timings, max_words=4, max_chars=24):
            c_start = chunk[0][1]
            c_end = chunk[-1][2]
            if c_end <= c_start:
                c_end = c_start + 0.25
            parts = []
            for wi, (w, wst, wen) in enumerate(chunk):
                next_st = chunk[wi + 1][1] if wi + 1 < len(chunk) else c_end
                dur_cs = max(6, int(round(max(0.06, next_st - wst) * 100)))
                parts.append(f"{{\\kf{dur_cs}}}{_ass_escape(w)}")
            events.append(
                f"Dialogue: 3,{_ass_time(c_start)},{_ass_time(c_end)},Karaoke,,0,0,0,,{' '.join(parts)}"
            )
        cursor = en

    ass_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")


def build_football_short(
    source_context: str,
    club_key: str,
    slot_mode: str,
    work_dir: Path,
    out_mp4: Path,
    nostalgia_profile: Optional[NostalgiaProfile] = None,
) -> VideoPackage:
    work_dir.mkdir(parents=True, exist_ok=True)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    is_nostalgia = nostalgia_profile is not None

    script = generate_script(source_context, slot_mode, is_nostalgia=is_nostalgia)
    raw_scenes = script["scenes"][:9]
    sentences = [str(s["sentence"]).strip() for s in raw_scenes]

    # 1) Tek parça Sadaltager TTS + faster-whisper gerçek kelime zamanlaması + melankolik beat
    full_audio = work_dir / "full_narration.wav"
    total_dur = synthesize_narration(sentences, full_audio, is_nostalgia=is_nostalgia)
    scene_bounds, scene_words = align_spoken_words(full_audio, sentences, total_dur)
    beat_seed = sum(ord(c) for c in (nostalgia_profile.player_name if nostalgia_profile else club_key))
    beat_audio = get_background_beat(work_dir, total_dur, seed=beat_seed)

    # 3) Doğrulanmış gerçek fotoğraflar havuzu (AI karikatür YASAK -> gerçek stat & oyuncu fotoğrafı + CC atıf)
    used_photo_urls: set[str] = set()
    real_photo_pool: list[tuple[Path, str]] = []
    if nostalgia_profile:
        real_photo_pool.extend(fetch_verified_player_photos(nostalgia_profile.player_name, work_dir, max_photos=3))
    stadium_photos = fetch_club_stadium_photos(club_key, work_dir, count=3, used_urls=used_photo_urls)
    real_photo_pool.extend(stadium_photos)

    # 4) Tüm 9 sahne için Playwright 1080x1920 yayın/taktik/nostalji kartlarını üret (güçlü yerel/yedek taban)
    broadcast_paths = render_broadcast_frames(raw_scenes, club_key, work_dir)
    _, secondary_hex, accent_hex, _ = CLUB_THEMES.get(club_key, CLUB_THEMES["default"])

    scenes: list[SceneAsset] = []
    used_attributions: list[str] = []
    photo_cursor = 0

    for idx, sc in enumerate(raw_scenes):
        st_b, en_b = scene_bounds[idx]
        dur = max(1.6, en_b - st_b)
        media_path = broadcast_paths[idx]
        layout = str(sc.get("layout") or "").lower()

        raw_title = str(sc.get("card_title") or "").strip()
        if re.fullmatch(r"SAHNE\s*\d+", raw_title, flags=re.IGNORECASE):
            raw_title = ""
        card_title = raw_title[:34]

        if layout in ("real_photo", "flux_art") and idx != 8 and photo_cursor < len(real_photo_pool):
            raw_photo, photo_attr = real_photo_pool[photo_cursor]
            photo_cursor += 1
            framed = work_dir / f"framed_photo_{idx:02d}.png"
            prepare_wide_editorial_frame(raw_photo, framed, accent_hex=accent_hex)
            media_path = framed
            if photo_attr and photo_attr not in used_attributions:
                used_attributions.append(photo_attr)
            logger.info("Sahne %d/9 [%s]: Doğrulanmış gerçek fotoğraf kullanıldı (%s).", idx + 1, card_title or "-", raw_photo.name)
        else:
            logger.info("Sahne %d/9 [%s] (%s): Playwright 2D yayın/taktik kartı hazır.", idx + 1, card_title or "-", layout or "hero_stat")

        scenes.append(
            SceneAsset(
                index=idx,
                sentence=sentences[idx],
                card_title=card_title,
                media_path=media_path,
                duration_sec=dur,
                word_timings=scene_words[idx],
            )
        )

    # 5) Gerçek sub-pixel akıcı yakınlaşma (FFmpeg zoompan tam sayı sıçraması/kasma tamamen giderildi)
    seg_paths: list[Path] = []
    for sc in scenes:
        seg_out = work_dir / f"seg_{sc.index:02d}.mp4"
        _render_smooth_zoom_segment(sc.media_path, seg_out, sc.duration_sec, fps=30, max_zoom=1.045)
        seg_paths.append(seg_out)

    concat_file = work_dir / "concat.txt"
    concat_file.write_text("\n".join(f"file '{p.as_posix()}'" for p in seg_paths) + "\n", encoding="utf-8")
    raw_video = work_dir / "raw_video.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(concat_file), "-c", "copy", str(raw_video)],
        check=True,
    )

    ass_path = work_dir / "subtitles.ass"
    _build_ass_subtitles(scenes, ass_path)
    ass_esc = ass_path.as_posix().replace(":", "\\:")
    fade_out_st = max(0.5, total_dur - 1.2)
    bar_hex = "0x" + secondary_hex.lstrip("#")
    cut_times = [b[0] for b in scene_bounds[1:]]
    whoosh_track = _build_whoosh_track(work_dir, cut_times, total_dur)

    # 6) Tek parça Sadaltager konuşma + (-17 dB) beat + sahne geçiş whoosh SFX + üstte 8px canlı ilerleme çubuğu
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", str(raw_video),
        "-i", str(full_audio),
        "-stream_loop", "-1", "-i", str(beat_audio),
        "-f", "lavfi", "-i", f"color=c={bar_hex}:s=1080x8:r=30:d={total_dur:.3f}",
    ]
    if whoosh_track and whoosh_track.exists():
        cmd.extend(["-i", str(whoosh_track)])
        audio_fc = (
            f"[1:a]volume=1.0[voice];"
            f"[2:a]volume=0.14,afade=t=in:st=0:d=0.6,afade=t=out:st={fade_out_st:.2f}:d=1.2[beat];"
            f"[4:a]volume=0.18[sfx];"
            f"[voice][beat][sfx]amix=inputs=3:duration=first:dropout_transition=2,alimiter=limit=0.95[aout]"
        )
    else:
        audio_fc = (
            f"[1:a]volume=1.0[voice];"
            f"[2:a]volume=0.14,afade=t=in:st=0:d=0.6,afade=t=out:st={fade_out_st:.2f}:d=1.2[beat];"
            f"[voice][beat]amix=inputs=2:duration=first:dropout_transition=2,alimiter=limit=0.95[aout]"
        )
    video_fc = (
        f"[0:v]ass='{ass_esc}'[vsub];"
        f"[vsub][3:v]overlay=x='-W+(W*min(t/{max(1.0, total_dur):.3f},1))':y=0:shortest=1[vout]"
    )
    cmd.extend([
        "-filter_complex", f"{video_fc};{audio_fc}",
        "-map", "[vout]",
        "-map", "[aout]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
        "-shortest",
        "-movflags", "+faststart",
        str(out_mp4),
    ])
    subprocess.run(cmd, check=True)

    title = str(script.get("youtube_title") or "Süper Lig Son Dakika! #Shorts").strip()
    if "#shorts" not in title.lower():
        title = f"{title[:88]} #Shorts"
    desc = str(script.get("youtube_description") or "Türk futbolundan anlık analizler için @SoccerPai'yi takip et! #futbol #süperlig #shorts").strip()
    if used_attributions:
        attr_block = "\n\nGörsel Kaynaklar:\n" + "\n".join(f"- {a}" for a in used_attributions)
        if "Görsel Kaynaklar:" not in desc:
            desc = f"{desc}{attr_block}"
        logger.info("YouTube açıklamasına %d adet CC görsel atıfı eklendi.", len(used_attributions))
    tags = [str(t).strip() for t in (script.get("youtube_tags") or ["futbol", "süper lig", "shorts", "soccerpai"])][:15]

    logger.info("SoccerPai Shorts/Reels videosu hazır! Süre: %.1f sn -> %s", total_dur, out_mp4)
    return VideoPackage(video_path=out_mp4, title=title, description=desc, tags=tags, total_duration=total_dur)
