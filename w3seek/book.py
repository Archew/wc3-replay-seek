"""The book's second page: the replay register and the clip maker."""
import os
import subprocess
import time
import threading
import tkinter as tk
from tkinter import ttk

from . import clips, replays
from .ui import (BG, FAINT, FIELD, FONT, GOLD, MUTED, PANEL, PINK, PINK_SOFT, STONE_HI,
                 TEXT, TITLE_FONT, FlatButton, RowList, entry, framed)

PAGE_W = 430


def fmt_hms(sec):
    return "%d:%02d:%02d" % (sec // 3600, sec // 60 % 60, sec % 60)


def style_tree(root):
    st = ttk.Style(root)
    st.theme_use("clam")
    st.configure("Book.Treeview", background=FIELD, fieldbackground=FIELD, foreground=TEXT,
                 rowheight=24, borderwidth=0, font=(FONT, 9))
    st.map("Book.Treeview", background=[("selected", PINK_SOFT)], foreground=[("selected", PINK)])
    st.configure("Book.Treeview.Heading", background=PANEL, foreground=MUTED, borderwidth=0,
                 font=(FONT, 8, "bold"), relief="flat")
    st.map("Book.Treeview.Heading", background=[("active", PANEL)])
    st.configure("Book.Vertical.TScrollbar", background=PANEL, troughcolor=FIELD, borderwidth=0,
                 arrowcolor=MUTED, gripcount=0)
    st.configure("Book.TCombobox", fieldbackground=FIELD, background=FIELD, foreground=TEXT,
                 arrowcolor=MUTED, borderwidth=0, bordercolor=FIELD, lightcolor=FIELD, darkcolor=FIELD,
                 padding=(8, 4), relief="flat")
    st.map("Book.TCombobox", background=[("active", STONE_HI)], bordercolor=[("focus", FIELD)],
           lightcolor=[("focus", FIELD)], darkcolor=[("focus", FIELD)])
    st.map("Book.TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", TEXT)])
    root.option_add("*TCombobox*Listbox.background", FIELD)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", PINK_SOFT)
    root.option_add("*TCombobox*Listbox.selectForeground", PINK)


class Tabs(tk.Frame):
    def __init__(self, master, names, on_change):
        super().__init__(master, bg=BG)
        self.labels = {}
        for n in names:
            box = tk.Frame(self, bg=BG)
            box.pack(side="left", padx=(0, 18))
            l = tk.Label(box, text=n, bg=BG, fg=MUTED, font=(TITLE_FONT, 12), cursor="hand2")
            l.pack()
            l.line = tk.Frame(box, bg=BG, height=2)
            l.line.pack(fill="x", pady=(2, 0))
            l.bind("<Button-1>", lambda e, n=n: on_change(n))
            self.labels[n] = l

    def select(self, name):
        for n, l in self.labels.items():
            on = n == name
            l.config(fg=TEXT if on else MUTED)
            l.line.config(bg=GOLD if on else BG)


