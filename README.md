# WC3 Replay Seek

Set a replay time and let your **Warcraft III: Reforged** replay find it for you. Then watch back what you saw and clip the best parts.

You open a replay and type the time you want to see. The app fast-forwards the replay **in the background**, so you can tab out, and pauses it exactly at that time. It tells you when it's there. Everything you watch is recorded, so you can easily go back through it later and cut a clip for Discord.

Why: Warcraft III replays can't jump to a time or rewind, and they stop playing as soon as you tab out of the game.

---

## Quick start

No installing, no Python, no commands. Just download and double-click.

1. Go to **[Releases](../../releases/latest)** and click **`WC3-Replay-Seek-win64.zip`** to download it.
2. Find the zip in your **Downloads** folder, **right-click it → Extract All… → Extract**.
3. Open the new folder and **double-click `WC3 Replay Seek.exe`**.
   *If Windows says "Windows protected your PC", click **More info → Run anyway**. That shows up for any new program that isn't signed.*
4. Optional: right-click `WC3 Replay Seek.exe` → **Show more options → Send to → Desktop (create shortcut)** to start it from your desktop next time.

Then:

1. **Open a replay:** double-click it in the list on the right, or drag a `.w3g` file onto the window.
2. **Type a time** (for example `0 : 45 : 00`) and press **Go**. Tab out and do something else. When it pings, the replay is paused right there.

To remove it, just delete the folder.

---

## How it works

### Opening a replay

Double-click a replay in the **Replays** list, or drop a `.w3g` file on the window or on the app's icon. The app:

1. copies the file into your Warcraft III replay folder (if it isn't there already),
2. starts Warcraft III through **Battle.net**, so you're logged in (or uses the game if it's already open on the main menu),
3. opens **Replays** and presses **Watch** for you.

If you typed a time first, it goes straight there once the replay has loaded.

**Game language:** pick your Warcraft III language top-right (**EN** / **DE**). English is the default. If nothing is picked yet and your game is installed in German, it starts on DE. German menu support is new and not yet tested on a real German client. If the app can't find the menu, it asks you to open the replay yourself and takes over as soon as it plays. It also saves a screenshot to `Documents\WC3 Replay Seek\diagnostics`, so please send that file if it happens.

### Going to a time

Type **hours : minutes : seconds** and press **Go** (or Enter). `61` minutes works and means 1:01:00.

- The replay runs at **64x** while you're in another window, and the app reads the game's clock as it goes.
- It slows down just before the target and **pauses exactly on it**.
- You get a **sound, a flashing taskbar icon and a small popup**. Click the popup to jump to the game. Click **⏰ notify on** to turn this off.
- **Stop** halts it wherever it is. **Restart** starts the replay over from 0:00, which you need to go backwards. Replays can only play forwards.

### Recording what you watch

While a replay is playing, the app records the game window by itself (**● AUTO REC**, red with a timer while recording). It stops when you leave the replay. Click the badge to switch automatic recording off or on.

The **5 newest recordings** are kept and older ones are deleted automatically, so it never fills up your disk.

### Making a clip

1. Go to the **Clips** tab, pick a recording and press **✂ Cut a clip**. The clip editor opens.
2. Find the moment: click or drag on the timeline, hover over it for a preview, or press **Play**.
3. Set **START** and **END**: type a time (e.g. `1:00` and `1:30`), drag the gold handles, or press **◆ here** at the current spot. Times are the recording's own time, from 0:00 to its length.
4. **▶ Preview** plays just that part, and **↻ Loop** repeats it.
5. Choose a size (**Discord 10 MB**, Nitro Basic 50 MB, Nitro 500 MB or full quality) and press **✂ Make clip**.

The clip then:

- is **saved** and shows up at the top of **Your clips** in the main window,
- is **copied**, so you can paste it straight into Discord with **Ctrl+V**.

From **Your clips** you can **drag a clip** straight into Discord, a chat or a folder, or **Copy**, **Play**, **Show in folder** or **Delete** it. Clips are kept until you delete them.

### Keyboard shortcuts in the clip editor

| Key | Does |
|---|---|
| Space | Play / pause |
| ← / → | Back / forward 5 seconds (Shift: 30 s) |
| I / O | Set start / end at the current spot |
| L | Loop the clip |
| F | Full size |

---

## Where things are saved

| What | Where |
|---|---|
| Replays you drop in | your Warcraft III replay folder (`Documents\Warcraft III\BattleNet\<your id>\Replays`) |
| Recordings (last 5) | `Videos\WC3 Replay Seek` |
| Your clips | `Videos\WC3 Replay Seek\clips` |

Nothing is uploaded anywhere.

---

## Requirements and limits

- **Windows 10 (version 2004 or newer) or Windows 11**, 64-bit. Recording needs a recent Windows 10 or Windows 11.
- **Warcraft III: Reforged** through Battle.net.
- **The game must be in English** for automatic replay opening (the app looks for the menu words and uses the R and W shortcuts). Going to a time works however the replay was opened.
- Windows needs text recognition for at least one installed language. Ordinary English, Danish, German and similar Windows installs have it. The app uses it to read the game's clock.
- If you run Warcraft III **as administrator**, run this app as administrator too, or Windows blocks its key presses.
- 64x is as fast as the game goes and it depends on your CPU, so a long jump still takes a while. It's just much quicker than watching.

---

## Under the hood

- **Background playback:** the app sends Warcraft III the same window messages it gets when it's the active window, so it doesn't pause. The speed and pause keys (`+`, `-`, `P`) are sent the same way.
- **Reading the clock:** the "Elapsed Time … at 64X Speed" line in the replay panel is read with Windows' built-in OCR a few times a second.
- **Recording:** ffmpeg captures the game window (Windows Graphics Capture) and encodes it on the graphics card when an NVIDIA card is present. A small log maps each moment of the video to the replay's clock.

The app never changes the game's files or memory. It only looks at the screen and presses keys.

---

## For developers

*You don't need any of this to use the app. It's only for changing the code.*

Run it from source with Python 3 (tested with 3.14):

```
pip install -r requirements.txt
pythonw "WC3 Replay Seek.pyw"
```

`build.bat` builds the exe with PyInstaller, runs its self-test (`WC3 Replay Seek.exe --selftest out.json`) and zips it into `release\`.

## Third-party software

- **ffmpeg** is included in the release for recording and clips. It's licensed under the GPL. Source code: <https://ffmpeg.org/download.html>. The build comes from [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg).
- Pillow, tkinterdnd2 (tkdnd), PyWinRT and Python, each under its own open-source licence.

## Disclaimer

Not affiliated with or endorsed by Blizzard Entertainment. Warcraft and Battle.net are trademarks of Blizzard Entertainment, Inc.

## License

MIT, see [LICENSE](LICENSE).
