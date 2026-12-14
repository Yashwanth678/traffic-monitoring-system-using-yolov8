"""
TMS Launcher - a small window to run the Traffic-Monitoring-System samples.

Put this file in the Traffic-Monitoring-System folder (next to Sample-1, Sample-2, Sample-3)
and run it with the same Python you use for test.py:

    python launcher.py

It runs a temporary copy of your test.py / play.py inside the sample's folder. The copy has a few
print() lines added so this window can show the vehicle count, each vehicle's speed and speed-limit
violations. Your own files are never changed. The OpenCV "TMS" window opens as usual; press Esc in
it to close it, or use Stop here.
"""
import os
import re
import subprocess
import sys
import threading
import time
import queue
import tkinter as tk

ROOT = os.path.dirname(os.path.abspath(__file__))

BG, PANEL, LINE = "#0f1418", "#171f26", "#2a3640"
FG, MUTED = "#e3eaee", "#8a9ba6"
AMBER, GREEN, RED = "#ffc83d", "#3de07f", "#ff5468"
MONO = ("Consolas", 10)


def find_ci(folder, name):
    """Case-insensitive file lookup (Play.py vs play.py)."""
    try:
        for f in os.listdir(folder):
            if f.lower() == name.lower():
                return os.path.join(folder, f)
    except OSError:
        pass
    return None


def find_samples():
    out = []
    for d in sorted(os.listdir(ROOT)):
        p = os.path.join(ROOT, d)
        if os.path.isdir(p) and d.lower().startswith("sample"):
            out.append((d, p))
    return out


def checks(path):
    vids = []
    vdir = find_ci(path, "Videos")
    if vdir:
        vids = [f for f in os.listdir(vdir) if f.lower().endswith((".mp4", ".avi", ".mov"))]
    return [
        ("test.py", bool(find_ci(path, "test.py"))),
        ("tracker.py", bool(find_ci(path, "tracker.py"))),
        ("video", bool(vids)),
        ("coco.txt", bool(find_ci(path, "coco.txt"))),
        ("yolov8s.pt", bool(find_ci(path, "yolov8s.pt"))),
    ]


def read_text(path):
    with open(path, encoding="utf-8", errors="ignore") as f:
        return f.read()


def default_limit(script):
    try:
        m = re.search(r"^[ \t]*speed_limit[ \t]*=[ \t]*(\d+)", read_text(script), re.M)
        return m.group(1) if m else "120"
    except OSError:
        return "120"


def working_dir(script, sample_path):
    """Run in the sample folder, unless the script's video path only works from the project root
    (Sample-1's play.py opens 'Sample-1/Videos/vid1.mp4')."""
    try:
        m = re.search(r"VideoCapture\(\s*['\"]([^'\"]+)['\"]", read_text(script))
        if m:
            rel = m.group(1)
            if not os.path.exists(os.path.join(sample_path, rel)) and os.path.exists(os.path.join(ROOT, rel)):
                return ROOT
    except OSError:
        pass
    return sample_path


