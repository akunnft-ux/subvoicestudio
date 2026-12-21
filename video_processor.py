"""
video_processor.py
Engine pemrosesan video & subtitle berbasis FFmpeg untuk SubVoice Studio.
Mendukung mode portable (PyInstaller) dengan mencari ffmpeg/ffprobe di folder aplikasi.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional


@dataclass
class SubtitleCue:
    """Satu baris subtitle + suara pada detik tertentu."""

    start_sec: float
    text: str
    duration_sec: float = 0.0
    voice_id: str = "id-ID-GadisNeural"
    audio_path: str = ""
    engine: str = ""

    @property
    def end_sec(self) -> float:
        dur = self.duration_sec if self.duration_sec > 0 else max(2.0, len(self.text.split()) * 0.45)
        return self.start_sec + dur


@dataclass
class RenderOptions:
    """Pengaturan render ekspor video akhir."""

    original_volume: float = 0.35   # 0.0 - 1.0 (meredam audio asli saat narasi)
    tts_volume: float = 1.2         # 0.1 - 2.0
    burn_subtitles: bool = True
    font_size: int = 22
    margin_v: int = 28
    subtitle_color: str = "white"   # "white" atau "yellow"
    output_srt_also: bool = True
    extra_metadata: dict = field(default_factory=dict)


def _search_portable_binary(name: str) -> Optional[str]:
    """Mencari binary ffmpeg/ffprobe di folder aplikasi portable atau PATH."""
    candidates = [name, f"{name}.exe"] if sys.platform.startswith("win") else [name]
    search_dirs: list[Path] = []

    if getattr(sys, "frozen", False):
        search_dirs.append(Path(sys.executable).resolve().parent)
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            search_dirs.append(Path(meipass))
    search_dirs.append(Path(__file__).resolve().parent)

    for folder in search_dirs:
        for cand in candidates:
            full = folder / cand
            if full.exists() and full.is_file():
                return str(full)

    return shutil.which(name)


def find_ffmpeg() -> Optional[str]:
    return _search_portable_binary("ffmpeg")


def find_ffprobe() -> Optional[str]:
    return _search_portable_binary("ffprobe")


def format_srt_timestamp(seconds: float) -> str:
    """Konversi detik float menjadi format timestamp SRT: HH:MM:SS,mmm."""
    seconds = max(0.0, float(seconds))
    total_ms = int(round(seconds * 1000))
    ms = total_ms % 1000
    total_sec = total_ms // 1000
    sec = total_sec % 60
    total_min = total_sec // 60
    minute = total_min % 60
    hour = total_min // 60
    return f"{hour:02d}:{minute:02d}:{sec:02d},{ms:03d}"


def format_mmss(seconds: float) -> str:
    """Konversi detik float menjadi format MM:SS.d yang mudah dibaca."""
    seconds = max(0.0, float(seconds))
    minutes = int(seconds // 60)
    rem = seconds - minutes * 60
    return f"{minutes:02d}:{rem:04.1f}"


def parse_timestamp(raw: str) -> float:
    """
    Menerima input detik ('12.5', '5') atau MM:SS ('01:15.5') atau HH:MM:SS ('00:01:15').
    """
    text = raw.strip().replace(",", ".")
    if not text:
        raise ValueError("Waktu mulai tidak boleh kosong.")

    parts = text.split(":")
    try:
        if len(parts) == 1:
            val = float(parts[0])
        elif len(parts) == 2:
            val = int(parts[0]) * 60 + float(parts[1])
        elif len(parts) == 3:
            val = int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
        else:
            raise ValueError
    except ValueError as exc:
        raise ValueError(
            f"Format waktu tidak valid: '{raw}'. Gunakan detik (mis. 5 atau 12.5) atau MM:SS (mis. 01:15)."
        ) from exc

    if val < 0:
        raise ValueError("Waktu mulai tidak boleh negatif.")
    return round(val, 2)


def get_media_duration(media_path: str) -> float:
    """Mengambil durasi file video/audio dalam detik menggunakan ffprobe."""
    ffprobe = find_ffprobe()
    if not ffprobe:
        return 0.0

    cmd = [
        ffprobe,
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(media_path),
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=15, check=True)
        return max(0.0, float(result.stdout.strip()))
    except Exception:
        return 0.0


def has_audio_stream(video_path: str) -> bool:
    """Mengecek apakah file video memiliki track audio asli."""
    ffprobe = find_ffprobe()
    if not ffprobe:
        return True

    cmd = [
        ffprobe,
        "-v", "error",
        "-select_streams", "a",
        "-show_entries", "stream=index",
        "-of", "csv=p=0",
        str(video_path),
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=15, check=True)
        return bool(result.stdout.strip())
    except Exception:
        return True


def write_srt_file(cues: list[SubtitleCue], srt_path: str) -> str:
    """Menulis daftar SubtitleCue ke file .srt UTF-8."""
    sorted_cues = sorted(cues, key=lambda c: c.start_sec)
    lines: list[str] = []
    for idx, cue in enumerate(sorted_cues, start=1):
        start_ts = format_srt_timestamp(cue.start_sec)
        end_ts = format_srt_timestamp(cue.end_sec)
        lines.append(f"{idx}\n{start_ts} --> {end_ts}\n{cue.text.strip()}\n")

    out = Path(srt_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    return str(out)


def _escape_ffmpeg_sub_path(path: str) -> str:
    p = Path(path).resolve().as_posix()
    p = p.replace(":", r"\:")
    p = p.replace("'", r"\'")
    return p


def build_ffmpeg_command(
    video_path: str,
    cues: list[SubtitleCue],
    srt_path: str,
    output_video_path: str,
    options: RenderOptions,
    video_has_audio: bool = True,
) -> list[str]:
    ffmpeg = find_ffmpeg() or "ffmpeg"
    valid_audio_cues = [
        c for c in sorted(cues, key=lambda x: x.start_sec)
        if c.audio_path and Path(c.audio_path).exists()
    ]

    cmd: list[str] = [ffmpeg, "-y", "-i", str(video_path)]
    for cue in valid_audio_cues:
        cmd.extend(["-i", str(cue.audio_path)])

    filter_parts: list[str] = []

    if options.burn_subtitles and cues:
        escaped_srt = _escape_ffmpeg_sub_path(srt_path)
        primary_color = "&H0000FFFF" if options.subtitle_color == "yellow" else "&H00FFFFFF"
        force_style = (
            f"Fontsize={options.font_size},"
            f"PrimaryColour={primary_color},"
            f"OutlineColour=&H00000000,"
            f"BackColour=&H66000000,"
            f"BorderStyle=3,"
            f"Outline=2,"
            f"Shadow=1,"
            f"MarginV={options.margin_v},"
            f"Alignment=2"
        )
        filter_parts.append(f"[0:v]subtitles='{escaped_srt}':force_style='{force_style}'[vout]")
        video_map = "[vout]"
    else:
        video_map = "0:v:0"

    mix_labels: list[str] = []
    if video_has_audio and options.original_volume > 0:
        filter_parts.append(f"[0:a]volume={options.original_volume:.2f}[orig]")
        mix_labels.append("[orig]")

    for idx, cue in enumerate(valid_audio_cues, start=1):
        delay_ms = max(0, int(round(cue.start_sec * 1000)))
        label = f"[tts{idx}]"
        filter_parts.append(
            f"[{idx}:a]adelay={delay_ms}|{delay_ms},volume={options.tts_volume:.2f}{label}"
        )
        mix_labels.append(label)

    if len(mix_labels) == 1:
        audio_map = mix_labels[0]
    elif len(mix_labels) > 1:
        joined = "".join(mix_labels)
        filter_parts.append(
            f"{joined}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0:normalize=0[aout]"
        )
        audio_map = "[aout]"
    else:
        audio_map = None

    if filter_parts:
        cmd.extend(["-filter_complex", ";".join(filter_parts)])

    cmd.extend(["-map", video_map])
    if audio_map:
        cmd.extend(["-map", audio_map])

    if options.burn_subtitles and cues:
        cmd.extend(["-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p"])
    else:
        cmd.extend(["-c:v", "copy"])

    if audio_map:
        cmd.extend(["-c:a", "aac", "-b:a", "192k"])

    cmd.extend(["-movflags", "+faststart", str(output_video_path)])
    return cmd


def export_video(
    video_path: str,
    cues: list[SubtitleCue],
    output_video_path: str,
    options: RenderOptions,
    log_cb: Optional[Callable[[str], None]] = None,
) -> tuple[str, str]:
    if not find_ffmpeg():
        raise RuntimeError(
            "FFmpeg tidak ditemukan.\n"
            "• Portable: taruh file ffmpeg.exe & ffprobe.exe di folder yang sama dengan aplikasi.\n"
            "• Lubuntu/Ubuntu: sudo apt install ffmpeg\n"
            "• Windows 11: winget install Gyan.FFmpeg"
        )

    out_video = Path(output_video_path)
    out_video.parent.mkdir(parents=True, exist_ok=True)
    srt_path = str(out_video.with_suffix(".srt"))

    write_srt_file(cues, srt_path)
    if log_cb:
        log_cb(f"File subtitle dibuat: {srt_path}")

    vid_has_audio = has_audio_stream(video_path)
    cmd = build_ffmpeg_command(
        video_path=video_path,
        cues=cues,
        srt_path=srt_path,
        output_video_path=str(out_video),
        options=options,
        video_has_audio=vid_has_audio,
    )

    if log_cb:
        log_cb("Menjalankan FFmpeg untuk menggabungkan video, suara, dan subtitle...")

    process = subprocess.run(cmd, capture_output=True, text=True)
    if process.returncode != 0:
        tail = "\n".join(process.stderr.splitlines()[-15:])
        raise RuntimeError(f"FFmpeg gagal memproses video:\n{tail}")

    return str(out_video), srt_path
