# SSBM Phillip Launcher: Mac Apple Silicon Port

A native **Apple Silicon (arm64) macOS** port of the SSBM Phillip Launcher, which runs
[slippi-ai](https://github.com/vladfi1/slippi-ai)'s Phillip bots (by vladfi1). It is built on
[beammeupscottyyy's fork](https://github.com/beammeupscottyyy/SSBMPhillipLauncher) (own models, speed test, selection fixes)
of [2gifts/SSBMPhillipLauncher](https://github.com/2gifts/SSBMPhillipLauncher). Unofficial: not affiliated with vladfi1,
Project Slippi or Nintendo. MIT licence, see LICENSE and THIRD_PARTY.md.

The sections below keep the fork's original README (v1.1.1-xp1, Windows instructions).

# SSBM Phillip Launcher (beammeupscottyyy fork), v1.1.1-xp1

## macOS (Apple Silicon) build

Needs an M-series Mac, macOS 12 or newer, Rosetta (Slippi Dolphin is Intel-only), Slippi Launcher set up with
your Melee 1.02 ISO. Use the **Stable** Slippi Dolphin (the Beta/Mainline Dolphin crashes when a controller is set up).
Build and install: `packaging/build_mac.sh --install` (uses `uv`), then open **SSBM Phillip Launcher** from Applications.
First open of a build from elsewhere: right-click > Open. The bot runs on the CPU unless the speed test finds the
Apple GPU (CoreML) faster. Data: `~/Library/Application Support/SSBMPhillipLauncher`. See `PORT_MACOS_PLAN.md`.


A fork of [2gifts/SSBMPhillipLauncher](https://github.com/2gifts/SSBMPhillipLauncher): play
[slippi-ai](https://github.com/vladfi1/slippi-ai)'s Phillip bots (by vladfi1) on your PC, or from a Wii
over Slippi Direct. This fork runs the bots the way slippi-ai's own code does, adds NVIDIA CUDA
support (GTX cards and Windows 10 included), and fixes several crashes. The original README is
further down.

## Download and play (no setup)

1. Download **`SSBMPhillipLauncher-v<version>-win64-cuda-<date>.zip`** from
   [Releases](https://github.com/beammeupscottyyy/SSBMPhillipLauncher/releases/latest).
2. Extract it anywhere, open the folder and double-click **SSBM Phillip Launcher.exe**.
   No Python, no .bat files, nothing to install. Keep the folder together: the .exe needs
   `_internal` and `phillip-bot.exe` next to it.
3. Pick a bot, choose **You play** (top left), press **Start**. The first Start downloads that bot.

The release is the NVIDIA (CUDA) build: on an NVIDIA card the bot runs on the GPU (about 6 ms per
frame on a GTX 1650), and on other PCs on the CPU. It is large (about 1.3 GB) because it carries
NVIDIA's CUDA and cuDNN runtime. Logs are in `%LOCALAPPDATA%\SSBMPhillipLauncher\logs`;
`app-crash.log` there records any crash of the window.

## New in 1.1.1-xp1

- **No more crash when closing during a speed test or download.** Closing the window while a
  background job ran ended in a Qt fatal error ("QThread: Destroyed while thread is still
  running"); the window now exits cleanly.
- **Start/Stop is safe to click quickly.** A speed test or download from an earlier Start can no
  longer start a bot after Stop (rapid clicks could start several).
- **Faster first Start.** The speed test stops early once a fast NVIDIA GPU wins (about 10 s
  instead of over a minute).
- **"Bot plays" (left) and "Bot plays as" (right) stay in step**, both ways.
- **Ready-to-run releases.** `packaging\build.ps1` builds the .exe and two versioned zips:
  `...-win64-cuda-<date>.zip` (extract and double-click) and `...-source-<date>.zip`.
  `-PackageOnly` re-zips an existing build.

## Run from source instead

1. Install Python 3.12 or newer: `winget install Python.Python.3.12`.
2. Download the source and double-click **Start Phillip Launcher.bat** (first start sets up
   Python and slippi-ai in `.venv`, a few minutes; steps go to `setup.log`).
3. NVIDIA card: click **Install CUDA support** when the launcher offers it (or run
   `Install CUDA support.bat`), then restart the launcher.
4. Build the .exe and release zips yourself: `powershell -ExecutionPolicy Bypass -File packaging\build.ps1`
   (uses `.venv-cuda` when it exists, for the CUDA build).

## What's different

| Change | Where |
| --- | --- |
| **Your own models.** Settings > Your models folder (Find looks for `slippi-ai*` folders on your Desktop, Documents, Downloads). `.onnx` files play directly. `.pkl` files are listed and `tools\convert_pkl.ps1` converts them | `local_models.py` |
| **Match my play setup.** Reads your `play` script and copies its temperature, name tag, console delay, Dolphin, ISO, provider and model file | Settings, `playsetup.py` |
| **Same settings as slippi-ai, now adjustable.** Temperature, name tag, Direct and local console delay, Runs on (GPU/CPU), the bot's Dolphin (Stable, Beta or any folder) | Settings > Advanced |
| **GPU.** Built with slippi-ai's `winml` extra like xpilot's own app (TensorRT-RTX on RTX cards). Falls back to CPU-only if it won't install | `requirements.txt` |
| **GPU check and fix.** On start: your GPU, Windows version and why the GPU isn't used (runtime missing, not RTX, Windows older than 11 24H2, old driver), with a one-click fix | `speed.py`, window |
| **Speed test.** Times TensorRT-RTX, CUDA, DirectML and the CPU with 1/2/4/8 threads on the bot you picked; uses the fastest (Settings > Runs on: Automatic) | `speed.py`, `common.speed_choice` |
| **CUDA option.** `Install CUDA support.bat` sets up onnxruntime-gpu in `.venv-cuda` (CUDA 13, or CUDA 12 for GTX 900/1000 and older drivers) | `tools\install_cuda.ps1` |
| **Catch-up.** If the bot's answer is late, it holds its last input for that frame instead of slowing the game (a slowed game lags over Direct and makes the bot react to guesses) | `speed.CatchUp`, Settings |
| **Speed check.** The model's own time per frame every 30 s and per game, plus frames held by catch-up; yellow above 12 ms, red above 16.7 ms | `phillip_trace.py`, window |
| **Guessed frames.** Counts rollback frames over Direct (the bot reacted to a guess of where you were) and says when to raise your own delay | same |
| **Bot's own buffer.** Shows model delay minus console delay; warns under 3 frames and blocks a delay above the model's | model card |
| **Right bot for you.** "You play" is required; bots trained against your character come first; a warning before playing one that never faced it; imitation bots and Bronze to Gold behind "Show more" | model list |
| **Auto-pick.** Each game, loads the newest bot trained against the character you picked | checkbox under the bot |
| **What's running.** Model file, sha256, delays, temperature, name tag, provider in the log and the Ready box | window |
| **No crash on a missed game start.** The bot resets itself instead of crashing or keeping last game's ports; a lost Dolphin connection gives a clear message | `bot_runner.py` |
| **Priority and minimizing are options** so you can test whether they matter | Settings |
| **Comparison tools** | `tools\` (see `tools\README.md`) |

Defaults are slippi-ai's own (temperature 1.0, model's name tag, console delay 15 over Direct and 2 on
one PC), so nothing changes how the bot plays until you change a setting or import your play script.

---

# SSBM Phillip Launcher

**Practice Super Smash Bros. Melee against Phillip**, the AI bots from
[slippi-ai](https://github.com/vladfi1/slippi-ai) by vladfi1: on your PC, or from a real Wii and CRT
with [SlippWii](https://github.com/2gifts/SlippWii). Pick a bot, press Start, play.

![SSBM Phillip Launcher](docs/screenshot-pc.png)

> SSBM Phillip Launcher is an unofficial, free and open-source launcher. It is not made by or
> affiliated with vladfi1, Project Slippi or Nintendo. The bots are vladfi1's; the launcher only
> downloads and runs them for you.

## What you need

- A Windows 10 or 11 PC.
- [Slippi Launcher](https://slippi.gg), set up with your Melee NTSC 1.02 ISO. (Open it and click
  **Play** once.) The bot plays in Slippi's Dolphin, Stable or Beta: whichever Slippi Launcher is
  set to.
- To play from a Wii: [SlippWii](https://github.com/2gifts/SlippWii) on the Wii, and a second, free
  Slippi account for the bot (see below).

## Install

1. Download **`SSBMPhillipLauncher-Setup-x.y.z.exe`** from
   [Releases](https://github.com/2gifts/SSBMPhillipLauncher/releases/latest) and run it.
2. Windows may say *"Windows protected your PC"*: the installer isn't signed. Click **More info**,
   then **Run anyway**.
3. Open **SSBM Phillip Launcher** from the Start menu or your desktop.

No admin rights needed. (Prefer no installer? The release also has a portable zip: extract it and
run `SSBM Phillip Launcher.exe`.)

## Pick a bot

The list on the left has every published bot:

- **Difficulty levels**, Bronze to **Super Grandmaster** (the strongest): one bot that plays 18
  characters. Choose its character under *Bot plays as*.
- **Character specialists**, such as *Fox vs Marth* or *Falco ditto*: trained for one matchup. Use
  *You play* to find the ones trained against your character.

A bot downloads the first time you start it (20 to 200 MB). To get them all at once, click
**Download all** under the list: you can keep playing while they download. Every bot has a human-like reaction
time of 18 to 24 frames, so it won't react inhumanly fast.

## Play on this PC

1. Choose **On this PC**, and the port your controller is in.
2. Press **Start**. Dolphin opens at the character screen.
3. In Dolphin, pick your character, press Start, and pick the stage. The bot picks its own
   character.

Your controller works as it does in your own Slippi Dolphin. No Slippi account or internet needed.

Close your own Slippi Dolphin first: only one can be open while the bot plays. (The launcher
offers to close it for you.)

## Play from your Wii (or another PC) over Slippi Direct

![Over Slippi Direct](docs/screenshot-direct.png)

The bot runs on your PC and plays you online, like any Slippi opponent.

1. Choose **Over Slippi Direct**, and type **your connect code**: the one your Wii (or other PC)
   plays with.
2. **The bot needs its own Slippi account**, a different one from yours. You can't search for
   yourself. Click **Set up** next to *Bot's account* and follow the steps:
   - In Slippi Launcher, log out and create a new free account (any name, like "MyPhillip").
   - Click **Use Slippi Launcher's account**.
   - Log back in to your own account in Slippi Launcher.

   You only do this once: the launcher keeps the bot's login on this PC.
3. Press **Start**. When the green **Ready!** box shows, go to **Online Play → Direct** on your Wii
   and enter the bot's code shown there.

The bot searches for you again after every game. On the Wii, SlippWii plays the bot smoothly: the
bot sends its inputs early, so your Wii doesn't wait on it.

**Please use Direct only.** Never bring bots to Slippi's Ranked or Unranked: that's vladfi1's and
the Slippi community's rule.

## Settings (⚙)

- **Melee ISO**: leave empty to use Slippi Launcher's.
- **Bot's stage pick** (over Slippi Direct): Battlefield by default. Bots play Pokémon Stadium
  poorly.
- **Over Slippi Direct**: save replays, minimize the bot's Dolphin, and the bot's input delay. The
  default of 15 frames gives the smoothest online games and doesn't change your own delay.

## Problems?

- **The yellow box says something is missing:** do what it says (install Slippi Launcher, or set
  your ISO), then come back.
- **"Slippi Dolphin is open" / the bot is stuck before the character screen:** close every other
  Slippi Dolphin window (yours, or one a bot or tool opened), then press Stop and Start again.
- **Dolphin says "Required update available":** open Slippi Launcher and let it update Dolphin,
  then press Stop and Start again. The launcher uses the Dolphin of the release channel Slippi
  Launcher is set to (*Settings → Netplay Dolphin Release Channel*).
- **"That is your account":** the bot needs a second Slippi account (see above).
- Anything else: [open an issue](https://github.com/2gifts/SSBMPhillipLauncher/issues) with the log
  (**Show log** in the app, or the newest file in `%LOCALAPPDATA%\SSBMPhillipLauncher\logs`).

## Credits

- **Phillip / slippi-ai** by [vladfi1](https://github.com/vladfi1): the bots and everything that
  runs them. Watch it play on [twitch.tv/x_pilot](https://twitch.tv/x_pilot).
- **libmelee** by altf4 and vladfi1, and **Slippi** by Project Slippi.
- Licence: MIT (see [LICENSE](LICENSE)); the bundled libraries and their licences are in
  [THIRD_PARTY.md](THIRD_PARTY.md) and [licenses](licenses).
