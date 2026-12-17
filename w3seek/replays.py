"""List the replays in the Warcraft III replay folder, with length, map, game name and players."""
import os
import re
import struct
import time
import zlib

from .launcher import replay_folder

_cache = {}


def _decode(enc):
    """WC3's 'encoded string': every 8th byte is a mask telling which of the next 7 bytes are odd."""
    out = bytearray()
    for i in range(0, len(enc), 8):
        mask = enc[i]
        for j, b in enumerate(enc[i + 1:i + 8]):
            out.append(b if mask & (1 << (j + 1)) else b - 1)
    return bytes(out)


def parse(path):
    """Header info of a .w3g: {'length': seconds, 'map': str, 'game': str, 'host': str, 'players': [..]}."""
    info = {"length": None, "map": "", "game": "", "host": "", "players": []}
    try:
        with open(path, "rb") as f:
            d = f.read(1 << 16)
        if not d.startswith(b"Warcraft III recorded game"):
            return info
        hsize, _, hver = struct.unpack_from("<3I", d, 28)
        if hver == 1:
            info["length"] = struct.unpack_from("<I", d, 0x3C)[0] // 1000
        build = struct.unpack_from("<H", d, 0x38)[0] if hver == 1 else 0
        c = struct.unpack_from("<I", d, hsize)[0]
        hdr_len = 12 if build >= 10032 or hver == 1 and len(d) > hsize + 12 and d[hsize + 12] == 0x78 else 8
        raw = zlib.decompressobj().decompress(d[hsize + hdr_len:hsize + hdr_len + c])
        pos = 4
        if raw[pos] != 0:
            return info
        pos += 2
        end = raw.index(b"\0", pos)
        info["host"] = raw[pos:end].decode("utf-8", "replace")
        pos = end + 1
        pos += 1 + raw[pos]                              # additional player data
        end = raw.index(b"\0", pos)
        info["game"] = raw[pos:end].decode("utf-8", "replace")
        pos = end + 2                                    # game name + empty string
        end = raw.index(b"\0", pos)
        dec = _decode(raw[pos:end])
        mp = dec[13:].split(b"\0")[0].decode("utf-8", "replace")
        info["map"] = re.sub(r"\.w3[xm]$", "", mp.replace("\\", "/").split("/")[-1], flags=re.I)
        names = [m.group(1).decode("utf-8", "replace") for m in re.finditer(rb"\x16.([^\x00]{2,40})\x00", raw[end:end + 4000])]
        info["players"] = [info["host"]] + [n for n in names if n != info["host"]]
    except Exception:
        pass
    return info


def scan():
    """All replays (newest first), including the autosaved ones."""
    root = replay_folder()
    items = []
    for dirpath, _, files in os.walk(root):
        for f in files:
            if not f.lower().endswith(".w3g"):
                continue
            p = os.path.join(dirpath, f)
            st = os.stat(p)
            key = (p, st.st_mtime, st.st_size)
            if key not in _cache:
                _cache[key] = parse(p)
            info = dict(_cache[key])
            rel = os.path.relpath(dirpath, root)
            info.update(path=p, name=f[:-4], mtime=st.st_mtime,
                        folder="" if rel == "." else rel.replace("\\", " / "))
            items.append(info)
    items.sort(key=lambda i: i["mtime"], reverse=True)
    return items


def short_time(sec):
    if sec is None:
        return "?"
    return f"{sec // 3600}:{sec // 60 % 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"


def short_date(ts):
    return time.strftime("%d %b %H:%M", time.localtime(ts))
