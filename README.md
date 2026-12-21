# SubVoice Studio (Live Preview + Portable Build)

Aplikasi desktop ringan untuk memasukkan video, mengetik subtitle pada detik tertentu, mengecek hasilnya langsung di **Live Video Preview**, lalu otomatis menghasilkan **suara narasi (TTS Bahasa Indonesia/Inggris)** sekaligus **subtitle** yang tertanam langsung ke video MP4.

## Fitur Baru
- **Live Video Preview** langsung di dalam jendela aplikasi (Play/Pause, Stop, timeline scrub/seek).
- **Overlay Subtitle Live** di atas frame video saat diputar atau digeser.
- **Tombol 📍 Ambil Detik Ini** untuk menyalin detik posisi video langsung ke kolom input.
- **Auto-bunyi TTS** saat live preview melewati timestamp subtitle.
- **Klik 2x pada baris tabel** untuk langsung melompat ke detik subtitle tersebut.
- **Workflow GitHub Actions (`.github/workflows/build.yml`)** untuk membuat file **`SubVoiceStudio.exe`** (Windows 11) dan **`SubVoiceStudio-linux`** (Lubuntu/Linux) agar bisa dibuka langsung dengan **klik 2 kali tanpa install Python**.

## Cara Membuat Aplikasi Klik 2 Kali (Tanpa Install)
1. Upload isi folder `SubVoiceStudio` ini ke repository GitHub baru (bisa Private/Public).
2. Buka tab **Actions** → pilih **Build Portable Executable** → tunggu selesai.
3. Download artifact:
   - **`SubVoiceStudio-Windows-EXE`** → ekstrak, dapat `SubVoiceStudio.exe` (klik 2x langsung jalan di Windows 11!).
   - **`SubVoiceStudio-Linux`** → ekstrak, beri izin executable sekali (`chmod +x SubVoiceStudio-linux`), lalu klik 2x.
4. *(Opsional untuk export MP4)*: Jika FFmpeg belum ada di komputer, cukup taruh `ffmpeg.exe` & `ffprobe.exe` di folder yang sama dengan `SubVoiceStudio.exe` (aplikasi otomatis mendeteksi mode portable).

## Kalau Aplikasi Tidak Terbuka / Klik 2x Tidak Respon? (Linux)
1. **Jalankan dari terminal** untuk melihat pesan error:
   ```bash
   cd ~/Downloads   # atau folder tempat binary disimpan
   ./SubVoiceStudio-linux
   ```
2. Binary di-build di **Ubuntu 22.04 (glibc 2.35)** → butuh Linux keluaran 2022 ke atas
   (Ubuntu/Lubuntu/Debian/Fedora versi baru aman). Jika muncul error
   `GLIBC_x.xx not found`, artinya versi Linux kamu lebih lama dari 2022 —
   gunakan cara "Menjalankan Langsung dari Source Code" di bawah.
3. Pastikan file bisa dieksekusi (sekali saja setelah download/extract):
   ```bash
   chmod +x SubVoiceStudio-linux
   ```

## Menjalankan Langsung dari Source Code
- **Windows 11**: Klik dua kali `run_windows.bat`
- **Lubuntu / Linux**:
  ```bash
  sudo apt install -y python3 python3-venv python3-tk ffmpeg
  chmod +x run_linux.sh
  ./run_linux.sh
  ```
