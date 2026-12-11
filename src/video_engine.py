"""
SoccerPai — 35-42 sn Viral Türk Futbolu Shorts & Reels Motoru

Standartlar:
- Her cümleye mutlaka yeni bir 9:16 sahne (9 cümle = 9 farklı telifsiz yayın/taktik/FLUX karesi)
- Tek Ses Garantisi: Google Gemini TTS 'Sadaltager' (tek API çağrısı + 0.04s sessizlik kırpma)
- Hook Kütüphanesi: İlk 0.18s kuralı, 55 karakter altı YouTube başlık, A/B taraftar yorum savaşı, sıfır AI klişesi
- Sıfır titreme (zero-shake): 2160x3840 supersample + yumuşak 1.00 -> 1.06 yakınlaşma
- Yaylanan pop-up başlıklar + 24 karakter dengeli kelime kelime parlayan karaoke serif altyazı
"""

import base64
import io
import json
import logging
import random
import re
import subprocess
import threading
import time
import urllib.parse
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

import requests
from google import genai
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from config import GEMINI_API_KEY, GEMINI_MODEL, USER_AGENT
from src.beat_maker import get_background_beat
from src.tactics_renderer import render_broadcast_frames

logger = logging.getLogger(__name__)

TTS_MODEL = "gemini-3.8-flash-tts"
TTS_VOICE = "Sadaltager"

FOOTBALL_SCRIPT_PROMPT = """Sen Türkiye'nin en çok izlenen futbol Shorts & Reels kanalı SOCCERPAI'nin baş senaristisin.
Verilen Türk futbolu haberinden 35-42 saniyelik, %90+ izlenme tutma ve yüksek yorum savaşı yaratacak TAM 9 VURUCU CÜMLELİK dikey video senaryosu yazacaksın.

ZORUNLU KURALLAR:
1. `scenes` dizisi KESİNLİKLE tam 9 öğe içermelidir (ne 8 ne 10).
2. İLK YARIM SANİYE KURALI (1. Cümle):
   - "Selam", "Merhaba", "Bugünkü haberimizde" gibi girişler KESİNLİKLE YASAK!
   - İlk kelime doğrudan çarpıcı skor, bonservis rakamı, sürpriz kadro kararı veya transfer bombası olsun.
3. Her cümle (`sentence`) kısa, vurucu, tutkulu spor spikeri konuşma dilinde ve KESİNLİKLE 6-9 kelime arasında olmalı (toplam video süresi tam 34-42 saniye çıksın, 44 saniyeyi asla aşmasın):
   - 1. cümle: Kaydırmayı anında durduran kanıtlı futbol kancası.
   - 2-7. cümleler: Somut rakamlar, taktik detaylar, kadro/transfer gerçekleri (bilgi uydurma!).
   - 8. cümle: Taraftarları yoruma kilitleyen somut A/B kıyas sorusu (ör. "Sence Osimhen mi, En-Nesyri mi fark yaratır?"). Klişe "Ne düşünüyorsunuz?" YASAK!
   - 9. cümle: "Günlük futbol analizleri için SoccerPai'ye abone ol!"
4. "AI YAZMIŞ" İŞARETLERİ YASAK: Uzun tire (—), motivasyon klişeleri, boş karşıtlık cümleleri kullanma.
5. YOUTUBE BAŞLIĞI (`youtube_title`): Max 55 karakter + " #Shorts" (kulüp/oyuncu adı en başta olsun).
6. GÖRSEL YÖNETİM (`layout` + `visual_data` + `flux_prompt`):
   - 9 sahnenin TAMAMI birbirinden farklı kompozisyonda olmalı.
   - `layout` değerleri şunlardan biri olmalı:
     * Sahne 1: `hero_stat` (`visual_data`: `{"metric": "45 M€" veya "SON DAKİKA", "label": "Kısa başlık", "sub": "SÜPER LİG"}`)
     * Sahne 2, 4, 6: `flux_art` (2D modern futbol belgesel illüstrasyonu; `flux_prompt` İngilizce, "no text, no letters, no watermark")
     * Sahne 3: `pitch_lineup` (`visual_data`: `{"formation": "4-2-3-1", "players": ["11 oyuncu veya mevki"]}`) veya `timeline` (`{"title": "...", "steps": [{"tag": "...", "text": "..."}]}`)
     * Sahne 5: `stat_bars` (`visual_data`: `{"title": "...", "items": [{"label": "...", "value": "...", "pct": 85}]}`)
     * Sahne 7: `vs_compare` (`visual_data`: `{"subtitle": "...", "left_name": "...", "left_val": "...", "right_name": "...", "right_val": "..."}`)
     * Sahne 8: `poll_debate` (`visual_data`: `{"question": "...", "option_a": "...", "option_b": "..."}`)
     * Sahne 9: `outro_cta` (`visual_data`: `{}`)
7. Sadece geçerli saf JSON döndür (markdown kod bloğu ekleme).

JSON Şeması:
{
  "youtube_title": "Kulüp/Oyuncu Başta Çarpıcı Başlık (max 55 kr) #Shorts",
  "youtube_description": "Kısa futbol özeti + @SoccerPai takip çağrısı + #futbol #süperlig #shorts",
  "youtube_tags": ["futbol", "süper lig", "galatasaray", "fenerbahçe", "beşiktaş", "shorts", "soccerpai"],
  "scenes": [
    {
      "sentence": "Türkçe konuşma cümlesi",
      "card_title": "KISA BAŞLIK (2-4 KELİME)",
      "layout": "hero_stat | pitch_lineup | stat_bars | vs_compare | timeline | poll_debate | flux_art | outro_cta",
      "visual_data": {},
      "flux_prompt": "2D modern editorial sports vector illustration of ..., dramatic stadium lights, no text, no letters, no watermark"
    }
  ]
}"""


