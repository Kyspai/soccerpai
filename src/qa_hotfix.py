"""
SoccerPai — Pre-Upload Video QA Gate + Otomatik FFmpeg Hotfix & Self-Healing Upload Motoru
(tarih-hybrid-studio/src/qa-and-hotfix.mjs mimarisinin Python uyarlaması)

Yüklemeden önce her videoyu otomatik denetler:
- Çözünürlük (1080x1920), H.264 yuv420p codec, AAC ses akışı
- Viral süre kilidi (>45.5 sn ise otomatik ~42 sn bandına atempo+setpts hotfix)
- Ses yüksekliği (volumedetect < -28 dB ise -14 LUFS loudnorm hotfix)
- Uzun siyah kare tespiti (blackdetect)
- YouTube yüklemesinde 3x retry + geçersiz başlık otomatik temizleme hotfix'i
"""

import json
import logging
import re
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

logger = logging.getLogger(__name__)


@dataclass
class QAReport:
    video_path: Path
    passed: bool = False
    hotfixes_applied: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)


def _probe_media(video_path: Path) -> dict:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-print_format", "json",
            "-show_format", "-show_streams",
            str(video_path),
        ],
        text=True,
    )
    return json.loads(out)


def _measure_audio_volume(video_path: Path) -> tuple[float, float]:
    res = subprocess.run(
        ["ffmpeg", "-i", str(video_path), "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True,
        text=True,
    )
    stderr = res.stderr or ""
    mean_m = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", stderr)
    max_m = re.search(r"max_volume:\s*([-\d.]+)\s*dB", stderr)
    mean_db = float(mean_m.group(1)) if mean_m else -99.0
    max_db = float(max_m.group(1)) if max_m else -99.0
    return mean_db, max_db


def _detect_black_frames(video_path: Path) -> int:
    res = subprocess.run(
        ["ffmpeg", "-i", str(video_path), "-vf", "blackdetect=d=0.5:pix_th=0.05", "-an", "-f", "null", "-"],
        capture_output=True,
        text=True,
    )
    stderr = res.stderr or ""
    return len(re.findall(r"black_duration:[\d.]+", stderr))


def run_video_qa_and_hotfix(video_path: Path, max_viral_duration: float = 45.5) -> QAReport:
    """
    Yayın öncesi kalite kapısı + otomatik FFmpeg onarımı.
    Süre, ses yüksekliği, çözünürlük veya codec bozuksa videoyu yerinde onarır.
    """
    report = QAReport(video_path=video_path)

    if not video_path.exists():
        report.errors.append("Video dosyası bulunamadı.")
        return report

    size_bytes = video_path.stat().st_size
    if size_bytes < 300_000:
        report.errors.append(f"Video dosyası çok küçük ({size_bytes} byte) — bozuk render olabilir.")
        return report

    try:
        info = _probe_media(video_path)
    except Exception as exc:
        report.errors.append(f"ffprobe okunamadı: {exc}")
        return report

    streams = info.get("streams") or []
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration = float((info.get("format") or {}).get("duration") or 0.0)

    if not v_stream:
        report.errors.append("Video akışı (stream) bulunamadı.")
    if not a_stream:
        report.errors.append("Ses akışı (audio stream) bulunamadı.")
    if report.errors:
        return report

    mean_db, max_db = _measure_audio_volume(video_path)
    black_segments = _detect_black_frames(video_path)

    width = int(v_stream.get("width") or 0)
    height = int(v_stream.get("height") or 0)
    v_codec = str(v_stream.get("codec_name") or "")
    pix_fmt = str(v_stream.get("pix_fmt") or "")
    a_codec = str(a_stream.get("codec_name") or "")

    report.metrics = {
        "size_mb": round(size_bytes / (1024 * 1024), 2),
        "width": width,
        "height": height,
        "codec": v_codec,
        "pix_fmt": pix_fmt,
        "audio_codec": a_codec,
        "duration_sec": round(duration, 2),
        "mean_db": mean_db,
        "max_db": max_db,
        "black_segments": black_segments,
    }

    if black_segments > 0:
        report.warnings.append(f"{black_segments} adet 0.5sn+ siyah kare tespit edildi.")

    needs_scale_fix = (width != 1080 or height != 1920)
    needs_pix_fix = (pix_fmt != "yuv420p" or v_codec != "h264")
    needs_duration_fix = duration > max_viral_duration
    needs_loudness_fix = (mean_db < -28.0 or max_db < -10.0)

    if needs_scale_fix or needs_pix_fix or needs_duration_fix or needs_loudness_fix:
        fixed_path = video_path.with_suffix(".hotfix.mp4")
        vf_parts: list[str] = []
        af_parts: list[str] = []

        if needs_scale_fix:
            vf_parts.append("scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2")
            report.hotfixes_applied.append(f"Çözünürlük 1080x1920 yapıldı (eski: {width}x{height}).")

        if needs_duration_fix:
            speed = min(1.25, duration / 42.0)
            vf_parts.append(f"setpts=PTS/{speed:.4f}")
            af_parts.append(f"atempo={speed:.4f}")
            report.hotfixes_applied.append(f"Süre {duration:.1f}s -> ~{duration / speed:.1f}s viral banda çekildi.")

        if needs_loudness_fix:
            af_parts.append("loudnorm=I=-14:TP=-1.5:LRA=11")
            report.hotfixes_applied.append(f"Ses -14 LUFS standardına yükseltildi (eski: {mean_db:.1f} dB).")

        if needs_pix_fix:
            report.hotfixes_applied.append(f"Codec/piksel H.264 yuv420p yapıldı (eski: {v_codec}/{pix_fmt}).")

        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(video_path)]
        if vf_parts:
            cmd.extend(["-vf", ",".join(vf_parts)])
        if af_parts:
            cmd.extend(["-af", ",".join(af_parts)])
        cmd.extend([
            "-c:v", "libx264", "-profile:v", "high", "-level", "4.0", "-pix_fmt", "yuv420p",
            "-r", "30", "-crf", "19", "-maxrate", "4500k", "-bufsize", "9000k",
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
            "-movflags", "+faststart",
            str(fixed_path),
        ])
        logger.info("[QA Hotfix] Otomatik FFmpeg onarımı uygulanıyor: %s", " | ".join(report.hotfixes_applied))
        subprocess.run(cmd, check=True)
        fixed_path.replace(video_path)
        report.metrics["repaired"] = True
    else:
        logger.info(
            "[QA Gate] GEÇTİ (%dx%d, %.1fs, mean=%.1fdB, %.2f MB) — hotfix gerekmedi.",
            width, height, duration, mean_db, report.metrics["size_mb"],
        )

    report.passed = len(report.errors) == 0
    return report


