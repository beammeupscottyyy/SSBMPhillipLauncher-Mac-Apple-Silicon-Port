# macOS (Apple Silicon) port plan: SSBM Phillip Launcher

Target: MacBook M3, macOS 14.1.1 (23B2082), arm64. Goal: a native `.app` (arm64) that does
everything the Windows build does: *On this PC* and *Over Slippi Direct*.
Status legend: `[ ]` todo, `[x]` done. Work phase by phase and tick boxes as you go.

## 1. Research findings (verified on this machine, 2026-12-09)

**Architecture.** A PySide6 (Qt) window (`launcher/app.py`, 1301 lines) starts a separate bot
process (`launcher/bot_runner.py`) with `QProcess`. The bot loads an ONNX model from
slippi-ai, drives Slippi Dolphin through libmelee, and reports JSON lines on stdout. Small
helpers: `common.py` (paths, settings, accounts, Dolphin discovery) and `unthrottle.py`
(Windows-only ctypes). Packaging is PyInstaller + Inno Setup (Windows only).

**Dependencies on arm64 + Python 3.12** (tested with `uv`, all install and import):

| Package | Result |
|---|---|
| slippi-ai @ pinned commit 5ada33e (`[onnx,gui]`) | installs, pure Python |
| melee (libmelee) 0.48.0 | has Darwin paths and FIFO pipes: no pywin32 needed |
| onnxruntime 1.32 | arm64 wheel; providers: CoreML + CPU |
| pyarrow, numpy, dm-tree, pyenet-vladfi, psutil, py-ubjson | arm64 or universal2 wheels |
| PySide6 6.12.1 | **BREAKS on macOS 14.1**: built for 14.4+ (`_os_sync_wait_on_address`). **6.9.3 works.** |
| pyinstaller 6.22 | installs, supports `BUNDLE` for `.app` |

**Blocker found:** pin `pyside6-essentials==6.9.3` and `shiboken6==6.9.3` (or upgrade macOS to 14.4+).
`import app` already succeeds on macOS with that pin (ctypes Windows calls are only reached at runtime).

**Slippi Dolphin on this Mac** (installed by Slippi Launcher): both Stable (`netplay/Slippi Dolphin.app`)
and Mainline beta (`netplay-beta/Slippi_Dolphin.app`, 4.0.0-mainline-beta.9) are **x86_64**.
They run under Rosetta 2. The launcher and the bot (inference) are native arm64; only Dolphin is translated.
The plan must not try to replace Dolphin. If Slippi ships an arm64 Dolphin later, nothing changes in our code.

**macOS paths** (libmelee/slippi-ai already encode these):
- Slippi Launcher data: `~/Library/Application Support/Slippi Launcher` (`Settings`, `netplay`, `netplay-beta`). Present here.
- Dolphin: `<folder>/Slippi Dolphin.app/Contents/MacOS/Slippi Dolphin` (Stable) or `Slippi_Dolphin.app/.../Slippi_Dolphin` (Mainline).
- Dolphin user dir: `~/Library/Application Support/com.project-slippi.dolphin/{netplay,netplay-beta}/User`. Present here.
  slippi-ai flags this path as "not tested in a while": verify in Phase 3.
- Model cache (slippi-ai): `~/.cache/phillip/models`. Launcher data: use `~/Library/Application Support/SSBMPhillipLauncher`.
- Controller input: libmelee writes to FIFOs in the Dolphin home's `Pipes/` dir (per Dolphin profile, not global).

