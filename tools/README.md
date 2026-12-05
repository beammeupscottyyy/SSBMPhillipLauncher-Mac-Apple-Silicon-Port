# Comparing the launcher with your slippi-ai setup

All of these run on Windows from the launcher folder, after **Start Phillip Launcher.bat** has run once (it makes
`.venv`). Python commands below use `.venv\Scripts\python`.

## 1. The quick report: `compare.ps1`

```powershell
powershell -ExecutionPolicy Bypass -File tools\compare.ps1 `
  -PlayModel "C:\path\to\slippi-ai_windows\<model file>" `
  -LauncherModel falco_d21_vs_marth `
  -PlayScript "C:\path\to\slippi-ai_windows\<play script>" `
  -Traces "$env:LOCALAPPDATA\SSBMPhillipLauncher\logs\trace-direct-....jsonl", official-direct.jsonl `
  -Replay "<a .slp of a game vs the launcher's bot>"
```

Pass only what you have. It answers: same model file (sha256)? which settings your play script uses?
how fast and on time each setup was (traces)? and whether the bot pressed what the model picks on the
frames the replay shows (replay check). The report opens when done.

## 2. Traces: same games, both setups

- Launcher: Settings > Advanced > **Write a per-frame trace**. Traces go to
  `%LOCALAPPDATA%\SSBMPhillipLauncher\logs\trace-*.jsonl`.
- xpilot's code path, same model and settings:

```powershell
# on this PC (the loop of slippi-ai's own app and eval_two.py)
.venv\Scripts\python tools\official_trace.py --mode pc --model <file.onnx> --char FALCO --human-port 1 --trace official-pc.jsonl
# over Slippi Direct (the loop of slippi-ai's scripts\netplay.py)
.venv\Scripts\python tools\official_trace.py --mode direct --model <file.onnx> --char FALCO `
  --connect-code ABCD#123 --user-json "$env:LOCALAPPDATA\SSBMPhillipLauncher\bot-account.json" --trace official-direct.jsonl
```

Add `--temperature`, `--name` and `--online-delay` to match your play script. Then:

```powershell
.venv\Scripts\python tools\compare_traces.py launcher.jsonl official.jsonl --out report.md
```

Play the same stage and character, 3 to 5 games each. Do four runs to tell the causes apart:
A `.\play` on one PC, B launcher on one PC, C launcher over Direct, D `official_trace.py` over
Direct. A vs B tests the launcher, B vs C tests Direct, C vs D tests the launcher over Direct.

## 3. Replay check (no Dolphin)

```powershell
.venv\Scripts\python tools\replay_check.py game.slp --model A.onnx --model2 B.onnx
```

Compares two model files on the same replay (the same bot picks the same input on about 99% of
frames), and finds the frame shift where the bot's real inputs best match the model's picks: 0 is on
time; +k means the inputs landed k frames late.

## 4. Converting a .pkl model

```powershell
powershell -ExecutionPolicy Bypass -File tools\convert_pkl.ps1 "C:\path\model.pkl"
```

Uses slippi-ai's own exporter at the launcher's slippi-ai version, in a separate environment
(about 1.5 GB, needs JAX). Put the .onnx in your models folder.
