"""Clip editor: watch a recording, pick a start and an end (typed, dragged or marked), export a clip.

All times the user sees are replay times (the in-game clock), mapped to the video via the clock log.
"""
import io
import os
import subprocess
import threading
import time
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageTk

from . import clips
from .recorder import CREATE_NO_WINDOW, ffmpeg_exe
from .ui import BG, FAINT, FONT, GOLD, MUTED, PANEL, TEXT, TITLE_FONT, FlatButton, entry, resource, round_rect

FPS = 30
SPEEDS = (0.5, 1, 2, 4)
TRACK = "#3b6fa8"          # the one timeline colour
SELECT = "#e8c35a"
SELECT_FILL = "#6a5520"
RED_TEXT = "#e07a6a"


def hms(sec):
    if sec is None:
        return "--:--"
    sec = int(round(sec))
    return f"{sec // 3600}:{sec // 60 % 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"


def grab_frame(path, v, width):
    """One frame at video time v, scaled to width. None on failure."""
    cmd = [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-ss", f"{max(0.0, v):.2f}", "-i", path,
           "-frames:v", "1", "-vf", f"scale={width}:-2", "-f", "image2pipe", "-c:v", "bmp", "-"]
    try:
        out = subprocess.run(cmd, capture_output=True, timeout=20, creationflags=CREATE_NO_WINDOW).stdout
        return Image.open(io.BytesIO(out)).convert("RGB") if out else None
    except Exception:
        return None