def upload_youtube_with_hotfix(
    upload_fn: Callable[..., Optional[str]],
    video_path: Path,
    title: str,
    description: str,
    tags: list[str],
    privacy_status: str = "public",
    first_comment: str = "",
) -> Optional[str]:
    """
    YouTube Shorts yüklemesini 3x deneme + geçersiz başlık temizleme hotfix'iyle korur.
    """
    cur_title = title
    for attempt in range(1, 4):
        try:
            url = upload_fn(
                video_path=video_path,
                title=cur_title,
                description=description,
                tags=tags,
                privacy_status=privacy_status,
                first_comment=first_comment,
            )
            if url:
                return url
            logger.warning("[Upload Hotfix] Deneme %d/3 boş URL döndürdü.", attempt)
        except Exception as exc:
            msg = str(exc)
            logger.warning("[Upload Hotfix] YouTube deneme %d/3 başarısız: %s", attempt, msg)
            if re.search(r"title|snippet|invalid", msg, flags=re.IGNORECASE):
                cleaned = re.sub(r"[^\w\s#?!.:-]", "", cur_title, flags=re.UNICODE).strip()
                if "#shorts" not in cleaned.lower():
                    cleaned = f"{cleaned[:84]} #Shorts"
                cur_title = cleaned[:95]
                logger.info("[Upload Hotfix] YouTube başlığı temizlendi: %s", cur_title)
        if attempt < 3:
            wait_s = attempt * 6
            logger.info("[Upload Hotfix] %d sn sonra yeniden denenecek...", wait_s)
            time.sleep(wait_s)
    return None
