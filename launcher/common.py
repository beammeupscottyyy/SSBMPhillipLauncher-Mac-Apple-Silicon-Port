"""Shared pieces of SSBM Phillip Launcher: where things live, settings, the
bot's Slippi account, and Slippi Launcher's Dolphin and ISO.

Everything the launcher keeps is in %LOCALAPPDATA%\\SSBMPhillipLauncher
(macOS: ~/Library/Application Support/SSBMPhillipLauncher):
settings.json, the bot's account (bot-account.json, a copy of a Slippi
user.json), and logs. Models are slippi-ai's own download cache
(%LOCALAPPDATA%\\phillip\\models), shared with vladfi1's app.
"""
import json
import os
import shutil
import sys
from pathlib import Path

APP_NAME = 'SSBM Phillip Launcher'
VERSION = '1.1.1-xp1'
REPO = 'https://github.com/beammeupscottyyy/SSBMPhillipLauncher'
UPSTREAM = 'https://github.com/2gifts/SSBMPhillipLauncher'
FROZEN = getattr(sys, 'frozen', False)

HERE = Path(__file__).resolve().parent
ASSETS = (Path(sys._MEIPASS) / 'assets') if FROZEN else HERE / 'assets'  # noqa: SLF001
IS_WIN = sys.platform == 'win32'
IS_MAC = sys.platform == 'darwin'
_HOME = Path.home()
_MAC_SUPPORT = _HOME / 'Library' / 'Application Support'

if IS_MAC:  # macOS: ~/Library/Application Support/SSBMPhillipLauncher
    _DEFAULT_DATA = _MAC_SUPPORT / 'SSBMPhillipLauncher'
    _SLIPPI_LAUNCHER = _MAC_SUPPORT / 'Slippi Launcher'
elif IS_WIN:
    _DEFAULT_DATA = Path(os.environ.get('LOCALAPPDATA') or _HOME / 'AppData' / 'Local') / 'SSBMPhillipLauncher'
    _SLIPPI_LAUNCHER = Path(os.environ.get('APPDATA', '')) / 'Slippi Launcher'
else:
    _DEFAULT_DATA = Path(os.environ.get('XDG_DATA_HOME') or _HOME / '.local' / 'share') / 'SSBMPhillipLauncher'
    _SLIPPI_LAUNCHER = _HOME / '.config' / 'Slippi Launcher'

DATA = Path(os.environ.get('SSBM_PHILLIP_DATA') or _DEFAULT_DATA)  # (tests: a scratch folder)
SETTINGS_FILE = DATA / 'settings.json'
BOT_ACCOUNT = DATA / 'bot-account.json'
LOG_DIR = DATA / 'logs'

SLIPPI_LAUNCHER = Path(os.environ.get('SSBM_SLIPPI_LAUNCHER') or _SLIPPI_LAUNCHER)  # (tests: a fake one)
# macOS: Slippi Dolphin keeps its user folders here, apart from the launcher's.
MAC_DOLPHIN_HOME = _MAC_SUPPORT / 'com.project-slippi.dolphin'
# Slippi Launcher keeps its netplay Dolphin in 'netplay' (Stable, Ishiiruka:
# "Slippi Dolphin.exe"), or 'netplay-beta' when its release channel is Beta
# (Mainline: "Slippi_Dolphin.exe"). Once Mainline becomes Stable it moves to
# 'netplay'. Only the channel's own Dolphin is kept up to date: the other one
# is out of date and Slippi Online refuses it ("Required update available").
ISHIIRUKA_EXE = 'Slippi Dolphin.exe'
MAINLINE_EXE = 'Slippi_Dolphin.exe'
DOLPHIN_EXES = (ISHIIRUKA_EXE, MAINLINE_EXE)
# macOS: the same two programs are .app bundles, with the program inside.
ISHIIRUKA_APP = 'Slippi Dolphin.app'
MAINLINE_APP = 'Slippi_Dolphin.app'
MAC_DOLPHINS = ((ISHIIRUKA_APP, 'Slippi Dolphin'), (MAINLINE_APP, 'Slippi_Dolphin'))