class Editor(tk.Toplevel):
    def __init__(self, master, rec, on_saved=None):
        super().__init__(master, bg=BG)
        self.rec, self.on_saved = rec, on_saved
        self.samples = rec["samples"]
        self.name = rec.get("replay") or "Replay"
        self.title(f"Clip editor · {self.name}")
        try:
            self.iconbitmap(resource("assets", "icon.ico"))
        except tk.TclError:
            pass
        self.dur = clips.duration(rec["path"]) or (self.samples[-1][0] if self.samples else 1.0)
        vs = clips.video_size(rec["path"])
        self.ratio = vs[0] / vs[1] if vs else 16 / 9

        self.pos = 0.0                     # video seconds
        self.mark_in = self.mark_out = None
        self.playing, self.play_proc, self.play_gen = False, None, 0
        self.speed, self.loop, self.stop_at = 1, False, None
        self.photo, self.photo_size = None, None
        self.box, self.tlw = (1000, int(1000 / self.ratio)), 1000
        self._resize_job = self._hover_job = None
        self._frame_busy, self._frame_want = False, None
        self.drag, self.was_playing = None, False     # drag: "in" / "out" / "head"
        self.thumbs = {}
        self.last_clip = None

        self.minsize(760, 520)
        self.geometry(f"1040x{int(1000 / self.ratio) + 330}")
        self.build()
        self.bind_keys()
        self.protocol("WM_DELETE_WINDOW", self.close)
        try:
            self.attributes("-topmost", master.winfo_toplevel().attributes("-topmost"))
        except tk.TclError:
            pass
        self.focus_set()
        self.after(50, lambda: (self.refresh(), self.request_frame(self.pos)))

    # ======================================================================= layout
    def build(self):
        outer = tk.Frame(self, bg=BG, padx=16, pady=12)
        outer.pack(fill="both", expand=True)

        head = tk.Frame(outer, bg=BG)
        head.pack(fill="x")
        tk.Label(head, text=self.name, bg=BG, fg=TEXT, font=(TITLE_FONT, 15)).pack(side="left")
        g = [s[1] for s in self.samples]
        base = os.path.basename(self.rec["path"])[4:-4]
        day, clk = (base.split("_") + [""])[:2]
        sub = f"watched {day[8:10]}/{day[5:7]} {clk.replace('-', ':')[:5]}"
        if g:
            sub += f"   ·   replay {hms(min(g))} → {hms(max(g))}"
        try:
            sub += f"   ·   {os.path.getsize(self.rec['path']) / 1e6:.0f} MB"
        except OSError:
            pass
        tk.Label(head, text=sub, bg=BG, fg=MUTED, font=(FONT, 9)).pack(side="left", padx=(14, 0), pady=(5, 0))

        # bottom parts are packed first (side=bottom) so the video takes whatever room is left
        bottom = tk.Frame(outer, bg=BG)
        bottom.pack(side="bottom", fill="x", pady=(8, 0))
        self.status = tk.Label(bottom, text="", bg=BG, fg=MUTED, font=(FONT, 9), anchor="w")
        self.status.pack(side="left", fill="x", expand=True)
        small = dict(primary=False, small=True)
        self.open_btn = FlatButton(bottom, "📁 Show clip", self.show_clip, **small)

        card = tk.Frame(outer, bg=PANEL, padx=14, pady=12)
        card.pack(side="bottom", fill="x", pady=(10, 0))
        tk.Label(card, text="Clip", bg=PANEL, fg=TEXT, font=(TITLE_FONT, 11)).pack(side="left")
        self.in_entry = self.time_entry(card, "START", "in")
        self.out_entry = self.time_entry(card, "END", "out")
        self.len_lbl = tk.Label(card, text="", bg=PANEL, fg=MUTED, font=(FONT, 10), width=8, anchor="w")
        self.len_lbl.pack(side="left", padx=(12, 0))
        self.cut_btn = FlatButton(card, "✂  Make clip", self.make_clip, width=122)
        self.cut_btn.pack(side="right")
        self.size_var = tk.StringVar(value=list(clips.SIZES)[0])
        ttk.Combobox(card, textvariable=self.size_var, values=list(clips.SIZES), state="readonly", width=17,
                     style="Book.TCombobox", font=(FONT, 9)).pack(side="right", padx=(0, 10))
        self.loop_btn = FlatButton(card, "↻ Loop", self.toggle_loop, width=86, **small)
        self.loop_btn.pack(side="right", padx=(0, 10))
        FlatButton(card, "▶ Preview", self.preview_clip, **small).pack(side="right", padx=(0, 6))

        tr = tk.Frame(outer, bg=BG)
        tr.pack(side="bottom", fill="x", pady=(6, 0))
        FlatButton(tr, "⇤", self.go_start, **small).pack(side="left")
        FlatButton(tr, "−5s", lambda: self.jump(-5), **small).pack(side="left", padx=(4, 0))
        self.play_btn = FlatButton(tr, "▶  Play", self.toggle_play, small=True, width=92)
        self.play_btn.pack(side="left", padx=(4, 0))
        FlatButton(tr, "+5s", lambda: self.jump(5), **small).pack(side="left", padx=(4, 0))
        self.speed_btn = FlatButton(tr, "1x", self.cycle_speed, small=True, primary=False, width=50)
        self.speed_btn.pack(side="left", padx=(10, 0))
        self.time_lbl = tk.Label(tr, text="", bg=BG, fg=TEXT, font=(TITLE_FONT, 13))
        self.time_lbl.pack(side="left", padx=(16, 0))
        FlatButton(tr, "Full size", self.toggle_max, **small).pack(side="right")

        self.tl = tk.Canvas(outer, height=58, bg=BG, highlightthickness=0, cursor="hand2")
        self.tl.pack(side="bottom", fill="x")
        self.tl.bind("<Configure>", self.on_tl_resize)
        self.tl.bind("<ButtonPress-1>", self.tl_press)
        self.tl.bind("<B1-Motion>", self.tl_drag)
        self.tl.bind("<ButtonRelease-1>", self.tl_release)
        self.tl.bind("<Motion>", self.tl_hover)
        self.tl.bind("<Leave>", lambda e: self.hide_hover())
        self.tl.bind("<MouseWheel>", lambda e: self.jump(-5 if e.delta > 0 else 5))

        vf = tk.Frame(outer, bg="#000000")
        vf.pack(fill="both", expand=True, pady=(10, 8))
        self.screen = tk.Canvas(vf, bg="#000000", highlightthickness=0, cursor="hand2",
                                width=self.box[0], height=self.box[1])
        self.screen.pack(fill="both", expand=True)
        self.screen.bind("<Configure>", self.on_resize)
        self.screen.bind("<Button-1>", lambda e: self.toggle_play())
        self.screen.bind("<Double-Button-1>", lambda e: self.toggle_max())

        # hover preview (thumbnail above the timeline)
        self.tip = tk.Toplevel(self, bg=PANEL)
        self.tip.overrideredirect(True)
        self.tip.attributes("-topmost", True)
        self.tip.withdraw()
        self.tip_img = tk.Label(self.tip, bg="#000000", bd=0)
        self.tip_img.pack(padx=1, pady=(1, 0))
        self.tip_txt = tk.Label(self.tip, bg=PANEL, fg=GOLD, font=(FONT, 9, "bold"))
        self.tip_txt.pack(fill="x", padx=1, pady=(0, 1))
        self.hint()

    def time_entry(self, parent, label, which):
        tk.Label(parent, text=label, bg=PANEL, fg=MUTED, font=(FONT, 8, "bold")).pack(side="left", padx=(20, 6))
        var = tk.StringVar()
        e = entry(parent, var, size=13, width=8, center=True, accent=True)
        e.pack(side="left", ipady=4)
        e.var = var
        e.bind("<Return>", lambda ev: (self.entry_done(which), self.focus_set()))
        e.bind("<FocusOut>", lambda ev: self.entry_done(which))
        e.bind("<Escape>", lambda ev: (self.refresh(), self.focus_set()))
        e.bind("<FocusIn>", lambda ev: e.after(1, lambda: e.select_range(0, "end")))
        FlatButton(parent, "◆ here", lambda: self.set_mark(which, self.pos), primary=False, small=True).pack(
            side="left", padx=(4, 0))
        return e

    def hint(self):
        self.say("Type a start and end (e.g. 5:00 and 10:00) or drag the gold handles.   "
                 "Space play · ←/→ 5 s · I/O mark here · L loop · F full size · scroll the timeline to step.")

    def say(self, text, color=MUTED):
        self.status.config(text=text, fg=color)

    def bind_keys(self):
        def key(fn):
            def h(e):
                if isinstance(self.focus_get(), tk.Entry):
                    return None
                fn()
                return "break"
            return h
        self.bind("<space>", key(self.toggle_play))
        self.bind("<Left>", key(lambda: self.jump(-5)))
        self.bind("<Right>", key(lambda: self.jump(5)))
        self.bind("<Shift-Left>", key(lambda: self.jump(-30)))
        self.bind("<Shift-Right>", key(lambda: self.jump(30)))
        self.bind("<i>", key(lambda: self.set_mark("in", self.pos)))
        self.bind("<o>", key(lambda: self.set_mark("out", self.pos)))
        self.bind("<f>", key(self.toggle_max))
        self.bind("<l>", key(self.toggle_loop))
        self.bind("<Escape>", key(lambda: self.state("normal") if self.state() == "zoomed" else None))

    # ======================================================================= time mapping
    def g_at(self, v):
        return clips.replay_time_at(self.samples, v)[0] if v is not None else None

    def label_at(self, v):
        g = self.g_at(v)
        return hms(g) if g is not None else f"v{hms(v)}"

    # ======================================================================= timeline
    def x_of(self, v):
        return 10 + (self.tlw - 20) * (v / max(0.001, self.dur))

    def v_of(self, x):
        return max(0.0, min(self.dur, (x - 10) / max(1, self.tlw - 20) * self.dur))

    def on_tl_resize(self, e):
        self.tlw = e.width
        self.draw_timeline()

    def draw_timeline(self):
        c, w = self.tl, self.tlw
        c.delete("all")
        y0, y1 = 20, 32
        round_rect(c, 10, y0, w - 10, y1, 6, fill=TRACK, outline="")
        if self.mark_in is not None and self.mark_out is not None:
            xa, xb = self.x_of(self.mark_in), self.x_of(self.mark_out)
            round_rect(c, xa, y0 - 3, xb, y1 + 3, 5, fill=SELECT_FILL, outline=SELECT, width=2)
        n = max(2, int(w / 130))                                                          # replay-time ticks
        for i in range(n + 1):
            v = self.dur * i / n
            x = self.x_of(v)
            c.create_line(x, y1 + 4, x, y1 + 7, fill=FAINT)
            anchor = "w" if i == 0 else "e" if i == n else "center"
            c.create_text(x, y1 + 15, text=self.label_at(v), fill=FAINT, font=(FONT, 8), anchor=anchor)
        for v in (self.mark_in, self.mark_out):                                           # handles
            if v is None:
                continue
            x = self.x_of(v)
            round_rect(c, x - 4, y0 - 8, x + 4, y1 + 8, 3, fill=SELECT, outline="")
            c.create_line(x, y0 - 3, x, y1 + 3, fill="#8a6d2a")
        x = self.x_of(self.pos)                                                           # playhead
        c.create_line(x, 10, x, y1 + 4, fill="#ffffff", width=2)
        c.create_oval(x - 6, 2, x + 6, 14, fill="#ffffff", outline="")

    def hit(self, x):
        for which, v in (("in", self.mark_in), ("out", self.mark_out)):
            if v is not None and abs(self.x_of(v) - x) <= 8:
                return which
        return "head"

    def tl_press(self, e):
        self.focus_set()
        self.drag = self.hit(e.x)
        self.was_playing = self.playing
        if self.playing:
            self.stop_play()
        self.tl_drag(e)

    def tl_drag(self, e):
        v = self.v_of(e.x)
        if self.drag in ("in", "out"):
            self.set_mark(self.drag, v, seek=False)
            self.show_hover(e.x, v, thumb=False)
        else:
            self.pos = v
            self.refresh(light=True)
        self.request_frame(v)

    def tl_release(self, e):
        if self.drag in ("in", "out"):
            self.pos = self.mark_in if self.drag == "in" else self.mark_out
            self.request_frame(self.pos)
        self.drag = None
        self.refresh()
        if self.was_playing:
            self.start_play()

    def tl_hover(self, e):
        if self.drag:
            return
        self.tl.config(cursor="sb_h_double_arrow" if self.hit(e.x) != "head" else "hand2")
        self.show_hover(e.x, self.v_of(e.x))

    def show_hover(self, x, v, thumb=True):
        self.tip_txt.config(text=f" {self.label_at(v)} ")
        key = int(v / max(0.5, self.dur / 400))
        if thumb:
            if key in self.thumbs:
                self.tip_img.config(image=self.thumbs[key])
            else:
                if self._hover_job:
                    self.after_cancel(self._hover_job)
                self._hover_job = self.after(80, lambda: self.load_thumb(key, v))
        self.tip.update_idletasks()
        tw, th = self.tip.winfo_reqwidth(), self.tip.winfo_reqheight()
        self.tip.geometry(f"+{self.tl.winfo_rootx() + int(x) - tw // 2}+{self.tl.winfo_rooty() - th - 4}")
        self.tip.deiconify()

    def load_thumb(self, key, v):
        self._hover_job = None

        def work():
            img = grab_frame(self.rec["path"], v, 240)
            if img is not None:
                self.after(0, lambda: self._set_thumb(key, img))
        threading.Thread(target=work, daemon=True).start()

    def _set_thumb(self, key, img):
        if len(self.thumbs) > 300:
            self.thumbs.clear()
        self.thumbs[key] = ImageTk.PhotoImage(img)
        if self.tip.winfo_viewable():
            self.tip_img.config(image=self.thumbs[key])

    def hide_hover(self):
        if self._hover_job:
            self.after_cancel(self._hover_job)
            self._hover_job = None
        if not self.drag:
            self.tip.withdraw()

    # ======================================================================= video
    def fit(self):
        bw, bh = self.box
        w = min(bw, int(bh * self.ratio))
        h = int(w / self.ratio)
        return max(2, w // 2 * 2), max(2, h // 2 * 2)

    def on_resize(self, e):
        if (e.width, e.height) == self.box:
            return
        self.box = (e.width, e.height)
        if self._resize_job:
            self.after_cancel(self._resize_job)
        self._resize_job = self.after(180, self.apply_resize)

    def apply_resize(self):
        self._resize_job = None
        if self.playing:
            stop = self.stop_at
            self.start_play()
            self.stop_at = stop
        else:
            self.request_frame(self.pos)

    def put_image(self, img):
        c = self.screen
        if self.photo is not None and self.photo_size == img.size:
            self.photo.paste(img)
        else:
            self.photo, self.photo_size = ImageTk.PhotoImage(img), img.size
            c.delete("img")
            c.create_image(0, 0, image=self.photo, tags="img")
        c.coords("img", c.winfo_width() // 2, c.winfo_height() // 2)
        c.tag_raise("overlay")

    def request_frame(self, v):
        """Show the frame at v. One grab at a time; the latest wish wins, so scrubbing stays smooth."""
        self._frame_want = v
        if self._frame_busy:
            return
        self._frame_busy = True
        w = self.fit()[0]

        def work():
            img = grab_frame(self.rec["path"], v, w)
            self.after(0, lambda: self._frame_done(v, img))
        threading.Thread(target=work, daemon=True).start()

    def _frame_done(self, v, img):
        self._frame_busy = False
        if self.playing:
            return
        if img is not None:
            self.put_image(img)
            self.overlay()
        if self._frame_want is not None and abs(self._frame_want - v) > 0.05:
            self.request_frame(self._frame_want)

    def overlay(self):
        """Big play symbol in the middle while paused."""
        c = self.screen
        c.delete("overlay")
        if self.playing:
            return
        cx, cy = c.winfo_width() // 2, c.winfo_height() // 2
        c.create_oval(cx - 32, cy - 32, cx + 32, cy + 32, fill="#000000", outline="", stipple="gray50",
                      tags="overlay")
        c.create_polygon(cx - 10, cy - 16, cx - 10, cy + 16, cx + 17, cy, fill="#ffffff", tags="overlay")

    # ======================================================================= playback
    def toggle_play(self):
        if self.playing:
            self.stop_play()
            self.overlay()
        else:
            self.stop_at = None
            self.start_play()

    def start_play(self):
        """Decode from self.pos with ffmpeg and show frames on a wall clock (drops frames if behind)."""
        if self.pos >= self.dur - 0.1:
            self.pos = 0.0
        self.stop_play()
        self.playing = True
        gen = self.play_gen
        self.play_btn.set_text("⏸  Pause")
        self.screen.delete("overlay")
        w, h = self.fit()
        cmd = [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-ss", f"{self.pos:.2f}", "-i", self.rec["path"],
               "-vf", f"fps={FPS},scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                creationflags=CREATE_NO_WINDOW)
        self.play_proc = proc
        frames, size, done = [], w * h * 3, [False]
        lock = threading.Lock()

        def reader():
            while gen == self.play_gen:
                buf = proc.stdout.read(size)
                if not buf or len(buf) < size:
                    break
                img = Image.frombytes("RGB", (w, h), buf)
                with lock:
                    frames.append(img)
                while gen == self.play_gen and len(frames) > 8:
                    time.sleep(0.004)
            done[0] = True
        threading.Thread(target=reader, daemon=True).start()

        start_pos = self.pos
        clock = {"t0": None, "shown": 0}

        def tick():
            if gen != self.play_gen:
                return
            now = time.perf_counter()
            if clock["t0"] is None:
                if not frames:
                    if done[0]:
                        return self.finish_play()
                    return self.after(5, tick)
                clock["t0"] = now
            due = int((now - clock["t0"]) * FPS * self.speed) + 1
            img = None
            with lock:
                while frames and clock["shown"] < due:
                    img = frames.pop(0)
                    clock["shown"] += 1
            if img is not None:
                self.put_image(img)
                self.pos = min(self.dur, start_pos + clock["shown"] / FPS)
                self.refresh(light=True)
                if self.stop_at is not None and self.pos >= self.stop_at:
                    if self.loop and self.mark_in is not None:
                        stop = self.stop_at
                        self.pos = self.mark_in
                        self.start_play()
                        self.stop_at = stop
                        return
                    self.stop_at = None
                    return self.finish_play()
            elif done[0] and not frames:
                return self.finish_play()
            self.after(max(1, int(500 / (FPS * self.speed))), tick)
        tick()

    def finish_play(self):
        self.stop_play()
        self.refresh()
        self.overlay()

    def stop_play(self):
        self.play_gen += 1
        self.playing = False
        self.play_btn.set_text("▶  Play")
        p, self.play_proc = self.play_proc, None
        if p:
            try:
                p.kill()
            except Exception:
                pass

    def seek(self, v):
        was, stop = self.playing, self.stop_at
        self.stop_play()
        self.pos = max(0.0, min(self.dur - 0.05, v))
        self.refresh()
        if was:
            self.start_play()
            self.stop_at = stop
        else:
            self.request_frame(self.pos)

    def jump(self, d):
        self.seek(self.pos + d)

    def go_start(self):
        self.seek(self.mark_in if self.mark_in is not None and self.pos > self.mark_in + 0.5 else 0.0)

    def cycle_speed(self):
        i = SPEEDS.index(self.speed) if self.speed in SPEEDS else 1
        self.speed = SPEEDS[(i + 1) % len(SPEEDS)]
        self.speed_btn.set_text(f"{self.speed:g}x")
        if self.playing:
            self.seek(self.pos)

    def toggle_loop(self):
        self.loop = not self.loop
        self.loop_btn.set_text("↻ Loop on" if self.loop else "↻ Loop")
        if self.loop and self.mark_in is not None and self.mark_out is not None:
            self.preview_clip()

    def preview_clip(self):
        if self.mark_in is None or self.mark_out is None:
            return self.say("Set a start and an end first.", GOLD)
        self.stop_play()
        self.pos = self.mark_in
        self.start_play()
        self.stop_at = self.mark_out

    def toggle_max(self):
        self.state("normal" if self.state() == "zoomed" else "zoomed")

    # ======================================================================= marks
    def entry_done(self, which):
        e = self.in_entry if which == "in" else self.out_entry
        text = e.var.get().strip()
        current = self.mark_in if which == "in" else self.mark_out
        if not text:
            if current is not None:
                self.set_mark(which, None, seek=False)
            return
        if current is not None and text == self.label_at(current):
            return
        g = clips.parse_time(text)
        if g is None:
            self.say(f"“{text}” isn't a time. Write it like 5:00, 1:02:30 or just 5 (minutes).", RED_TEXT)
            return self.refresh()
        v = clips.video_at(self.samples, g)
        if v is None:
            gs = [s[1] for s in self.samples]
            have = f" It has {hms(min(gs))} → {hms(max(gs))}." if gs else ""
            self.say(f"{hms(g)} isn't in this recording.{have}", RED_TEXT)
            return self.refresh()
        self.set_mark(which, v)

    def set_mark(self, which, v, seek=True):
        if which == "in":
            self.mark_in = v
            if v is not None and self.mark_out is not None and self.mark_out <= v:
                self.mark_out = None
        else:
            self.mark_out = v
            if v is not None and self.mark_in is not None and self.mark_in >= v:
                self.mark_in = None
        if v is not None and seek:
            self.seek(v)
        self.refresh()

    def refresh(self, light=False):
        g = self.g_at(self.pos)
        self.time_lbl.config(text=hms(g) if g is not None else "--:--")
        self.draw_timeline()
        if light:
            return
        for e, v in ((self.in_entry, self.mark_in), (self.out_entry, self.mark_out)):
            if self.focus_get() is not e:
                e.var.set(self.label_at(v) if v is not None else "")
        if self.mark_in is not None and self.mark_out is not None:
            secs = self.mark_out - self.mark_in
            self.len_lbl.config(text=f"{secs:.0f} s" if secs < 120 else f"{secs / 60:.1f} min", fg=TEXT)
        else:
            self.len_lbl.config(text="")

    # ======================================================================= export
    def make_clip(self):
        for which in ("in", "out"):
            self.entry_done(which)
        if self.mark_in is None or self.mark_out is None:
            return self.say("Set a start and an end first.", GOLD)
        v0, v1 = self.mark_in, self.mark_out
        g0, g1 = self.g_at(v0), self.g_at(v1)
        tag = f"{hms(g0)}-{hms(g1)}".replace(":", ".") if g0 is not None and g1 is not None else f"v{int(v0)}-{int(v1)}"
        safe = "".join(ch for ch in self.name if ch not in '\\/:*?"<>|')[:60]
        name = f"{safe} {tag} {time.strftime('%H%M%S')}"
        size = clips.SIZES[self.size_var.get()]
        self.cut_btn.set_enabled(False)
        self.cut_btn.set_text("Working…")
        self.say(f"Making the clip {self.label_at(v0)} → {self.label_at(v1)}…", TEXT)

        def work():
            try:
                out = clips.export_video(self.rec["path"], v0, v1, size, name)
                clips.copy_file_to_clipboard(out)
                mb = os.path.getsize(out) / 1e6
                self.last_clip = out
                msg = f"✔ Clip ready ({mb:.1f} MB) and copied. Paste it in Discord with Ctrl+V."
                self.after(0, lambda: (self.say(msg, GOLD), self.open_btn.pack(side="right")))
                if self.on_saved:
                    self.after(0, lambda: self.on_saved(out))
            except Exception as ex:
                err = str(ex)
                self.after(0, lambda: self.say(err, RED_TEXT))
            finally:
                self.after(0, lambda: (self.cut_btn.set_enabled(True), self.cut_btn.set_text("✂  Make clip")))
        threading.Thread(target=work, daemon=True).start()

    def show_clip(self):
        if self.last_clip and os.path.exists(self.last_clip):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(self.last_clip)])

    def close(self):
        self.stop_play()
        try:
            self.tip.destroy()
        except tk.TclError:
            pass
        self.destroy()
