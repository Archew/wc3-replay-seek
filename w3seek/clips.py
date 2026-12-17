"""Cut a replay-time range out of a recording and size it for Discord."""
import json
import os
import subprocess

from .recorder import CREATE_NO_WINDOW, encoder_args, ffmpeg_exe, has_nvenc, videos_dir

SIZES = {"Discord (10 MB)": 10, "Nitro Basic (50 MB)": 50, "Nitro (500 MB)": 500, "Full quality": 0}


def recordings():
    """Newest first: list of dicts {path, json, label, start, end} (replay times covered)."""
    d = videos_dir()
    out = []
    for f in sorted(os.listdir(d), reverse=True):
        if not (f.startswith("rec_") and f.endswith(".mkv")):
            continue
        meta_path = os.path.join(d, f[:-4] + ".json")
        samples, replay = [], None
        if os.path.exists(meta_path):
            try:
                meta = json.load(open(meta_path))
                samples, replay = meta["samples"], meta.get("replay")
            except Exception:
                pass
        g = [s[1] for s in samples]
        out.append({"path": os.path.join(d, f), "samples": samples, "replay": replay,
                    "label": f[4:-4].replace("_", "  ").replace("-", ":", 0),
                    "start": min(g) if g else None, "end": max(g) if g else None})
    return out


def clips_dir():
    d = os.path.join(videos_dir(), "clips")
    os.makedirs(d, exist_ok=True)
    return d


def list_clips():
    """Clips you've made, newest first: dicts {path, name, size, mtime}."""
    d = clips_dir()
    out = []
    for f in os.listdir(d):
        if f.lower().endswith((".mp4", ".mkv", ".webm")):
            p = os.path.join(d, f)
            try:
                st = os.stat(p)
            except OSError:
                continue
            out.append({"path": p, "name": os.path.splitext(f)[0], "size": st.st_size, "mtime": st.st_mtime})
    return sorted(out, key=lambda c: c["mtime"], reverse=True)


def _runs(samples):
    """Split samples into runs where the replay clock only moves forward (a restart starts a new run)."""
    runs, cur = [], []
    for s in samples:
        if cur and s[1] < cur[-1][1]:
            runs.append(cur)
            cur = []
        cur.append(s)
    if cur:
        runs.append(cur)
    return runs


def _video_time(run, g):
    """Interpolate the video time at which the replay clock showed g (first time it got there)."""
    for a, b in zip(run, run[1:]):
        if a[1] <= g <= b[1]:
            if b[1] == a[1]:
                return a[0]
            return a[0] + (b[0] - a[0]) * (g - a[1]) / (b[1] - a[1])
    return None


def locate(samples, g_from, g_to):
    """(video_start, video_end) for replay range [g_from, g_to]. If the range was watched more than once,
    the slowest viewing wins (that's the one actually watched, not a fast-forward)."""
    best = None
    for run in _runs(samples):
        if not run or run[0][1] > g_from or run[-1][1] < g_to:
            continue
        v0, v1 = _video_time(run, g_from), _video_time(run, g_to)
        if v0 is None or v1 is None or v1 <= v0:
            continue
        if best is None or (v1 - v0) > (best[1] - best[0]):
            best = (v0, v1)
    return best


def video_at(samples, g):
    """Video time at which the replay clock showed g. If that moment was on screen more than once,
    pick the viewing where the replay moved slowest around it (watched, not fast-forwarded)."""
    best, best_slow = None, -1.0
    for run in _runs(samples):
        if not run or not (run[0][1] <= g <= run[-1][1]):
            continue
        v = _video_time(run, g)
        if v is None:
            continue
        lo, hi = max(run[0][1], g - 3), min(run[-1][1], g + 3)
        a, b = _video_time(run, lo), _video_time(run, hi)
        slow = (b - a) / max(1, hi - lo) if a is not None and b is not None else 0.0
        if slow > best_slow:
            best, best_slow = v, slow
    return best