NOSTALGIA_SCRIPT_PROMPT = """Sen Türkiye'nin en çok izlenen futbol belgesel & nostalji Shorts kanalı SOCCERPAI'nin baş senaristisin.
Verilen Süper Lig efsanesinin hikayesini ("Bu Oyuncu Şu An Ne Yapıyor?" formatında) 34-42 saniyelik, melankolik ve sürükleyici TAM 9 VURUCU CÜMLELİK senaryoya dönüştüreceksin.

ZORUNLU KURALLAR:
1. `scenes` dizisi KESİNLİKLE tam 9 öğe içermelidir.
2. İLK YARIM SANİYE KURALI (1. Cümle):
   - "Selam", "Merhaba", "Bu videoda" KESİNLİKLE YASAK!
   - Doğrudan efsaneyi ve merakı patlat: Örn. "Süper Lig'i sallayan Ryan Babel şu an ne yapıyor?" veya "[Takım] taraftarının unutamadığı [Oyuncu] şimdi nerede?"
3. Her cümle (`sentence`) KESİNLİKLE 6-9 kelime arasında, akıcı belgesel tonunda olsun (toplam süre 34-42 sn):
   - 1. cümle: İlk 0.18sn hook (oyuncunun adı + şu an ne yapıyor merakı).
   - 2. cümle: İlk çıkışı ve onu dünyaya tanıtan dönem.
   - 3. cümle: Süper Lig'e geliş hikayesi.
   - 4. cümle: Türkiye'de yaptıkları (şampiyonluk/coşku YA DA beklentileri karşılayamaması — verilen kaynağa sadık kal, bilgi uydurma!).
   - 5. cümle: Süper Lig'den ayrıldıktan sonra gittiği takımlar.
   - 6. cümle: Kariyerindeki kırılma anı veya futbolu bırakma / geçiş süreci.
   - 7. cümle: ŞU AN NE YAPIYOR? (2025-2026 güncel işi, rolü veya hayatı — verilen Wikipedia ve haber kaynaklarından!).
   - 8. cümle: Taraftarları bölen somut A/B yorum savaşı sorusu (ör. "Sence Babel efsane miydi, beklentinin altında mı kaldı?").
   - 9. cümle: "Yarın hangi eski yıldızı anlatalım? Yorumda yaz ve SoccerPai'ye abone ol!"
4. "AI YAZMIŞ" İŞARETLERİ YASAK (uzun tire, motivasyon klişeleri yok).
5. YOUTUBE BAŞLIĞI (`youtube_title`): Max 55 karakter + " #Shorts" (oyuncu adı en başta: ör. "Ryan Babel Şu An Ne Yapıyor? #Shorts").
6. GÖRSEL YÖNETİM (`layout` + `visual_data` + `flux_prompt`):
   - Sahne 1: `hero_stat` (`{"metric": "DÖNEM / YIL", "label": "OYUNCU ADI", "sub": "SÜPER LİG NOSTALJİ"}`)
   - Sahne 2, 4, 6: `player_photo` (doğrulanmış gerçek oyuncu fotoğrafı kullanılır; `visual_data` da yine fallback için dolu olsun)
   - Sahne 3: `career_journey` (`{"title": "KARİYER YOLCULUĞU", "stops": [{"year": "2004", "club": "AJAX", "note": "Avrupa çıkışı"}, {"year": "2017", "club": "BEŞİKTAŞ", "note": "Süper Lig şampiyonluğu"}, {"year": "2019", "club": "GALATASARAY", "note": "Kısa dönem"}, {"year": "ŞİMDİ", "club": "GÜNCEL", "note": "Yeni hayat"}]}`)
   - Sahne 5: `stat_bars` (`{"title": "SÜPER LİG KARNESİ", "items": [{"label": "...", "value": "...", "pct": 85}]}`)
   - Sahne 7: `where_now` (`{"player": "OYUNCU ADI", "headline": "BÜYÜK FİNAL / YENİ ROL", "status": "2026 güncel durumu tek net cümle", "year": "2026 GÜNCEL"}`)
   - Sahne 8: `poll_debate` (`{"question": "...", "option_a": "...", "option_b": "..."}`)
   - Sahne 9: `outro_cta` (`{}`)
7. Sadece saf JSON döndür.

JSON Şeması:
{
  "youtube_title": "Oyuncu Adı Şu An Ne Yapıyor? #Shorts",
  "youtube_description": "Kısa kariyer özeti + yarın kimi anlatalım? + #futbol #süperlig #nostalji #shorts",
  "youtube_tags": ["futbol", "süper lig", "nostalji", "şu an ne yapıyor", "shorts", "soccerpai"],
  "scenes": [
    {
      "sentence": "Türkçe konuşma cümlesi",
      "card_title": "KISA BAŞLIK (2-4 KELİME)",
      "layout": "hero_stat | player_photo | career_journey | stat_bars | where_now | poll_debate | outro_cta",
      "visual_data": {},
      "flux_prompt": "2D nostalgic moody sports documentary illustration of ..., warm golden stadium spotlights, no text, no letters, no watermark"
    }
  ]
}"""


