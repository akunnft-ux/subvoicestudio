"""
app.py
SubVoice Studio — Aplikasi Desktop dengan Live Video Preview,
Subtitle Otomatis, dan Suara TTS pada detik tertentu.

Siap dijalankan langsung atau di-bundle menjadi EXE/binary portable (klik 2x tanpa install).
"""

from __future__ import annotations

from typing import Optional

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from tts_engine import (
    DEFAULT_VOICE_LABEL,
    VOICE_PRESETS,
    generate_speech,
    is_edge_tts_available,
    play_audio_file,
)
from video_processor import (
    RenderOptions,
    SubtitleCue,
    export_video,
    find_ffmpeg,
    format_mmss,
    get_media_duration,
    parse_timestamp,
    write_srt_file,
)

# Dependensi opsional untuk Live Video Preview di dalam aplikasi
try:
    import cv2  # type: ignore
    from PIL import Image, ImageTk  # type: ignore
    PREVIEW_AVAILABLE = True
except ImportError:
    cv2 = None
    Image = None
    ImageTk = None
    PREVIEW_AVAILABLE = False

# Palet warna Dark Slate modern
BG_APP = "#0F172A"
BG_CARD = "#1E293B"
BG_INPUT = "#0B1220"
BORDER = "#334155"
TEXT_MAIN = "#F8FAFC"
TEXT_MUTED = "#94A3B8"
ACCENT = "#38BDF8"
ACCENT_DARK = "#0284C7"
SUCCESS = "#22C55E"
DANGER = "#EF4444"


class SubVoiceApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("SubVoice Studio — Live Video Preview, Subtitle & Suara")
        self.geometry("1180x780")
        self.minsize(980, 680)
        self.configure(bg=BG_APP)

        # State aplikasi
        self.video_path: str = ""
        self.video_duration: float = 0.0
        self.video_fps: float = 25.0
        self.video_total_frames: int = 0
        self.cues: list[SubtitleCue] = []
        self.work_dir = Path(tempfile.mkdtemp(prefix="subvoice_"))
        self.busy: bool = False
        self._loading_video: bool = False
        self._preview_broken: bool = False

        # State Live Video Preview
        self.cap = None
        self._cap_last_frame: int = -1  # frame decoder terakhir; -1 = belum ada
        self.is_playing: bool = False
        self.current_sec: float = 0.0
        self.play_start_wall: float = 0.0
        self.play_start_sec: float = 0.0
        self.last_triggered_cue_idx: set[int] = set()
        self.current_photo = None
        self._dragging_slider: bool = False
        self._after_id: str | None = None
        self._active_audio_proc: subprocess.Popen | None = None

        # Variabel form
        self.var_video_label = tk.StringVar(value="Belum ada video dipilih")
        self.var_time = tk.StringVar(value="0")
        self.var_voice = tk.StringVar(value=DEFAULT_VOICE_LABEL)
        self.var_rate = tk.IntVar(value=0)
        self.var_orig_vol = tk.DoubleVar(value=0.35)
        self.var_tts_vol = tk.DoubleVar(value=1.2)
        self.var_font_size = tk.IntVar(value=22)
        self.var_sub_color = tk.StringVar(value="white")
        self.var_burn_sub = tk.BooleanVar(value=True)
        self.var_auto_tts_preview = tk.BooleanVar(value=True)
        self.var_seek = tk.DoubleVar(value=0.0)
        self.var_clock = tk.StringVar(value="00:00.0 / 00:00.0")
        self.var_status = tk.StringVar(value="Siap. Pilih video untuk melihat live preview & mulai menambahkan subtitle.")

        self._setup_styles()
        self._build_ui()
        self._check_environment()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _setup_styles(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")

        style.configure("TFrame", background=BG_APP)
        style.configure("Card.TFrame", background=BG_CARD)
        style.configure("TLabel", background=BG_CARD, foreground=TEXT_MAIN, font=("Segoe UI", 9))
        style.configure("Header.TLabel", background=BG_APP, foreground=TEXT_MAIN, font=("Segoe UI", 14, "bold"))
        style.configure("SubHeader.TLabel", background=BG_APP, foreground=TEXT_MUTED, font=("Segoe UI", 9))
        style.configure("CardTitle.TLabel", background=BG_CARD, foreground=ACCENT, font=("Segoe UI", 9, "bold"))
        style.configure("Muted.TLabel", background=BG_CARD, foreground=TEXT_MUTED, font=("Segoe UI", 8))

        style.configure(
            "Accent.TButton",
            background=ACCENT_DARK,
            foreground="#FFFFFF",
            font=("Segoe UI", 9, "bold"),
            borderwidth=0,
            padding=(12, 6),
        )
        style.map("Accent.TButton", background=[("active", ACCENT)])

        style.configure(
            "Success.TButton",
            background="#16A34A",
            foreground="#FFFFFF",
            font=("Segoe UI", 10, "bold"),
            borderwidth=0,
            padding=(16, 7),
        )
        style.map("Success.TButton", background=[("active", SUCCESS)])

        style.configure(
            "Ghost.TButton",
            background=BORDER,
            foreground=TEXT_MAIN,
            font=("Segoe UI", 9),
            borderwidth=0,
            padding=(9, 5),
        )
        style.map("Ghost.TButton", background=[("active", "#475569")])

        style.configure(
            "Danger.TButton",
            background="#B91C1C",
            foreground="#FFFFFF",
            font=("Segoe UI", 9),
            borderwidth=0,
            padding=(9, 5),
        )
        style.map("Danger.TButton", background=[("active", DANGER)])

        style.configure(
            "Treeview",
            background=BG_INPUT,
            foreground=TEXT_MAIN,
            fieldbackground=BG_INPUT,
            rowheight=26,
            font=("Segoe UI", 9),
            borderwidth=0,
        )
        style.configure(
            "Treeview.Heading",
            background=BORDER,
            foreground=TEXT_MAIN,
            font=("Segoe UI", 9, "bold"),
            relief="flat",
        )
        style.map("Treeview", background=[("selected", ACCENT_DARK)], foreground=[("selected", "#FFFFFF")])

        style.configure("TCheckbutton", background=BG_CARD, foreground=TEXT_MAIN, font=("Segoe UI", 9))
        style.map("TCheckbutton", background=[("active", BG_CARD)])

        style.configure(
            "TCombobox",
            fieldbackground=BG_INPUT,
            background=BORDER,
            foreground=TEXT_MAIN,
            arrowcolor=TEXT_MAIN,
        )

    def _build_ui(self) -> None:
        main = tk.Frame(self, bg=BG_APP, padx=14, pady=10)
        main.pack(fill="both", expand=True)

        # Header
        header = tk.Frame(main, bg=BG_APP)
        header.pack(fill="x", pady=(0, 8))

        title_box = tk.Frame(header, bg=BG_APP)
        title_box.pack(side="left")
        ttk.Label(title_box, text="SubVoice Studio", style="Header.TLabel").pack(anchor="w")
        ttk.Label(
            title_box,
            text="Live Video Preview + ketik subtitle di detik tertentu → suara & subtitle otomatis",
            style="SubHeader.TLabel",
        ).pack(anchor="w")

        proj_btns = tk.Frame(header, bg=BG_APP)
        proj_btns.pack(side="right")
        ttk.Button(proj_btns, text="Pilih Video...", style="Accent.TButton", command=self.choose_video).pack(side="left", padx=4)
        ttk.Button(proj_btns, text="Buka Proyek", style="Ghost.TButton", command=self.load_project).pack(side="left", padx=4)
        ttk.Button(proj_btns, text="Simpan Proyek", style="Ghost.TButton", command=self.save_project).pack(side="left", padx=4)

        # Body 2 Kolom: Kiri (Live Preview + Kontrol), Kanan (Form + Daftar Subtitle)
        body = tk.Frame(main, bg=BG_APP)
        body.pack(fill="both", expand=True, pady=(0, 8))

        # --- KOLOM KIRI: LIVE VIDEO PREVIEW ---
        preview_card = tk.Frame(body, bg=BG_CARD, padx=12, pady=10, width=560, highlightthickness=1, highlightbackground=BORDER)
        preview_card.pack(side="left", fill="both", expand=True, padx=(0, 10))

        prev_head = tk.Frame(preview_card, bg=BG_CARD)
        prev_head.pack(fill="x", pady=(0, 6))
        ttk.Label(prev_head, text="LIVE VIDEO PREVIEW", style="CardTitle.TLabel").pack(side="left")
        tk.Label(
            prev_head,
            textvariable=self.var_video_label,
            bg=BG_CARD,
            fg=TEXT_MUTED,
            font=("Segoe UI", 8),
            anchor="e",
        ).pack(side="right", fill="x", expand=True, padx=(10, 0))

        # Canvas Video
        self.preview_canvas = tk.Canvas(
            preview_card,
            bg="#000000",
            highlightthickness=1,
            highlightbackground=BORDER,
            width=540,
            height=340,
        )
        self.preview_canvas.pack(fill="both", expand=True)
        self.preview_canvas.bind("<Configure>", lambda _e: self._render_current_frame())
        self._draw_placeholder("Pilih video untuk mulai Live Preview")

        # Timeline Slider
        slider_row = tk.Frame(preview_card, bg=BG_CARD)
        slider_row.pack(fill="x", pady=(8, 4))

        self.seek_scale = tk.Scale(
            slider_row,
            from_=0.0,
            to=1.0,
            resolution=0.05,
            orient="horizontal",
            variable=self.var_seek,
            showvalue=False,
            bg=BG_CARD,
            troughcolor=BG_INPUT,
            activebackground=ACCENT,
            highlightthickness=0,
            command=self._on_slider_move,
        )
        self.seek_scale.pack(side="left", fill="x", expand=True)
        self.seek_scale.bind("<ButtonPress-1>", self._on_slider_press)
        self.seek_scale.bind("<ButtonRelease-1>", self._on_slider_release)

        tk.Label(
            slider_row,
            textvariable=self.var_clock,
            bg=BG_CARD,
            fg=TEXT_MAIN,
            font=("Consolas", 9),
            width=18,
            anchor="e",
        ).pack(side="right", padx=(8, 0))

        # Kontrol Playback
        ctrl_row = tk.Frame(preview_card, bg=BG_CARD)
        ctrl_row.pack(fill="x", pady=(2, 0))

        self.btn_play = ttk.Button(ctrl_row, text="▶ Play", style="Accent.TButton", command=self.toggle_play)
        self.btn_play.pack(side="left", padx=(0, 6))
        ttk.Button(ctrl_row, text="⏹ Stop", style="Ghost.TButton", command=self.stop_playback).pack(side="left", padx=(0, 6))
        ttk.Button(
            ctrl_row,
            text="📍 Ambil Detik Ini",
            style="Ghost.TButton",
            command=self.grab_current_timestamp,
        ).pack(side="left", padx=(0, 8))

        ttk.Checkbutton(
            ctrl_row,
            text="Auto-bunyi TTS saat preview",
            variable=self.var_auto_tts_preview,
        ).pack(side="right")

        # --- KOLOM KANAN: INPUT SUBTITLE + DAFTAR CUE ---
        right_col = tk.Frame(body, bg=BG_APP, width=500)
        right_col.pack(side="right", fill="both", expand=False)
        right_col.pack_propagate(False)

        # Form Input
        form_card = tk.Frame(right_col, bg=BG_CARD, padx=12, pady=10, highlightthickness=1, highlightbackground=BORDER)
        form_card.pack(fill="x", pady=(0, 8))

        ttk.Label(form_card, text="TAMBAH SUBTITLE & SUARA", style="CardTitle.TLabel").pack(anchor="w", pady=(0, 6))

        top_form = tk.Frame(form_card, bg=BG_CARD)
        top_form.pack(fill="x", pady=(0, 6))

        t_box = tk.Frame(top_form, bg=BG_CARD)
        t_box.pack(side="left", padx=(0, 10))
        ttk.Label(t_box, text="Detik Mulai (5 / 01:12):").pack(anchor="w")
        tk.Entry(
            t_box,
            textvariable=self.var_time,
            width=12,
            bg=BG_INPUT,
            fg=TEXT_MAIN,
            insertbackground=TEXT_MAIN,
            relief="flat",
            font=("Segoe UI", 10, "bold"),
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=ACCENT,
        ).pack(anchor="w", pady=(2, 0), ipady=4)

        v_box = tk.Frame(top_form, bg=BG_CARD)
        v_box.pack(side="left", fill="x", expand=True)
        ttk.Label(v_box, text="Suara Narasi:").pack(anchor="w")
        ttk.Combobox(
            v_box,
            textvariable=self.var_voice,
            values=list(VOICE_PRESETS.keys()),
            state="readonly",
            font=("Segoe UI", 9),
        ).pack(fill="x", pady=(2, 0))

        ttk.Label(form_card, text="Teks Subtitle / Narasi:").pack(anchor="w", pady=(2, 2))
        self.txt_subtitle = tk.Text(
            form_card,
            height=3,
            bg=BG_INPUT,
            fg=TEXT_MAIN,
            insertbackground=TEXT_MAIN,
            relief="flat",
            wrap="word",
            font=("Segoe UI", 10),
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=ACCENT,
            padx=8,
            pady=5,
        )
        self.txt_subtitle.pack(fill="x", pady=(0, 6))

        rate_add_row = tk.Frame(form_card, bg=BG_CARD)
        rate_add_row.pack(fill="x")

        ttk.Label(rate_add_row, text="Speed:").pack(side="left")
        tk.Scale(
            rate_add_row,
            from_=-30,
            to=40,
            orient="horizontal",
            variable=self.var_rate,
            length=110,
            bg=BG_CARD,
            fg=TEXT_MAIN,
            troughcolor=BG_INPUT,
            highlightthickness=0,
            showvalue=False,
            command=lambda v: self.lbl_rate.config(text=f"{int(float(v)):+d}%"),
        ).pack(side="left", padx=(4, 4))
        self.lbl_rate = ttk.Label(rate_add_row, text="0%", style="Muted.TLabel")
        self.lbl_rate.pack(side="left", padx=(0, 8))

        self.btn_add = ttk.Button(
            rate_add_row,
            text="+ Tambah & Buat Suara",
            style="Accent.TButton",
            command=self.add_cue_with_tts,
        )
        self.btn_add.pack(side="right")

        # Daftar Subtitle
        list_card = tk.Frame(right_col, bg=BG_CARD, padx=12, pady=10, highlightthickness=1, highlightbackground=BORDER)
        list_card.pack(fill="both", expand=True)

        list_head = tk.Frame(list_card, bg=BG_CARD)
        list_head.pack(fill="x", pady=(0, 6))
        ttk.Label(list_head, text="DAFTAR SUBTITLE (klik 2x untuk lompat)", style="CardTitle.TLabel").pack(side="left")
        self.lbl_count = ttk.Label(list_head, text="0 baris", style="Muted.TLabel")
        self.lbl_count.pack(side="right")

        tree_frame = tk.Frame(list_card, bg=BG_CARD)
        tree_frame.pack(fill="both", expand=True)

        cols = ("start", "end", "text", "status")
        self.tree = ttk.Treeview(tree_frame, columns=cols, show="headings", selectmode="browse")
        self.tree.heading("start", text="Mulai")
        self.tree.heading("end", text="Selesai")
        self.tree.heading("text", text="Teks Subtitle")
        self.tree.heading("status", text="Audio")

        self.tree.column("start", width=66, anchor="center", stretch=False)
        self.tree.column("end", width=66, anchor="center", stretch=False)
        self.tree.column("text", width=250, anchor="w", stretch=True)
        self.tree.column("status", width=68, anchor="center", stretch=False)
        self.tree.bind("<Double-1>", self._on_tree_double_click)

        scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        action_row = tk.Frame(list_card, bg=BG_CARD)
        action_row.pack(fill="x", pady=(8, 0))
        ttk.Button(action_row, text="▶ Suara", style="Ghost.TButton", command=self.preview_selected_audio).pack(side="left", padx=(0, 4))
        ttk.Button(action_row, text="↻ Ulang TTS", style="Ghost.TButton", command=self.regenerate_selected_audio).pack(side="left", padx=(0, 4))
        ttk.Button(action_row, text="Export .SRT", style="Ghost.TButton", command=self.export_srt_only).pack(side="left", padx=(0, 4))
        ttk.Button(action_row, text="Hapus", style="Danger.TButton", command=self.delete_selected_cue).pack(side="right")

        # --- BARIS BAWAH: EXPORT VIDEO MP4 ---
        export_card = tk.Frame(main, bg=BG_CARD, padx=12, pady=8, highlightthickness=1, highlightbackground=BORDER)
        export_card.pack(fill="x")

        settings_left = tk.Frame(export_card, bg=BG_CARD)
        settings_left.pack(side="left", fill="x", expand=True)

        ttk.Checkbutton(settings_left, text="Tempel Subtitle (Burn-in)", variable=self.var_burn_sub).grid(row=0, column=0, sticky="w", padx=(0, 12))

        ttk.Label(settings_left, text="Vol. Video:").grid(row=0, column=1, sticky="w")
        tk.Scale(
            settings_left, from_=0.0, to=1.0, resolution=0.05, orient="horizontal",
            variable=self.var_orig_vol, length=85, bg=BG_CARD, fg=TEXT_MAIN,
            troughcolor=BG_INPUT, highlightthickness=0, showvalue=True, font=("Segoe UI", 8)
        ).grid(row=0, column=2, padx=(4, 12))

        ttk.Label(settings_left, text="Vol. TTS:").grid(row=0, column=3, sticky="w")
        tk.Scale(
            settings_left, from_=0.5, to=2.0, resolution=0.1, orient="horizontal",
            variable=self.var_tts_vol, length=85, bg=BG_CARD, fg=TEXT_MAIN,
            troughcolor=BG_INPUT, highlightthickness=0, showvalue=True, font=("Segoe UI", 8)
        ).grid(row=0, column=4, padx=(4, 12))

        ttk.Label(settings_left, text="Font:").grid(row=0, column=5, sticky="w")
        tk.Spinbox(
            settings_left, from_=14, to=48, textvariable=self.var_font_size, width=4,
            bg=BG_INPUT, fg=TEXT_MAIN, insertbackground=TEXT_MAIN, relief="flat",
        ).grid(row=0, column=6, padx=(4, 8))

        cb_color = ttk.Combobox(
            settings_left, textvariable=self.var_sub_color, values=["white", "yellow"],
            state="readonly", width=7, font=("Segoe UI", 9)
        )
        cb_color.grid(row=0, column=7, padx=(0, 8))
        cb_color.bind("<<ComboboxSelected>>", lambda _e: self._render_current_frame())

        self.btn_export = ttk.Button(
            export_card,
            text="⬇ EXPORT VIDEO MP4",
            style="Success.TButton",
            command=self.export_final_video,
        )
        self.btn_export.pack(side="right", padx=(10, 0))

        # Status bar
        status_bar = tk.Frame(main, bg=BG_APP)
        status_bar.pack(fill="x", pady=(6, 0))
        tk.Label(
            status_bar,
            textvariable=self.var_status,
            bg=BG_APP,
            fg=TEXT_MUTED,
            font=("Segoe UI", 9),
            anchor="w",
        ).pack(side="left", fill="x", expand=True)

        self.progress = ttk.Progressbar(status_bar, mode="indeterminate", length=150)
        self.progress.pack(side="right")

    def _check_environment(self) -> None:
        warnings: list[str] = []
        if not PREVIEW_AVAILABLE:
            warnings.append("Live preview butuh opencv-python & Pillow")
        if not find_ffmpeg():
            warnings.append("FFmpeg belum ada (taruh di folder app untuk export MP4)")
        if not is_edge_tts_available():
            warnings.append("edge-tts belum terinstal")
        if warnings:
            self.var_status.set("Catatan: " + " | ".join(warnings))

    def _set_busy(self, busy: bool, message: str = "", determinate: bool = False) -> None:
        self.busy = busy
        state = "disabled" if busy else "normal"
        self.btn_add.config(state=state)
        self.btn_export.config(state=state)
        self.btn_play.config(state=state)
        if busy:
            if determinate:
                self.progress.stop()
                self.progress.config(mode="determinate", maximum=100, value=0)
            else:
                self.progress.config(mode="indeterminate", maximum=100)
                self.progress.start(12)
        else:
            self.progress.stop()
            self.progress.config(mode="indeterminate", maximum=100, value=0)
        if message:
            self.var_status.set(message)

    def _set_loading(self, loading: bool, message: str = "", percent: Optional[float] = None) -> None:
        """State khusus saat memuat video (UI tetap responsif, tapi aksi dibatasi)."""
        self._loading_video = loading
        state = "disabled" if loading else "normal"
        self.btn_add.config(state=state)
        self.btn_export.config(state=state)
        self.btn_play.config(state=state)
        if loading:
            self.progress.stop()
            self.progress.config(mode="determinate", maximum=100, value=max(0.0, min(100.0, percent or 0.0)))
        else:
            # jangan ganggu mode busy lain
            if not self.busy:
                self.progress.stop()
                self.progress.config(mode="indeterminate", maximum=100, value=0)
        if message:
            self.var_status.set(message)
        if loading and percent is not None:
            self.progress["value"] = max(0.0, min(100.0, percent))

    # ---------------- LIVE VIDEO PREVIEW ENGINE ---------------- #

    def _draw_placeholder(self, text: str) -> None:
        self.preview_canvas.delete("all")
        w = max(self.preview_canvas.winfo_width(), 540)
        h = max(self.preview_canvas.winfo_height(), 320)
        self.preview_canvas.create_text(
            w // 2,
            h // 2,
            text=text,
            fill=TEXT_MUTED,
            font=("Segoe UI", 11),
            justify="center",
        )

    def _open_video_capture(self, path: str) -> None:
        """Wrapper sinkron (dipakai load_project) yang memakai jalur async responsif."""
        self._open_video_capture_async(path)

    def _active_subtitle_at(self, sec: float) -> str:
        for cue in self.cues:
            if cue.start_sec <= sec <= cue.end_sec:
                return cue.text.strip()
        return ""

    def _render_frame_rgb(self, frame_rgb) -> None:
        """Render array frame RGB ke canvas (tanpa baca dari capture)."""
        if not PREVIEW_AVAILABLE or self._preview_broken:
            return
        cw = max(self.preview_canvas.winfo_width(), 320)
        ch = max(self.preview_canvas.winfo_height(), 200)

        fh, fw = frame_rgb.shape[:2]
        scale = min(cw / fw, ch / fh)
        nw, nh = max(1, int(fw * scale)), max(1, int(fh * scale))

        img = Image.fromarray(frame_rgb).resize((nw, nh), Image.Resampling.BILINEAR)
        try:
            self.current_photo = ImageTk.PhotoImage(image=img)
        except Exception as exc:
            # Di binary PyInstaller, PIL._tkinter_finder bisa tidak ikut ter-bundle.
            # Tandai preview rusak agar tidak melempar error terus-menerus saat play.
            self._preview_broken = True
            self._draw_placeholder("Preview tidak tersedia di build ini.")
            raise

        self.preview_canvas.delete("all")
        ox, oy = cw // 2, ch // 2
        self.preview_canvas.create_image(ox, oy, image=self.current_photo, anchor="center")

        # Gambar overlay subtitle aktif secara live di atas video
        sub_text = self._active_subtitle_at(self.current_sec)
        if sub_text:
            sub_y = oy + nh // 2 - 34
            sub_color = "#FACC15" if self.var_sub_color.get() == "yellow" else "#FFFFFF"
            font_sz = max(11, min(20, int(self.var_font_size.get() * 0.65)))
            text_id = self.preview_canvas.create_text(
                ox,
                sub_y,
                text=sub_text,
                fill=sub_color,
                font=("Segoe UI", font_sz, "bold"),
                width=max(160, nw - 40),
                justify="center",
            )
            bbox = self.preview_canvas.bbox(text_id)
            if bbox:
                x1, y1, x2, y2 = bbox
                pad_x, pad_y = 10, 5
                bg_id = self.preview_canvas.create_rectangle(
                    x1 - pad_x,
                    y1 - pad_y,
                    x2 + pad_x,
                    y2 + pad_y,
                    fill="#000000",
                    stipple="gray50",
                    outline="",
                )
                self.preview_canvas.tag_lower(bg_id, text_id)

    def _render_current_frame(self) -> None:
        if self.cap is None or not PREVIEW_AVAILABLE:
            return

        frame_idx = int(round(self.current_sec * self.video_fps))
        if self.video_total_frames > 0:
            frame_idx = max(0, min(frame_idx, self.video_total_frames - 1))

        # Baca frame secara sekuensial; seek HANYA saat posisi melompat
        # (slider, lompat ke cue, dll). Seek berulang di setiap render terbukti
        # bisa deadlock pada cv2 5.1.x + video H264 tertentu: preview blank,
        # UI macet, dan aplikasi tidak bisa ditutup.
        if frame_idx != self._cap_last_frame + 1:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
        ok, frame = self.cap.read()
        if not ok or frame is None:
            return
        self._cap_last_frame = frame_idx

        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        self._render_frame_rgb(frame_rgb)

    def _update_clock(self) -> None:
        self.var_clock.set(f"{format_mmss(self.current_sec)} / {format_mmss(self.video_duration)}")

    def toggle_play(self) -> None:
        if self.cap is None:
            messagebox.showinfo("Info", "Pilih video terlebih dahulu.")
            return
        if self.is_playing:
            self.pause_playback()
        else:
            self.start_playback()

    def start_playback(self) -> None:
        if self.cap is None:
            return
        if self.current_sec >= self.video_duration - 0.05:
            self.current_sec = 0.0
            self.last_triggered_cue_idx.clear()
        self.is_playing = True
        self.play_start_wall = time.monotonic()
        self.play_start_sec = self.current_sec
        self.btn_play.config(text="⏸ Pause")
        self._tick_playback()

    def pause_playback(self) -> None:
        self.is_playing = False
        self.btn_play.config(text="▶ Play")
        if self._after_id:
            self.after_cancel(self._after_id)
            self._after_id = None

    def stop_playback(self) -> None:
        self.pause_playback()
        self._stop_active_audio()
        self.current_sec = 0.0
        self.last_triggered_cue_idx.clear()
        self.var_seek.set(0.0)
        self._update_clock()
        self._render_current_frame()

    def _stop_active_audio(self) -> None:
        if self._active_audio_proc and self._active_audio_proc.poll() is None:
            try:
                self._active_audio_proc.terminate()
            except Exception:
                pass
        self._active_audio_proc = None

    def _tick_playback(self) -> None:
        if not self.is_playing:
            return

        elapsed = time.monotonic() - self.play_start_wall
        self.current_sec = self.play_start_sec + elapsed

        if self.current_sec >= self.video_duration:
            self.current_sec = self.video_duration
            self.pause_playback()
            self.var_seek.set(self.current_sec)
            self._update_clock()
            self._render_current_frame()
            return

        # Trigger suara TTS otomatis jika melewati timestamp cue
        if self.var_auto_tts_preview.get():
            for idx, cue in enumerate(self.cues):
                if idx in self.last_triggered_cue_idx:
                    continue
                if cue.start_sec <= self.current_sec <= cue.start_sec + 0.35:
                    if cue.audio_path and Path(cue.audio_path).exists():
                        self.last_triggered_cue_idx.add(idx)
                        try:
                            self._active_audio_proc = play_audio_file(cue.audio_path)
                        except Exception:
                            pass

        if not self._dragging_slider:
            self.var_seek.set(self.current_sec)
        self._update_clock()
        self._render_current_frame()

        delay_ms = max(20, int(1000 / min(self.video_fps, 30.0)))
        self._after_id = self.after(delay_ms, self._tick_playback)

    def _on_slider_press(self, _event) -> None:
        self._dragging_slider = True

    def _on_slider_move(self, val: str) -> None:
        if self._dragging_slider:
            self.current_sec = float(val)
            self.last_triggered_cue_idx.clear()
            self._update_clock()
            self._render_current_frame()

    def _on_slider_release(self, _event) -> None:
        self._dragging_slider = False
        self.current_sec = float(self.var_seek.get())
        self.play_start_wall = time.monotonic()
        self.play_start_sec = self.current_sec
        self.last_triggered_cue_idx.clear()
        self._update_clock()
        self._render_current_frame()

    def grab_current_timestamp(self) -> None:
        self.var_time.set(f"{self.current_sec:.1f}")
        self.var_status.set(f"Detik mulai diisi dari posisi video: {format_mmss(self.current_sec)}")

    def _on_tree_double_click(self, _event) -> None:
        selected = self.tree.selection()
        if not selected:
            return
        idx = int(selected[0])
        cue = self.cues[idx]
        self.current_sec = cue.start_sec
        self.play_start_wall = time.monotonic()
        self.play_start_sec = self.current_sec
        self.var_seek.set(cue.start_sec)
        self.last_triggered_cue_idx.clear()
        self._update_clock()
        self._render_current_frame()
        if cue.audio_path and Path(cue.audio_path).exists() and not self.is_playing:
            try:
                self._active_audio_proc = play_audio_file(cue.audio_path)
            except Exception:
                pass

    # ---------------- FILE & SUBTITLE ACTIONS ---------------- #

    def choose_video(self) -> None:
        if self.busy or self._loading_video:
            messagebox.showinfo("Tunggu", "Aplikasi sedang memproses. Tunggu sampai selesai.")
            return
        path = filedialog.askopenfilename(
            title="Pilih File Video",
            filetypes=[
                ("File Video", "*.mp4 *.mkv *.mov *.avi *.webm *.m4v"),
                ("Semua File", "*.*"),
            ],
        )
        if not path:
            return
        self._open_video_capture_async(path)

    def _open_video_capture_async(self, path: str) -> None:
        """Muat video di background agar UI tetap responsif."""
        name = Path(path).name
        self.video_path = path
        self.stop_playback()
        if self.cap is not None:
            try:
                self.cap.release()
            except Exception:
                pass
            self.cap = None
        self._cap_last_frame = -1
        self.current_sec = 0.0
        self.var_seek.set(0.0)
        self.video_duration = 0.0
        self.video_total_frames = 0
        self._update_clock()
        self._draw_placeholder(f"Memuat video...\n{name}")
        self._set_loading(True, f"Memuat video: {name} (0%)", percent=0.0)

        def worker() -> None:
            try:
                def report(pct: float, msg: str) -> None:
                    self.after(0, lambda p=pct, m=msg: self._set_loading(True, m, percent=p))

                report(5, f"Memuat video: {name} (5%) — membuka file...")
                cap = cv2.VideoCapture(path)
                if not cap.isOpened():
                    raise RuntimeError("Gagal membuka video untuk live preview.")

                report(25, f"Memuat video: {name} (25%) — membaca metadata...")
                fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
                total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
                fps = fps if fps > 0 else 25.0
                if total_frames > 0:
                    duration = total_frames / fps
                else:
                    duration = get_media_duration(path)

                report(60, f"Memuat video: {name} (60%) — menyiapkan frame pertama...")
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, frame = cap.read()
                if not ok or frame is None:
                    cap.release()
                    raise RuntimeError("Gagal membaca frame pertama video.")

                frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                report(90, f"Memuat video: {name} (90%) — finalisasi preview...")

                def on_done() -> None:
                    # jika user sudah memilih video lain saat loading, abaikan hasil lama
                    if self.video_path != path:
                        cap.release()
                        return
                    self.cap = cap
                    self._cap_last_frame = 0
                    self.video_fps = fps
                    self.video_total_frames = total_frames
                    self.video_duration = duration
                    self.seek_scale.config(to=max(0.1, self.video_duration))
                    self.current_sec = 0.0
                    self.var_seek.set(0.0)
                    self.var_video_label.set(f"{name}  ({format_mmss(self.video_duration)})" if self.video_duration > 0 else name)
                    self._update_clock()
                    # Render frame pertama yang sudah didecode (tanpa cap.read lagi).
                    # Apapun hasil render, state loading WAJIB ditutup — kalau tidak,
                    # tombol tetap disabled dan app terasa freeze saat buka video.
                    render_error = ""
                    try:
                        self._render_frame_rgb(frame_rgb)
                    except Exception as exc:
                        render_error = str(exc)
                    finally:
                        self._set_loading(False, f"Video siap: {name} ({format_mmss(self.video_duration)})", percent=100)
                        self.progress.config(mode="indeterminate", maximum=100, value=0)
                    if render_error:
                        self.var_status.set(f"Video siap, tapi preview gagal: {render_error}")

                self.after(0, on_done)
            except Exception as exc:
                err = str(exc)

                def on_err() -> None:
                    if self.video_path == path:
                        self._set_loading(False, f"Gagal memuat video: {err}", percent=0)
                        self.progress.config(mode="indeterminate", maximum=100, value=0)
                        self._draw_placeholder("Gagal membuka video untuk live preview.")
                        messagebox.showerror("Gagal Memuat Video", err)

                self.after(0, on_err)

        threading.Thread(target=worker, daemon=True).start()

    def _refresh_tree(self) -> None:
        self.tree.delete(*self.tree.get_children())
        self.cues.sort(key=lambda c: c.start_sec)
        for idx, cue in enumerate(self.cues):
            audio_status = "✓ Siap" if cue.audio_path and Path(cue.audio_path).exists() else "✗ Kosong"
            preview_text = cue.text.replace("\n", " ")
            self.tree.insert(
                "",
                "end",
                iid=str(idx),
                values=(
                    format_mmss(cue.start_sec),
                    format_mmss(cue.end_sec),
                    preview_text,
                    audio_status,
                ),
            )
        self.lbl_count.config(text=f"{len(self.cues)} baris")
        self._render_current_frame()

    def add_cue_with_tts(self) -> None:
        if self.busy:
            return
        try:
            start_sec = parse_timestamp(self.var_time.get())
        except ValueError as exc:
            messagebox.showerror("Waktu Tidak Valid", str(exc))
            return

        text = self.txt_subtitle.get("1.0", "end").strip()
        if not text:
            messagebox.showwarning("Teks Kosong", "Ketik teks subtitle terlebih dahulu.")
            return

        voice_id = VOICE_PRESETS.get(self.var_voice.get(), "id-ID-GadisNeural")
        rate = self.var_rate.get()
        cue = SubtitleCue(start_sec=start_sec, text=text, voice_id=voice_id)
        out_audio = str(self.work_dir / f"cue_{int(start_sec*1000)}_{len(self.cues)}.mp3")

        self._set_busy(True, "Membuat suara TTS otomatis...")

        def worker() -> None:
            try:
                audio_file, engine_used = generate_speech(
                    text=text,
                    output_path=out_audio,
                    voice_id=voice_id,
                    rate_percent=rate,
                )
                duration = get_media_duration(audio_file)
                cue.audio_path = audio_file
                cue.engine = engine_used
                cue.duration_sec = duration if duration > 0 else max(2.0, len(text.split()) * 0.45)

                def on_done() -> None:
                    self.cues.append(cue)
                    # Lompat preview ke detik subtitle yang baru dibuat agar langsung terlihat!
                    self.current_sec = cue.start_sec
                    self.var_seek.set(cue.start_sec)
                    self._update_clock()
                    self._refresh_tree()
                    self.txt_subtitle.delete("1.0", "end")
                    self.var_time.set(f"{cue.end_sec + 0.5:.1f}")
                    self._set_busy(
                        False,
                        f"Berhasil! Suara dibuat ({engine_used}, {cue.duration_sec:.1f} dtk) & ditampilkan di preview.",
                    )

                self.after(0, on_done)
            except Exception as exc:
                self.after(0, lambda: self._handle_error("Gagal Membuat Suara", str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def _get_selected_index(self) -> int | None:
        selected = self.tree.selection()
        if not selected:
            messagebox.showinfo("Pilih Baris", "Pilih salah satu baris subtitle di tabel terlebih dahulu.")
            return None
        return int(selected[0])

    def preview_selected_audio(self) -> None:
        idx = self._get_selected_index()
        if idx is None:
            return
        cue = self.cues[idx]
        if not cue.audio_path or not Path(cue.audio_path).exists():
            messagebox.showwarning("Audio Belum Ada", "Klik 'Ulang TTS' untuk menghasilkan audio.")
            return
        try:
            self._stop_active_audio()
            self._active_audio_proc = play_audio_file(cue.audio_path)
            self.var_status.set(f"Memutar audio baris {idx + 1} ({format_mmss(cue.start_sec)})...")
        except Exception as exc:
            messagebox.showerror("Gagal Memutar", str(exc))

    def regenerate_selected_audio(self) -> None:
        if self.busy:
            return
        idx = self._get_selected_index()
        if idx is None:
            return
        cue = self.cues[idx]
        voice_id = VOICE_PRESETS.get(self.var_voice.get(), cue.voice_id)
        rate = self.var_rate.get()
        out_audio = str(self.work_dir / f"cue_regen_{int(cue.start_sec*1000)}_{idx}.mp3")

        self._set_busy(True, f"Membuat ulang suara baris {idx + 1}...")

        def worker() -> None:
            try:
                audio_file, engine_used = generate_speech(
                    text=cue.text,
                    output_path=out_audio,
                    voice_id=voice_id,
                    rate_percent=rate,
                )
                duration = get_media_duration(audio_file)
                cue.voice_id = voice_id
                cue.audio_path = audio_file
                cue.engine = engine_used
                cue.duration_sec = duration if duration > 0 else max(2.0, len(cue.text.split()) * 0.45)

                self.after(0, lambda: (
                    self._refresh_tree(),
                    self._set_busy(False, f"Suara baris {idx + 1} diperbarui ({engine_used})."),
                ))
            except Exception as exc:
                self.after(0, lambda: self._handle_error("Gagal Regenerate Suara", str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def delete_selected_cue(self) -> None:
        idx = self._get_selected_index()
        if idx is None:
            return
        removed = self.cues.pop(idx)
        self.last_triggered_cue_idx.clear()
        self._refresh_tree()
        self.var_status.set(f"Baris di {format_mmss(removed.start_sec)} dihapus.")

    def export_srt_only(self) -> None:
        if not self.cues:
            messagebox.showinfo("Kosong", "Belum ada subtitle untuk diekspor.")
            return
        path = filedialog.asksaveasfilename(
            title="Simpan File Subtitle SRT",
            defaultextension=".srt",
            filetypes=[("SubRip Subtitle", "*.srt")],
        )
        if not path:
            return
        write_srt_file(self.cues, path)
        self.var_status.set(f"File SRT tersimpan: {path}")
        messagebox.showinfo("Berhasil", f"File subtitle SRT berhasil disimpan:\n{path}")

    def export_final_video(self) -> None:
        if self.busy:
            return
        if self._loading_video:
            messagebox.showinfo("Tunggu", "Video masih dimuat. Tunggu sampai selesai.")
            return
        if not self.video_path or not Path(self.video_path).exists():
            messagebox.showwarning("Video Belum Dipilih", "Pilih video sumber terlebih dahulu.")
            return
        if not self.cues:
            messagebox.showwarning("Subtitle Kosong", "Tambahkan minimal satu subtitle terlebih dahulu.")
            return

        default_name = Path(self.video_path).stem + "_subvoice.mp4"
        out_path = filedialog.asksaveasfilename(
            title="Simpan Video Hasil",
            initialfile=default_name,
            defaultextension=".mp4",
            filetypes=[("MP4 Video", "*.mp4")],
        )
        if not out_path:
            return

        options = RenderOptions(
            original_volume=float(self.var_orig_vol.get()),
            tts_volume=float(self.var_tts_vol.get()),
            burn_subtitles=bool(self.var_burn_sub.get()),
            font_size=int(self.var_font_size.get()),
            subtitle_color=self.var_sub_color.get(),
            output_srt_also=True,
        )

        self._set_busy(True, "Merender video... 0%", determinate=True)

        def on_progress(percent: float, msg: str) -> None:
            self.after(0, lambda p=percent, m=msg: (
                self.progress.config(mode="determinate", maximum=100, value=max(0.0, min(100.0, p))),
                self.var_status.set(m),
            ))

        def worker() -> None:
            try:
                vid_out, srt_out = export_video(
                    video_path=self.video_path,
                    cues=list(self.cues),
                    output_video_path=out_path,
                    options=options,
                    log_cb=lambda msg: self.after(0, lambda m=msg: self.var_status.set(m)),
                    progress_cb=on_progress,
                )

                def on_done() -> None:
                    self._set_busy(False, f"Selesai! Video tersimpan: {Path(vid_out).name} (100%)")
                    self.progress.config(mode="determinate", maximum=100, value=100)
                    messagebox.showinfo(
                        "Export Selesai!",
                        f"Video berhasil dibuat dengan subtitle & suara otomatis!\n\n"
                        f"Video: {vid_out}\nSubtitle: {srt_out}",
                    )

                self.after(0, on_done)
            except Exception as exc:
                self.after(0, lambda: self._handle_error("Export Gagal", str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def save_project(self) -> None:
        if not self.video_path and not self.cues:
            messagebox.showinfo("Info", "Belum ada data proyek untuk disimpan.")
            return
        path = filedialog.asksaveasfilename(
            title="Simpan Proyek SubVoice",
            defaultextension=".json",
            filetypes=[("Proyek SubVoice", "*.json")],
        )
        if not path:
            return
        payload = {
            "video_path": self.video_path,
            "cues": [
                {
                    "start_sec": c.start_sec,
                    "duration_sec": c.duration_sec,
                    "text": c.text,
                    "voice_id": c.voice_id,
                    "audio_path": c.audio_path,
                    "engine": c.engine,
                }
                for c in self.cues
            ],
        }
        Path(path).write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        self.var_status.set(f"Proyek disimpan: {path}")

    def load_project(self) -> None:
        if self.busy or self._loading_video:
            messagebox.showinfo("Tunggu", "Aplikasi sedang memproses. Tunggu sampai selesai.")
            return
        path = filedialog.askopenfilename(
            title="Buka Proyek SubVoice",
            filetypes=[("Proyek SubVoice", "*.json")],
        )
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            loaded_video = data.get("video_path", "")
            cues = [
                SubtitleCue(
                    start_sec=float(item["start_sec"]),
                    text=item["text"],
                    duration_sec=float(item.get("duration_sec", 0.0)),
                    voice_id=item.get("voice_id", "id-ID-GadisNeural"),
                    audio_path=item.get("audio_path", ""),
                    engine=item.get("engine", ""),
                )
                for item in data.get("cues", [])
            ]
            self.cues = cues
            self._refresh_tree()

            if loaded_video and Path(loaded_video).exists():
                self._open_video_capture_async(loaded_video)
                # status/label video akan di-update oleh loader async saat selesai
                self.var_status.set(f"Proyek dimuat ({len(self.cues)} baris). Memuat video...")
            else:
                self.video_path = loaded_video or ""
                self.var_video_label.set("Video tidak ditemukan — silakan pilih ulang")
                self.var_status.set(f"Proyek dimuat: {Path(path).name} ({len(self.cues)} baris)")
        except Exception as exc:
            messagebox.showerror("Gagal Membuka Proyek", str(exc))

    def _handle_error(self, title: str, message: str) -> None:
        self._set_busy(False, f"Error: {title}")
        messagebox.showerror(title, message)

    def _on_close(self) -> None:
        # Matikan playback & timer TANPA me-render frame lagi.
        # (stop_playback() memanggil _render_current_frame() → cap.read() —
        #  jika decoder bermasalah, read() bisa macet dan aplikasi tidak
        #  mau ditutup. Saat close, render tidak diperlukan lagi.)
        self.is_playing = False
        if self._after_id:
            try:
                self.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None
        self._stop_active_audio()

        cap, self.cap = self.cap, None
        if cap is not None:
            try:
                cap.release()
            except Exception:
                pass
        try:
            self.destroy()
        except Exception:
            pass


def main() -> None:
    app = SubVoiceApp()
    app.mainloop()


if __name__ == "__main__":
    main()
