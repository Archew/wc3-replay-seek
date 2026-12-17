"""Record the Warcraft III window to a video, and log which replay time each moment of the video shows.

Each recording is a pair of files in the recordings folder:
  rec_YYYY-MM-DD_HH-MM-SS.mkv   the video (H.264, NVENC on NVIDIA cards, otherwise x264)
  rec_YYYY-MM-DD_HH-MM-SS.json  samples [video_seconds, replay_seconds, speed] taken ~3x per second
"""
import json
import os
import subprocess
import threading
import time

from .clock import ClockReader
from .wc3 import capture

CREATE_NO_WINDOW = 0x08000000


def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def videos_dir():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            base = os.path.expandvars(winreg.QueryValueEx(k, "My Video")[0])
    except OSError:
        base = os.path.join(os.path.expanduser("~"), "Videos")
    d = os.path.join(base, "WC3 Replay Seek")
    os.makedirs(os.path.join(d, "clips"), exist_ok=True)
    return d


_nvenc = None


def has_nvenc():
    global _nvenc
    if _nvenc is None:
        try:
            r = subprocess.run([ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                                "color=c=black:s=256x256:d=0.1", "-c:v", "h264_nvenc", "-f", "null", "-"],
                               capture_output=True, timeout=20, creationflags=CREATE_NO_WINDOW)
            _nvenc = r.returncode == 0
        except Exception:
            _nvenc = False
    return _nvenc


def encoder_args(quality=True):
    if has_nvenc():
        return ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "23" if quality else "28"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23" if quality else "28"]


class Recorder:
    def __init__(self, keep=5):
        self.proc = None
        self.samples = []
        self.path = None
        self.keep = keep
        self._stop = threading.Event()
        self._sampler = None

    @property
    def active(self):
        return self.proc is not None and self.proc.poll() is None

    def start(self, hwnd, height=1080, fps=30, replay_name=None):
        if self.active:
            return self.path
        self.cleanup()
        stamp = time.strftime("%Y-%m-%d_%H-%M-%S")
        self.path = os.path.join(videos_dir(), f"rec_{stamp}.mkv")
        self.samples = []
        self.replay_name = replay_name
        vf = (f"gfxcapture=hwnd={hwnd}:max_framerate={fps}:capture_cursor=1,hwdownload,format=bgra,"
              f"scale=-2:'min({height},ih)',format=yuv420p")
        cmd = [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y", "-filter_complex", vf,
               *encoder_args(), "-g", str(fps * 2), "-t", "21600", self.path]   # hard stop after 6 h
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.PIPE, creationflags=CREATE_NO_WINDOW)
        self.t0 = time.time()
        self._stop.clear()
        self._sampler = threading.Thread(target=self._sample, args=(hwnd,), daemon=True)
        self._sampler.start()
        time.sleep(1.0)
        if not self.active:
            err = self.proc.stderr.read().decode(errors="replace").strip()
            self.proc = None
            raise RuntimeError(f"Recording failed to start: {err[-300:] or 'unknown error'}")
        return self.path

    def _sample(self, hwnd):
        reader = ClockReader()
        last_save = time.time()
        while not self._stop.is_set():
            try:
                t, sp = reader.read(capture(hwnd))
            except Exception:
                t, sp = None, None
            if t is not None:
                self.samples.append([round(time.time() - self.t0, 2), t, sp])
            if time.time() - last_save > 10:
                self._save()
                last_save = time.time()
            time.sleep(0.3)
        self._save()

    def _save(self):
        if not self.path:
            return
        meta = {"video": os.path.basename(self.path), "started": self.t0, "replay": self.replay_name,
                "samples": self.samples}
        tmp = self.path[:-4] + ".json.tmp"
        with open(tmp, "w") as f:
            json.dump(meta, f)
        os.replace(tmp, self.path[:-4] + ".json")

    def last_seen(self):
        """Seconds since the replay clock was last read during this recording (or since it started)."""
        last = self.samples[-1][0] if self.samples else 0.0
        return (time.time() - self.t0) - last

    def stop(self):
        if not self.proc:
            return None
        self._stop.set()
        try:
            self.proc.stdin.write(b"q")
            self.proc.stdin.flush()
            self.proc.wait(timeout=15)
        except Exception:
            self.proc.kill()
        self.proc = None
        if self._sampler:
            self._sampler.join(timeout=5)
        return self.path

    def cleanup(self):
        """Keep only the newest `keep` recordings (they take ~1-3 GB per hour)."""
        d = videos_dir()
        recs = sorted((f for f in os.listdir(d) if f.startswith("rec_") and f.endswith(".mkv")), reverse=True)
        for old in recs[max(0, self.keep - 1):]:
            for ext in (".mkv", ".json"):
                try:
                    os.remove(os.path.join(d, old[:-4] + ext))
                except OSError:
                    pass
