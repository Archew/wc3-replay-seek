"""Fast-forward an open Warcraft III replay to a target time and pause there."""
import time

from . import diagnostics
from .clock import ClockReader
from .wc3 import VK_MINUS, VK_P, VK_PLUS, Game

MAX_SPEED = 64


def fmt(sec):
    if sec is None:
        return "--:--:--"
    return "%d:%02d:%02d" % (sec // 3600, sec // 60 % 60, sec % 60)


class SeekError(Exception):
    pass


class Seeker:
    """Runs in a worker thread. Reports through on_status(text) and on_progress(current, speed)."""

    def __init__(self, hwnd, on_status, on_progress):
        self.game = Game(hwnd)
        self.reader = ClockReader()
        self.on_status, self.on_progress = on_status, on_progress
        self.cancel = False

    # -- helpers ---------------------------------------------------------
    def read(self, tries=4):
        for _ in range(tries):
            if not self.game.alive():
                raise SeekError("Warcraft III was closed.")
            self.game.keep_active()
            t, sp = self.reader.read(self.game.screenshot())
            if t is not None:
                return t, sp
            time.sleep(0.12)
        return None, None

    def is_running(self, t0, speed=1):
        """True if the clock moves while the game is kept active. At high speed a short look is enough."""
        self.game.wait(0.4 if (speed or 1) >= 8 else 0.7 if (speed or 1) >= 2 else 1.15)
        t1, _ = self.read()
        return t0 is not None and t1 is not None and t1 != t0

    def set_speed(self, want):
        _, sp = self.read()
        if sp:
            steps = abs((want.bit_length() - 1) - (sp.bit_length() - 1))
            for _ in range(steps):
                self.game.key(VK_PLUS if sp < want else VK_MINUS)
        for _ in range(8):
            _, sp = self.read()
            if sp is None or sp == want:
                return sp
            self.game.key(VK_PLUS if sp < want else VK_MINUS)
        return self.read()[1]

    def pause_here(self):
        """Pause with P and make sure it really is paused (P toggles)."""
        self.game.key(VK_P)
        for _ in range(3):
            a, sp = self.read()
            if a is None:
                continue
            if not self.is_running(a, sp):
                return True
            self.game.key(VK_P)
        return False

    def restart_button(self, img):
        """Client position of the replay panel's Restart button, measured from the clock line.
        Returns None unless the spot really shows the yellow restart icon."""
        box = self.reader.box
        if not box or img is None:
            return None
        k = img.size[1] / 1349.0                 # the WC3 UI scales with window height
        x, y = box[0] + 266 * k, box[3] + 151 * k
        r = int(14 * k)
        patch = img.crop((int(x - r), int(y - r), int(x + r), int(y + r))).convert("RGB")
        px = list(patch.getdata())
        yellow = sum(1 for (R, G, B) in px if R > 150 and G > 120 and B < 90)
        return (x, y) if px and yellow / len(px) > 0.08 else None

    def restart(self):
        """Click 'Restart Replay' and wait until the replay is back at the start."""
        t0, _ = self.read()
        if t0 is None:
            raise SeekError("Can't find the replay clock. Open a replay and keep the replay panel visible.")
        pos = self.restart_button(self.game.screenshot())
        if not pos:
            raise SeekError("Couldn't find the Restart button on the replay panel.")
        self.on_status("Restarting the replay…")
        self.game.click(*pos)
        end = time.time() + 30
        while time.time() < end and not self.cancel:
            t, sp = self.read(tries=1)
            if t is not None and t < t0 and t <= 10:
                self.on_progress(t, sp)
                return t
            self.game.wait(0.3)
        raise SeekError("Clicked Restart, but the replay didn't go back to the start. Check the game "
                        "for a confirmation box.")

    # -- main ------------------------------------------------------------
    def run(self, target):
        t0, sp = self.read()
        if t0 is None:
            where = diagnostics.save(self.game.screenshot(), "replay clock not found", self.reader)
            raise SeekError("Can't find the replay clock. Open a replay and keep the replay panel (bottom right) visible."
                            + (f" A screenshot was saved in {where}." if where else ""))
        self.on_progress(t0, sp)
        if t0 >= target:
            raise SeekError(f"The replay is already at {fmt(t0)}. Press ↺ Restart to start over and go there.")
        if not self.is_running(t0, sp):
            self.on_status("Replay was paused, resuming…")
            self.game.key(VK_P)
        sp = self.set_speed(MAX_SPEED)
        self.on_status(f"Fast-forwarding to {fmt(target)}…")
        blind_since = None
        safety_paused = False
        while not self.cancel:
            self.game.keep_active()
            cur, sp = self.read(tries=2)
            if cur is None:
                # can't see the clock: don't let the replay run blind past the target
                blind_since = blind_since or time.time()
                if not safety_paused and time.time() - blind_since > 1.0:
                    self.game.key(VK_P)
                    safety_paused = True
                    self.on_status("Lost sight of the clock, holding…")
                continue
            if safety_paused:
                self.game.key(VK_P)
                safety_paused = False
                self.on_status(f"Fast-forwarding to {fmt(target)}…")
            blind_since = None
            self.on_progress(cur, sp)
            remaining = target - cur
            if remaining <= 0:
                break
            if sp and sp > 1 and remaining < sp * 1.5:   # brake so we land close to the target
                self.game.key(VK_MINUS)
        if safety_paused:
            self.game.key(VK_P)
        ok = self.pause_here()
        self.set_speed(1)
        cur, sp = self.read()
        self.on_progress(cur, sp)
        what = "Stopped" if self.cancel else "Arrived"
        tail = "Press P in the game to play." if ok else "Couldn't confirm the pause; check the game."
        self.on_status(f"{what} at {fmt(cur)} and paused. {tail}")
        return cur
