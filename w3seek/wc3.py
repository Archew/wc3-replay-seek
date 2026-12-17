"""Talk to a running Warcraft III window: find it, capture it, keep it 'active', send keys.

Everything goes through window messages, so the game can stay in the background and
nothing is injected into the game process.
"""
import ctypes
import ctypes.wintypes as wt
import time

from PIL import Image

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    user32.SetProcessDPIAware()

WINDOW_TITLE = "Warcraft III"

VK_PLUS, VK_MINUS, VK_P = 0xBB, 0xBD, 0x50
WM_ACTIVATE, WM_SETFOCUS, WM_ACTIVATEAPP, WM_NCACTIVATE = 0x0006, 0x0007, 0x001C, 0x0086
WM_KEYDOWN, WM_KEYUP = 0x0100, 0x0101


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
                ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
                ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG),
                ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD)]


def find_window():
    """Return the HWND of the visible Warcraft III window, or None."""
    found = []
    buf = ctypes.create_unicode_buffer(256)

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            user32.GetWindowTextW(hwnd, buf, 256)
            if buf.value == WINDOW_TITLE:
                found.append(hwnd)
        return True

    user32.EnumWindows(cb, 0)
    return found[0] if found else None


def capture(hwnd):
    """Screenshot of the window's client area as a PIL image (works while the window is in the background)."""
    r = wt.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(r))
    w, h = r.right, r.bottom
    if w <= 0 or h <= 0:
        return None
    hdc = user32.GetDC(hwnd)
    mdc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    old = gdi32.SelectObject(mdc, bmp)
    try:
        user32.PrintWindow(hwnd, mdc, 3)  # PW_CLIENTONLY | PW_RENDERFULLCONTENT
        bmi = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        data = ctypes.create_string_buffer(w * h * 4)
        gdi32.GetDIBits(mdc, bmp, 0, h, data, ctypes.byref(bmi), 0)
    finally:
        gdi32.SelectObject(mdc, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mdc)
        user32.ReleaseDC(hwnd, hdc)
    return Image.frombuffer("RGB", (w, h), data, "raw", "BGRX", 0, 1)


class Game:
    def __init__(self, hwnd):
        self.hwnd = hwnd

    def alive(self):
        return bool(user32.IsWindow(self.hwnd))

    def keep_active(self):
        """Tell the game it has focus, so a replay keeps running while you're in another window."""
        h = self.hwnd
        user32.PostMessageW(h, WM_ACTIVATEAPP, 1, 0)
        user32.PostMessageW(h, WM_NCACTIVATE, 1, 0)
        user32.PostMessageW(h, WM_ACTIVATE, 1, 0)
        user32.PostMessageW(h, WM_SETFOCUS, 0, 0)

    def key(self, vk):
        sc = user32.MapVirtualKeyW(vk, 0)
        self.keep_active()
        user32.PostMessageW(self.hwnd, WM_KEYDOWN, vk, 1 | (sc << 16))
        time.sleep(0.04)
        user32.PostMessageW(self.hwnd, WM_KEYUP, vk, 1 | (sc << 16) | 0xC0000000)
        time.sleep(0.09)

    def wait(self, seconds, cancel=lambda: False):
        end = time.time() + seconds
        while time.time() < end and not cancel():
            self.keep_active()
            time.sleep(0.1)

    def screenshot(self):
        return capture(self.hwnd)

    def click(self, x, y):
        """A real left click at client (x, y). The game ignores posted mouse messages, so this briefly
        brings Warcraft III to the front, clicks, and then gives focus and the cursor back."""
        prev = user32.GetForegroundWindow()
        old = wt.POINT()
        user32.GetCursorPos(ctypes.byref(old))
        pt = wt.POINT(int(x), int(y))
        user32.ClientToScreen(self.hwnd, ctypes.byref(pt))
        # a tapped Alt lets us take the foreground (Windows blocks focus stealing otherwise)
        user32.keybd_event(0x12, 0, 0, 0)
        user32.keybd_event(0x12, 0, 2, 0)
        user32.SetForegroundWindow(self.hwnd)
        time.sleep(0.15)
        user32.SetCursorPos(pt.x, pt.y)
        time.sleep(0.05)
        user32.mouse_event(0x0002, 0, 0, 0, 0)  # left down
        time.sleep(0.05)
        user32.mouse_event(0x0004, 0, 0, 0, 0)  # left up
        time.sleep(0.15)
        user32.SetCursorPos(old.x, old.y)
        if prev and prev != self.hwnd:
            user32.keybd_event(0x12, 0, 0, 0)
            user32.keybd_event(0x12, 0, 2, 0)
            user32.SetForegroundWindow(prev)