@dataclass
class SceneAsset:
    index: int
    sentence: str
    card_title: str
    media_path: Path
    duration_sec: float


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


def generate_football_script(source_context: str, slot_mode: str, is_nostalgia: bool = False) -> dict:
    client = genai.Client(api_key=GEMINI_API_KEY)
    sys_prompt = NOSTALGIA_SCRIPT_PROMPT if is_nostalgia else FOOTBALL_SCRIPT_PROMPT
    label = "Nostalji Dosyası" if is_nostalgia else "Futbol Haberi"
    prompt = f"Yayın Slotu: {slot_mode}\n\n{label}:\n{source_context}\n\nKurallara birebir uyarak JSON üret."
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
                    logger.info("9 sahnelik futbol senaryosu üretildi (%s): %s", m, data.get("youtube_title"))
                    return data
        except Exception as exc:
            last_err = exc
            logger.warning("Senaryo modeli başarısız (%s): %s", m, exc)

    raise RuntimeError(f"Futbol senaryosu üretilemedi: {last_err}")


def _wav_duration(wav_path: Path) -> float:
    with wave.open(str(wav_path), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate())


def synthesize_narration(sentences: list[str], out_wav: Path) -> float:
    """Tüm 9 cümleyi tek parça Sadaltager sesiyle seslendirir ve başlangıç sessizliğini kırpar."""
    full_text = " ".join(s.strip() for s in sentences if s.strip())
    client = genai.Client(api_key=GEMINI_API_KEY, http_options={"api_version": "v1beta"})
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
                                    "annotations": [
                                        {
                                            "type": "speech_metadata",
                                            "style": "energetic, authoritative Turkish football broadcast analyst, crisp pacing",
                                        }
                                    ],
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
                            "-af", "silenceremove=start_periods=1:start_silence=0.04:start_threshold=-42dB",
                            str(out_wav),
                        ],
                        check=True,
                    )
                except Exception:
                    out_wav.write_bytes(raw_wav.read_bytes())
                dur = _wav_duration(out_wav)
                logger.info("Tek parça Sadaltager futbol sesi hazır (%s, %.1f sn).", tts_model, dur)
                return dur
        except Exception as exc:
            last_err = exc
            logger.warning("TTS hatası (%s): %s", tts_model, exc)

    raise RuntimeError(f"Sadaltager TTS başarısız: {last_err}")


