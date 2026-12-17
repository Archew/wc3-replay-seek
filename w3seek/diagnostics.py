"""Save what the app saw when it got stuck (screenshot + the text it read), so it can be fixed.

Files go to Documents\\WC3 Replay Seek\\diagnostics; only the newest few are kept.
"""
import glob
import os
import time

KEEP = 6


def folder():
    from .launcher import documents_dir
    return os.path.join(documents_dir(), "WC3 Replay Seek", "diagnostics")


def save(img, reason, reader=None):
    """Returns the folder the files were written to, or None."""
    if img is None:
        return None
    try:
        from . import lang
        d = folder()
        os.makedirs(d, exist_ok=True)
        stem = os.path.join(d, time.strftime("%Y-%m-%d_%H-%M-%S"))
        img.save(stem + ".png")
        lines = []
        if reader is not None:
            try:
                lines = [t for t, _ in reader._lines(img, (0, 0) + img.size, 1)]
            except Exception as ex:
                lines = [f"(text reading failed: {ex})"]
        with open(stem + ".txt", "w", encoding="utf-8") as f:
            f.write(f"reason: {reason}\nlanguage setting: {lang.current}\n"
                    f"window: {img.size[0]}x{img.size[1]}\n\ntext on screen:\n")
            f.write("\n".join(lines))
        for old in sorted(glob.glob(os.path.join(d, "*.png")))[:-KEEP]:
            for ext in (".png", ".txt"):
                try:
                    os.remove(os.path.splitext(old)[0] + ext)
                except OSError:
                    pass
        return d
    except Exception:
        return None
