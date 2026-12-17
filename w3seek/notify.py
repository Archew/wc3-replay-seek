"""'Your replay is ready' notification: sound, taskbar flash and a small pink pop-up."""
import ctypes
import ctypes.wintypes as wt
import tkinter as tk
import winsound

user32 = ctypes.windll.user32

BG, TEXT, MUTED, PINK = "#1c1d21", "#e7e5e0", "#8b8e96", "#e0b45a"
FONT = "Segoe UI"


class FLASHWINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.UINT), ("hwnd", wt.HWND), ("dwFlags", wt.DWORD),
                ("uCount", wt.UINT), ("dwTimeout", wt.DWORD)]


def flash_taskbar(hwnd, times=6):
    fi = FLASHWINFO(ctypes.sizeof(FLASHWINFO), hwnd, 0x3 | 0xC, times, 0)  # FLASHW_ALL | FLASHW_TIMERNOFG
    user32.FlashWindowEx(ctypes.byref(fi))


def bring_to_front(hwnd):
    user32.keybd_event(0x12, 0, 0, 0)
    user32.keybd_event(0x12, 0, 2, 0)
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    user32.SetForegroundWindow(hwnd)


def work_area():
    r = wt.RECT()
    user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0)  # SPI_GETWORKAREA
    return r.left, r.top, r.right, r.bottom


class Toast:
    """Borderless always-on-top card in the bottom-right corner; click it to jump to the game."""

    def __init__(self, root, title, body, game_hwnd=None, logo=None, seconds=12):
        self.win = w = tk.Toplevel(root)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.configure(bg=PINK)
        inner = tk.Frame(w, bg=BG, padx=14, pady=12)
        inner.pack(padx=(4, 0), pady=0, fill="both")   # pink stripe on the left
        row = tk.Frame(inner, bg=BG)
        row.pack(fill="x")
        if logo is not None:
            tk.Label(row, image=logo, bg=BG).pack(side="left", padx=(0, 10))
        txt = tk.Frame(row, bg=BG)
        txt.pack(side="left")
        tk.Label(txt, text=title, bg=BG, fg=TEXT, font=(FONT, 12, "bold")).pack(anchor="w")
        tk.Label(txt, text=body, bg=BG, fg=MUTED, font=(FONT, 9)).pack(anchor="w")
        close = tk.Label(row, text="✕", bg=BG, fg=MUTED, font=(FONT, 10), cursor="hand2")
        close.pack(side="right", anchor="n", padx=(12, 0))
        close.bind("<Button-1>", lambda e: self.close())

        def jump(_):
            if game_hwnd:
                bring_to_front(game_hwnd)
            self.close()
        for widget in (w, inner, row, txt) + tuple(txt.winfo_children()):
            widget.bind("<Button-1>", jump)
            widget.configure(cursor="hand2")

        w.update_idletasks()
        l, t, r, b = work_area()
        ww, wh = w.winfo_reqwidth(), w.winfo_reqheight()
        w.geometry(f"+{r - ww - 18}+{b - wh - 18}")
        self.after_id = w.after(seconds * 1000, self.close)

    def close(self):
        try:
            self.win.destroy()
        except tk.TclError:
            pass


def ready(root, when_text, game_hwnd=None, logo=None, sound=True):
    if sound:
        winsound.PlaySound("SystemNotification", winsound.SND_ALIAS | winsound.SND_ASYNC)
    if game_hwnd:
        flash_taskbar(game_hwnd)
    return Toast(root, "Replay ready", f"Paused at {when_text} — click to open the game", game_hwnd, logo)