DEFAULTS = {
    'mode': 'pc',               # 'pc': play the bot on this PC; 'direct': over Slippi Direct
    'opponent_code': '',        # Direct: the connect code the bot searches for (yours)
    'human_port': 1,            # This PC: your controller's port
    'iso': '',                  # empty: Slippi Launcher's Melee ISO
    'stage': 'BATTLEFIELD',     # the bot's stage pick when it gets to pick
    'save_replays': True,       # Direct: keep .slp replays of the games (Slippi's replay folder)
    'online_delay': 15,         # Direct: the bot's own input delay (frames)
    'minimize_dolphin': True,   # Direct: minimize the bot's Dolphin window once it's running
    'model': '',
    'character': '',
    'you_play': '',
    # Matching xpilot's setup (Settings > Advanced). The defaults are slippi-ai's own.
    'local_models_dir': '',     # a folder of your own models, e.g. your slippi-ai setup's
    'temperature': 1.0,         # sampling temperature (slippi-ai default)
    'name_tag': '',             # play style name tag; empty: the model's own
    'provider': '',             # onnxruntime provider; empty: slippi-ai's default (GPU if it can)
    'dolphin_path': '',         # the bot's Dolphin folder; empty: Slippi Launcher's channel
    'local_delay': -1,          # This PC: console delay; -1: min(2, model delay), like slippi-ai's app
    'boost_priority': True,     # Dolphin at Above Normal priority
    'unthrottle': True,         # Windows power throttling off for Dolphin
    'threads': 0,               # onnxruntime CPU threads; 0: from the speed test (or onnxruntime's default)
    'catch_up': True,           # hold the last input instead of slowing the game when an answer is late
    'trace': False,             # write a per-frame trace for tools/compare_traces.py
    'auto_pick': False,         # pick the bot trained against your character, each game
    'show_more': False,         # list imitation bots and the low difficulty tiers
}

STAGES = {
    'BATTLEFIELD': 'Battlefield',
    'FINAL_DESTINATION': 'Final Destination',
    'DREAMLAND': 'Dream Land',
    'YOSHIS_STORY': "Yoshi's Story",
    'FOUNTAIN_OF_DREAMS': 'Fountain of Dreams',
    'POKEMON_STADIUM': 'Pokémon Stadium (the bot plays it poorly)',
}

CHARACTER_NAMES = {
    'FOX': 'Fox', 'FALCO': 'Falco', 'MARTH': 'Marth', 'SHEIK': 'Sheik', 'JIGGLYPUFF': 'Jigglypuff',
    'CPTFALCON': 'Captain Falcon', 'PEACH': 'Peach', 'DOC': 'Dr. Mario', 'POPO': 'Ice Climbers',
    'YOSHI': 'Yoshi', 'SAMUS': 'Samus', 'DK': 'Donkey Kong', 'LUIGI': 'Luigi', 'GANONDORF': 'Ganondorf',
    'MARIO': 'Mario', 'LINK': 'Link', 'YLINK': 'Young Link', 'NESS': 'Ness', 'PIKACHU': 'Pikachu',
    'ZELDA': 'Zelda', 'MEWTWO': 'Mewtwo', 'GAMEANDWATCH': 'Mr. Game & Watch', 'ROY': 'Roy',
    'KIRBY': 'Kirby', 'PICHU': 'Pichu', 'BOWSER': 'Bowser', 'NANA': 'Nana',
}


def character_name(code: str) -> str:
    return CHARACTER_NAMES.get(code, code.title())


def load_settings() -> dict:
    settings = dict(DEFAULTS)
    try:
        settings.update(json.loads(SETTINGS_FILE.read_text(encoding='utf-8')))
    except (OSError, ValueError):
        pass
    return settings


def save_settings(settings: dict):
    DATA.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps(settings, indent=2), encoding='utf-8')


def runner_command() -> list:
    """The bot's process: phillip-bot(.exe) next to the app, or bot_runner.py."""
    if FROZEN:
        return [str(Path(sys.executable).with_name('phillip-bot.exe' if IS_WIN else 'phillip-bot'))]
    python = Path(sys.executable)
    if python.name.lower() == 'pythonw.exe':  # the window has no console; the runner needs stdout
        python = python.with_name('python.exe')
    return [str(python), '-u', str(HERE / 'bot_runner.py')]


