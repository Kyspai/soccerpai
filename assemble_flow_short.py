"""
SoccerPai — Google Flow (Veo 3.1) + Editoryal Kart + Sadaltager + Whisper + Boombap Birleştirici

Flow'dan üretilen 5 adet 9:16 sinematik Veo 3.1 klibini, 4 adet DESIGN.md editoryal
spor dergisi kartıyla (stat_bars, career_journey, poll_debate, outro_cta) harmanlayarak
TAM 9 cümleye 9 ayrı sahneli, `Sadaltager` sesli, `faster-whisper` anlık karaoke altyazılı
ve `-17 dB` melankolik boombap beat'li 35-42 sn Shorts/Reels MP4 üretir.
"""

import json
import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path

import requests

from config import BASE_DIR, OUTPUT_DIR, USER_AGENT, WORK_DIR
from src.audio_aligner import align_spoken_words
from src.beat_maker import get_background_beat
from src.tactics_renderer import render_broadcast_frames
from src.video_engine import SceneAsset, _build_ass_subtitles, synthesize_narration

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("soccerpai-flow")


def _download_asset(repo: str, tag: str, filename: str, dest: Path) -> Path:
    url = f"https://github.com/{repo}/releases/download/{tag}/{filename}"
    resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=90)
    if resp.status_code != 200 or len(resp.content) < 500:
        raise RuntimeError(f"Release varlığı indirilemedi ({url}): HTTP {resp.status_code}")
    dest.write_bytes(resp.content)
    return dest