_last_flux_ts = 0.0


def _fetch_flux_illustration(prompt: str, out_img: Path, seed: int) -> Optional[Path]:
    """Pollinations.ai ücretsiz FLUX motoru ile %100 telifsiz 9:16 2D futbol illüstrasyonu üretir."""
    global _last_flux_ts
    full_prompt = (
        f"{prompt.strip()}. Modern 2D editorial sports documentary vector illustration, "
        "dramatic stadium floodlights, vibrant emerald green and gold accents, "
        "vertical 9:16 composition, no text, no letters, no numbers, no watermark"
    )
    encoded = urllib.parse.quote(full_prompt[:420], safe="")
    url = f"https://image.pollinations.ai/prompt/{encoded}?model=flux&width=768&height=1344&seed={seed}&nologo=true&enhance=true"
    elapsed = time.time() - _last_flux_ts
    if _last_flux_ts > 0 and elapsed < 6.0:
        time.sleep(6.0 - elapsed)
    try:
        _last_flux_ts = time.time()
        resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=35)
        if resp.status_code == 200 and len(resp.content) > 25_000:
            im = Image.open(io.BytesIO(resp.content)).convert("RGB")
            if im.size[0] >= 512 and im.size[1] >= 768:
                im.resize((1080, 1920), Image.Resampling.LANCZOS).save(out_img, format="PNG")
                return out_img
    except Exception as exc:
        logger.debug("Pollinations FLUX atlandı (Playwright kartına düşülecek): %s", exc)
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


def _build_ass_subtitles(scenes: list[SceneAsset], ass_path: Path) -> None:
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Brand,DejaVu Sans,32,&H00FFFFFF,&H00FFFFFF,&H00599605,&H00000000,-1,0,0,0,100,100,3,0,3,14,0,8,70,70,88,1
Style: CardTitle,DejaVu Serif,50,&H00FFFFFF,&H00FFFFFF,&H00120C08,&H90000000,-1,0,0,0,100,100,1,0,1,4,3,8,85,85,175,1
Style: Karaoke,DejaVu Serif,52,&H001BBDF5,&H00FFFFFF,&H00100A06,&HA0000000,-1,0,0,0,100,100,0,0,1,4,3,2,95,95,215,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events: list[str] = []
    total_dur = sum(s.duration_sec for s in scenes)
    events.append(f"Dialogue: 2,{_ass_time(0)},{_ass_time(total_dur)},Brand,,0,0,0,,⚽ SOCCERPAI  |  @SoccerPai")

    cursor = 0.0
    for sc in scenes:
        st, en = cursor, cursor + sc.duration_sec
        spring = r"{\fscx0\fscy0\t(0,170,\fscx114\fscy114)\t(170,290,\fscx97\fscy97)\t(290,380,\fscx100\fscy100)}"
        events.append(
            f"Dialogue: 2,{_ass_time(st)},{_ass_time(en)},CardTitle,,0,0,0,,{spring}{_ass_escape(sc.card_title.upper())}"
        )
        words = sc.sentence.strip().split()
        if words:
            total_w = sum(max(2, len(w)) for w in words)
            usable_cs = max(20, int(round((sc.duration_sec - 0.12) * 100)))
            formatted_lines = []
            for lw in _wrap_words(words, max_chars=24):
                parts = []
                for w in lw:
                    w_cs = max(8, int(round(usable_cs * (max(2, len(w)) / float(total_w)))))
                    parts.append(f"{{\\kf{w_cs}}}{_ass_escape(w)}")
                formatted_lines.append(" ".join(parts))
            events.append(
                f"Dialogue: 3,{_ass_time(st)},{_ass_time(en)},Karaoke,,0,0,0,,{r'\N'.join(formatted_lines)}"
            )
        cursor = en

    ass_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")