**Windows-only code to replace** (file: what, Mac replacement):
- `common.py` `DATA`/`SLIPPI_LAUNCHER`: `LOCALAPPDATA`/`APPDATA` → `~/Library/Application Support/...` on darwin.
- `common.py` `ISHIIRUKA_EXE`/`MAINLINE_EXE`/`dolphin_exe`/`is_mainline`: `.exe` names → `.app` bundles (see above); `dolphin_exe` must return the inner Mach-O.
- `common.py` `runner_command`: `phillip-bot.exe`/`pythonw.exe` → `phillip-bot` next to the app binary / `python`.
- `common.py` `bot_pipes_taken`: Windows pipe name clash does not exist on macOS (pipes per profile) → return False. Keep "another Dolphin open" only as a soft warning via `pgrep`.
- `unthrottle.py` (all): EcoQS throttling → macOS App Nap/QoS. Run Dolphin under `caffeinate -i`/`taskpolicy`, or set `NSAppSleepDisabled` for the bot's Dolphin. `minimize_windows` → `osascript` hide by pid (needs Automation permission prompt).
- `app.py:216-235` `close_leftover_dolphins`, `close_slippi_dolphins`: PowerShell/`taskkill` → `pgrep -f libmelee_` + `kill`, `pkill -f "Slippi.*Dolphin"`.
- `app.py:1074` `CREATE_NO_WINDOW` modifier, `app.py:1191` `taskkill /T`: guard by platform; use process-group kill (`os.killpg`) or `psutil` children.
- `app.py:1255-1270` `restore_dolphin` (user32): → `osascript` activate by pid.
- `app.py:1286-1287` AppUserModelID + mutex: skip on darwin; optional single-instance via `QLockFile`.
- `app.py` STYLE (lines 29, 35, 67): Segoe UI/Cascadia/Consolas → `-apple-system`/`Menlo`; check pt sizes (Qt on macOS renders ~1.0x Windows 10.5pt text smaller).
- `bot_runner.py`: imports `unthrottle` (guard), `_is_mainline` monkeypatch uses exe name (fix via `common.is_mainline`), uses stop-file (fine on macOS).
- `packaging/*`: PowerShell + Inno Setup + `.ico` → shell script + `BUNDLE` + `.icns` + DMG.
- Docs: README (Windows 10/11 only, `%LOCALAPPDATA%`), THIRD_PARTY (pywin32 not shipped on macOS).

## 2. Plan

### Phase 0: dev environment (small)
- [x] `brew install python@3.12` or use `uv` (already installed: `~/.local/bin/uv`). `uv venv --python 3.12 .venv`.
- [x] Create `requirements-macos.txt`: same slippi-ai pin + `pyside6-essentials==6.9.3`, `shiboken6==6.9.3`. Leave `requirements.txt` for Windows.
- [x] Add `.venv/` ignored; `*.dmg`, `*.app/` added.
- [x] Confirm Rosetta: `/usr/bin/pgrep oahd` (install with `softwareupdate --install-rosetta --agree-to-license` if missing).
- Done when: `QT_QPA_PLATFORM=offscreen python -c "import app"` works from `launcher/` (already true).

