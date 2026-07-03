#!/usr/bin/env python3
"""
peach_picker_gui.py

A simple, cute desktop GUI wrapper around peach_bottom_extractor.py and
contact_sheet.py. Point it at a folder of orchard videos, click "Pick
Peaches!", and it runs both steps for you -- extracting crops, then
building contact sheets from the best-scoring ones so you can review
results visually.

Must be run from the same folder as peach_bottom_extractor.py and
contact_sheet.py (or have those two files next to this one).

Run it with:
    python3 peach_picker_gui.py
"""

import csv
import queue
import shutil
import subprocess
import sys
import threading
from pathlib import Path

try:
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
except ImportError:
    sys.exit(
        "tkinter isn't available in this Python install.\n"
        "On macOS with conda, try:  conda install -c conda-forge tk\n"
        "Or run this with your system Python 3 instead of conda's."
    )

HERE = Path(__file__).resolve().parent
EXTRACTOR = HERE / "peach_bottom_extractor.py"
CONTACT_SHEET = HERE / "contact_sheet.py"
VIDEO_EXTS = {".mp4", ".mov", ".m4v"}

# --- Cute peachy color palette ---
BG = "#fff4e8"
PANEL_BG = "#ffffff"
ACCENT = "#ff8a65"
ACCENT_DARK = "#e8623f"
TEXT = "#5d3a2e"
LEAF_GREEN = "#7cb342"
PEACH_LIGHT = "#ffcaa8"
PEACH_MID = "#ffab87"
PEACH_BLUSH = "#ff8a75"


def draw_peach(canvas):
    """Draws a simple cute peach icon on a tkinter Canvas."""
    canvas.delete("all")
    # Leaf
    canvas.create_oval(58, 8, 86, 26, fill=LEAF_GREEN, outline="")
    canvas.create_line(58, 17, 46, 12, fill="#4f7a28", width=2)
    # Peach body: two overlapping lobes for that classic peach silhouette
    canvas.create_oval(14, 24, 78, 88, fill=PEACH_LIGHT, outline="")
    canvas.create_oval(10, 22, 50, 62, fill=PEACH_MID, outline="")
    canvas.create_oval(42, 22, 82, 62, fill=PEACH_MID, outline="")
    # Blush
    canvas.create_oval(46, 40, 72, 66, fill=PEACH_BLUSH, outline="", stipple="gray25")
    # Center crease
    canvas.create_line(46, 26, 40, 82, fill="#e8623f", width=2, smooth=True)


