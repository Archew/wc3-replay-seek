"""Open a replay inside Warcraft III the way a player would: start the game through Battle.net
(so it's logged in), press R for Replays and W for Watch.

The game's replay list is sorted newest first with the top entry selected, so the chosen replay is
made the newest file for a moment and its original date is put back once it's playing.
"""
import glob
import os
import subprocess
import time

from . import diagnostics, lang, launcher
from .clock import ClockReader
from .wc3 import Game, find_window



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


def has(words, options):
    return any(o in words for o in options)


def find_button(reader, img, options):
    """Centre of the on-screen word that matches one of options (the lowest one if several), or None."""
    hits = [box for text, box in reader.words(img) if any(o in text for o in options)]
    if not hits:
        return None
    x0, y0, x1, y1 = max(hits, key=lambda b: b[1])
    return (x0 + x1) / 2, (y0 + y1) / 2


MANUAL_AFTER = 40      # seconds on the game window without recognising any menu -> ask for help


def open_replay(path, on_status, cancelled=lambda: False, timeout=150):
    """Returns the game's HWND once the replay is playing. Raises OpenError otherwise."""
    prof = lang.profile()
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
        seen_window = recognised = None
        manual = False
        img = None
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
            if manual:
                time.sleep(1.2)                 # the player opens it; we just wait for the clock
                continue
            words = screen_words(reader, img)
            now = time.time()
            seen_window = seen_window or now
            if has(words, prof["login"]):
                raise OpenError("Warcraft III is asking you to log in. Log in to Battle.net and try again.")
            if has(words, prof["watch_button"]) and has(words, prof["replay_list"]):
                recognised = now
                if now - pressed_w > 6:
                    on_status("Starting the replay")
                    press(game, reader, img, prof, "watch")
                    pressed_w = now
            elif has(words, prof["replay_button"]) and has(words, prof["main_menu"]):
                recognised = now
                if now - pressed_r > 4:
                    on_status("Opening the replay list")
                    press(game, reader, img, prof, "replay")
                    pressed_r = now
            elif has(words, prof["in_replay"]):
                recognised = now                # replay screen still loading the clock
            stuck = (pressed_r and not pressed_w and now - pressed_r > 20) or \
                    (not recognised and now - seen_window > MANUAL_AFTER)
            if stuck:
                manual = True
                where = diagnostics.save(img, "menu not recognised while opening a replay", reader)
                deadline = max(deadline, time.time() + 300)
                on_status("Couldn't find the replay menu. Open the replay yourself in Warcraft III "
                          "(Replays, top of the list); I'll take over once it plays."
                          + (f" A screenshot was saved in {where}." if where else ""))
            time.sleep(1.2)
        where = diagnostics.save(img, "timed out opening a replay", reader)
        raise OpenError("Timed out waiting for Warcraft III to start the replay."
                        + (f" A screenshot of what the app saw is in {where}." if where else ""))
    finally:
        try:
            os.utime(dest, (original.st_atime, original.st_mtime))
        except OSError:
            pass


def press(game, reader, img, prof, which):
    """Press a menu button: its hotkey if the language has known hotkeys, else click it on screen."""
    if prof.get("keys"):
        game.key(prof["keys"][which])
        return
    pos = find_button(reader, img, prof["watch_button" if which == "watch" else "replay_button"])
    if pos:
        game.click(*pos)
