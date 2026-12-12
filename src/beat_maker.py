"""
SoccerPai — %100 Telifsiz Melankolik Boombap (Sagopa Tarzı) Arka Plan Beat Motoru

1. Eğer `assets/beats/` klasöründe özel telifsiz MP3/WAV/M4A/OGG beat dosyaları varsa `seed`'e göre seçer.
2. Yoksa (veya bulutta ilk çalışmada) %100 özgün, sıfır telif riskli 88 BPM melankolik
   old-school lo-fi boombap enstrümantal (minör Rhodes akorları + vinil çıtırtısı + derin kick/snare + sub-bass)
   üretir ve FFmpeg ile sıcak lo-fi EQ'dan geçirir.
"""

import logging
import math
import random
import struct
import subprocess
import wave
from pathlib import Path

from config import BASE_DIR

logger = logging.getLogger(__name__)

BEATS_DIR = BASE_DIR / "assets" / "beats"

# 3 farklı melankolik minör akor yürüyüşü (Hz) — 90'lar Türkçe rap / lo-fi boombap atmosferi
PROGRESSIONS = [
    # 0: D Minor Melancholic (Dm9 -> Bbmaj7 -> Gm7 -> A7)
    [
        (146.83, [220.00, 261.63, 329.63, 349.23]),
        (116.54, [220.00, 293.66, 349.23, 440.00]),
        (98.00,  [196.00, 233.08, 293.66, 349.23]),
        (110.00, [220.00, 277.18, 329.63, 392.00]),
    ],
    # 1: A Minor Nostalgia (Am9 -> Fmaj7 -> Dm7 -> E7)
    [
        (110.00, [196.00, 246.94, 261.63, 329.63]),
        (87.31,  [174.61, 220.00, 261.63, 329.63]),
        (146.83, [220.00, 261.63, 293.66, 349.23]),
        (82.41,  [164.81, 207.65, 246.94, 293.66]),
    ],
    # 2: E Minor Dramatic (Em9 -> Cmaj7 -> Am7 -> B7)
    [
        (82.41,  [164.81, 196.00, 246.94, 293.66]),
        (130.81, [196.00, 246.94, 261.63, 329.63]),
        (110.00, [196.00, 220.00, 261.63, 329.63]),
        (123.47, [185.00, 220.00, 246.94, 311.13]),
    ],
]


def _synth_boombap_loop(out_wav: Path, duration_sec: float, prog_idx: int = 0) -> Path:
    """88 BPM sıcak vinil melankolik lo-fi boombap enstrümantal WAV üretir."""
    sr = 22050
    bpm = 88.0
    beat_dur = 60.0 / bpm
    bar_dur = beat_dur * 4.0
    n_samples = int((duration_sec + 1.5) * sr)

    prog = PROGRESSIONS[prog_idx % len(PROGRESSIONS)]
    rng = random.Random(42 + prog_idx * 17)
    samples = bytearray(n_samples * 2)

    kick_steps = {0, 7, 10}
    snare_steps = {4, 12}
    step_dur = beat_dur / 4.0

    for i in range(n_samples):
        t = i / float(sr)
        bar_idx = int(t / bar_dur)
        t_in_bar = t - bar_idx * bar_dur
        chord_idx = bar_idx % len(prog)
        bass_hz, chord_hzs = prog[chord_idx]

        # 1) Sıcak Rhodes / elektrik piyano melankolik akorları
        env_chord = math.exp(-0.55 * t_in_bar) * min(1.0, t_in_bar / 0.04)
        trem = 0.88 + 0.12 * math.sin(2.0 * math.pi * 3.2 * t)
        chord_val = 0.0
        for hz in chord_hzs:
            chord_val += math.sin(2.0 * math.pi * hz * t) + 0.22 * math.sin(2.0 * math.pi * (hz * 2.0) * t)
        chord_val = (chord_val / len(chord_hzs)) * 0.26 * env_chord * trem

        # 2) Derin sıcak sub-bass
        bass_env = math.exp(-0.8 * t_in_bar) * min(1.0, t_in_bar / 0.02)
        bass_val = math.sin(2.0 * math.pi * bass_hz * t) * 0.24 * bass_env

        # 3) Old-school boombap davul
        step_f = t_in_bar / step_dur
        step_idx = int(step_f) % 16
        t_in_step = (step_f - int(step_f)) * step_dur

        drum_val = 0.0
        if step_idx in kick_steps and t_in_step < 0.16:
            k_freq = 115.0 * math.exp(-26.0 * t_in_step) + 44.0
            drum_val += math.sin(2.0 * math.pi * k_freq * t_in_step) * math.exp(-16.0 * t_in_step) * 0.52

        if step_idx in snare_steps and t_in_step < 0.13:
            s_tone = math.sin(2.0 * math.pi * 185.0 * t_in_step) * math.exp(-24.0 * t_in_step)
            s_noise = (rng.random() * 2.0 - 1.0) * math.exp(-28.0 * t_in_step)
            drum_val += 0.22 * s_tone + 0.30 * s_noise

        if step_idx % 2 == 0 and t_in_step < 0.035:
            drum_val += (rng.random() * 2.0 - 1.0) * math.exp(-95.0 * t_in_step) * 0.09

        # 4) Nostaljik vinil çıtırtısı
        vinyl = (rng.random() * 2.0 - 1.0) * 0.008
        if rng.random() < 0.0005:
            vinyl += (rng.random() * 2.0 - 1.0) * 0.12

        val = math.tanh((chord_val + bass_val + drum_val + vinyl) * 1.15) * 0.85
        s16 = max(-32767, min(32767, int(val * 32767)))
        struct.pack_into("<h", samples, i * 2, s16)

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(samples)

    return out_wav


def get_background_beat(work_dir: Path, duration_sec: float, seed: int = 0) -> Path:
    """
    `assets/beats/` içinde hazır telifsiz beat varsa onu döndürür;
    yoksa sıcak lo-fi melankolik boombap beat sentezleyip sıcak EQ'dan geçirir.
    """
    if BEATS_DIR.exists():
        custom = sorted(
            [p for p in BEATS_DIR.iterdir() if p.suffix.lower() in (".mp3", ".wav", ".m4a", ".ogg")]
        )
        if custom:
            chosen = custom[seed % len(custom)]
            logger.info("Özel telifsiz beat kullanılıyor: %s", chosen.name)
            return chosen

    raw_wav = work_dir / "beat_raw.wav"
    warm_wav = work_dir / "beat_warm.wav"
    _synth_boombap_loop(raw_wav, duration_sec=duration_sec, prog_idx=seed % len(PROGRESSIONS))

    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-loglevel", "error",
                "-i", str(raw_wav),
                "-af", "lowpass=f=3600,highpass=f=45,aecho=0.8:0.7:45:0.18",
                "-ar", "44100", "-ac", "2",
                str(warm_wav),
            ],
            check=True,
        )
        logger.info("Telifsiz melankolik boombap beat hazırlandı (tema #%d).", seed % len(PROGRESSIONS))
        return warm_wav
    except Exception:
        return raw_wav