def patch_source(text, limit):
    """Return (patched text, list of what was changed). Adds print() lines next to the code that
    counts vehicles, computes speed and checks the limit, and works around Boxes.boxes."""
    out, changed = [], set()
    src = text.splitlines()
    for i, line in enumerate(src):
        s = line.strip()
        ind = line[: len(line) - len(line.lstrip())]
        # indent of the block body = indent of the next real line
        body = ind + "    "
        for nxt in src[i + 1:]:
            if nxt.strip() and not nxt.strip().startswith("#"):
                body = nxt[: len(nxt) - len(nxt.lstrip())]
                break
        if limit and re.match(r"speed_limit\s*=\s*\d+\s*(#.*)?$", s):
            out.append(f"{ind}speed_limit = {limit}")
            changed.add("limit")
            continue
        out.append(line)
        if re.match(r"cnt\s*=\s*len\(area_c\)", s):
            out.append(f'{ind}print("TMS_COUNT", cnt, flush=True)')
            changed.add("count")
        elif re.match(r"speed_KH\s*=\s*\(dist\s*/\s*elapsed_time\)", s):
            out.append(f'{ind}print("TMS_SPEED", id, speed_KH, flush=True)')
            changed.add("speed")
        elif re.match(r"if\s+speed_KH\s*>=\s*speed_limit\s*:", s):
            out.append(f'{body}print("TMS_VIOL", id, speed_KH, speed_limit, flush=True)')
            changed.add("viol")
    new = "\n".join(out) + "\n"
    if ".boxes.boxes" in new:
        new = new.replace(".boxes.boxes", ".boxes.data")
        changed.add("boxes")
    return new, changed


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("TMS Launcher")
        self.configure(bg=BG)
        self.geometry("980x760")
        self.minsize(860, 620)
        self.samples = find_samples()
        self.sel = tk.StringVar(value=self.samples[0][0] if self.samples else "")
        self.limit_var = tk.StringVar(value="120")
        self.proc = None
        self.tmp = None
        self.q = queue.Queue()
        self.reset_run()
        self.build()
        self.on_select()
        self.after(60, self.pump)

    def reset_run(self):
        self.frames, self.ms_total, self.started = 0, 0.0, 0.0
        self.stopping = False
        self.speeds, self.viols, self.count = {}, set(), 0
        self.banner_job = None

    # ---------- layout ----------
    def build(self):
        head = tk.Frame(self, bg=BG)
        head.pack(fill="x", padx=18, pady=(16, 8))
        tk.Label(head, text="TMS", bg=BG, fg=FG, font=("Segoe UI Semibold", 22)).pack(side="left")
        tk.Label(head, text=" Traffic Monitoring", bg=BG, fg=AMBER, font=("Segoe UI Semibold", 22)).pack(side="left")
        tk.Label(head, text=ROOT, bg=BG, fg=MUTED, font=("Consolas", 9)).pack(side="right")

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=18)

        left = tk.Frame(body, bg=BG)
        left.pack(side="left", fill="y", padx=(0, 14))
        tk.Label(left, text="SAMPLE", bg=BG, fg=MUTED, font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(0, 6))
        self.cards = {}
        if not self.samples:
            tk.Label(left, text="No Sample-* folders found next to launcher.py", bg=BG, fg=RED, wraplength=240,
                     justify="left").pack(anchor="w")
        for name, path in self.samples:
            self.make_card(left, name, path)

        right = tk.Frame(body, bg=BG)
        right.pack(side="left", fill="both", expand=True)

        bar = tk.Frame(right, bg=BG)
        bar.pack(fill="x")
        self.b_run = self.button(bar, "Run detection  (test.py)", lambda: self.run("test.py"), primary=True)
        self.b_run.pack(side="left")
        self.b_play = self.button(bar, "Preview / coordinates  (play.py)", lambda: self.run("play.py"))
        self.b_play.pack(side="left", padx=8)
        self.b_stop = self.button(bar, "Stop", self.stop, danger=True)
        self.b_stop.pack(side="right")
        self.b_stop.config(state="disabled")

        self.banner = tk.Label(right, text="No speed violations yet", bg=PANEL, fg=MUTED,
                               font=("Segoe UI Semibold", 13), anchor="w", padx=14, pady=10,
                               highlightbackground=LINE, highlightthickness=1)
        self.banner.pack(fill="x", pady=(12, 0))

        stats = tk.Frame(right, bg=PANEL, highlightbackground=LINE, highlightthickness=1)
        stats.pack(fill="x", pady=10)
        self.v = {}
        cells = [("count", "VEHICLE COUNT", 22), ("speed", "LAST SPEED", 22), ("limit", "SPEED LIMIT (km/h)", 0),
                 ("viol", "VIOLATIONS", 22), ("status", "STATUS", 12), ("seen", "YOLO SEES", 12),
                 ("ms", "INFERENCE", 12), ("time", "RUNNING", 12), ("ptr", "POINTER", 12)]
        for i, (k, label, size) in enumerate(cells):
            cell = tk.Frame(stats, bg=PANEL)
            cell.grid(row=i // 3, column=i % 3, sticky="nsew", padx=14, pady=8)
            stats.grid_columnconfigure(i % 3, weight=1, uniform="s")
            tk.Label(cell, text=label, bg=PANEL, fg=MUTED, font=("Segoe UI", 8, "bold")).pack(anchor="w")
            if k == "limit":
                self.limit_entry = tk.Entry(cell, textvariable=self.limit_var, width=6, bg="#0a0e11", fg=AMBER,
                                            insertbackground=AMBER, relief="flat", font=("Consolas", 22, "bold"),
                                            highlightbackground=LINE, highlightthickness=1)
                self.limit_entry.pack(anchor="w")
                continue
            self.v[k] = tk.Label(cell, text="-", bg=PANEL, fg=FG, font=("Consolas", size if size > 12 else 12, "bold"),
                                 anchor="w", wraplength=230, justify="left")
            self.v[k].pack(anchor="w")
        self.set("count", "0", AMBER)
        self.set("viol", "0", FG)
        self.set("status", "Idle", MUTED)

        tk.Label(right, text="OUTPUT", bg=BG, fg=MUTED, font=("Segoe UI", 8, "bold")).pack(anchor="w")
        box = tk.Frame(right, bg=PANEL, highlightbackground=LINE, highlightthickness=1)
        box.pack(fill="both", expand=True, pady=(4, 0))
        self.log = tk.Text(box, bg="#0a0e11", fg=FG, font=MONO, wrap="word", bd=0, padx=10, pady=8,
                           state="disabled", height=10)
        sb = tk.Scrollbar(box, command=self.log.yview)
        self.log.config(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.log.pack(fill="both", expand=True)
        self.log.tag_config("det", foreground=GREEN)
        self.log.tag_config("err", foreground=RED)
        self.log.tag_config("dim", foreground=MUTED)
        self.log.tag_config("hi", foreground=AMBER)
        self.log.tag_config("viol", foreground=RED, font=("Consolas", 10, "bold"))

        tk.Label(self, text="Esc closes the TMS video window. Change the speed limit before you press Run.",
                 bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", padx=18, pady=(8, 12))
        self.refresh_cards()
        self.protocol("WM_DELETE_WINDOW", self.close)

    def button(self, parent, text, cmd, primary=False, danger=False):
        bg = AMBER if primary else PANEL
        fg = "#1a1400" if primary else (RED if danger else FG)
        return tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg, activebackground=bg, activeforeground=fg,
                         relief="flat", bd=0, padx=14, pady=8, font=("Segoe UI Semibold", 10), cursor="hand2",
                         highlightbackground=LINE, highlightthickness=0 if primary else 1, disabledforeground=MUTED)

    def make_card(self, parent, name, path):
        f = tk.Frame(parent, bg=PANEL, highlightbackground=LINE, highlightthickness=1, cursor="hand2")
        f.pack(fill="x", pady=4)
        title = tk.Label(f, text=name.replace("-", " "), bg=PANEL, fg=FG, font=("Segoe UI Semibold", 13), anchor="w")
        title.pack(fill="x", padx=12, pady=(10, 2))
        row = tk.Frame(f, bg=PANEL)
        row.pack(fill="x", padx=12, pady=(0, 10))
        dots = []
        for label, ok in checks(path):
            d = tk.Label(row, text=("● " if ok else "○ ") + label, bg=PANEL, fg=GREEN if ok else RED,
                         font=("Consolas", 9), anchor="w")
            d.pack(anchor="w")
            dots.append(d)
        for w in (f, title, row, *dots):
            w.bind("<Button-1>", lambda e, n=name: self.select(n))
        self.cards[name] = f

    def refresh_cards(self):
        for n, f in self.cards.items():
            on = n == self.sel.get()
            f.config(highlightbackground=AMBER if on else LINE, highlightthickness=2 if on else 1)

    def select(self, name):
        self.sel.set(name)
        self.refresh_cards()
        self.on_select()

    def on_select(self):
        """Fill the limit box with the speed_limit written in this sample's test.py."""
        if not self.samples:
            return
        script = find_ci(dict(self.samples)[self.sel.get()], "test.py")
        if script:
            self.limit_var.set(default_limit(script))

    # ---------- helpers ----------
    def set(self, key, text, color=FG):
        self.v[key].config(text=text, fg=color)

    def write(self, text, tag=None):
        self.log.config(state="normal")
        self.log.insert("end", text + "\n", tag)
        self.log.see("end")
        self.log.config(state="disabled")

    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def flash_banner(self, text):
        self.banner.config(text=text, bg=RED, fg="white")
        if self.banner_job:
            self.after_cancel(self.banner_job)
        self.banner_job = self.after(4000, lambda: self.banner.config(
            text=f"{len(self.viols)} speed violation(s) so far" if self.viols else "No speed violations yet",
            bg=PANEL, fg=RED if self.viols else MUTED))

    # ---------- run / stop ----------
    def run(self, script_name):
        if not self.samples:
            return
        if self.running():
            self.stop()
            self.after(700, lambda: self.run(script_name))
            return
        name = self.sel.get()
        path = dict(self.samples)[name]
        script = find_ci(path, script_name)
        if not script:
            self.write(f"{script_name} not found in {name}", "err")
            return
        limit = self.limit_var.get().strip()
        if limit and not limit.isdigit():
            self.write("Speed limit must be a whole number, for example 60.", "err")
            return
        self.reset_run()
        self.started = time.time()
        for k in ("speed", "seen", "ms", "ptr"):
            self.set(k, "-", FG)
        self.set("count", "0", AMBER)
        self.set("viol", "0", FG)
        self.banner.config(text="No speed violations yet", bg=PANEL, fg=MUTED)
        self.log.config(state="normal")
        self.log.delete("1.0", "end")
        self.log.config(state="disabled")
        self.write(f"{name} / {os.path.basename(script)}", "hi")
        self.write("Loading YOLO and opening the TMS window... the first frame can take a few seconds.", "dim")

        cwd = working_dir(script, path)
        run_script, self.tmp = script, None
        try:
            new, changed = patch_source(read_text(script), limit if script_name == "test.py" else "")
            if changed:
                self.tmp = os.path.join(os.path.dirname(script), "_tms_run.py")
                with open(self.tmp, "w", encoding="utf-8") as f:
                    f.write(new)
                run_script = self.tmp
            if script_name == "test.py" and not {"count", "speed"} <= changed:
                self.write("Could not find the count/speed lines in this test.py, so only YOLO output is shown.", "err")
            if "boxes" in changed:
                self.write("Your ultralytics no longer has Boxes.boxes, so this run uses Boxes.data. "
                           "To fix the file itself, change .boxes.boxes to .boxes.data.", "dim")
        except OSError as e:
            self.write(f"Could not prepare the run: {e}", "err")
            return

        env = dict(os.environ, PYTHONUNBUFFERED="1")
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        try:
            self.proc = subprocess.Popen([sys.executable, "-u", run_script], cwd=cwd, env=env, stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                         creationflags=flags)
        except OSError as e:
            self.write(f"Could not start Python: {e}", "err")
            self.cleanup()
            return
        threading.Thread(target=self.reader, args=(self.proc,), daemon=True).start()
        self.set("status", "Running", GREEN)
        self.b_stop.config(state="normal")

    def reader(self, proc):
        for line in proc.stdout:
            self.q.put(line.rstrip("\r\n"))
        self.q.put(None)

    def stop(self):
        if self.running():
            self.stopping = True
            self.proc.terminate()
            threading.Timer(2.0, lambda p=self.proc: p.kill() if p.poll() is None else None).start()

    def cleanup(self):
        if self.tmp:
            try:
                os.remove(self.tmp)
            except OSError:
                pass
            self.tmp = None

    def close(self):
        self.stop()
        if self.proc:
            try:
                self.proc.wait(timeout=3)
            except Exception:
                pass
        self.cleanup()
        self.destroy()

    # ---------- output ----------
    DET = re.compile(r"^\d+:\s+\S+\s+(.*?),?\s*([\d.]+)ms$")
    PTR = re.compile(r"^\[(\d+),\s*(\d+)\]$")

    def pump(self):
        try:
            while True:
                line = self.q.get_nowait()
                if line is None:
                    self.finished()
                else:
                    self.handle(line)
        except queue.Empty:
            pass
        if self.running():
            self.set("time", f"{int(time.time() - self.started)} s")
        self.after(60, self.pump)

    def handle(self, line):
        s = line.strip()
        if not s:
            return
        if s.startswith("TMS_"):
            self.handle_tms(s.split())
            return
        m = self.PTR.match(s)
        if m:
            self.set("ptr", f"x {m.group(1)}   y {m.group(2)}", AMBER)
            return
        m = self.DET.match(s)
        if m:
            self.frames += 1
            self.ms_total += float(m.group(2))
            self.set("seen", m.group(1) or "nothing")
            self.set("ms", f"{float(m.group(2)):.0f} ms (avg {self.ms_total / self.frames:.0f})")
            return
        if s.startswith("Speed:") or "deprecated" in s.lower():
            return
        err = re.search(r"error|traceback|exception|no such file|cannot", s, re.I) or line.startswith(" ")
        self.write(line, "err" if err else None)

    def handle_tms(self, p):
        try:
            if p[0] == "TMS_COUNT":
                n = int(p[1])
                if n != self.count:
                    self.count = n
                    self.set("count", str(n), AMBER)
                    self.write(f"Vehicle count: {n}", "hi")
            elif p[0] == "TMS_SPEED":
                vid, kmh = p[1], float(p[2])
                self.set("speed", f"{kmh:.0f} km/h #{vid}")
                if vid not in self.speeds:
                    self.speeds[vid] = kmh
                    self.write(f"Vehicle #{vid}   {kmh:.0f} km/h", "det")
            elif p[0] == "TMS_VIOL":
                vid, kmh, lim = p[1], float(p[2]), float(p[3])
                self.set("speed", f"{kmh:.0f} km/h #{vid}", RED)
                if vid not in self.viols:
                    self.viols.add(vid)
                    self.set("viol", str(len(self.viols)), RED)
                    msg = f"SPEED LIMIT VIOLATED   vehicle #{vid}   {kmh:.0f} km/h  (limit {lim:.0f})"
                    self.write(msg, "viol")
                    self.flash_banner(msg)
        except (ValueError, IndexError):
            pass

    def finished(self):
        code = self.proc.wait() if self.proc else 0
        self.cleanup()
        self.b_stop.config(state="disabled")
        if self.stopping:
            self.set("status", "Stopped", AMBER)
        elif code == 0:
            self.set("status", "Finished", GREEN)
        else:
            self.set("status", f"Error ({code})", RED)
            self.write("The script exited with an error. Check the lines above.", "err")
        if self.speeds or self.count:
            self.write(f"Summary: {self.count} vehicles counted, {len(self.speeds)} speeds measured, "
                       f"{len(self.viols)} over the limit.", "hi")


if __name__ == "__main__":
    App().mainloop()
