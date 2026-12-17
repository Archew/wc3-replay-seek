"""`WC3 Replay Seek.exe --selftest out.json`: checks that every part the app needs is present and working
on this PC, without touching Warcraft III. Used to test a build; harmless to run anywhere."""
import json
import os
import subprocess
import sys
import traceback


def _check(results, name, fn):
    try:
        detail = fn()
        results.append({"check": name, "ok": True, "detail": detail})
    except Exception as ex:
        results.append({"check": name, "ok": False, "detail": f"{type(ex).__name__}: {ex}",
                        "trace": traceback.format_exc(limit=3)})


def run(out_path):
    results = []

    def window():
        import tkinter as tk
        try:
            from tkinterdnd2 import TkinterDnD
            root = TkinterDnD.Tk()
            dnd = "drag-and-drop loaded"
        except Exception as ex:
            root = tk.Tk()
            dnd = f"drag-and-drop missing ({ex})"
        root.withdraw()
        root.update()
        root.destroy()
        if "missing" in dnd:
            raise RuntimeError(dnd)
        return dnd

    def ocr():
        from PIL import Image, ImageDraw, ImageFont
        from .clock import ClockReader
        font_path = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arial.ttf")
        font = ImageFont.truetype(font_path, 22)
        for text in ("Elapsed Time: 01:02:03 at 4X Speed", "Verstrichene Zeit: 01:02:03 bei 4-facher Geschwindigkeit"):
            img = Image.new("RGB", (1600, 900), (18, 20, 24))
            ImageDraw.Draw(img).text((1000, 760), text, font=font, fill=(235, 235, 235))
            t, sp = ClockReader().read(img)
            if (t, sp) != (3723, 4):
                raise RuntimeError(f"'{text}': read {t}, {sp} instead of 3723 s at 4x")
        return "read 1:02:03 at 4x correctly (English + German style)"

    def ffmpeg():
        from .recorder import CREATE_NO_WINDOW, ffmpeg_exe
        exe = ffmpeg_exe()
        out = subprocess.run([exe, "-hide_banner", "-filters"], capture_output=True, text=True, timeout=30,
                             creationflags=CREATE_NO_WINDOW).stdout
        if "gfxcapture" not in out:
            raise RuntimeError("ffmpeg has no gfxcapture (window recording)")
        return os.path.basename(exe)

    def assets():
        from .ui import resource
        for f in ("icon.ico", "icon.png"):
            if not os.path.isfile(resource("assets", f)):
                raise FileNotFoundError(f)
        return "icons present"

    def folders():
        from . import launcher, opener
        return {"replays": launcher.replay_folder(), "battle.net": opener.battlenet_exe(),
                "game": launcher.game_exe()}

    def replays_parse():
        from . import replays
        items = replays.scan()
        return f"{len(items)} replays listed"

    _check(results, "window + drag-and-drop", window)
    _check(results, "clock reading (Windows OCR)", ocr)
    _check(results, "ffmpeg (recording/clips)", ffmpeg)
    _check(results, "icons", assets)
    _check(results, "finds folders", folders)
    _check(results, "reads replay list", replays_parse)
    report = {"frozen": bool(getattr(sys, "frozen", False)), "python": sys.version.split()[0],
              "executable": sys.executable, "results": results,
              "all_ok": all(r["ok"] for r in results)}
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    return report["all_ok"]