def bot_pythons() -> list:
    """Pythons the bot can run in: this one, and .venv-cuda's (Install CUDA support.bat)."""
    if FROZEN:  # phillip-bot.exe --speed runs speed.py
        return [runner_command()[0]]
    main = runner_command()[0]
    out = [main]
    cuda = HERE.parent / '.venv-cuda' / 'Scripts' / 'python.exe'
    if cuda.exists():
        out.append(str(cuda))
    return out


def run_speed_tool(python: str, *args, timeout=300) -> dict:
    """Runs speed.py in its own process (a GPU driver crash can't close the window)."""
    import subprocess
    flags = 0x08000000 if sys.platform == 'win32' else 0
    cmd = [python, '--speed', *args] if FROZEN else [python, '-u', str(HERE / 'speed.py'), *args]
    r = subprocess.run(cmd, capture_output=True, text=True,
                       timeout=timeout, creationflags=flags, cwd=str(DATA),
                       env=dict(os.environ, PYTHONIOENCODING='utf-8'))
    for line in r.stdout.splitlines():
        if line.startswith('@@'):
            return json.loads(line[2:])
    raise RuntimeError((r.stderr or r.stdout).strip()[-600:] or f'speed.py exited with {r.returncode}')


def speed_choice(model_path: str, force=False) -> dict:
    """The fastest way to run this model here, tested once per model file and setup:
    {'provider', 'threads', 'python', 'median', 'p95', 'results'}. Cached in speed.json."""
    st = os.stat(model_path)
    pythons = bot_pythons()
    # Same-size models share an architecture, so one test covers e.g. every 18-character level.
    key = f'{st.st_size}|{"+".join(pythons)}'
    cache_file = DATA / 'speed.json'
    try:
        cache = json.loads(cache_file.read_text(encoding='utf-8'))
    except Exception:
        cache = {}
    if key in cache and not force:
        return cache[key]
    results, errors = [], []
    # CUDA's Python first: when its GPU is fast, the others (~40 s each to test) can't beat it.
    for py in sorted(pythons, key=lambda p: '.venv-cuda' not in p):
        if any('error' not in r and r['provider'] != 'CPUExecutionProvider' and r['p95'] <= 8 for r in results):
            break
        try:
            out = run_speed_tool(py, 'test', '--model', model_path)
            results += [dict(r, python=py) for r in out['results']]
        except Exception as e:
            errors.append(f'{py}: {e}')
    ok = sorted((r for r in results if 'error' not in r), key=lambda r: r['p95'] + r['median'])
    if not ok:
        raise RuntimeError('Speed test failed: ' + ' | '.join(errors))
    choice = dict(ok[0], results=results, errors=errors)
    cache[key] = choice
    cache_file.write_text(json.dumps(cache, indent=1), encoding='utf-8')
    return choice


# ---- Melee and Dolphin ---------------------------------------------------------

def launcher_iso() -> str:
    """The Melee ISO Slippi Launcher is set up with, or ''."""
    try:
        data = json.loads((SLIPPI_LAUNCHER / 'Settings').read_text(encoding='utf-8'))
        path = data['settings']['isoPath']
        return path if path and Path(path).is_file() else ''
    except (OSError, ValueError, KeyError, TypeError):
        return ''