def _prepare_wide_photo_frame(src_img: Path, out_img: Path) -> Path:
    """
    Doğrulanmış gerçek oyuncu fotoğrafını kesip tanınmaz hale getirmeden 1080x1920
    (koyu sıcak nostalji bulanık fon + ortada tam kırpılmamış fotoğraf) çerçeveye oturtur.
    """
    cw, ch = 1080, 1920
    im = Image.open(src_img).convert("RGB")
    iw, ih = im.size

    scale_bg = max(cw / iw, ch / ih)
    bg = im.resize((int(iw * scale_bg), int(ih * scale_bg)), Image.Resampling.LANCZOS)
    left, top = (bg.width - cw) // 2, (bg.height - ch) // 2
    bg = bg.crop((left, top, left + cw, top + ch))
    bg = bg.filter(ImageFilter.GaussianBlur(radius=32))
    bg = ImageEnhance.Brightness(bg).enhance(0.32)

    max_fw, max_fh = int(cw * 0.92), int(ch * 0.54)
    fit = min(max_fw / iw, max_fh / ih)
    fw, fh = max(1, int(iw * fit)), max(1, int(ih * fit))
    fg = im.resize((fw, fh), Image.Resampling.LANCZOS)

    px = (cw - fw) // 2
    py = int(ch * 0.47) - fh // 2
    draw = ImageDraw.Draw(bg)
    draw.rounded_rectangle(
        [(px - 6, py - 6), (px + fw + 6, py + fh + 6)],
        radius=16,
        fill=(10, 14, 24),
        outline=(245, 158, 11),
        width=3,
    )
    bg.paste(fg, (px, py))
    bg.save(out_img, format="PNG")
    return out_img


