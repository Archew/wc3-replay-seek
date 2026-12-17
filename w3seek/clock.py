"""Read the replay clock ('Elapsed Time: HH:MM:SS at NX Speed') with the Windows built-in OCR.

The first read searches the lower-right part of the window, so any resolution or window size
works; after that only the small area around the clock line is read, which is much faster.
"""
import asyncio
import re
import threading

from PIL import Image
from winrt.windows.graphics.imaging import BitmapAlphaMode, BitmapPixelFormat, SoftwareBitmap
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import DataWriter

# One event loop for the whole app, running in its own thread. asyncio.run() per OCR call creates and
# destroys a loop (and its internal socket pair) every time; at several reads a second that exhausts
# Windows' socket buffers (WinError 10055).
_loop = None
_loop_lock = threading.Lock()


def _run(coro, timeout=15):
    global _loop
    with _loop_lock:
        if _loop is None:
            _loop = asyncio.new_event_loop()
            threading.Thread(target=_loop.run_forever, daemon=True, name="ocr-loop").start()
    return asyncio.run_coroutine_threadsafe(coro, _loop).result(timeout)


# speed as "64X" (English), "64x", "x64" or "64-fach" (German-style); the time is always HH:MM:SS
PAT = re.compile(r"(\d{1,2}):(\d{2}):(\d{2})(?:\D{0,40}?(\d{1,2})(?:[xX×]|-?fach)|\D{0,40}?[xX×](\d{1,2}))",
                 re.IGNORECASE)
FIXES = (("O", "0"), ("o", "0"), ("I", "1"), ("l", "1"), ("|", "1"), ("!", "1"), (".", ":"), (";", ":"))
LABEL_HINTS = ("lapsed", "Speed", "speed", "Zeit", "eschwindigkeit", "fach")


def parse_digits(text):
    """Text from the white-only image, e.g. '01:01:57 64X Speed' or '0101 57 64XSpeed'.
    WC3 always shows HH:MM:SS, so the first 6 digits are the time and the rest before X is the speed."""
    t = "".join(text.split())
    for a, b in FIXES[:6]:
        t = t.replace(a, b)
    m = re.match(r"\D*([\d:]+?)\D*?(\d{1,2})(?:[xX×]|-?fach)", t, re.IGNORECASE)
    if not m:
        return None
    digits = re.sub(r"\D", "", m.group(1))
    sp = int(m.group(2))
    if len(digits) == 8 and sp == int(digits[6:]):   # speed glued to the time
        digits = digits[:6]
    if len(digits) != 6:
        return None
    hh, mm, ss = int(digits[:2]), int(digits[2:4]), int(digits[4:])
    if mm > 59 or ss > 59 or sp not in (1, 2, 4, 8, 16, 32, 64):
        return None
    return hh * 3600 + mm * 60 + ss, sp


def white_only(img):
    """Keep only the white clock digits (labels are yellow): black text on white."""
    g = img.convert("RGB")
    r, gch, b = g.split()
    from PIL import ImageChops
    m = ImageChops.darker(ImageChops.darker(r, gch), b)          # min(R,G,B): high only for white/grey
    m = m.point(lambda v: 0 if v > 140 else 255)
    return m.convert("RGB")


def parse(text):
    """'Elapsed Time: 0 1 :0 1 :57 at 64X Speed' -> (3717, 64) or None."""
    t = "".join(text.split())
    for a, b in FIXES:
        t = t.replace(a, b)
    m = PAT.search(t)
    if not m:
        return None
    hh, mm, ss = int(m.group(1)), int(m.group(2)), int(m.group(3))
    sp = int(m.group(4) or m.group(5))
    if mm > 59 or ss > 59 or sp not in (1, 2, 4, 8, 16, 32, 64):
        return None
    return hh * 3600 + mm * 60 + ss, sp


class ClockReader:
    def __init__(self):
        self.engine = OcrEngine.try_create_from_user_profile_languages()
        if self.engine is None:
            raise RuntimeError("Windows OCR is not available (no OCR language pack installed).")
        self.box = None  # (x0, y0, x1, y1) of the clock line, in window pixels

    async def _ocr(self, img):
        img = img.convert("RGBA")
        dw = DataWriter()
        dw.write_bytes(img.tobytes("raw", "BGRA"))
        sb = SoftwareBitmap.create_copy_from_buffer(
            dw.detach_buffer(), BitmapPixelFormat.BGRA8, img.width, img.height, BitmapAlphaMode.PREMULTIPLIED)
        return await self.engine.recognize_async(sb)

    def _lines(self, img, area, scale):
        crop = img.crop(area)
        crop = crop.resize((max(1, int(crop.width * scale)), max(1, int(crop.height * scale))), Image.LANCZOS)
        for line in _run(self._ocr(crop)).lines:
            rects = [w.bounding_rect for w in line.words]
            box = (min(r.x for r in rects) / scale + area[0], min(r.y for r in rects) / scale + area[1],
                   max(r.x + r.width for r in rects) / scale + area[0],
                   max(r.y + r.height for r in rects) / scale + area[1])
            yield line.text, box

    def words(self, img, scale=1):
        """Every word on screen with its box in window pixels: [(TEXT_UPPER, (x0, y0, x1, y1))]."""
        if img is None:
            return []
        im = img if scale == 1 else img.resize((int(img.width * scale), int(img.height * scale)), Image.LANCZOS)
        out = []
        for line in _run(self._ocr(im)).lines:
            for w in line.words:
                r = w.bounding_rect
                out.append((w.text.upper(), (r.x / scale, r.y / scale, (r.x + r.width) / scale,
                                             (r.y + r.height) / scale)))
        return out

    def _read_box(self, img):
        w, h = img.size
        x0, y0, x1, y1 = self.box
        pad_x, pad_y = (x1 - x0) * 0.12 + 8, (y1 - y0) * 0.7 + 4
        area = (max(0, int(x0 - pad_x)), max(0, int(y0 - pad_y)), min(w, int(x1 + pad_x)), min(h, int(y1 + pad_y)))
        crop = img.crop(area)
        variants = ((crop.convert("L"), (3, 4, 2), parse), (crop, (3, 2), parse), (white_only(crop), (3, 4), parse_digits))
        for im, scales, parser in variants:
            for scale in scales:
                for text, _ in self._lines(im, (0, 0) + im.size, scale):
                    hit = parser(text)
                    if hit:
                        return hit
        return None

    def _locate(self, img):
        """Find the clock line in the lower-right part of the window."""
        w, h = img.size
        area = (int(w * 0.40), int(h * 0.70), w, h)
        for scale in (1, 2, 1.5):
            for text, box in self._lines(img, area, scale):
                if parse(text) or any(k in text for k in LABEL_HINTS) and ":" in text and "Vision" not in text:
                    return box
        return None

    def read(self, img):
        """Return (seconds, speed) from a window screenshot, or (None, None)."""
        if img is None:
            return None, None
        if self.box:
            hit = self._read_box(img)
            if hit:
                return hit
        box = self._locate(img)
        if box:
            self.box = box
            hit = self._read_box(img)
            if hit:
                return hit
        self.box = None
        return None, None
