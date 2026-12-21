#!/usr/bin/env bash
set -e

echo "Memeriksa dependensi SubVoice Studio..."

if ! command -v python3 >/dev/null 2>&1; then
    echo "[ERROR] python3 belum terinstal. Jalankan: sudo apt install python3 python3-venv python3-tk"
    exit 1
fi

if ! python3 -c "import tkinter" >/dev/null 2>&1; then
    echo "[ERROR] python3-tk belum terinstal. Jalankan: sudo apt install python3-tk"
    exit 1
fi

if [ ! -d ".venv" ]; then
    echo "Membuat virtual environment (.venv)..."
    python3 -m venv .venv
fi

source .venv/bin/activate
pip install --quiet --upgrade pip
pip install --quiet -r requirements.txt

if ! command -v ffmpeg >/dev/null 2>&1; then
    echo "[PERINGATAN] FFmpeg belum terpasang. Untuk export MP4, jalankan:"
    echo "  sudo apt install ffmpeg"
    echo ""
fi

echo "Menjalankan SubVoice Studio..."
python3 app.py