def launcher_settings() -> dict:
    """Slippi Launcher's Settings file (empty if it can't be read)."""
    try:
        data = json.loads((SLIPPI_LAUNCHER / 'Settings').read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def dolphin_exe(folder):
    """The Slippi Dolphin program in a folder, or None (on macOS, the program
    inside the .app bundle)."""
    if not folder:
        return None
    if IS_MAC:
        for app, name in MAC_DOLPHINS:
            path = Path(folder) / app / 'Contents' / 'MacOS' / name
            if path.is_file():
                return path
        return None
    for name in DOLPHIN_EXES:
        if (Path(folder) / name).is_file():
            return Path(folder) / name
    return None


def is_mainline(folder) -> bool:
    """Whether a Dolphin folder (or the Dolphin program itself) is Mainline (Beta) Slippi Dolphin."""
    if folder and Path(folder).is_file():  # libmelee passes the program, deep inside the .app on macOS
        return Path(folder).name in (MAINLINE_EXE, MAC_DOLPHINS[1][1])
    exe = dolphin_exe(folder)
    return exe is not None and exe.name in (MAINLINE_EXE, MAC_DOLPHINS[1][1])


def dolphin_user_files(folder) -> list:
    """Where a Dolphin folder's logged-in Slippi account (user.json) may be,
    most likely first. Windows: next to the program. macOS: Slippi Dolphin
    keeps it under com.project-slippi.dolphin (Stable also in its own
    Slippi folder there)."""
    if not folder:
        return []
    folder = Path(folder)
    if not IS_MAC:
        return [folder / 'User' / 'Slippi' / 'user.json']
    channel = folder.name  # 'netplay' or 'netplay-beta'
    paths = [MAC_DOLPHIN_HOME / channel / 'User' / 'Slippi' / 'user.json']
    if channel != 'netplay-beta':
        paths.append(MAC_DOLPHIN_HOME / 'Slippi' / 'user.json')
    return paths


def dolphin_folder(override: str = ''):
    """override: a Dolphin folder chosen in Settings (used if it has Slippi Dolphin).

    The netplay Dolphin Slippi Launcher plays with (its release channel's,
    so it's up to date), or None if it isn't installed.

    The bot runs this Dolphin, but always with a temporary profile, so the
    player's own Dolphin settings are never changed."""
    if override and dolphin_exe(override):
        return Path(override)
    data = launcher_settings()
    settings = data.get('settings') if isinstance(data.get('settings'), dict) else {}
    beta = bool(settings.get('useNetplayBeta'))
    promoted = bool(data.get('netplayPromotedToStable') or settings.get('netplayPromotedToStable'))
    order = ['netplay-beta', 'netplay'] if beta and not promoted else ['netplay', 'netplay-beta']
    for name in order:
        if dolphin_exe(SLIPPI_LAUNCHER / name):
            return SLIPPI_LAUNCHER / name
    return None


# ---- Slippi accounts -------------------------------------------------------------

def read_account(path):
    """(display name, connect code) of a Slippi user.json, or None."""
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not data.get('playKey') or not data.get('connectCode'):
        return None
    return data.get('displayName') or '', data['connectCode']


def launcher_account_file():
    """The user.json of the account Slippi Launcher on this PC is logged in
    to (in its current Dolphin's folder first), or None."""
    for folder in (dolphin_folder(), SLIPPI_LAUNCHER / 'netplay', SLIPPI_LAUNCHER / 'netplay-beta'):
        for path in dolphin_user_files(folder):
            if read_account(path):
                return path
    return None


def launcher_account():
    """The account Slippi Launcher on this PC is logged in to, or None."""
    path = launcher_account_file()
    return read_account(path) if path else None


def bot_account():
    """The bot's own saved account, or None."""
    return read_account(BOT_ACCOUNT)


def set_bot_account(source) -> tuple:
    """Saves a copy of a Slippi user.json as the bot's account."""
    account = read_account(source)
    if not account:
        raise ValueError('That file is not a Slippi account (user.json).')
    DATA.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, BOT_ACCOUNT)
    return account


def bot_pipes_taken() -> bool:
    """Whether another Slippi Dolphin is open. On Windows every Slippi Dolphin
    serves the controller pipes slippibot1-4 (one set for the whole
    PC), so while one is open, a new Dolphin can't and the bot's inputs would
    go to the other one. (Elsewhere, e.g. macOS, libmelee's pipes are files in
    the temporary profile, so Dolphins don't clash.)"""
    if os.name != 'nt':
        return False
    try:
        return any(name.lower().startswith('slippibot') for name in os.listdir('\\\\.\\pipe\\'))
    except OSError:
        return False


def normalize_code(code: str) -> str:
    return code.strip().upper().replace('＃', '#')


def valid_code(code: str) -> bool:
    import re
    return bool(re.fullmatch(r'[A-Z0-9]{1,7}#\d{1,4}', normalize_code(code)))


def sha256_file(path) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()
