"""
SoccerPai — Milisaniye Hassasiyetinde Ses-Altyazı & Sahne Kesim Hizalayıcı

Google Gemini TTS (`Sadaltager`) tarafından üretilen tek parça ses dosyası üzerinde
`faster-whisper` (`word_timestamps=True`) çalıştırarak:
- Her kelimenin ağzından çıktığı gerçek (start_sec, end_sec) zaman damgasını bulur.
- Orijinal temiz Türkçe senaryo kelimelerini monotonik imleçle konuşma zamanlamasına oturtur.
- 9 sahnenin gerçek başlangıç/bitiş sınırlarını hesaplar, böylece hem kare geçişleri
  hem de kelime kelime parlayan altyazılar konuşmayla birebir senkron olur.
"""

import logging
import re
import subprocess
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)


def _load_audio_16k_mono(wav_path: Path) -> np.ndarray:
    """PyAV metadata_errors uyumsuzluğunu tamamen atlamak için FFmpeg ile 16kHz mono float32 dizi okur."""
    proc = subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(wav_path),
            "-ar", "16000", "-ac", "1", "-f", "s16le", "-",
        ],
        capture_output=True,
        check=True,
    )
    return np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def _fallback_alignment(
    sentences: list[str],
    total_dur: float,
) -> tuple[list[tuple[float, float]], list[list[tuple[str, float, float]]]]:
    """Whisper erişilemezse karakter ağırlıklı pürüzsüz yedek zamanlama döndürür."""
    sent_weights = [max(4, len(s.strip())) for s in sentences]
    total_w = float(sum(sent_weights))
    bounds: list[tuple[float, float]] = []
    all_words: list[list[tuple[str, float, float]]] = []

    cursor = 0.0
    for idx, s in enumerate(sentences):
        dur = total_dur * (sent_weights[idx] / total_w)
        st = cursor
        en = total_dur if idx == len(sentences) - 1 else cursor + dur
        bounds.append((st, en))

        words = s.strip().split()
        w_weights = [max(2, len(re.sub(r"\W+", "", w)) or len(w)) for w in words]
        w_tot = float(sum(w_weights) or 1)
        w_cur = st
        w_list: list[tuple[str, float, float]] = []
        for wi, w in enumerate(words):
            wd = (en - st) * (w_weights[wi] / w_tot)
            wst = w_cur
            wen = en if wi == len(words) - 1 else w_cur + wd
            w_list.append((w, wst, wen))
            w_cur = wen
        all_words.append(w_list)
        cursor = en

    return bounds, all_words


