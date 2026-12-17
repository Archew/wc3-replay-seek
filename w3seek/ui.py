"""Shared look: calm dark greys with one warm gold accent. Flat surfaces, rounded buttons, few borders."""
import os
import sys
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

# palette
BG = "#141518"          # window background
PANEL = "#1c1d21"       # cards (set apart by tone, not by borders)
FIELD = "#25272c"       # inputs
ROW_ALT = "#1f2024"
HOVER = "#2a2c32"
BORDER = "#2c2e34"      # only where a line really helps (barely visible)
GOLD = "#e0b45a"        # the accent
GOLD_DIM = "#b08d4a"
TEXT = "#e7e5e0"
MUTED = "#8b8e96"
FAINT = "#5c5f67"
RED = GOLD              # primary button fill (kept the old name)
RED_HI = "#ebc274"
STONE = "#2a2c32"       # secondary button
STONE_HI = "#33363d"
SEL = "#2d2718"         # selected row / soft accent background
GREEN = "#7fbf7a"
DANGER = "#e0705f"

# older names used around the code base
PINK, PINK_DARK, PINK_SOFT = GOLD, GOLD_DIM, SEL

FONT = "Segoe UI"
TITLE_FONT = "Segoe UI Semibold"


def resource(*parts):
    base = getattr(sys, "_MEIPASS", os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    return os.path.join(base, *parts)


def framed(master, **kw):
    """A card: a slightly lighter surface, no border."""
    kw.setdefault("bg", PANEL)
    return tk.Frame(master, highlightthickness=0, **kw)


def _shade(hex_color, f):
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    clamp = lambda v: max(0, min(255, int(v)))
    return "#%02x%02x%02x" % (clamp(r * f), clamp(g * f), clamp(b * f))


def round_rect(c, x0, y0, x1, y1, r, **kw):
    r = max(0, min(r, (x1 - x0) / 2, (y1 - y0) / 2))
    pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1, x0 + r, y1,
           x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
    return c.create_polygon(pts, smooth=True, **kw)


class Button(tk.Canvas):
    """Flat rounded button. primary = gold fill with dark text; secondary = quiet grey."""

    def __init__(self, master, text, command, primary=True, small=False, width=None):
        self.text, self.command, self.primary, self.enabled = text, command, primary, True
        self.font = tkfont.Font(family=FONT, size=9 if small else 10, weight="bold")
        pad_x, pad_y = (11, 5) if small else (16, 8)
        w = width or self.font.measure(text) + pad_x * 2
        h = self.font.metrics("linespace") + pad_y * 2
        try:
            bg = master.cget("bg")
        except tk.TclError:
            bg = BG
        super().__init__(master, width=w, height=h, bg=bg, highlightthickness=0, bd=0, cursor="hand2")
        self.w, self.h = w, h
        self.hover = self.pressed = False
        self.bind("<Enter>", lambda e: self._set(hover=True))
        self.bind("<Leave>", lambda e: self._set(hover=False, pressed=False))
        self.bind("<ButtonPress-1>", lambda e: self._set(pressed=True))
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Configure>", lambda e: self._resize(e.width))
        self._draw()

    def _resize(self, w):
        if w != self.w and w > 10:
            self.w = w
            self._draw()

    def _release(self, e):
        was = self.pressed
        self._set(pressed=False)
        if was and self.enabled and 0 <= e.x <= self.w and 0 <= e.y <= self.h:
            self.command()

    def _set(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)
        self._draw()

    def _draw(self):
        self.delete("all")
        w, h = self.w, self.h
        if not self.enabled:
            face, fg = ("#3a3426" if self.primary else "#202226"), FAINT
        elif self.primary:
            face, fg = (RED_HI if self.hover else GOLD), "#1a1408"
        else:
            face, fg = (STONE_HI if self.hover else STONE), TEXT
        if self.pressed and self.enabled:
            face = _shade(face, 0.82)
        round_rect(self, 0, 0, w - 1, h - 1, 7, fill=face, outline="")
        off = 1 if self.pressed and self.enabled else 0
        self.create_text(w // 2, h // 2 + off, text=self.text, font=self.font, fill=fg)
        self.config(cursor="hand2" if self.enabled else "arrow")

    def set_enabled(self, on):
        self.enabled = on
        self._draw()

    def set_text(self, text):
        self.text = text
        self._draw()


FlatButton = BevelButton = Button   # old names


def entry(master, var, size=10, width=None, center=False, accent=False):
    """Flat input: tinted surface, a thin accent line only while focused."""
    e = tk.Entry(master, textvariable=var, bg=FIELD, fg=GOLD if accent else TEXT, insertbackground=GOLD,
                 relief="flat", bd=0, font=(FONT, size, "bold") if accent else (FONT, size),
                 highlightthickness=1, highlightbackground=FIELD, highlightcolor=GOLD_DIM,
                 disabledbackground=FIELD, justify="center" if center else "left")
    if width:
        e.config(width=width)
    return e


class TimeField(tk.Frame):
    def __init__(self, master, label, maxval, size=22):
        super().__init__(master, bg=master.cget("bg"))
        self.maxval = maxval
        self.var = tk.StringVar(value="")
        self.entry = entry(self, self.var, size=size, width=3, center=True, accent=True)
        self.entry.pack(ipady=4)
        tk.Label(self, text=label, bg=master.cget("bg"), fg=MUTED, font=(FONT, 8)).pack(pady=(3, 0))
        self.entry.bind("<FocusIn>", lambda e: self.entry.select_range(0, "end"))
        self.entry.bind("<Up>", lambda e: self.bump(1))
        self.entry.bind("<Down>", lambda e: self.bump(-1))
        self.entry.bind("<MouseWheel>", lambda e: self.bump(1 if e.delta > 0 else -1))

    def value(self):
        s = self.var.get().strip()
        if s == "":
            return 0
        if not s.isdigit():
            raise ValueError
        return int(s)

    def bump(self, d):
        try:
            v = self.value()
        except ValueError:
            v = 0
        self.var.set(str(max(0, min(self.maxval, v + d))))
        return "break"


def slim_scrollbar_style(widget):
    st = ttk.Style(widget)
    try:
        st.theme_use("clam")
    except tk.TclError:
        pass
    st.layout("Slim.Vertical.TScrollbar",
              [("Vertical.Scrollbar.trough", {"children": [("Vertical.Scrollbar.thumb", {"expand": 1, "sticky": "nswe"})],
                                               "sticky": "ns"})])
    st.configure("Slim.Vertical.TScrollbar", troughcolor=BG, background="#3a3d44", bordercolor=BG,
                 lightcolor="#3a3d44", darkcolor="#3a3d44", relief="flat", borderwidth=0, arrowsize=8)
    st.map("Slim.Vertical.TScrollbar", background=[("active", "#4a4e57")])
    return "Slim.Vertical.TScrollbar"


class RowList(tk.Frame):
    """Scrollable flat list drawn on one canvas. Rows light up on hover; the selected row gets a soft
    gold tint and an accent bar on the left. rows: list of dicts {'cells': [...], 'data': any,
    'folder': bool, 'indent': bool}."""

    ROW_H, GAP = 34, 2

    def __init__(self, master, columns, height=300, on_select=None, on_open=None, on_folder=None):
        super().__init__(master, bg=BG)
        self.columns = columns          # [(title, width_px or None = stretch)]
        self.on_select, self.on_open, self.on_folder = on_select, on_open, on_folder
        self.font = tkfont.Font(family=FONT, size=9)
        self.bold = tkfont.Font(family=FONT, size=9, weight="bold")
        self.head = tk.Frame(self, bg=BG, height=20)
        self.head.pack(fill="x")
        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(body, bg=BG, highlightthickness=0, height=height)
        self.sb = ttk.Scrollbar(body, orient="vertical", command=self.canvas.yview,
                                style=slim_scrollbar_style(self))
        self.canvas.configure(yscrollcommand=self.sb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.sb.pack(side="left", fill="y", padx=(4, 0))
        self.canvas.bind("<Configure>", lambda e: self.redraw())
        self.canvas.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(int(-e.delta / 40), "units"))
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self.canvas.bind("<Double-1>", self._double)
        self.canvas.bind("<Motion>", self._motion)
        self.canvas.bind("<Leave>", lambda e: self._hover(None))
        self.rows, self.sel, self.hov, self.down = [], None, None, None
        self._head_w = None

    # geometry -----------------------------------------------------------------
    def _col_x(self, w):
        fixed = sum(c[1] for c in self.columns if c[1])
        stretch = max(60, w - 24 - fixed)
        xs, x = [], 14
        for _, cw in self.columns:
            cw = cw or stretch
            xs.append((x, x + cw - 10))
            x += cw
        return xs

    def _draw_head(self, w):
        for c in self.head.winfo_children():
            c.destroy()
        for (title, _), (x0, x1) in zip(self.columns, self._col_x(w)):
            tk.Label(self.head, text=title, bg=BG, fg=FAINT, font=(FONT, 8, "bold")).place(x=x0, y=1)

    def _index_at(self, y):
        y = self.canvas.canvasy(y)
        i = int(y // (self.ROW_H + self.GAP))
        inside = 0 <= y - i * (self.ROW_H + self.GAP) <= self.ROW_H
        return i if inside and 0 <= i < len(self.rows) else None

    def _fit(self, text, width, font):
        if font.measure(text) <= width:
            return text
        while text and font.measure(text + "…") > width:
            text = text[:-1]
        return text + "…"

    # drawing ----------------------------------------------------------------
    def redraw(self):
        c = self.canvas
        w = max(200, c.winfo_width())
        if self._head_w != w:
            self._draw_head(w)
            self._head_w = w
        c.delete("all")
        for i in range(len(self.rows)):
            self._draw_row(i, w)
        total = len(self.rows) * (self.ROW_H + self.GAP)
        c.configure(scrollregion=(0, 0, w, max(total, 1)))

    def _draw_row(self, i, w=None):
        c = self.canvas
        w = w or max(200, c.winfo_width())
        tag = f"row{i}"
        c.delete(tag)
        r = self.rows[i]
        y0 = i * (self.ROW_H + self.GAP)
        y1 = y0 + self.ROW_H
        x0, x1 = (12 if r.get("indent") else 0), w - 1
        selected = i == self.sel
        pressed = i == self.down
        hover = i == self.hov
        if selected:
            face = _shade(SEL, 1.15) if hover else SEL
        elif pressed:
            face = "#2f3137"
        elif hover:
            face = HOVER
        else:
            face = PANEL if not r.get("folder") else "#1a1b1e"
        round_rect(c, x0, y0, x1, y1, 6, fill=face, outline="", tags=tag)
        if selected:
            round_rect(c, x0, y0 + 6, x0 + 3, y1 - 6, 1, fill=GOLD, outline="", tags=tag)
        cols = self._col_x(w)
        for k, ((cx0, cx1), text) in enumerate(zip(cols, r["cells"])):
            if not text:
                continue
            cx0 += x0
            main = k == 1 or len(cols) == 1
            font = self.bold if main else self.font
            if r.get("folder"):
                fg = GOLD_DIM
            elif selected:
                fg = "#ffffff" if main else GOLD
            else:
                fg = TEXT if main else MUTED
            t = self._fit(text, cx1 - cx0, font)
            c.create_text(cx0, (y0 + y1) / 2, text=t, anchor="w", font=font, fill=fg, tags=tag)

    # interaction ----------------------------------------------------------------
    def _press(self, e):
        i = self._index_at(e.y)
        if i is None:
            return
        self.down = i
        self._draw_row(i)

    def _release(self, e):
        i, self.down = self.down, None
        if i is None:
            return
        if self._index_at(e.y) != i:
            self._draw_row(i)
            return
        r = self.rows[i]
        if r.get("folder"):
            self._draw_row(i)
            if self.on_folder:
                self.on_folder(r)
            return
        old, self.sel = self.sel, i
        if old is not None and old < len(self.rows):
            self._draw_row(old)
        self._draw_row(i)
        if self.on_select:
            self.on_select(r["data"])

    def _double(self, e):
        i = self._index_at(e.y)
        if i is not None and not self.rows[i].get("folder") and self.on_open:
            self.on_open(self.rows[i]["data"])

    def _motion(self, e):
        self._hover(self._index_at(e.y))

    def _hover(self, i):
        if i == self.hov:
            return
        old, self.hov = self.hov, i
        for k in (old, i):
            if k is not None and k < len(self.rows):
                self._draw_row(k)
        self.canvas.config(cursor="hand2" if i is not None else "")

    # data -------------------------------------------------------------------
    def set_rows(self, rows, keep=None):
        """keep: data object to keep selected if it's still in the list."""
        self.rows, self.sel, self.hov, self.down = rows, None, None, None
        if keep is not None:
            for i, r in enumerate(rows):
                if r.get("data") is keep:
                    self.sel = i
        self.redraw()

    def selected_data(self):
        return self.rows[self.sel]["data"] if self.sel is not None and self.sel < len(self.rows) else None
