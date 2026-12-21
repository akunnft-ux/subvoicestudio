"""
tts_engine.py
Engine Text-to-Speech untuk SubVoice Studio.
Menggunakan Microsoft Edge Neural TTS (gratis, suara natural Bahasa Indonesia/Inggris)
dengan fallback otomatis ke pyttsx3 jika sedang offline.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from pathlib import Path
from typing import Optional

VOICE_PRESETS: dict[str, str] = {
    "Indonesia - Gadis (Wanita, Natural)": "id-ID-GadisNeural",
    "Indonesia - Ardi (Pria, Natural)": "id-ID-ArdiNeural",
    "Inggris US - Aria (Wanita)": "en-US-AriaNeural",
    "Inggris US - Guy (Pria)": "en-US-GuyNeural",
    "Inggris UK - Sonia (Wanita)": "en-GB-SoniaNeural",
}

DEFAULT_VOICE_LABEL = "Indonesia - Gadis (Wanita, Natural)"


def is_edge_tts_available() -> bool:
    try:
        import edge_tts  # noqa: F401
        return True
    except ImportError:
        return False


async def _generate_edge_tts_async(
    text: str,
    output_path: str,
    voice: str,
    rate: str = "+0%",
    pitch: str = "+0Hz",
) -> None:
    import edge_tts

    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
    await communicate.save(output_path)


def generate_speech(
    text: str,
    output_path: str,
    voice_id: str = "id-ID-GadisNeural",
    rate_percent: int = 0,
    pitch_hz: int = 0,
) -> tuple[str, str]:
    """
    Menghasilkan file audio dari teks.
    Mengembalikan tuple (path_output_aktual, nama_engine_yang_dipakai).
    """
    clean_text = text.strip()
    if not clean_text:
        raise ValueError("Teks subtitle tidak boleh kosong.")

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    rate_str = f"{rate_percent:+d}%"
    pitch_str = f"{pitch_hz:+d}Hz"

    # Utamakan edge-tts (online, sangat natural)
    if is_edge_tts_available():
        try:
            asyncio.run(
                _generate_edge_tts_async(
                    text=clean_text,
                    output_path=str(out),
                    voice=voice_id,
                    rate=rate_str,
                    pitch=pitch_str,
                )
            )
            if out.exists() and out.stat().st_size > 0:
                return str(out), "edge-tts"
        except Exception as exc:
            edge_error = exc
    else:
        edge_error = ImportError("edge-tts belum terinstal.")

    # Fallback offline menggunakan pyttsx3 jika tersedia
    try:
        import pyttsx3

        wav_path = str(out.with_suffix(".wav"))
        engine = pyttsx3.init()
        base_rate = engine.getProperty("rate") or 175
        engine.setProperty("rate", max(80, int(base_rate * (1 + rate_percent / 100))))
        engine.save_to_file(clean_text, wav_path)
        engine.runAndWait()
        if Path(wav_path).exists() and Path(wav_path).stat().st_size > 0:
            return wav_path, "pyttsx3 (offline)"
    except Exception:
        pass

    raise RuntimeError(
        f"Gagal membuat suara TTS. Pastikan koneksi internet aktif dan paket 'edge-tts' terinstal.\n"
        f"Detail: {edge_error}"
    )


def play_audio_file(audio_path: str) -> Optional[subprocess.Popen]:
    """Memutar file audio menggunakan player bawaan OS."""
    path = Path(audio_path)
    if not path.exists():
        raise FileNotFoundError(f"File audio tidak ditemukan: {audio_path}")

    if sys.platform.startswith("win"):
        os.startfile(str(path))  # type: ignore[attr-defined]
        return None
    if sys.platform == "darwin":
        return subprocess.Popen(["afplay", str(path)])

    # Linux: coba ffplay dulu (quiet, auto-exit), lalu mpv / vlc / xdg-open
    for cmd in (
        ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", str(path)],
        ["mpv", "--no-video", "--really-quiet", str(path)],
        ["cvlc", "--play-and-exit", "--quiet", str(path)],
        ["xdg-open", str(path)],
    ):
        from shutil import which

        if which(cmd[0]):
            return subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

    raise RuntimeError(
        "Tidak ditemukan audio player (ffplay/mpv/vlc/xdg-open). "
        "Instal ffmpeg agar preview suara bisa diputar."
    )
