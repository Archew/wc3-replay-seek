"""Game-language profiles: the menu words the app looks for when it opens a replay.

English is verified on a real client. Other languages are best guesses until someone sends a
diagnostic (see diagnostics.py); when a menu isn't recognised the app falls back to letting the
player open the replay by hand, so a wrong guess never blocks it.
"""
import json
import os
import re

VK_R, VK_W = 0x52, 0x57

PROFILES = {
    "en": {
        "name": "English",
        "verified": True,
        "login": ("LOG IN", "PASSWORD"),
        # main menu: the replay button + something that proves it's the main menu
        "replay_button": ("REPLAY",),
        "main_menu": ("OPTIONS", "SINGLE PLAYER"),
        # replay list: the watch button + something that proves it's the list
        "watch_button": ("WATCH",),
        "replay_list": ("REPLAYS", "QUICK FILTER"),
        "in_replay": ("ELAPSED", "REPLAY VISION"),
        # English menus answer to hotkeys, so no clicking (keeps the game in the background)
        "keys": {"replay": VK_R, "watch": VK_W},
    },
    "de": {
        "name": "Deutsch",
        "verified": False,
        "login": ("ANMELDEN", "EINLOGGEN", "PASSWORT", "LOG IN"),
        "replay_button": ("WIEDERHOLUNG", "REPLAY", "AUFZEICHNUNG"),
        "main_menu": ("OPTIONEN", "EINZELSPIELER", "MEHRSPIELER", "KAMPAGNE"),
        "watch_button": ("ANSEHEN", "ABSPIELEN", "WIEDERGEBEN", "ANSCHAUEN", "WATCH"),
        "replay_list": ("SCHNELLFILTER", "FILTER", "WIEDERHOLUNGEN", "REPLAYS", "AUFZEICHNUNGEN"),
        "in_replay": ("VERSTRICHEN", "VERGANGEN", "SPIELZEIT", "GESCHWINDIGKEIT", "ELAPSED"),
        # hotkeys in the German client are unknown: click the buttons instead
        "keys": None,
    },
}
DEFAULT = "en"


def settings_path():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "WC3 Replay Seek", "settings.json")


def load_settings():
    try:
        with open(settings_path(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_setting(key, value):
    s = load_settings()
    s[key] = value
    os.makedirs(os.path.dirname(settings_path()), exist_ok=True)
    with open(settings_path(), "w", encoding="utf-8") as f:
        json.dump(s, f, indent=2)


def detect_game_language():
    """'de', 'en', … from the text language Battle.net installed (.build.info 'deDE text?'), or None."""
    from . import launcher
    exe = launcher.game_exe()
    roots = [os.path.dirname(os.path.dirname(os.path.dirname(exe)))] if exe else []
    roots.append(r"C:\Program Files (x86)\Warcraft III")
    for root in roots:
        try:
            with open(os.path.join(root, ".build.info"), encoding="utf-8", errors="ignore") as f:
                m = re.search(r"\b([a-z]{2})[A-Z]{2} text\?", f.read())
            if m:
                return m.group(1)
        except OSError:
            pass
    return None


def initial_language():
    """Saved choice first; otherwise the game's own language if we have a profile for it; else English."""
    saved = load_settings().get("language")
    if saved in PROFILES:
        return saved
    try:
        found = detect_game_language()
    except Exception:
        found = None
    return found if found in PROFILES else DEFAULT


current = DEFAULT


def profile():
    return PROFILES.get(current, PROFILES[DEFAULT])
