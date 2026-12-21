@echo off
title SubVoice Studio
echo Memeriksa dependensi SubVoice Studio...

where python >nul 2>nul
if %errorlevel% neq 0 (
    echo [ERROR] Python belum terinstal. Unduh dari https://www.python.org/downloads/
    pause
    exit /b 1
)

if not exist ".venv" (
    echo Membuat virtual environment (.venv)...
    python -m venv .venv
)

call .venv\Scripts\activate.bat
pip install --quiet --upgrade pip
pip install --quiet -r requirements.txt

where ffmpeg >nul 2>nul
if %errorlevel% neq 0 (
    echo [PERINGATAN] FFmpeg belum terdeteksi. Untuk export MP4, jalankan:
    echo   winget install Gyan.FFmpeg
    echo.
)

echo Menjalankan SubVoice Studio...
python app.py
pause
