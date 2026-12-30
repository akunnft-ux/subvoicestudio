# SubVoice Studio (Live Preview + Portable Build)

A lightweight desktop app for importing a video, typing subtitles at specific timestamps, checking the result directly in the **Live Video Preview**, then automatically generating **narration voice (Indonesian/English TTS)** and **subtitles** burned directly into the MP4 video.

## New Features
- **Live Video Preview** right inside the app window (Play/Pause, Stop, timeline scrub/seek).
- **Live Subtitle Overlay** on top of video frames during playback or scrubbing.
- **📍 Grab Current Second** button to copy the current video timestamp straight into the input field.
- **Automatic TTS playback** when live preview passes a subtitle timestamp.
- **Double-click a table row** to jump straight to that subtitle's timestamp.
- **GitHub Actions workflow (`.github/workflows/build.yml`)** to produce **`SubVoiceStudio.exe`** (Windows 11) and **`SubVoiceStudio-linux`** (Lubuntu/Linux), so they can be launched with **a double-click without installing Python**.

## How to Create a Double-Click App (No Installation)
1. Upload the contents of this `SubVoiceStudio` folder to a new GitHub repository (Private/Public is fine).
2. Open the **Actions** tab → select **Build Portable Executable** → wait for completion.
3. Download the artifact:
   - **`SubVoiceStudio-Windows-EXE`** → extract to get `SubVoiceStudio.exe` (double-click to run directly on Windows 11!).
   - **`SubVoiceStudio-Linux`** → extract, make it executable once (`chmod +x SubVoiceStudio-linux`), then double-click.
4. *(Optional for MP4 export)*: If FFmpeg isn't installed on your machine, just place `ffmpeg.exe` & `ffprobe.exe` in the same folder as `SubVoiceStudio.exe` (the app automatically detects portable mode).

## App Won't Open / Double-Click Doesn't Respond? (Linux)
1. **Run from a terminal** to see the error message:
   ```bash
   cd ~/Downloads   # or the folder containing the binary
   ./SubVoiceStudio-linux
   ```
2. The binary is built on **Ubuntu 22.04 (glibc 2.35)** → requires Linux from 2022 onward
   (recent Ubuntu/Lubuntu/Debian/Fedora are fine). If you see
   `GLIBC_x.xx not found`, your Linux is older than 2022 —
   use the "Run Directly from Source Code" method below.
3. Make sure the file is executable (once after download/extract):
   ```bash
   chmod +x SubVoiceStudio-linux
   ```

## Run Directly from Source Code
- **Windows 11**: Double-click `run_windows.bat`
- **Lubuntu / Linux**:
  ```bash
  sudo apt install -y python3 python3-venv python3-tk ffmpeg
  chmod +x run_linux.sh
  ./run_linux.sh
  ```