class BookPage(tk.Frame):
    def __init__(self, master, app):
        super().__init__(master, bg=BG, padx=14, pady=14, width=PAGE_W)
        self.app = app
        style_tree(self.winfo_toplevel())
        # spine between the two pages
        tk.Frame(master, bg=PANEL, width=1).pack(side="left", fill="y", pady=14)
        self.tabs = Tabs(self, ["Replays", "Clips"], self.show)
        self.tabs.pack(anchor="w")
        self.pages = {"Replays": self.build_replays(), "Clips": self.build_clips()}
        self.show("Replays")

    def show(self, name):
        self.tabs.select(name)
        for n, f in self.pages.items():
            f.pack_forget()
        self.pages[name].pack(fill="both", expand=True, pady=(10, 0))
        if name == "Replays":
            self.refresh_replays()
        else:
            self.refresh_recordings()
            self.refresh_clips()

    # -- replays ------------------------------------------------------------
    def build_replays(self):
        f = tk.Frame(self, bg=BG)
        top = tk.Frame(f, bg=BG)
        top.pack(fill="x")
        tk.Label(top, text="Search", bg=BG, fg=MUTED, font=(FONT, 9)).pack(side="left", padx=(0, 6))
        self.search = tk.StringVar()
        e = entry(top, self.search)
        e.pack(side="left", fill="x", expand=True, ipady=5)
        self.search.trace_add("write", lambda *a: self.fill_replays())
        FlatButton(top, "↻", self.refresh_replays, primary=False, small=True).pack(side="left", padx=(6, 0))

        self.list = RowList(f, [("WHEN", 92), ("MAP / REPLAY", None), ("LENGTH", 62)], height=320,
                            on_select=lambda it: self.show_details(), on_open=lambda it: self.open_selected(),
                            on_folder=lambda r: self.toggle_auto())
        self.list.pack(fill="both", expand=True, pady=(8, 0))

        self.details = tk.Label(framed(f), text="Click a replay to see who played.", bg=PANEL, fg=MUTED,
                                font=(FONT, 9), justify="left", anchor="nw", wraplength=PAGE_W - 40,
                                padx=10, pady=8, height=4)
        self.details.master.pack(fill="x", pady=(8, 0))
        self.details.pack(fill="x")
        btns = tk.Frame(f, bg=BG)
        btns.pack(fill="x", pady=(8, 0))
        FlatButton(btns, "▶ Open in Warcraft III", self.open_selected).pack(side="left")
        FlatButton(btns, "Show file", self.show_file, primary=False).pack(side="left", padx=(8, 0))
        self.items, self.auto_open = [], False
        return f

    def refresh_replays(self):
        def work():
            items = replays.scan()
            self.app.call(lambda: (setattr(self, "items", items), self.fill_replays()))
        threading.Thread(target=work, daemon=True).start()

    def toggle_auto(self):
        self.auto_open = not self.auto_open
        self.fill_replays()

    def fill_replays(self):
        q = self.search.get().strip().lower()
        own, auto = [], []
        for it in self.items:                       # already newest first
            text = " ".join([it["name"], it["map"], it["game"], " ".join(it["players"])]).lower()
            if q and q not in text:
                continue
            (auto if it["folder"].lower().startswith("autosaved") else own).append(it)

        def row(it, sub="", indent=False):
            label = it["map"] or it["name"]
            if it["name"] and not it["name"].startswith("Replay_") and it["name"] != "LastReplay":
                label = f"{it['name']}  ·  {it['map']}" if it["map"] else it["name"]
            if sub:
                label = f"{label}  ({sub})"
            return {"cells": [replays.short_date(it["mtime"]), label, replays.short_time(it["length"])],
                    "data": it, "indent": indent}

        rows = [row(it) for it in own]
        if auto:
            show = self.auto_open or bool(q)
            rows.append({"cells": ["", f"{'▾' if show else '▸'}  📁 Autosaved   ({len(auto)})", ""],
                         "folder": True, "data": None})
            if show:
                for it in auto:
                    sub = it["folder"].split("/")[-1].strip() if "/" in it["folder"] else ""
                    rows.append(row(it, sub, indent=True))
        self.list.set_rows(rows, keep=self.list.selected_data())

    def selected(self):
        return self.list.selected_data()

    def show_details(self):
        it = self.selected()
        if not it:
            return
        players = [p for p in it["players"] if p.isprintable() and "\ufffd" not in p]
        self.details.config(fg=TEXT, text=(
            f"{it['name']}.w3g   {('(' + it['folder'] + ')') if it['folder'] else ''}\n"
            f"Game: {it['game'] or '?'}    Length: {replays.short_time(it['length'])}\n"
            f"Players: {', '.join(players) or '?'}"))

    def open_selected(self):
        it = self.selected()
        if not it:
            return self.app.post("status", "Pick a replay in the list first.", PINK)
        self.app.open_replay(it["path"])

    def show_file(self):
        it = self.selected()
        if it:
            subprocess.Popen(["explorer", "/select,", it["path"]])

    # -- clips --------------------------------------------------------------
    def build_clips(self):
        f = tk.Frame(self, bg=BG)

        # -- recordings: what you watched
        top = tk.Frame(f, bg=BG)
        top.pack(fill="x")
        tk.Label(top, text="Recordings", bg=BG, fg=TEXT, font=(TITLE_FONT, 10)).pack(side="left")
        tk.Label(top, text="what you watched · last 5 kept", bg=BG, fg=FAINT, font=(FONT, 8)).pack(
            side="left", padx=(8, 0))
        FlatButton(top, "↻", self.refresh_recordings, primary=False, small=True).pack(side="right")
        self.rec_list = RowList(f, [("WATCHED", 92), ("REPLAY", None), ("LENGTH", 62)], height=144,
                                on_select=lambda r: self.show_rec_info(), on_open=lambda r: self.open_editor())
        self.rec_list.pack(fill="x", pady=(6, 0))
        rb = tk.Frame(f, bg=BG)
        rb.pack(fill="x", pady=(6, 0))
        FlatButton(rb, "✂ Cut a clip", self.open_editor, small=True).pack(side="left")
        self.rec_info = tk.Label(rb, text="", bg=BG, fg=FAINT, font=(FONT, 8), anchor="w")
        self.rec_info.pack(side="left", padx=(10, 0))
        FlatButton(rb, "Delete", self.delete_rec, primary=False, small=True).pack(side="right")

        # -- your clips: what you cut
        top2 = tk.Frame(f, bg=BG)
        top2.pack(fill="x", pady=(16, 0))
        tk.Label(top2, text="Your clips", bg=BG, fg=TEXT, font=(TITLE_FONT, 10)).pack(side="left")
        tk.Label(top2, text="drag one straight into Discord", bg=BG, fg=FAINT, font=(FONT, 8)).pack(
            side="left", padx=(8, 0))
        FlatButton(top2, "Open folder", lambda: os.startfile(clips.clips_dir()), primary=False, small=True).pack(
            side="right")
        self.clip_list = RowList(f, [("MADE", 92), ("CLIP", None), ("SIZE", 62)], height=144,
                                 on_open=lambda c: os.startfile(c["path"]))
        self.clip_list.pack(fill="both", expand=True, pady=(6, 0))
        self.enable_clip_drag()
        cb = tk.Frame(f, bg=BG)
        cb.pack(fill="x", pady=(6, 0))
        FlatButton(cb, "Copy", self.copy_clip, small=True).pack(side="left")
        FlatButton(cb, "▶ Play", self.play_clip, primary=False, small=True).pack(side="left", padx=(6, 0))
        FlatButton(cb, "Show in folder", self.show_clip, primary=False, small=True).pack(side="left", padx=(6, 0))
        FlatButton(cb, "Delete", self.delete_clip, primary=False, small=True).pack(side="right")

        self.clip_status = tk.Label(f, text="Replays are recorded by themselves while they play. "
                                            "Pick one above and press ✂ Cut a clip.", bg=BG, fg=MUTED,
                                    font=(FONT, 9), justify="left", anchor="w", wraplength=PAGE_W - 30)
        self.clip_status.pack(fill="x", pady=(10, 0))
        self.last_clip = None
        self.recs = []
        return f

    # -- your clips -----------------------------------------------------------
    def refresh_clips(self, select=None):
        rows, keep = [], None
        prev = self.clip_list.selected_data()
        want = select or (prev["path"] if prev else None)
        for c in clips.list_clips():
            when = time.strftime("%d/%m %H:%M", time.localtime(c["mtime"]))
            size = f"{c['size'] / 1e6:.1f} MB"
            rows.append({"cells": [when, c["name"], size], "data": c})
            if want and os.path.normcase(c["path"]) == os.path.normcase(want):
                keep = c
        self.clip_list.set_rows(rows, keep=keep)
        if not rows:
            self.clip_list.canvas.delete("empty")
            self.clip_list.canvas.create_text(14, 20, text="No clips yet.", anchor="w", fill=FAINT,
                                              font=(FONT, 9), tags="empty")

    def clip_saved(self, path):
        """Called by the clip editor when a clip is done."""
        self.last_clip = path
        self.show("Clips")
        self.refresh_clips(select=path)
        self.set_clip_status(f"New clip saved: {os.path.basename(path)}. It's copied too, so Ctrl+V works.", GOLD)

    def current_clip(self):
        c = self.clip_list.selected_data()
        if not c:
            self.set_clip_status("Click a clip first.", PINK)
        return c

    def copy_clip(self):
        c = self.current_clip()
        if c:
            clips.copy_file_to_clipboard(c["path"])
            self.set_clip_status(f"Copied {c['name']}. Paste it in Discord with Ctrl+V.", GOLD)

    def play_clip(self):
        c = self.current_clip()
        if c:
            os.startfile(c["path"])

    def show_clip(self):
        c = self.current_clip()
        if c:
            subprocess.Popen(["explorer", "/select,", os.path.normpath(c["path"])])

    def delete_clip(self):
        c = self.current_clip()
        if not c:
            return
        if getattr(self, "_confirm_clip_del", None) != c["path"]:
            self._confirm_clip_del = c["path"]
            return self.set_clip_status("Click Delete again to delete this clip for good.", PINK)
        self._confirm_clip_del = None
        try:
            os.remove(c["path"])
            self.set_clip_status("Clip deleted.")
        except OSError as ex:
            self.set_clip_status(f"Couldn't delete it: {ex}", PINK)
        self.refresh_clips()

    def enable_clip_drag(self):
        """Let clips be dragged out of the list like files (into Discord, a folder, a chat...)."""
        try:
            from tkinterdnd2 import COPY, DND_FILES
        except Exception:
            return
        c = self.clip_list.canvas

        def start(e):
            i = self.clip_list._index_at(e.y_root - c.winfo_rooty())
            if i is None:
                return None
            path = self.clip_list.rows[i]["data"]["path"]
            return (COPY, DND_FILES, "{%s}" % path)
        try:
            c.drag_source_register(1, DND_FILES)
            c.dnd_bind("<<DragInitCmd>>", start)
        except Exception:
            pass

    def refresh_recordings(self):
        self.recs = clips.recordings()
        rows, keep = [], None
        prev = self.rec_list.selected_data()
        for r in self.recs:
            name = os.path.basename(r["path"])[4:-4]
            day, clock = (name.split("_") + [""])[:2]
            when = f"{day[8:10]}/{day[5:7]} {clock.replace('-', ':')[:5]}"
            secs = int(r["samples"][-1][0]) if r["samples"] else int(clips.duration(r["path"]) or 0)
            covers = f"{secs // 3600}:{secs // 60 % 60:02d}:{secs % 60:02d}" if secs >= 3600 else f"{secs // 60}:{secs % 60:02d}"
            live = self.app.recorder.active and self.app.recorder.path == r["path"]
            who = (r.get("replay") or "Replay") + ("   ● recording" if live else "")
            rows.append({"cells": [when, who, covers], "data": r})
            if prev and prev["path"] == r["path"]:
                keep = r
        self.rec_list.set_rows(rows, keep=keep)
        if keep is None and rows:
            self.rec_list.sel = 0
            self.rec_list.redraw()
        self.show_rec_info()

    def current_rec(self):
        return self.rec_list.selected_data()

    def show_rec_info(self):
        r = self.current_rec()
        if not r:
            return self.rec_info.config(text="No recordings yet." if not self.recs else "")
        try:
            size = os.path.getsize(r["path"]) / 1e6
        except OSError:
            size = 0
        self.rec_info.config(text=f"{size:.0f} MB")

    def set_clip_status(self, text, color=TEXT):
        self.clip_status.config(text=text, fg=color)

    def open_editor(self):
        rec = self.current_rec()
        if not rec:
            return self.set_clip_status("No recording yet. Recordings start by themselves while a replay plays.", PINK)
        if self.app.recorder.active and self.app.recorder.path == rec["path"]:
            return self.set_clip_status("That one is still recording. Leave the replay (or click ● REC) first.", PINK)
        from .editor import Editor
        Editor(self.winfo_toplevel(), rec, on_saved=self.clip_saved)

    def delete_rec(self):
        rec = self.current_rec()
        if not rec:
            return
        if self.app.recorder.active and self.app.recorder.path == rec["path"]:
            return self.set_clip_status("That one is still recording.", PINK)
        if getattr(self, "_confirm_del", None) != rec["path"]:
            self._confirm_del = rec["path"]
            return self.set_clip_status("Click Delete again to delete this recording for good.", PINK)
        self._confirm_del = None
        clips.delete_recording(rec)
        self.set_clip_status("Recording deleted.")
        self.refresh_recordings()
