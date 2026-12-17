"""Put a dropped replay into Warcraft III's replay folder and start the game with it."""
import glob
import filecmp
import os
import shutil
import subprocess
import winreg

DEFAULT_EXE = r"C:\Program Files (x86)\Warcraft III\_retail_\x86_64\Warcraft III.exe"


def documents_dir():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            return os.path.expandvars(winreg.QueryValueEx(k, "Personal")[0])
    except OSError:
        return os.path.join(os.path.expanduser("~"), "Documents")


def replay_folder():
    """The Battle.net account replay folder that was used most recently (falls back to the local one)."""
    base = os.path.join(documents_dir(), "Warcraft III")
    folders = [f for f in glob.glob(os.path.join(base, "BattleNet", "*", "Replays")) if os.path.isdir(f)]
    if folders:
        return max(folders, key=os.path.getmtime)
    local = os.path.join(base, "Replay")
    os.makedirs(local, exist_ok=True)
    return local


def game_exe():
    """Path of Warcraft III.exe, from the .w3g file association if possible."""
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"Warcraft3.Replay\shell\open\command") as k:
            cmd = winreg.QueryValueEx(k, "")[0]
        exe = cmd.split('"')[1] if cmd.startswith('"') else cmd.split()[0]
        if os.path.isfile(exe):
            return exe
    except (OSError, IndexError):
        pass
    return DEFAULT_EXE if os.path.isfile(DEFAULT_EXE) else None


def import_replay(path):
    """Copy the replay into the replay folder (unless it's already there). Returns the new path."""
    path = os.path.abspath(path)
    folder = replay_folder()
    if os.path.dirname(path).lower() == folder.lower():
        return path
    dest = os.path.join(folder, os.path.basename(path))
    if os.path.exists(dest) and not filecmp.cmp(dest, path, shallow=False):
        # a different replay with the same name: keep both, and use (or reuse) a numbered copy
        stem, ext = os.path.splitext(dest)
        n = 2
        while os.path.exists(f"{stem} ({n}){ext}") and not filecmp.cmp(f"{stem} ({n}){ext}", path, shallow=False):
            n += 1
        dest = f"{stem} ({n}){ext}"
    if not os.path.exists(dest):
        shutil.copy2(path, dest)
    return dest


def launch(replay_path):
    """Start Warcraft III with the replay, the way Battle.net starts the game (-uid w3)."""
    exe = game_exe()
    if not exe:
        raise FileNotFoundError("Couldn't find Warcraft III.exe.")
    subprocess.Popen([exe, "-launch", "-uid", "w3", "-loadfile", replay_path], cwd=os.path.dirname(exe))