def parse_time(text):
    """'5' = 5:00, '5:30', '1:01:05', '65' = 1:05:00. Returns seconds or None."""
    t = text.strip().replace(".", ":").replace(" ", "")
    if not t:
        return None
    try:
        parts = [int(p) for p in t.split(":")]
    except ValueError:
        return None
    if len(parts) == 1:
        return parts[0] * 60
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    return None


def export(rec, g_from, g_to, size_mb, name):
    """Cut by replay time. Returns the clip path. Raises ValueError if the range isn't in the recording."""
    span = locate(rec["samples"], g_from, g_to)
    if not span:
        raise ValueError("That part of the replay isn't in this recording.")
    v0, v1 = span
    return export_video(rec["path"], max(0.0, v0 - 0.5), v1 + 0.5, size_mb, name)


def replay_time_at(samples, v):
    """Replay clock (seconds, speed) shown at video time v, interpolated; (None, None) if unknown."""
    if not samples:
        return None, None
    prev = None
    for s in samples:
        if s[0] >= v:
            if prev is None:
                return (s[1], s[2]) if s[0] - v < 2 else (None, None)
            if s[1] < prev[1] or s[0] - prev[0] > 5:          # restart or gap in between
                return (prev[1], prev[2]) if v - prev[0] < 2 else (None, None)
            f = (v - prev[0]) / max(1e-6, s[0] - prev[0])
            return int(round(prev[1] + (s[1] - prev[1]) * f)), prev[2]
        prev = s
    return (prev[1], prev[2]) if v - prev[0] < 2 else (None, None)


def video_size(path):
    """(width, height) of a recording, or None."""
    import re
    r = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", path], capture_output=True, text=True,
                       creationflags=CREATE_NO_WINDOW)
    m = re.search(r"Video: .*?, (\d{3,5})x(\d{3,5})", r.stderr)
    return (int(m.group(1)), int(m.group(2))) if m else None


def duration(path):
    r = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", path], capture_output=True, text=True,
                       creationflags=CREATE_NO_WINDOW)
    import re
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else None


def delete_recording(rec):
    for p in (rec["path"], rec["path"][:-4] + ".json"):
        try:
            os.remove(p)
        except OSError:
            pass


def export_video(path, v0, v1, size_mb, name):
    """Cut video time [v0, v1] of a recording and encode it (sized for Discord when size_mb is set)."""
    dur = v1 - v0
    if dur <= 0.2:
        raise ValueError("The clip is too short.")
    out = os.path.join(videos_dir(), "clips", name + ".mp4")
    cmd = [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{v0:.2f}", "-i", path,
           "-t", f"{dur:.2f}", "-an"]
    if size_mb:
        kbps = int(size_mb * 8000 * 0.92 / dur)          # leave ~8% for container overhead
        height = 1080 if kbps > 4000 else 720 if kbps > 1500 else 540 if kbps > 700 else 360
        cmd += ["-vf", f"scale=-2:'min({height},ih)'"]
        if has_nvenc():
            cmd += ["-c:v", "h264_nvenc", "-preset", "p6", "-rc", "vbr", "-multipass", "fullres",
                    "-b:v", f"{kbps}k", "-maxrate", f"{int(kbps * 1.2)}k", "-bufsize", f"{kbps * 2}k"]
        else:
            cmd += ["-c:v", "libx264", "-preset", "medium", "-b:v", f"{kbps}k",
                    "-maxrate", f"{int(kbps * 1.2)}k", "-bufsize", f"{kbps * 2}k"]
    else:
        cmd += encoder_args(quality=True)
    cmd += ["-pix_fmt", "yuv420p", "-movflags", "+faststart", out]
    r = subprocess.run(cmd, capture_output=True, creationflags=CREATE_NO_WINDOW)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode(errors="replace")[-300:])
    return out


def copy_file_to_clipboard(path):
    """Put the file on the clipboard so it can be pasted straight into Discord."""
    safe = path.replace("'", "''")
    ps = f"Set-Clipboard -Path '{safe}'"
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], creationflags=CREATE_NO_WINDOW)