### Phase 1: platform layer in `common.py` (core, do first)
- [x] Add `IS_MAC = sys.platform == 'darwin'`, `IS_WIN`.
- [x] Path constants per platform (see findings).
- [x] `dolphin_exe`, `is_mainline`, `dolphin_folder`, `launcher_account_file` (user.json lives in `<Dolphin home>/Slippi/user.json`: verify exact mac location with `find ~/Library/Application\ Support -name user.json`).
- [x] `runner_command`, `bot_pipes_taken` (False on mac).
- Done when: on this Mac `common.dolphin_folder()`, `launcher_iso()` and `launcher_account()` return real values (the ISO is set in Slippi Launcher's `Settings`).

**Phase 0-1 result (done):** `requirements-macos.txt` added; `common.py` has `IS_MAC`/`IS_WIN`, mac paths, `.app` Dolphin discovery, `dolphin_user_files()`.
Verified on this Mac: Dolphin found (Stable `netplay`), account read. `user.json` on macOS is at
`~/Library/Application Support/com.project-slippi.dolphin/<netplay|netplay-beta>/User/Slippi/user.json`; Stable here keeps it at `com.project-slippi.dolphin/Slippi/user.json` (both handled).
Note: the ISO is at `/Users/kg/Movies/ssbmvanilla.iso`; Slippi Launcher still points to a missing `~/Desktop` path, so set the ISO in this launcher's Settings (⚙, "Melee ISO") for Phase 3.

### Phase 2: process control (`app.py`, `unthrottle.py`)
- [x] New `launcher/platform_mac.py` + `platform_win.py`, via the `launcher/osplatform.py` dispatcher (not `platform.py`: it would shadow the stdlib) exposing: `close_leftover_dolphins`, `close_slippi_dolphins`, `kill_tree(pid)`, `unthrottle(pid)`, `minimize_windows(pid)`, `restore_window(pid)`, `no_window_modifier`.
- [x] `app.py` and `bot_runner.py` call that interface only; no direct ctypes/taskkill left.
- [x] Qt fonts + stylesheet pass for macOS; high-DPI check (Retina).
- Done when: no `ctypes.WinDLL`/`taskkill`/`powershell` reachable on darwin (`grep`), Start/Stop leaves no Dolphin running (`pgrep -il dolphin`).

**Phase 2 result (done):** `app.py`/`bot_runner.py` call only `osplatform.*`; no ctypes/taskkill/powershell left in them. macOS: `pkill -f` for Dolphins (bot-only pattern `libmelee_`), `psutil` kill tree, `taskpolicy -B -p` + `caffeinate -i -w` as unthrottle, `osascript` System Events for hide/show. Fonts: system UI font + Menlo; all `pt` sizes scaled 1.25x on macOS. Verified offscreen: window renders, Dolphin + ISO detected, kill_tree/unthrottle work. Windows path moved unchanged (untested here). Unverified until Phase 3: osascript permission prompt, whether unthrottle actually keeps a covered Dolphin at 60fps.

### Phase 3: run it for real (no packaging yet)
- [ ] `On this PC` mode: `cd launcher && python app.py`; pick Bronze, Fox; confirm Dolphin opens at character screen, controller on your port works, bot plays. Check the temp-profile copy (`copy_home_directory`) finds the mac Dolphin User dir.
- [ ] Headless smoke test with `bot_runner.py --test-cpu 3` (games start by themselves) and read JSON lines for `game_start`/`game_end`.
- [ ] `Over Slippi Direct`: second Slippi account, play the bot from another machine/Wii; confirm bot searches again after each game.
- [ ] Performance: ONNX provider CPU vs CoreML (`eval_lib`/`onnx_policies` pick providers; measure frame-time of the 18-frame reaction budget; stay on CPU if CoreML adds latency). Check Dolphin stays at 60fps when covered (App Nap fix).
- Done when: 3 consecutive games without error in each mode; clean Stop.

**Phase 3 result (partial, headless):** `bot_runner.py --mode pc --test-cpu 3` with Fox model `fox_d18_imitation_v3` (cached in `~/.cache/phillip/models`) on **Stable** Dolphin (`netplay`) works end to end on this M3: Dolphin starts under Rosetta, bot reaches the character screen, stage select, game start on Battlefield, and Stop closes Dolphin cleanly (also with the copied user profile).
Bugs found and fixed: (1) `is_mainline` got the program path, not the folder (libmelee passes `.../Contents/MacOS/...`); (2) **Dolphin's Slippi ENet server ignores the first connect attempt on macOS**, the second succeeds: `bot_runner.py` patches `SlippstreamWorker.connect` to retry (done at import time, because macOS multiprocessing uses "spawn").
**Open:** (a) **Mainline (Beta) Dolphin 4.0.0-mainline-beta.9 segfaults when libmelee configures a controller** (`ControllerEmu::NumericSetting::SaveToIni`); without a controller it runs. Use Stable until investigated, and warn in the UI/README. (b) Not yet tested: human controller feel, Direct mode, GUI Start button end to end, 60fps while covered, CoreML vs CPU, osascript permission prompt (Accessibility/Automation: `osascript` hide/show failed with "not allowed assistive access" in headless tests, so the launcher must treat it as optional).
Debug aid: env `SSBM_CLEAN_PROFILE=1` makes `bot_runner.py` start from a clean Dolphin profile.
### Phase 4: packaging (`.app` + DMG)
- [x] `packaging/launcher_mac.spec` (copy `launcher.spec`): `BUNDLE(coll, name='SSBM Phillip Launcher.app', icon='launcher/assets/icon.icns', bundle_identifier='com.2gifts.ssbmphillip', info_plist={'NSHighResolutionCapable': True, 'LSMinimumSystemVersion': '12.0'})`; second program `phillip-bot` (console=True, no `.exe`); `collect_dynamic_libs('onnxruntime')`; keep excludes.
- [x] Make `.icns` from `icon.png` (`sips` + `iconutil`).
- [x] `packaging/build.sh`: venv → install requirements-macos → PyInstaller → ad-hoc `codesign --force --deep -s -` → `hdiutil create` DMG + SHA256. Target arm64 only (`target_arch='arm64'`).
- [x] Verify bundled bot path: `runner_command` must resolve `Contents/MacOS/phillip-bot` when `sys.frozen`; `ASSETS` via `sys._MEIPASS` (in `Contents/Frameworks` or `Resources`: test).
- [x] Unsigned-app note in README: right-click → Open, or `xattr -dr com.apple.quarantine "SSBM Phillip Launcher.app"`. Proper signing/notarization needs an Apple Developer ID ($99/yr): optional.
- Done when: the DMG-installed app, on a clean user without the venv, completes Phase 3 *On this PC*.

**Fork merge (done):** `beammeupscottyyy/SSBMPhillipLauncher` merged into `macos-port`: model selection fixes (selection/launch in step, Start/Stop race guard), "Bot plays"/"Bot plays as"/"You play" panels kept in step, own models folder, Match my play setup, speed test, catch-up, speed/guessed-frame trace. Windows/CUDA/GTX-only files removed (`.bat`, `.ps1`, `requirements-cuda.txt`).
**Apple GPU:** CoreML is offered in the speed test and Settings > Runs on. Measured on this M3 Pro with the `gold` model: CoreML 10.8 ms/frame vs CPU 4 threads 4.5 ms: the automatic speed test picks the CPU (Accelerate/NEON), which is well inside the 16.7 ms frame. Dolphin itself renders on the GPU (Metal via MoltenVK). CoreML provider options (MLComputeUnits) can't be set: slippi-ai hashes provider entries.
**Phase 4 result (done):** `packaging/launcher_mac.spec` + `packaging/build_mac.sh [--install]` build `dist/SSBM Phillip Launcher.app` (arm64, ad-hoc signed, ~293 MB, two programs in Contents/MacOS), installed at `/Applications/SSBM Phillip Launcher.app`. Packaged `phillip-bot` verified playing a full game vs a CPU on Stable Dolphin.
### Phase 5: docs, license, CI (small)
- [ ] README: add macOS section (requirements: Apple Silicon, macOS 12+, Rosetta, Slippi Launcher, NTSC 1.02 ISO), paths, first-launch Gatekeeper steps, troubleshooting (Rosetta, "Required update available").
- [ ] THIRD_PARTY/licenses: drop pywin32 for mac build; add any new libs.
- [ ] Optional: GitHub Actions `macos-14` runner builds DMG on tag.
- [ ] Commit in small steps on branch `macos-port`; do not push or open a PR without asking.

### Key risks
1. **Dolphin is Intel-only** (Rosetta): expected, but measure Mainline vs Stable speed. Fallback: recommend Stable.
2. **Dolphin user-dir/user.json location on mac** is unverified: Phase 1 check.
3. **PySide6 vs macOS 14.1**: pinned 6.9.3; frozen app inherits the minimum OS from the wheels. Re-test after any upgrade.
4. **Background throttling** of the covered Dolphin (App Nap): Phase 3 measurement.
5. **Osascript Automation prompts** for minimize/restore: make them optional, fail silently.
6. **Unsigned app** friction: documented, signing optional.
7. libmelee mac path code is lightly tested upstream: expect small patches via the existing monkeypatch in `bot_runner.py`, not forks.
