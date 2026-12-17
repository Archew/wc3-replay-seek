# WC3 Replay Seek

Jump to any point of a **Warcraft III: Reforged** replay without sitting through it, and clip the parts you want to show.

Warcraft III replays can't be rewound or skipped, and the game stops playing them the moment you tab out. WC3 Replay Seek keeps the replay running in the background at maximum speed, watches the in-game clock and pauses exactly where you asked, then pings you.

## What it does

- **Go to a time**: type hours, minutes and seconds (61 minutes works too) and press **Go**. The replay runs at 64x in the background and pauses on the spot.
- **Notification**: a sound, a flashing taskbar icon and a popup when it gets there. Click ⏰ to turn it off.
- **Restart**: start the replay over from the beginning, needed to go backwards.
- **Replay list**: all your replays, newest first, with map, players and length. Autosaved replays are tucked into their own folder. Double-click one to open it in Warcraft III.
- **Drag and drop**: drop a `.w3g` file on the window or on the app's icon. It's copied to your replay folder, the game is started through Battle.net (logged in), and the replay is opened for you.
- **Automatic recording**: what you watch is recorded while a replay plays. The 5 newest recordings are kept.
- **Clip editor**: scrub through a recording, type a start and end in replay time (e.g. `48:00` to `52:30`) or drag the handles, preview it, and export a clip sized for Discord (10 MB, 50 MB or 500 MB). The clip is copied, ready to paste.

## Download

Grab `WC3-Replay-Seek-win64.zip` from [Releases](../../releases), unzip it anywhere and run **WC3 Replay Seek.exe**. Nothing is installed and nothing is sent anywhere.

Windows SmartScreen may say "Windows protected your PC" because the app isn't signed. Click **More info → Run anyway**.

## How to use it

1. Open a replay: double-click it in the list, drop a `.w3g` on the window, or start it in Warcraft III yourself.
2. Type the time you want and press **Go** (or Enter). You can tab out and do something else.
3. When it pings, the replay is paused right there. Press **P** in the game to continue.

Recordings and clips are saved in `Videos\WC3 Replay Seek`.

## Requirements and limits

- Windows 10 (version 2004 or newer) or Windows 11, 64-bit. Recording needs a recent Windows 10 or Windows 11.
- Warcraft III: Reforged through Battle.net.
- **The game must be in English** for the automatic replay opening (it looks for the menu words and uses the R and W shortcuts). Jumping to a time works with the replay already open.
- Windows must have text recognition for at least one installed language (ordinary English, Danish, German, etc. Windows does). The app reads the game's clock with it.
- If you run Warcraft III as administrator, run this app as administrator too, or Windows blocks the key presses.
- At 64x the game is limited by your CPU, so a long jump still takes a while. It is just far quicker than watching.

## How it works

- Window messages tell Warcraft III it's still the active window, so it keeps playing in the background. The speed and pause keys (`+`, `-`, `P`) are sent the same way.
- The "Elapsed Time" line in the replay panel is read with Windows' built-in text recognition (OCR).
- Recording uses ffmpeg's Windows Graphics Capture of the game window, encoded with NVENC when an NVIDIA card is present.

## Run from source

```
pip install -r requirements.txt
pythonw "WC3 Replay Seek.pyw"
```

`build.bat` builds the exe with PyInstaller, runs its self-test (`WC3 Replay Seek.exe --selftest out.json`) and zips it into `release\`.

## Third-party software

- **ffmpeg** is included in the release for recording and clips. It's licensed under the GPL. Source code: <https://ffmpeg.org/download.html>. The build comes from [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg).
- Pillow, tkinterdnd2 (with tkdnd), PyWinRT, and Python itself, each under its own open-source licence.

## Disclaimer

Not affiliated with or endorsed by Blizzard Entertainment. Warcraft and Battle.net are trademarks of Blizzard Entertainment, Inc. The app only reads the game's screen and sends it normal key presses. It doesn't modify the game or read its memory.

## License

MIT, see [LICENSE](LICENSE).