def assemble() -> int:
    repo = os.getenv("GITHUB_REPOSITORY", "Kyspai/soccerpai").strip()
    episode_id = os.getenv("EPISODE_ID", "quaresma_01").strip()
    raw_tag = os.getenv("FLOW_RAW_TAG", "flow-raw").strip()

    WORK_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # 1) Senaryo JSON'unu indir
    script_path = _download_asset(repo, raw_tag, f"{episode_id}_script.json", WORK_DIR / "script.json")
    spec = json.loads(script_path.read_text(encoding="utf-8"))
    club_key = str(spec.get("club_key") or "besiktas")
    raw_scenes = spec["scenes"][:9]
    sentences = [str(s["sentence"]).strip() for s in raw_scenes]

    # 2) Flow Veo 3.1 kliplerini indir (sahne tanımında clip_file olanlar)
    clip_files: dict[str, Path] = {}
    for sc in raw_scenes:
        cf = str(sc.get("clip_file") or "").strip()
        if cf and cf not in clip_files:
            clip_files[cf] = _download_asset(repo, raw_tag, cf, WORK_DIR / cf)
            logger.info("Flow Veo 3.1 klibi indirildi: %s", cf)

    # 3) Tek parça Sadaltager TTS + faster-whisper gerçek kelime zamanlaması + melankolik beat
    full_audio = WORK_DIR / "full_narration.wav"
    total_dur = synthesize_narration(sentences, full_audio, is_nostalgia=True)
    scene_bounds, scene_words = align_spoken_words(full_audio, sentences, total_dur)
    beat_audio = get_background_beat(WORK_DIR, total_dur, seed=sum(ord(c) for c in episode_id))

    # 4) Editoryal kart sahnelerini Playwright ile üret
    card_paths = render_broadcast_frames(raw_scenes, club_key, WORK_DIR)

    # 5) 9 sahneyi (Veo 3.1 video + Editoryal kartlar) 1080x1920 30fps segmentlere çevir
    scenes: list[SceneAsset] = []
    seg_paths: list[Path] = []

    for idx, sc in enumerate(raw_scenes):
        st_b, en_b = scene_bounds[idx]
        dur = max(1.8, en_b - st_b)
        cf = str(sc.get("clip_file") or "").strip()
        seg_out = WORK_DIR / f"seg_{idx:02d}.mp4"

        if cf and cf in clip_files:
            # Gerçek hareketli Veo 3.1 9:16 klibi (sesi kapalı, yumuşak okuma bantlı)
            vf = (
                "scale=1080:1920:force_original_aspect_ratio=increase,"
                "crop=1080:1920,fps=30,"
                "drawbox=x=0:y=0:w=1080:h=305:color=black@0.42:t=fill,"
                "drawbox=x=0:y=1470:w=1080:h=450:color=black@0.58:t=fill"
            )
            subprocess.run(
                [
                    "ffmpeg", "-y", "-loglevel", "error",
                    "-stream_loop", "-1", "-i", str(clip_files[cf]),
                    "-vf", vf,
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
                    "-t", f"{dur:.3f}",
                    "-an",
                    str(seg_out),
                ],
                check=True,
            )
            media_path = clip_files[cf]
            logger.info("Sahne %d/9: Google Flow Veo 3.1 klibi işlendi (%s, %.2fs).", idx + 1, cf, dur)
        else:
            # Editoryal spor dergisi kartı (sıfır titreme, sakin 1.04x yaklaşma)
            frames = max(30, int(round(dur * 30)))
            vf = (
                "scale=2160:3840:flags=lanczos,"
                f"zoompan=z='1.0+0.04*(on/{frames})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps=30,"
                "drawbox=x=0:y=0:w=1080:h=305:color=black@0.40:t=fill,"
                "drawbox=x=0:y=1470:w=1080:h=450:color=black@0.56:t=fill"
            )
            subprocess.run(
                [
                    "ffmpeg", "-y", "-loglevel", "error",
                    "-i", str(card_paths[idx]),
                    "-vf", vf,
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
                    "-t", f"{dur:.3f}",
                    "-an",
                    str(seg_out),
                ],
                check=True,
            )
            media_path = card_paths[idx]
            logger.info("Sahne %d/9 (%s): Editoryal kart işlendi (%.2fs).", idx + 1, sc.get("layout"), dur)

        seg_paths.append(seg_out)
        scenes.append(
            SceneAsset(
                index=idx,
                sentence=sentences[idx],
                card_title=str(sc.get("card_title") or f"SAHNE {idx+1}").strip()[:34],
                media_path=media_path,
                duration_sec=dur,
                word_timings=scene_words[idx],
            )
        )

    # 6) 9 segmenti birleştir + Whisper karaoke ASS yak + Sadaltager & -17 dB boombap beat miksle
    concat_file = WORK_DIR / "concat.txt"
    concat_file.write_text("\n".join(f"file '{p.as_posix()}'" for p in seg_paths) + "\n", encoding="utf-8")
    raw_video = WORK_DIR / "raw_video.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(concat_file), "-c", "copy", str(raw_video)],
        check=True,
    )

    ass_path = WORK_DIR / "subtitles.ass"
    _build_ass_subtitles(scenes, ass_path)
    ass_esc = ass_path.as_posix().replace(":", "\\:")
    fade_out_st = max(0.5, total_dur - 1.5)
    out_mp4 = OUTPUT_DIR / f"soccerpai_flow_{episode_id}.mp4"

    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(raw_video),
            "-i", str(full_audio),
            "-stream_loop", "-1", "-i", str(beat_audio),
            "-filter_complex",
            (
                f"[1:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,volume=1.0[voice];"
                f"[2:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,volume=0.14,"
                f"afade=t=in:st=0:d=0.8,afade=t=out:st={fade_out_st:.2f}:d=1.5[beat];"
                f"[voice][beat]amix=inputs=2:duration=first:dropout_transition=2,alimiter=limit=0.95[aout]"
            ),
            "-map", "0:v",
            "-map", "[aout]",
            "-vf", f"ass='{ass_esc}'",
            "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            "-shortest",
            "-movflags", "+faststart",
            str(out_mp4),
        ],
        check=True,
    )

    logger.info("Flow + Editoryal Shorts hazır! Süre: %.1f sn -> %s", total_dur, out_mp4)
    if WORK_DIR.exists():
        shutil.rmtree(WORK_DIR, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(assemble())