def align_spoken_words(
    wav_path: Path,
    sentences: list[str],
    total_dur: float,
) -> tuple[list[tuple[float, float]], list[list[tuple[str, float, float]]]]:
    """
    `wav_path` üzerindeki gerçek konuşmayı kelime bazında analiz edip:
    - `scene_bounds`: her sahne için `[(scene_start, scene_end), ...]`
    - `scene_words`: her sahne için `[[(kelime, baslangic_sn, bitis_sn), ...], ...]`
    döndürür.
    """
    try:
        from faster_whisper import WhisperModel  # type: ignore

        audio_arr = _load_audio_16k_mono(wav_path)
        model = WhisperModel("base", device="cpu", compute_type="int8")
        segments, _ = model.transcribe(
            audio_arr,
            language="tr",
            word_timestamps=True,
            vad_filter=False,
        )

        whisper_words: list[tuple[str, float, float]] = []
        for seg in segments:
            for w in getattr(seg, "words", None) or []:
                w_txt = str(getattr(w, "word", "") or "").strip()
                wst = float(getattr(w, "start", 0.0) or 0.0)
                wen = float(getattr(w, "end", wst + 0.12) or (wst + 0.12))
                if w_txt:
                    whisper_words.append((w_txt, max(0.0, wst), max(wst + 0.05, wen)))

        script_counts = [len(s.strip().split()) for s in sentences]
        total_script_words = sum(script_counts)

        if len(whisper_words) < max(8, total_script_words // 3):
            logger.warning(
                "Whisper yeterli kelime döndürmedi (%d vs %d), yedek zamanlama kullanılıyor.",
                len(whisper_words),
                total_script_words,
            )
            return _fallback_alignment(sentences, total_dur)

        n_wh = len(whisper_words)
        scene_bounds: list[tuple[float, float]] = []
        scene_words: list[list[tuple[str, float, float]]] = []

        # Temiz Türkçe senaryo kelimelerini konuşma sırasına oransal + monotonik şekilde haritala
        cum_script = 0
        prev_scene_end = 0.0

        for idx, s in enumerate(sentences):
            words = s.strip().split()
            k = len(words)

            wh_start_idx = min(n_wh - 1, int(round((cum_script / float(max(1, total_script_words))) * n_wh)))
            cum_script += k
            wh_end_idx = min(n_wh, int(round((cum_script / float(max(1, total_script_words))) * n_wh)))
            if wh_end_idx <= wh_start_idx:
                wh_end_idx = min(n_wh, wh_start_idx + 1)

            seg_slice = whisper_words[wh_start_idx:wh_end_idx]
            raw_st = 0.0 if idx == 0 else prev_scene_end
            raw_en = total_dur if idx == len(sentences) - 1 else seg_slice[-1][2]

            # Sonraki sahnelere yer kalacak şekilde en az 1.6 sn garanti et
            remaining_min = (len(sentences) - 1 - idx) * 1.6
            en = max(raw_st + 1.6, min(total_dur - remaining_min, raw_en))
            if idx == len(sentences) - 1:
                en = max(raw_st + 0.8, total_dur)

            scene_bounds.append((raw_st, en))
            prev_scene_end = en

            # Sahne içindeki her kelimeye Whisper'dan gelen gerçek zaman damgasını dağıt
            w_timings: list[tuple[str, float, float]] = []
            slice_st = seg_slice[0][1]
            slice_en = seg_slice[-1][2]
            slice_span = max(0.3, slice_en - slice_st)

            prev_w_end = raw_st
            n_words = max(1, len(words))
            m_seg = len(seg_slice)
            for wi, w in enumerate(words):
                if m_seg == n_words:
                    _, wst_raw, wen_raw = seg_slice[wi]
                else:
                    # Gerçek Whisper kelime sınırlarını ve duraklamaları koruyarak
                    # [wi/n, (wi+1)/n] aralığını seg_slice üzerine monotonik oransal haritala
                    pos_a = (wi / float(n_words)) * m_seg
                    pos_b = ((wi + 1) / float(n_words)) * m_seg

                    idx_a = min(m_seg - 1, int(pos_a))
                    frac_a = pos_a - int(pos_a)
                    _, tok_st_a, tok_en_a = seg_slice[idx_a]
                    wst_raw = tok_st_a + frac_a * (tok_en_a - tok_st_a)

                    if pos_b >= m_seg:
                        wen_raw = seg_slice[-1][2]
                    else:
                        idx_b = min(m_seg - 1, int(pos_b))
                        frac_b = pos_b - int(pos_b)
                        if frac_b <= 1e-6 and idx_b > 0:
                            wen_raw = seg_slice[idx_b - 1][2]
                        else:
                            _, tok_st_b, tok_en_b = seg_slice[idx_b]
                            wen_raw = tok_st_b + frac_b * (tok_en_b - tok_st_b)

                    wen_raw = max(wst_raw + 0.02, wen_raw)

                # Whisper aralığını (raw_st..en) sınırına hizala
                rel_a = max(0.0, min(1.0, (wst_raw - slice_st) / slice_span))
                rel_b = max(rel_a + 0.04, min(1.0, (wen_raw - slice_st) / slice_span))
                wst = max(prev_w_end, raw_st + rel_a * (en - raw_st))
                wen = en if wi == len(words) - 1 else max(wst + 0.08, min(en, raw_st + rel_b * (en - raw_st)))
                w_timings.append((w, wst, wen))
                prev_w_end = wen

            scene_words.append(w_timings)

        logger.info(
            "faster-whisper gerçek konuşma hizalaması tamamlandı (%d kelime -> %d sahne).",
            n_wh,
            len(sentences),
        )
        return scene_bounds, scene_words
    except Exception as exc:
        logger.warning("Whisper hizalama hatası (%s), yedek zamanlama kullanılıyor.", exc)
        return _fallback_alignment(sentences, total_dur)