def build_football_short(
    source_context: str,
    club_key: str,
    slot_mode: str,
    work_dir: Path,
    out_mp4: Path,
    verified_photos: Optional[list[Path]] = None,
    is_nostalgia: bool = False,
) -> VideoPackage:
    work_dir.mkdir(parents=True, exist_ok=True)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    script = generate_football_script(source_context, slot_mode, is_nostalgia=is_nostalgia)
    raw_scenes = script["scenes"][:9]
    sentences = [str(s["sentence"]).strip() for s in raw_scenes]

    # 1) Tek parça Sadaltager TTS + telifsiz melankolik boombap arka plan beat'i
    full_audio = work_dir / "full_narration.wav"
    total_dur = synthesize_narration(sentences, full_audio)
    beat_audio = get_background_beat(work_dir, total_dur, seed=abs(hash(source_context[:60])) % 97)

    # 2) Tüm 9 sahne için Playwright 1080x1920 telifsiz futbol yayın/taktik kartlarını üret
    broadcast_paths = render_broadcast_frames(raw_scenes, club_key, work_dir)

    # 3) Her sahne için en uygun görseli yerleştir (doğrulanmış oyuncu foto / FLUX / Playwright kart)
    weights = [max(4, len(s)) for s in sentences]
    total_weight = float(sum(weights))
    scenes: list[SceneAsset] = []
    photo_queue = list(verified_photos or [])

    for idx, sc in enumerate(raw_scenes):
        dur = max(2.4, total_dur * (weights[idx] / total_weight))
        media_path = broadcast_paths[idx]
        layout = str(sc.get("layout") or "").lower()
        flux_prompt = str(sc.get("flux_prompt") or "").strip()

        if (layout == "player_photo" or (is_nostalgia and idx in (1, 3, 5))) and photo_queue and idx not in (0, 8):
            raw_photo = photo_queue.pop(0)
            framed_photo = work_dir / f"framed_photo_{idx:02d}.png"
            _prepare_wide_photo_frame(raw_photo, framed_photo)
            media_path = framed_photo
            logger.info("Sahne %d/9: Doğrulanmış Wikimedia oyuncu fotoğrafı (geniş kadraj) kullanıldı.", idx + 1)
        elif layout in ("flux_art", "player_photo") and flux_prompt and idx not in (0, 8):
            flux_out = work_dir / f"flux_{idx:02d}.png"
            got = _fetch_flux_illustration(flux_prompt, flux_out, seed=random.randint(1000, 999999) + idx * 41)
            if got:
                media_path = got
                logger.info("Sahne %d/9: Pollinations FLUX 2D futbol illüstrasyonu kullanıldı!", idx + 1)
            else:
                logger.info("Sahne %d/9: Playwright 2D futbol yayın kartı kullanıldı.", idx + 1)
        else:
            logger.info("Sahne %d/9 (%s): Playwright 2D futbol yayın/taktik kartı hazır.", idx + 1, layout or "hero_stat")

        scenes.append(
            SceneAsset(
                index=idx,
                sentence=sentences[idx],
                card_title=str(sc.get("card_title") or f"SAHNE {idx+1}").strip()[:34],
                media_path=media_path,
                duration_sec=dur,
            )
        )

    # 4) Titremesiz (zero-shake) 2160x3840 -> 1080x1920 pürüzsüz yavaş yakınlaştırma
    seg_paths: list[Path] = []
    for sc in scenes:
        seg_out = work_dir / f"seg_{sc.index:02d}.mp4"
        frames = max(30, int(round(sc.duration_sec * 30)))
        vf = (
            "scale=2160:3840:flags=lanczos,"
            f"zoompan=z='1.0+0.06*(on/{frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps=30,"
            "drawbox=x=0:y=0:w=1080:h=310:color=black@0.42:t=fill,"
            "drawbox=x=0:y=1460:w=1080:h=460:color=black@0.58:t=fill"
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-loglevel", "error",
                "-i", str(sc.media_path),
                "-vf", vf,
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                "-t", f"{sc.duration_sec:.3f}",
                "-an",
                str(seg_out),
            ],
            check=True,
        )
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

    fade_out = max(1.5, total_dur - 1.2)
    complex_filter = (
        f"[0:v]ass='{ass_esc}'[vout];"
        "[1:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,volume=1.0[v];"
        f"[2:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,volume=0.14,"
        f"afade=t=in:st=0:d=0.6,afade=t=out:st={fade_out:.2f}:d=1.2[b];"
        "[v][b]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
    )

    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(raw_video),
            "-i", str(full_audio),
            "-stream_loop", "-1", "-i", str(beat_audio),
            "-filter_complex", complex_filter,
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            "-shortest",
            "-movflags", "+faststart",
            str(out_mp4),
        ],
        check=True,
    )

    title = str(script.get("youtube_title") or "Süper Lig Son Dakika! #Shorts").strip()
    if "#shorts" not in title.lower():
        title = f"{title[:88]} #Shorts"
    desc = str(script.get("youtube_description") or "Türk futbolundan anlık analizler için @SoccerPai'yi takip et! #futbol #süperlig #shorts").strip()
    tags = [str(t).strip() for t in (script.get("youtube_tags") or ["futbol", "süper lig", "shorts", "soccerpai"])][:15]

    logger.info("SoccerPai Shorts/Reels videosu hazır! Süre: %.1f sn -> %s", total_dur, out_mp4)
    return VideoPackage(video_path=out_mp4, title=title, description=desc, tags=tags, total_duration=total_dur)