class PeachPickerApp:
    def __init__(self, root):
        self.root = root
        root.title("🍑 Peach Picker")
        root.geometry("660x560")
        root.minsize(580, 480)
        root.configure(bg=BG)

        self.msg_queue = queue.Queue()
        self.worker_thread = None
        self.last_output_dir = None

        self._setup_style()

        pad = {"padx": 12, "pady": 6}

        # --- Header with peach icon + title ---
        header = tk.Frame(root, bg=BG)
        header.pack(fill="x", padx=12, pady=(14, 4))
        icon_canvas = tk.Canvas(header, width=96, height=96, bg=BG, highlightthickness=0)
        icon_canvas.pack(side="left")
        draw_peach(icon_canvas)
        title_frame = tk.Frame(header, bg=BG)
        title_frame.pack(side="left", padx=(10, 0), fill="y")
        tk.Label(title_frame, text="Peach Picker", font=("Helvetica", 22, "bold"), bg=BG, fg=TEXT).pack(anchor="w", pady=(14, 0))
        tk.Label(title_frame, text="finds the good ones so you don't have to", font=("Helvetica", 11), bg=BG, fg=ACCENT_DARK).pack(anchor="w")

        # --- Videos folder ---
        frm_in = ttk.Frame(root, style="Card.TFrame")
        frm_in.pack(fill="x", **pad)
        ttk.Label(frm_in, text="🎥  Folder with your videos", style="Card.TLabel").pack(anchor="w", padx=10, pady=(8, 2))
        row = ttk.Frame(frm_in, style="Card.TFrame")
        row.pack(fill="x", padx=10, pady=(0, 10))
        self.input_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.input_var).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Browse...", command=self.pick_input).pack(side="left", padx=(6, 0))

        # --- Output folder ---
        frm_out = ttk.Frame(root, style="Card.TFrame")
        frm_out.pack(fill="x", **pad)
        ttk.Label(frm_out, text="🧺  Where to save results", style="Card.TLabel").pack(anchor="w", padx=10, pady=(8, 2))
        row2 = ttk.Frame(frm_out, style="Card.TFrame")
        row2.pack(fill="x", padx=10, pady=(0, 10))
        self.output_var = tk.StringVar()
        ttk.Entry(row2, textvariable=self.output_var).pack(side="left", fill="x", expand=True)
        ttk.Button(row2, text="Browse...", command=self.pick_output).pack(side="left", padx=(6, 0))

        # --- Options ---
        frm_opts = ttk.Frame(root, style="Card.TFrame")
        frm_opts.pack(fill="x", **pad)
        ttk.Label(frm_opts, text="⚙️  Options", style="Card.TLabel").pack(anchor="w", padx=10, pady=(8, 4))

        opt_row = ttk.Frame(frm_opts, style="Card.TFrame")
        opt_row.pack(fill="x", padx=10, pady=(0, 4))
        self.dimple_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            opt_row, text="Score crops for likely peach-bottom dimple (recommended)",
            variable=self.dimple_var, style="Card.TCheckbutton"
        ).pack(anchor="w")

        opt_row2 = ttk.Frame(frm_opts, style="Card.TFrame")
        opt_row2.pack(fill="x", padx=10, pady=4)
        ttk.Label(opt_row2, text="Sample 1 in every", style="Card.TLabel").pack(side="left")
        self.sample_var = tk.IntVar(value=15)
        ttk.Spinbox(opt_row2, from_=1, to=200, width=5, textvariable=self.sample_var).pack(side="left", padx=6)
        ttk.Label(opt_row2, text="frames", style="Card.TLabel").pack(side="left")

        opt_row3 = ttk.Frame(frm_opts, style="Card.TFrame")
        opt_row3.pack(fill="x", padx=10, pady=(4, 10))
        ttk.Label(opt_row3, text="Build contact sheets from the top", style="Card.TLabel").pack(side="left")
        self.top_n_var = tk.IntVar(value=300)
        ttk.Spinbox(opt_row3, from_=10, to=5000, increment=10, width=6, textvariable=self.top_n_var).pack(side="left", padx=6)
        ttk.Label(opt_row3, text="crops", style="Card.TLabel").pack(side="left")

        # --- Go button + status ---
        frm_go = tk.Frame(root, bg=BG)
        frm_go.pack(fill="x", **pad)
        self.go_button = ttk.Button(frm_go, text="🍑  Pick Peaches!", style="Accent.TButton", command=self.start)
        self.go_button.pack(side="left")
        self.open_button = ttk.Button(frm_go, text="Open Results Folder", command=self.open_results, state="disabled")
        self.open_button.pack(side="left", padx=(8, 0))
        self.progress = ttk.Progressbar(frm_go, mode="indeterminate")
        self.progress.pack(side="left", fill="x", expand=True, padx=(12, 0))

        # --- Log box ---
        frm_log = ttk.Frame(root, style="Card.TFrame")
        frm_log.pack(fill="both", expand=True, **pad)
        ttk.Label(frm_log, text="📋  Progress", style="Card.TLabel").pack(anchor="w", padx=10, pady=(8, 2))
        log_inner = tk.Frame(frm_log, bg=PANEL_BG)
        log_inner.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.log_text = tk.Text(log_inner, height=12, wrap="word", state="disabled",
                                 bg="#fffaf3", fg=TEXT, relief="flat", padx=8, pady=6)
        self.log_text.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(log_inner, command=self.log_text.yview)
        scroll.pack(side="right", fill="y")
        self.log_text.config(yscrollcommand=scroll.set)

        self.root.after(100, self.poll_queue)

    def _setup_style(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Card.TFrame", background=PANEL_BG, relief="flat")
        style.configure("Card.TLabel", background=PANEL_BG, foreground=TEXT, font=("Helvetica", 10))
        style.configure("Card.TCheckbutton", background=PANEL_BG, foreground=TEXT)
        style.map("Card.TCheckbutton", background=[("active", PANEL_BG)])
        style.configure("Accent.TButton", background=ACCENT, foreground="white",
                         font=("Helvetica", 11, "bold"), padding=8)
        style.map("Accent.TButton", background=[("active", ACCENT_DARK)])

    # ---------- UI helpers ----------

    def pick_input(self):
        folder = filedialog.askdirectory(title="Select folder with your videos")
        if folder:
            self.input_var.set(folder)
            if not self.output_var.get():
                self.output_var.set(str(Path(folder) / "peach_picker_output"))

    def pick_output(self):
        folder = filedialog.askdirectory(title="Select (or create) an output folder")
        if folder:
            self.output_var.set(folder)

    def log(self, text):
        self.log_text.config(state="normal")
        self.log_text.insert("end", text if text.endswith("\n") else text + "\n")
        self.log_text.see("end")
        self.log_text.config(state="disabled")

    def open_results(self):
        if not self.last_output_dir:
            return
        target = self.last_output_dir / "sheets"
        if not target.exists():
            target = self.last_output_dir
        if sys.platform == "darwin":
            subprocess.run(["open", str(target)])
        elif sys.platform.startswith("win"):
            subprocess.run(["explorer", str(target)])
        else:
            subprocess.run(["xdg-open", str(target)])

    # ---------- Run pipeline ----------

    def start(self):
        input_dir = self.input_var.get().strip()
        output_dir = self.output_var.get().strip()

        if not input_dir or not Path(input_dir).is_dir():
            messagebox.showerror("Peach Picker", "Please choose a valid folder containing your videos.")
            return
        if not output_dir:
            messagebox.showerror("Peach Picker", "Please choose an output folder.")
            return
        if not EXTRACTOR.exists() or not CONTACT_SHEET.exists():
            messagebox.showerror(
                "Peach Picker",
                "peach_bottom_extractor.py and contact_sheet.py must be in the same "
                "folder as this app."
            )
            return

        videos = [p for p in Path(input_dir).rglob("*") if p.suffix.lower() in VIDEO_EXTS]
        if not videos:
            messagebox.showwarning("Peach Picker", f"No .mp4/.mov/.m4v files found in {input_dir}")
            return

        self.go_button.config(state="disabled")
        self.open_button.config(state="disabled")
        self.progress.start(12)
        self.log_text.config(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.config(state="disabled")
        self.log(f"🍑 Found {len(videos)} video(s). Off we go...\n")

        self.worker_thread = threading.Thread(
            target=self.run_pipeline,
            args=(input_dir, output_dir, self.sample_var.get(), self.dimple_var.get(), self.top_n_var.get()),
            daemon=True,
        )
        self.worker_thread.start()

    def run_pipeline(self, input_dir, output_dir, sample_every, score_dimple, top_n):
        out_dir = Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        crops_dir = out_dir / "crops"

        try:
            # Step 1: extract crops
            cmd = [
                sys.executable, str(EXTRACTOR),
                "--input", input_dir,
                "--output", str(crops_dir),
                "--sample-every", str(sample_every),
            ]
            if score_dimple:
                cmd.append("--score-dimple")
            self.msg_queue.put(("log", "=== Step 1/2: finding peaches in your videos ===\n"))
            self.run_subprocess(cmd)

            log_csv = crops_dir / "log.csv"
            if not log_csv.exists():
                self.msg_queue.put(("log", "No crops were produced -- nothing to build contact sheets from."))
                self.msg_queue.put(("done", None))
                return

            # Step 2: pick top-N by dimple_score (or first N if not scored) into their own folder
            top_dir = out_dir / "top_crops"
            top_dir.mkdir(parents=True, exist_ok=True)
            rows = self.pick_top_rows(log_csv, top_n)
            for row in rows:
                src = crops_dir / row["filename"]
                if src.exists():
                    shutil.copy2(src, top_dir / row["filename"])
            with open(top_dir / "log.csv", "w", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=["filename", "source_video", "frame", "sharpness", "dimple_score"])
                writer.writeheader()
                writer.writerows(rows)

            self.msg_queue.put(("log", f"\n=== Step 2/2: building contact sheets from top {len(rows)} crops ===\n"))
            sheets_dir = out_dir / "sheets"
            cmd2 = [sys.executable, str(CONTACT_SHEET), "--input", str(top_dir), "--output", str(sheets_dir)]
            self.run_subprocess(cmd2)

            self.msg_queue.put(("log", f"\n🍑 All done! Results are in:\n{out_dir}"))
            self.last_output_dir = out_dir
        except Exception as exc:  # noqa: BLE001 -- surface any failure to the user
            self.msg_queue.put(("log", f"\nSomething went wrong: {exc}"))
        finally:
            self.msg_queue.put(("done", None))

    def run_subprocess(self, cmd):
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, bufsize=1
        )
        for line in proc.stdout:
            self.msg_queue.put(("log", line.rstrip("\n")))
        proc.wait()
        if proc.returncode != 0:
            raise RuntimeError(f"{Path(cmd[1]).name} exited with an error (see log above).")

    @staticmethod
    def pick_top_rows(log_csv, top_n):
        with open(log_csv, newline="") as f:
            rows = list(csv.DictReader(f))

        def score_key(r):
            raw = r.get("dimple_score", "")
            try:
                return -float(raw)
            except (TypeError, ValueError):
                return 0.0  # unscored runs: keep original order

        rows.sort(key=score_key)
        return rows[:top_n]

    # ---------- Queue polling (keeps Tk calls on the main thread) ----------

    def poll_queue(self):
        try:
            while True:
                kind, payload = self.msg_queue.get_nowait()
                if kind == "log":
                    self.log(payload)
                elif kind == "done":
                    self.progress.stop()
                    self.go_button.config(state="normal")
                    if self.last_output_dir:
                        self.open_button.config(state="normal")
        except queue.Empty:
            pass
        self.root.after(100, self.poll_queue)


def main():
    root = tk.Tk()
    PeachPickerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
