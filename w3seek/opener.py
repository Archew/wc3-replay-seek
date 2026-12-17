"""Open a replay inside Warcraft III the way a player would: start the game through Battle.net
(so it's logged in), press R for Replays and W for Watch.

The game's replay list is sorted newest first with the top entry selected, so the chosen replay is
made the newest file for a moment and its original date is put back once it's playing.
"""
import glob
import os
import subprocess
import time

from . import launcher
from .clock import ClockReader
from .wc3 import Game, find_window

VK_R, VK_W, VK_ESC = 0x52, 0x57, 0x1B


class OpenError(Exception):
    pass


def battlenet_exe():
    """Battle.net.exe, wherever it's installed (registry first, then the usual folders)."""
    import winreg
    lookups = [
        (winreg.HKEY_CLASSES_ROOT, r"battlenet\shell\open\command", ""),
        (winreg.HKEY_CLASSES_ROOT, r"blizzard\shell\open\command", ""),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Battle.net", "DisplayIcon"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Battle.net", "DisplayIcon"),
    ]
    for hive, key, value in lookups:
        try:
            with winreg.OpenKey(hive, key) as k:
                v = winreg.QueryValueEx(k, value)[0]
            exe = v.split('"')[1] if v.startswith('"') else v.split(",")[0].split(" --")[0]
            if exe.lower().endswith("battle.net.exe") and os.path.isfile(exe):
                return exe
        except (OSError, IndexError):
            pass
    for p in (r"C:\Program Files (x86)\Battle.net\Battle.net.exe", r"C:\Program Files\Battle.net\Battle.net.exe"):
        if os.path.isfile(p):
            return p
    hits = glob.glob(r"?:\Program Files*\Battle.net\Battle.net.exe") + glob.glob(r"?:\Battle.net\Battle.net.exe")
    return hits[0] if hits else None


def screen_words(reader, img):
    """Upper-cased text found on screen (downscaled for speed)."""
    if img is None:
        return ""
    return " ".join(t for t, _ in reader._lines(img, (0, 0) + img.size, 1)).upper()


def open_replay(path, on_status, cancelled=lambda: False, timeout=150):
    """Returns the game's HWND once the replay is playing. Raises OpenError otherwise."""
    hwnd = find_window()
    if hwnd:
        t, _ = ClockReader().read(Game(hwnd).screenshot())
        if t is not None:
            raise OpenError("Warcraft III is showing a replay right now. Quit it to the main menu and try again.")
    dest = launcher.import_replay(path)
    original = os.stat(dest)
    os.utime(dest, None)                       # make it the newest replay -> top of the game's list
    try:
        hwnd = find_window()
        if not hwnd:
            exe = battlenet_exe()
            if not exe:
                raise OpenError("Couldn't find Battle.net. Start Warcraft III yourself and try again.")
            on_status("Starting Warcraft III through Battle.net")
            subprocess.Popen([exe, "--exec=launch W3"])
        reader = ClockReader()
        deadline = time.time() + timeout
        pressed_r = pressed_w = 0.0
        while time.time() < deadline:
            if cancelled():
                raise OpenError("Cancelled.")
            hwnd = find_window()
            if not hwnd:
                time.sleep(1.5)
                continue
            game = Game(hwnd)
            img = game.screenshot()
            t, _ = reader.read(img)
            if t is not None:
                return hwnd                     # replay clock visible: it's playing
            words = screen_words(reader, img)
            now = time.time()
            if "LOG IN" in words or "PASSWORD" in words:
                raise OpenError("Warcraft III is asking you to log in. Log in to Battle.net and try again.")
            if "WATCH" in words and ("REPLAYS" in words or "QUICK FILTER" in words):
                if now - pressed_w > 6:
                    on_status("Starting the replay")
                    game.key(VK_W)
                    pressed_w = now
            elif "REPLAY" in words and ("OPTIONS" in words or "SINGLE PLAYER" in words):
                if now - pressed_r > 4:
                    on_status("Opening the replay list")
                    game.key(VK_R)
                    pressed_r = now
            elif "ELAPSED" in words or "REPLAY VISION" in words:
                pass                             # replay screen still loading the clock
            elif now - pressed_r > 20 and pressed_r and not pressed_w:
                raise OpenError("Warcraft III isn't on its main menu. Go back to the main menu and try again.")
            time.sleep(1.2)
        raise OpenError("Timed out waiting for Warcraft III to start the replay.")
    finally:
        try:
            os.utime(dest, (original.st_atime, original.st_mtime))
        except OSError:
            pass
