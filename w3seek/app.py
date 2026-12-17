"""WC3 Replay Seek — small always-on-top window."""
import ctypes
import os
import queue
import sys
import threading
import time
import tkinter as tk

from . import lang, notify, opener
from .book import BookPage
from .recorder import Recorder
from .clock import ClockReader
from .seeker import SeekError, Seeker, fmt
from .wc3 import capture, find_window

APP_NAME = "WC3 Replay Seek"
VERSION = "1.0.2"

from .ui import (BG, FIELD, FONT, GOLD, MUTED, PANEL, PINK, PINK_SOFT, FAINT, DANGER,
                 TEXT, TITLE_FONT, FlatButton, TimeField, framed, resource)


class App:
    def __init__(self, root):
        self.root = root
        self.q = queue.Queue()
        self.seeker = None
        self.busy = False
        self.start_t = None
        self.target = None
        self.last_clock = None
        self.recorder = Recorder(keep=5)
        self.auto_rec = True
        self.current_replay = None
        self.clock_hist = []
        self.book = None

        root.title(APP_NAME)
        root.configure(bg=BG)
        root.resizable(False, False)
        root.attributes("-topmost", True)
        try:
            root.iconbitmap(resource("assets", "icon.ico"))
        except tk.TclError:
            pass

        self.spread = tk.Frame(root, bg=BG)          # the open book: left page + right page
        self.spread.pack()
        outer = tk.Frame(self.spread, bg=BG, padx=16, pady=14)
        outer.pack(side="left", anchor="n")

        # header
        head = tk.Frame(outer, bg=BG)
        head.pack(fill="x")
        try:
            from PIL import Image, ImageTk
            img = Image.open(resource("assets", "icon.png")).resize((34, 34), Image.LANCZOS)
            self._logo = ImageTk.PhotoImage(img)
            self._toast_logo = ImageTk.PhotoImage(Image.open(resource("assets", "icon.png")).resize((30, 30), Image.LANCZOS))
            tk.Label(head, image=self._logo, bg=BG).pack(side="left", padx=(0, 10))
        except Exception:
            pass
        titles = tk.Frame(head, bg=BG)
        titles.pack(side="left")
        tk.Label(titles, text=APP_NAME, bg=BG, fg=TEXT, font=(TITLE_FONT, 15)).pack(anchor="w")
        tk.Label(titles, text="Jump to any point of a Warcraft III replay", bg=BG, fg=MUTED,
                 font=(FONT, 9)).pack(anchor="w")

        # game language (menus differ per language). English is the default.
        lang.current = lang.initial_language()
        langs = tk.Frame(head, bg=BG)
        langs.pack(side="right", anchor="n")
        tk.Label(langs, text="GAME LANGUAGE", bg=BG, fg=FAINT, font=(FONT, 7, "bold")).pack(anchor="e")
        row = tk.Frame(langs, bg=BG)
        row.pack(anchor="e", pady=(2, 0))
        self.lang_lbls = {}
        for code in lang.PROFILES:
            lbl = tk.Label(row, text=code.upper(), font=(FONT, 8, "bold"), cursor="hand2", padx=7, pady=1)
            lbl.pack(side="left", padx=(4, 0))
            lbl.bind("<Button-1>", lambda e, c=code: self.set_language(c))
            self.lang_lbls[code] = lbl
        self.paint_language()

        # drop zone
        self.drop = tk.Label(outer, text="⬇  Drop a .w3g replay here to open it in Warcraft III",
                             bg=PANEL, fg=MUTED, font=(FONT, 9), pady=12,
                             highlightthickness=1, highlightbackground=PANEL)
        self.drop.pack(fill="x", pady=(12, 0))
        try:
            from tkinterdnd2 import DND_FILES
            for w in (self.drop, root):
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", self.on_drop)
                w.dnd_bind("<<DropEnter>>", lambda e: self.drop.config(fg=PINK, highlightbackground=PINK) or e.action)
                w.dnd_bind("<<DropLeave>>", lambda e: self.drop.config(fg=MUTED, highlightbackground=PANEL) or e.action)
        except Exception:
            self.drop.config(text="Drag-and-drop unavailable: drop a replay on the app's icon instead")

        # live clock card
        card = framed(outer, padx=16, pady=12)
        card.pack(fill="x", pady=(8, 8))
        head_row = tk.Frame(card, bg=PANEL)
        head_row.grid(row=0, column=0, columnspan=3, sticky="w")
        tk.Label(head_row, text="REPLAY", bg=PANEL, fg=MUTED, font=(FONT, 8, "bold")).pack(side="left")
        # alarm clock: click to turn the "ready" notification on/off
        self.notify_var = tk.BooleanVar(value=True)
        self.alarm_lbl = tk.Label(head_row, bg=PANEL, font=(FONT, 8, "bold"), cursor="hand2", padx=6)
        self.alarm_lbl.pack(side="left", padx=(8, 0))
        self.alarm_lbl.bind("<Button-1>", lambda e: self.toggle_alarm())
        self.paint_alarm()
        # record button: records the game window so parts can be clipped later
        self.rec_lbl = tk.Label(head_row, text="● REC", bg=FIELD, fg=FAINT, font=(FONT, 8, "bold"),
                                cursor="hand2", padx=6)
        self.rec_lbl.pack(side="left", padx=(6, 0))
        self.rec_lbl.bind("<Button-1>", lambda e: self.toggle_rec())
        self.now_lbl = tk.Label(card, text="--:--:--", bg=PANEL, fg=TEXT, font=("Segoe UI Semibold", 26))
        self.now_lbl.grid(row=1, column=0, sticky="w")
        self.speed_lbl = tk.Label(card, text="", bg=PANEL, fg=PINK, font=(FONT, 10, "bold"), padx=8, pady=2)
        self.speed_lbl.grid(row=1, column=1, padx=(12, 0))
        card.grid_columnconfigure(2, weight=1)
        self.conn_lbl = tk.Label(card, text="● looking for game", bg=PANEL, fg=MUTED, font=(FONT, 9))
        self.conn_lbl.grid(row=1, column=2, sticky="e")
        self.eta_lbl = tk.Label(card, text="", bg=PANEL, fg=MUTED, font=(FONT, 9))
        self.eta_lbl.grid(row=2, column=0, columnspan=3, sticky="w")

        # target fields
        tcard = framed(outer, padx=16, pady=14)
        tcard.pack(fill="x")
        tk.Label(tcard, text="GO TO", bg=PANEL, fg=MUTED, font=(FONT, 8, "bold")).grid(row=0, column=0, columnspan=5, sticky="w", pady=(0, 6))
        self.h = TimeField(tcard, "hours", 9)
        self.m = TimeField(tcard, "min", 59)
        self.s = TimeField(tcard, "sec", 59)
        self.h.grid(row=1, column=0)
        tk.Label(tcard, text=":", bg=PANEL, fg=MUTED, font=(FONT, 20, "bold")).grid(row=1, column=1, sticky="n", padx=4, pady=(4, 0))
        self.m.grid(row=1, column=2)
        tk.Label(tcard, text=":", bg=PANEL, fg=MUTED, font=(FONT, 20, "bold")).grid(row=1, column=3, sticky="n", padx=4, pady=(4, 0))
        self.s.grid(row=1, column=4)
        btns = tk.Frame(tcard, bg=PANEL)
        btns.grid(row=1, column=5, padx=(18, 0), sticky="n", pady=(2, 0))
        self.go_btn = FlatButton(btns, "Go", self.go, primary=True)
        self.go_btn.pack(fill="x")
        self.stop_btn = FlatButton(btns, "Stop", self.stop, primary=False)
        self.stop_btn.pack(fill="x", pady=(6, 0))
        self.stop_btn.set_enabled(False)
        self.restart_btn = FlatButton(btns, "↺ Restart", lambda: self.go(restart=True), primary=False, small=True)
        self.restart_btn.pack(fill="x", pady=(6, 0))

        # progress
        self.bar = tk.Canvas(outer, height=4, bg=FIELD, highlightthickness=0, width=340)
        self.bar.pack(fill="x", pady=(12, 6))
        self.bar_fill = self.bar.create_rectangle(0, 0, 0, 4, fill=GOLD, width=0)
        self.loading = None

        self.status = tk.Label(outer, text="Open a replay in Warcraft III, type a time and press Go.",
                               bg=BG, fg=MUTED, font=(FONT, 9), anchor="w", justify="left", wraplength=360)
        self.status.pack(fill="x")

        foot = tk.Frame(outer, bg=BG)
        foot.pack(fill="x", pady=(8, 0))
        self.top_var = tk.BooleanVar(value=True)
        tk.Checkbutton(foot, text="Always on top", variable=self.top_var, command=self.toggle_top,
                       bg=BG, fg=MUTED, selectcolor=FIELD, activebackground=BG, activeforeground=TEXT,
                       font=(FONT, 9), bd=0, highlightthickness=0).pack(side="left")

        tk.Label(foot, text=f"v{VERSION}", bg=BG, fg=FAINT, font=(FONT, 8)).pack(side="right")

        self.m.entry.focus_set()
        for f in (self.h, self.m, self.s):
            f.entry.bind("<Return>", lambda e: self.go())
        root.bind("<Escape>", lambda e: self.stop())

        root.protocol("WM_DELETE_WINDOW", self.on_close)
        threading.Thread(target=self.idle_watch, daemon=True).start()
        threading.Thread(target=self.auto_watch, daemon=True).start()
        self.open_book()
        self.paint_rec()
        self.poll()

    # -- thread-safe UI updates -------------------------------------------
    def post(self, kind, *data):
        self.q.put((kind, data))

    def poll(self):
        try:
            while True:
                kind, data = self.q.get_nowait()
                if kind == "status":
                    self.status.config(text=data[0], fg=data[1] if len(data) > 1 else MUTED)
                elif kind == "clock":
                    self.show_clock(*data)
                elif kind == "conn":
                    self.conn_lbl.config(text=data[0], fg=data[1])
                elif kind == "arrived":
                    if self.notify_var.get():
                        notify.ready(self.root, data[0], data[1], getattr(self, "_toast_logo", None))
                elif kind == "call":
                    data[0]()
                elif kind == "rec":
                    self.paint_rec()
                elif kind == "go":
                    self.go()
                elif kind == "done":
                    self.busy = False
                    self.eta_lbl.config(text="")
                    self.go_btn.set_enabled(True)
                    self.restart_btn.set_enabled(True)
                    self.stop_btn.set_enabled(False)
        except queue.Empty:
            pass
        self.root.after(80, self.poll)

    def show_clock(self, t, sp):
        self.now_lbl.config(text=fmt(t))
        if t is not None:
            self.last_clock = t
            now = time.time()
            self.clock_hist = [(w, v) for w, v in self.clock_hist if now - w < 6] + [(now, t)]
        if self.busy and t is not None and self.target:
            now = time.time()
            self.samples = [(a, b) for a, b in getattr(self, "samples", []) if now - a < 8] + [(now, t)]
            (a0, g0), (a1, g1) = self.samples[0], self.samples[-1]
            if a1 - a0 > 1.5 and g1 > g0:
                left = (self.target - t) / ((g1 - g0) / (a1 - a0))
                self.eta_lbl.config(text=f"≈ {int(left // 60)}:{int(left % 60):02d} left  ·  {(g1 - g0) / (a1 - a0):.0f} game-sec per sec")
        self.speed_lbl.config(text=f"{sp}x" if sp else "", bg=PINK_SOFT if sp else PANEL)
        if self.busy and t is not None and self.target and self.start_t is not None:
            span = max(1, self.target - self.start_t)
            frac = max(0.0, min(1.0, (t - self.start_t) / span))
            self.bar.coords(self.bar_fill, 0, 0, self.bar.winfo_width() * frac, 6)

    # -- actions ------------------------------------------------------------
    def start_loading(self, text):
        """Animated gold bar + dots while Warcraft III loads something."""
        self.loading = {"text": text, "step": 0}
        self._loading_tick()

    def _loading_tick(self):
        if not self.loading:
            return
        st = self.loading
        w = max(40, self.bar.winfo_width())
        seg = w // 4
        x = (st["step"] * 9) % (w + seg) - seg
        self.bar.coords(self.bar_fill, max(0, x), 0, min(w, x + seg), 6)
        self.status.config(text=st["text"] + "." * (1 + st["step"] // 4 % 3), fg=GOLD)
        st["step"] += 1
        self.root.after(50, self._loading_tick)

    def stop_loading(self):
        self.loading = None
        self.bar.coords(self.bar_fill, 0, 0, 0, 6)

    def call(self, fn):
        """Run fn on the Tk thread (safe to call from worker threads)."""
        self.post("call", fn)

    def open_book(self):
        """The book is always open: replays and clips sit on the right-hand page."""
        if self.book is None:
            self.book = BookPage(self.spread, self)
            self.book.pack(side="left", fill="both", expand=True)

    # -- recording ----------------------------------------------------------
    def toggle_rec(self):
        """Click: stop a running recording (and turn auto off), or switch auto-recording on/off."""
        if self.recorder.active:
            self.auto_rec = False
            self.rec_lbl.config(text="● saving…")
            threading.Thread(target=self.stop_recording, daemon=True).start()
            return
        self.auto_rec = not self.auto_rec
        self.paint_rec()
        self.post("status", "Auto-record on: replays are recorded while they play." if self.auto_rec
                  else "Auto-record off.", TEXT)

    def stop_recording(self, why=""):
        self.recorder.stop()
        self.current_replay = None
        self.post("rec")
        self.post("status", f"Recording saved{why}. Open 📖 → Clips to cut a part of it.", TEXT)
        if self.book:
            self.call(self.book.refresh_recordings)

    def auto_watch(self):
        """Start recording when a replay is playing; stop when it's gone for a while."""
        while True:
            time.sleep(1.5)
            try:
                hwnd = find_window()
                if self.recorder.active:
                    if not hwnd or self.recorder.last_seen() > 25:
                        self.stop_recording(" (replay closed)")
                    continue
                if self.recorder.proc is not None:          # ffmpeg died on its own
                    self.recorder.proc = None
                    self.post("rec")
                if not (self.auto_rec and hwnd):
                    continue
                recent = [t for when, t in self.clock_hist if time.time() - when < 4]
                if len(set(recent)) >= 2:                    # clock is moving: a replay is playing
                    self.recorder.start(hwnd, replay_name=self.current_replay)
                    self.post("rec")
            except Exception as ex:
                self.post("status", f"Recording problem: {ex}", PINK)
                time.sleep(10)

    def paint_rec(self, tick=False):
        if tick:
            self._rec_ticking = False
        if self.recorder.active:
            secs = int(time.time() - self.recorder.t0)
            self.rec_lbl.config(text=f"● REC {secs // 60}:{secs % 60:02d}", fg="#ffffff", bg="#b3392b")
            if not getattr(self, "_rec_ticking", False):
                self._rec_ticking = True
                self.root.after(1000, lambda: self.paint_rec(tick=True))
        elif self.auto_rec:
            self.rec_lbl.config(text="● AUTO REC", fg=DANGER, bg="#2b1d1c")
        else:
            self.rec_lbl.config(text="● REC off", fg=FAINT, bg=FIELD)

    def on_close(self):
        if self.recorder.active:
            self.recorder.stop()
        self.root.destroy()

    def paint_alarm(self):
        on = self.notify_var.get()
        self.alarm_lbl.config(text="⏰ notify on" if on else "⏰ notify off",
                              fg=PINK if on else FAINT, bg=PINK_SOFT if on else FIELD)

    def toggle_alarm(self):
        self.notify_var.set(not self.notify_var.get())
        self.paint_alarm()

    def set_language(self, code):
        if self.busy:
            return self.post("status", "Busy, press Stop first.", PINK)
        lang.current = code
        try:
            lang.save_setting("language", code)
        except OSError:
            pass
        self.paint_language()
        p = lang.profile()
        note = "" if p["verified"] else " (not tested on a real client yet; if it gets stuck, open the replay yourself and I'll take over)"
        self.post("status", f"Game language: {p['name']}{note}.", TEXT)

    def paint_language(self):
        for code, lbl in self.lang_lbls.items():
            on = code == lang.current
            lbl.config(bg=PINK_SOFT if on else FIELD, fg=PINK if on else FAINT)

    def toggle_top(self):
        self.root.attributes("-topmost", self.top_var.get())

    def go(self, restart=False):
        """Seek to the typed time. With restart=True, restart the replay first (then seek if a time is typed)."""
        if self.busy:
            return
        try:
            target = self.h.value() * 3600 + self.m.value() * 60 + self.s.value()
        except ValueError:
            return self.post("status", "Only numbers in the time fields.", PINK)
        if target <= 0 and not restart:
            return self.post("status", "Type a time to go to, e.g. 50 in the min field.", PINK)
        if target > 0:
            # show the normalised time, e.g. 61 min -> 1 h 1 min
            self.h.var.set(str(target // 3600) if target >= 3600 else "")
            self.m.var.set(str(target // 60 % 60))
            self.s.var.set(str(target % 60) if target % 60 else "")
        hwnd = find_window()
        if not hwnd:
            return self.post("status", "Warcraft III isn't running.", PINK)
        self.busy, self.target, self.start_t = True, target, None
        self.samples = []
        self.bar.coords(self.bar_fill, 0, 0, 0, 6)
        self.go_btn.set_enabled(False)
        self.restart_btn.set_enabled(False)
        self.stop_btn.set_enabled(True)

        def progress(t, sp):
            if self.start_t is None and t is not None:
                self.start_t = t
            self.post("clock", t, sp)

        def work():
            try:
                self.seeker = Seeker(hwnd, lambda s: self.post("status", s, TEXT), progress)
                if restart:
                    self.call(lambda: self.start_loading("Restarting the replay"))
                    try:
                        self.seeker.restart()
                    finally:
                        self.call(self.stop_loading)
                    if target <= 0 or self.seeker.cancel:
                        self.post("status", "Replay restarted.", TEXT)
                        return
                cur = self.seeker.run(target)
                if not self.seeker.cancel and cur is not None:
                    self.post("arrived", fmt(cur), hwnd)
            except SeekError as ex:
                self.post("status", str(ex), PINK)
            except Exception as ex:  # keep the window alive on unexpected errors
                self.post("status", f"Error: {ex}", PINK)
            finally:
                self.post("done")
        threading.Thread(target=work, daemon=True).start()

    def target_seconds(self):
        try:
            return self.h.value() * 3600 + self.m.value() * 60 + self.s.value()
        except ValueError:
            return 0

    def on_drop(self, event):
        self.drop.config(fg=MUTED, highlightbackground=PANEL)
        files = self.root.tk.splitlist(event.data)
        if files:
            self.open_replay(files[0])
        return event.action

    def open_replay(self, path):
        if self.busy:
            return self.post("status", "Busy, press Stop first.", PINK)
        if not path.lower().endswith(".w3g") or not os.path.isfile(path):
            return self.post("status", "That's not a .w3g replay file.", PINK)
        name = os.path.splitext(os.path.basename(path))[0]
        target = self.target_seconds()
        if self.recorder.active:
            threading.Thread(target=self.stop_recording, daemon=True).start()
        self.current_replay = name
        self.busy, self.opening = True, {"cancel": False}
        self.go_btn.set_enabled(False)
        self.restart_btn.set_enabled(False)
        self.stop_btn.set_enabled(True)
        self.start_loading(f"Loading {name}")

        def status(text):
            self.call(lambda: self.loading and self.loading.update(text=text))

        def work():
            ok = False
            try:
                opener.open_replay(path, status, cancelled=lambda: self.opening["cancel"])
                ok = True
            except opener.OpenError as ex:
                self.post("status", str(ex), PINK)
            except Exception as ex:
                self.post("status", f"Couldn't open the replay: {ex}", PINK)
            finally:
                self.call(self.stop_loading)
                self.opening = None
                self.post("done")
            if ok:
                if self.book:
                    self.call(self.book.refresh_replays)
                if target > 0:
                    self.post("go")
                else:
                    self.post("status", f"{name} is playing. Type a time and press Go.", TEXT)
        threading.Thread(target=work, daemon=True).start()

    def stop(self):
        if getattr(self, "opening", None):
            self.opening["cancel"] = True
            return self.post("status", "Stopping…", TEXT)
        if self.busy and self.seeker and not self.seeker.cancel:
            self.seeker.cancel = True
            self.post("status", "Stopping…", TEXT)

    def idle_watch(self):
        """When not seeking, show the replay clock (read-only: sends nothing to the game)."""
        reader = None
        while True:
            if not self.busy:
                hwnd = find_window()
                if not hwnd:
                    self.post("conn", "● game not running", MUTED)
                else:
                    try:
                        reader = reader or ClockReader()
                        t, sp = reader.read(capture(hwnd))
                    except Exception:
                        t, sp = None, None
                    if t is None:
                        self.post("conn", "● no replay clock", MUTED)
                    else:
                        self.post("conn", "● connected", PINK)
                        self.post("clock", t, sp)
            time.sleep(1.0)


def main():
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("w3seek.replayseek")
    except Exception:
        pass
    try:
        from tkinterdnd2 import TkinterDnD
        root = TkinterDnD.Tk()
    except Exception:
        root = tk.Tk()
    app = App(root)
    # a replay dropped onto the app's icon / shortcut arrives as an argument
    args = [a for a in sys.argv[1:] if a.lower().endswith(".w3g")]
    if args:
        root.after(500, lambda: app.open_replay(args[0]))
    root.mainloop()
