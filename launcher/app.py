"""SSBM Phillip Launcher: pick one of slippi-ai's Melee bots ("Phillip", by
vladfi1) and play it, on this PC or over Slippi Direct (from a Wii running
SlippWii, or another PC).

The window downloads the models and runs the bot in its own process
(bot_runner.py, or phillip-bot.exe in the installed app), which reports what
it is doing as JSON lines on stdout.
"""
import ctypes
import ctypes.wintypes as wt
import datetime
import html
import json
import os
import re
import subprocess
import sys
import threading
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402
import local_models  # noqa: E402
import playsetup  # noqa: E402

from slippi_ai import models as model_index  # noqa: E402

ACCENT = '#8b5cf6'
STYLE = """
* { font-family: "Segoe UI Variable Text", "Segoe UI", sans-serif; font-size: 10.5pt; color: #e7e9ee; }
QMainWindow, QDialog { background: #0e1015; }
QWidget#panel { background: #151821; border: 1px solid #232836; border-radius: 14px; }
QLabel#title { font-size: 20pt; font-weight: 700; }
QLabel#subtitle, QLabel.muted, QLabel#muted { color: #9aa1b1; }
QLabel#h2 { font-size: 15pt; font-weight: 650; }
QLabel#code { font-family: "Cascadia Mono", Consolas, monospace; font-size: 26pt; font-weight: 700; color: #ffffff; }
QLabel#warn { background: #33290f; border: 1px solid #7a5d16; border-radius: 10px; padding: 10px; color: #ffe7a8; }
QLabel#info { background: #171c2a; border: 1px solid #262d40; border-radius: 10px; padding: 10px; color: #c9cfdb; }
QPushButton#seg { background: #1b1f2a; border: 1px solid #2a3040; border-radius: 10px; padding: 10px 8px; color: #b9bfcc; }
QPushButton#seg:checked { background: #221d3a; border: 1px solid %(accent)s; color: white; font-weight: 650; }
QPushButton#link { background: transparent; border: none; color: #b9a5ff; padding: 0px; text-align: left; }
QPushButton#link:hover { color: white; }
QLabel#banner { background: #3b1d24; border: 1px solid #7f2a3a; border-radius: 10px; padding: 10px; color: #ffd7dc; }
QLabel#ready { background: #13281f; border: 1px solid #1f6b47; border-radius: 12px; padding: 14px; }
QLineEdit, QComboBox, QSpinBox { background: #1b1f2a; border: 1px solid #2a3040; border-radius: 9px; padding: 7px 10px; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus { border: 1px solid %(accent)s; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView { background: #1b1f2a; border: 1px solid #2a3040; selection-background-color: #2c2450; }
QListWidget { background: transparent; border: none; outline: none; }
QListWidget::item { border: none; padding: 0px; margin: 3px 0px; }
QFrame#card { background: #1a1e28; border: 1px solid #252b3a; border-radius: 12px; }
QFrame#card[selected="true"] { background: #221d3a; border: 1px solid %(accent)s; }
QLabel#cardTitle { font-size: 11.5pt; font-weight: 650; }
QLabel#chip { background: #252b3a; border-radius: 8px; padding: 2px 8px; color: #c7cbd6; font-size: 9pt; }
QLabel#chipStar { background: #3a2f12; border-radius: 8px; padding: 2px 8px; color: #ffd76a; font-size: 9pt; }
QLabel#chipOk { background: #14321f; border-radius: 8px; padding: 2px 8px; color: #8ff0b0; font-size: 9pt; }
QPushButton { background: #232836; border: 1px solid #2f3647; border-radius: 10px; padding: 8px 16px; }
QPushButton:hover { background: #2a3142; }
QPushButton:disabled { color: #6b7080; }
QPushButton#primary { background: %(accent)s; border: none; font-size: 13pt; font-weight: 700; padding: 13px; color: white; }
QPushButton#primary:hover { background: #9d74ff; }
QPushButton#primary:disabled { background: #3a3352; color: #a49cc0; }
QPushButton#danger { background: #3a1d25; border: 1px solid #6d2a39; color: #ffc9d2; }
QPushButton#icon { background: transparent; border: none; font-size: 15pt; padding: 4px 8px; }
QPushButton#icon:hover { background: #1e2230; }
QProgressBar { background: #1b1f2a; border: none; border-radius: 6px; height: 10px; text-align: center; font-size: 8pt; }
QProgressBar::chunk { background: %(accent)s; border-radius: 6px; }
QPlainTextEdit { background: #0b0d12; border: 1px solid #232836; border-radius: 10px; font-family: Consolas, monospace; font-size: 9pt; color: #aeb4c2; }
QCheckBox { spacing: 8px; }
QScrollBar:vertical { background: transparent; width: 10px; }
QScrollBar::handle:vertical { background: #2a3040; border-radius: 5px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0px; }
""" % {'accent': ACCENT}

VERSION_RE = re.compile(r'[_-]v(\d+)(?:\.(\d+))?$')

# The all-character models are a difficulty ladder, named like Slippi's ranks.
TIERS = {'bronze': 'Bronze', 'silver': 'Silver', 'gold': 'Gold', 'plat': 'Platinum', 'diamond': 'Diamond',
         'master': 'Master', 'gm': 'Grandmaster', 'super-gm': 'Super Grandmaster', 'medium': 'Medium'}
LADDER = ['bronze', 'silver', 'gold', 'plat', 'diamond', 'master', 'gm', 'super-gm']


# ---- models -------------------------------------------------------------------

class Model:
    """A published model, with what the launcher shows about it."""

    def __init__(self, info: model_index.ModelInfo, local_path: str = ''):
        self.info = info
        self.local_path = local_path  # a file in your own models folder
        self.needs_convert = bool(local_path) and local_path.lower().endswith('.pkl')
        self.key = info.name + ('@local' if local_path else '')
        self.name = info.name
        m = VERSION_RE.search(info.name)
        self.version = (int(m.group(1)), int(m.group(2) or 0)) if m else (0, 0)
        self.base = VERSION_RE.sub('', info.name).replace('_delay_', '_d')
        self.multi = len(info.characters) > 1
        # 'Everyone' only for bots trained against the whole cast (the ladder's 18, imitation's 26);
        # e.g. falco_d21_v6.2 faces 8 characters, which the card now lists.
        self.all_opponents = len(info.opponents) >= 18
        # The ladder is xpilot's 18-character tiers (bronze ... super-gm). gm-v1 and medium-v1 are
        # older 4-character bots: not ladder levels, even though gm-v1 shares a tier name.
        self.full_cast = len(info.characters) >= 18
        self.level = LADDER.index(self.base) + 1 if self.base in LADDER and self.full_cast else 0

    @property
    def downloaded(self) -> bool:
        return bool(self.local_path) or model_index.downloaded_path(self.info) is not None

    def path(self):
        """The model file to run, or None if it isn't downloaded."""
        return self.local_path or model_index.downloaded_path(self.info)

    def hidden_by_default(self) -> bool:
        """Imitation bots and the three lowest tiers: shown with 'Show more'."""
        if self.local_path:
            return False
        return self.info.agent_type == 'IMITATION' or (0 < self.level <= 3)

    def trained_against(self, you: str) -> bool:
        return bool(you) and you in self.info.opponents

    def specialist_for(self, you: str) -> bool:
        return bool(you) and self.info.opponents == [you]

    def title(self) -> str:
        t = self._title()
        return f'{t} · your folder' if self.local_path else t

    def _title(self) -> str:
        i = self.info
        if self.base in TIERS:
            v = f'v{self.version[0]}' if self.version != (0, 0) else ''
            if not self.full_cast:
                return f'{TIERS[self.base]} ({", ".join(x for x in (v, f"{len(i.characters)} characters") if x)})'
            return TIERS[self.base] + (f' ({v})' if v else '')
        if self.multi or not re.match(r'^[a-z]+_d\d+', self.base):
            name = i.name[:1].upper() + i.name[1:]
            if not self.multi:  # e.g. SFIL: say who it is
                vs = 'ditto' if i.opponents == i.characters else f'vs {self.against()}'
                return f'{name} ({common.character_name(i.characters[0])} {vs})'
            return name
        me = common.character_name(i.characters[0])
        # <char>_d<delay>[_<kind>][_<style>]; a style is the player it learned from
        m = re.match(r'^[a-z]+_d\d+(?:_(.*))?$', self.base)
        rest = (m.group(1) or '') if m else ''
        kind = re.match(r'^(ditto|imitation|vs_[a-z]+)?_?(.*)$', rest)
        style = kind.group(2)
        style = f', {style.replace("_", " ").title()} style' if style else ''
        if i.agent_type == 'IMITATION':
            return f'{me}: human-like{style}'
        if i.opponents == i.characters:
            return f'{me} ditto{style}'
        if len(i.opponents) == 1:
            return f'{me} vs {common.character_name(i.opponents[0])}{style}'
        if not self.all_opponents:
            return f'{me} vs {len(i.opponents)} characters{style}'
        return f'{me} vs everyone{style}'

    def plays(self) -> str:
        if self.multi:
            return f'{len(self.info.characters)} characters'
        return common.character_name(self.info.characters[0])

    def against(self) -> str:
        if self.all_opponents:
            return 'everyone'
        return ', '.join(common.character_name(c) for c in self.info.opponents)

    def kind(self) -> str:
        return 'Reinforcement learning' if self.info.agent_type == 'RL' else 'Imitation (plays like humans)'

    def section(self) -> str:
        if self.multi:
            return 'All characters: difficulty levels' if self.full_cast else 'Older multi-character bots'
        return common.character_name(self.info.characters[0])

    def sort_key(self):
        return (0 if self.multi else 1, self.plays() if not self.multi else '', self.level or 99,
                '' if self.all_opponents else self.against(), -self.info.delay, self.name)


def build_models(infos, show_old: bool) -> list:
    """infos: ModelInfo, or (ModelInfo, local path) for your own files."""
    models = []
    for i in infos:
        info, local = i if isinstance(i, tuple) else (i, '')
        if local or info.compatible():
            models.append(Model(info, local))
    if not show_old:
        newest = {}
        for m in models:
            key = (m.base, m.info.delay, m.local_path)
            if key not in newest or (m.info.published, m.version) > (newest[key].info.published, newest[key].version):
                newest[key] = m
        models = list(newest.values())
    models.sort(key=Model.sort_key)
    return models


# ---- background work -------------------------------------------------------------

class Worker(QtCore.QThread):
    done = QtCore.Signal(object)
    failed = QtCore.Signal(str)
    progress = QtCore.Signal(int, int)
    status = QtCore.Signal(int, int, str)

    def __init__(self, fn, *args):
        super().__init__()
        self.fn, self.args = fn, args
        self.cancel = threading.Event()

    def run(self):
        try:
            self.done.emit(self.fn(self, *self.args))
        except Exception as e:  # shown to the user
            self.failed.emit(str(e) or type(e).__name__)


UNREADABLE = []  # files in your models folder that couldn't be read


def load_index(worker, local_folder=''):
    """Online index + downloaded models + your folder's: [ModelInfo or (ModelInfo, path)]."""
    try:
        index = model_index.get_index(refresh=True)
        infos = list(index.models)
    except Exception:
        infos = []
    seen = {i.sha256 for i in infos}
    infos += [i for i, _ in model_index.downloaded_models() if i.sha256 not in seen]
    unreadable = []
    for info, path, error in local_models.scan(local_folder):
        if info is None:
            unreadable.append(f'{path}: {error}')
        else:
            infos.append((info, path))
    UNREADABLE[:] = unreadable
    return infos


# One download at a time: Start and "Download all" may want the same model.
DOWNLOAD_LOCK = threading.Lock()


def download_model(worker, info):
    with DOWNLOAD_LOCK:
        return model_index.download(info, progress=lambda d, t: worker.progress.emit(d, t), cancel=worker.cancel)


def download_all(worker, infos):
    """Downloads every model in infos, one after another: (downloaded, failed names)."""
    done, failed = 0, []
    for n, info in enumerate(infos, 1):
        if worker.cancel.is_set():
            break
        worker.status.emit(n, len(infos), info.name)
        try:
            with DOWNLOAD_LOCK:
                model_index.download(info, progress=lambda d, t: worker.progress.emit(d, t), cancel=worker.cancel)
            done += 1
        except Exception:
            if worker.cancel.is_set():
                break
            failed.append(info.name)
    return done, failed


def close_leftover_dolphins():
    """Closes bot Dolphins left running (by a crash or a killed launcher):
    the bot's controller pipe names are shared, so a leftover one would take
    the new bot's inputs. Only Dolphins libmelee started (with a temporary
    libmelee_ profile) are touched, never the player's own."""
    ps = ("Get-CimInstance Win32_Process -Filter \"name='Slippi Dolphin.exe' or name='Slippi_Dolphin.exe'\" | "
          "Where-Object { $_.CommandLine -match 'libmelee_' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }")
    try:
        subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True, timeout=20,
                       creationflags=0x08000000)
    except (OSError, subprocess.SubprocessError):
        pass


def close_slippi_dolphins():
    """Closes every Slippi Dolphin (the player said yes)."""
    try:
        subprocess.run(['taskkill', '/F', '/IM', 'Slippi Dolphin.exe', '/IM', 'Slippi_Dolphin.exe'],
                       capture_output=True, timeout=20, creationflags=0x08000000)
    except (OSError, subprocess.SubprocessError):
        pass


# ---- widgets ------------------------------------------------------------------------

def chip(text, kind='chip'):
    label = QtWidgets.QLabel(text)
    label.setObjectName(kind)
    return label


class ModelCard(QtWidgets.QFrame):
    def __init__(self, model: Model, star: bool):
        super().__init__()
        self.setObjectName('card')
        self.setProperty('selected', False)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(5)
        top = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel(model.title())
        title.setObjectName('cardTitle')
        top.addWidget(title)
        if star:
            top.addWidget(chip('★ Strongest', 'chipStar'))
        top.addStretch(1)
        if model.downloaded:
            top.addWidget(chip('✓ Ready', 'chipOk'))
        layout.addLayout(top)
        chips = QtWidgets.QHBoxLayout()
        chips.setSpacing(6)
        if model.level:
            chips.addWidget(chip(f'Level {model.level} of {len(LADDER)}'))
        chips.addWidget(chip(f'Plays {model.plays()}'))
        chips.addWidget(chip(f'vs {model.against()}' if not model.all_opponents else 'vs everyone'))
        chips.addWidget(chip(f'{model.info.delay}f reaction'))
        chips.addWidget(chip('RL' if model.info.agent_type == 'RL' else 'Imitation'))
        if model.version != (0, 0):
            chips.addWidget(chip(f'v{model.version[0]}.{model.version[1]}' if model.version[1] else f'v{model.version[0]}'))
        chips.addStretch(1)
        layout.addLayout(chips)

    def set_selected(self, on: bool):
        self.setProperty('selected', on)
        self.style().unpolish(self)
        self.style().polish(self)


class SettingsDialog(QtWidgets.QDialog):
    def __init__(self, parent, settings: dict):
        super().__init__(parent)
        self.setWindowTitle('Settings')
        self.setMinimumWidth(640)
        self.settings = dict(settings)
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        outer.addWidget(scroll)
        inner = QtWidgets.QWidget()
        scroll.setWidget(inner)
        screen = QtGui.QGuiApplication.primaryScreen().availableGeometry()
        self.resize(680, min(900, screen.height() - 80))
        form = QtWidgets.QFormLayout(inner)
        form.setSpacing(12)
        form.setContentsMargins(22, 22, 22, 22)

        iso_row = QtWidgets.QHBoxLayout()
        self.iso = QtWidgets.QLineEdit(settings['iso'])
        self.iso.setPlaceholderText(common.launcher_iso() or 'Melee NTSC 1.02 .iso')
        browse = QtWidgets.QPushButton('Browse…')
        browse.clicked.connect(self._browse)
        iso_row.addWidget(self.iso, 1)
        iso_row.addWidget(browse)
        form.addRow('Melee ISO', iso_row)
        hint = QtWidgets.QLabel('Leave empty to use the one Slippi Launcher uses.')
        hint.setObjectName('muted')
        form.addRow('', hint)

        self.stage = QtWidgets.QComboBox()
        for key, name in common.STAGES.items():
            self.stage.addItem(name, key)
        self.stage.setCurrentIndex(max(0, self.stage.findData(settings['stage'])))
        form.addRow('Bot\'s stage pick', self.stage)

        direct = QtWidgets.QLabel('Over Slippi Direct')
        direct.setStyleSheet('font-weight:650; margin-top:6px')
        form.addRow(direct)
        self.replays = QtWidgets.QCheckBox('Save replays of your games (Slippi\'s replay folder)')
        self.replays.setChecked(bool(settings['save_replays']))
        form.addRow('', self.replays)
        self.minimize = QtWidgets.QCheckBox('Minimize the bot\'s Dolphin window once it starts')
        self.minimize.setChecked(bool(settings['minimize_dolphin']))
        form.addRow('', self.minimize)

        self.delay = QtWidgets.QSpinBox()
        self.delay.setRange(0, 30)
        self.delay.setValue(int(settings['online_delay']))
        form.addRow('Bot\'s input delay (frames)', self.delay)
        dhint = QtWidgets.QLabel('Part of the bot\'s reaction time. 15 (the default) gives the\n'
                                 'smoothest games over the internet; it doesn\'t change yours.')
        dhint.setObjectName('muted')
        form.addRow('', dhint)

        # ---- Advanced: run the bot exactly like xpilot's setup
        adv = QtWidgets.QLabel('Advanced: match xpilot\'s setup')
        adv.setStyleSheet('font-weight:650; margin-top:6px')
        form.addRow(adv)
        match = QtWidgets.QPushButton('Match my play setup…')
        match.setToolTip('Read the settings from the play script of your slippi-ai folder (play.bat, play.ps1, …)')
        match.clicked.connect(self._match_play)
        form.addRow('', match)

        folder_row = QtWidgets.QHBoxLayout()
        self.models_dir = QtWidgets.QLineEdit(settings.get('local_models_dir', ''))
        self.models_dir.setPlaceholderText('e.g. Desktop\\local phillip\\slippi-ai_windows')
        find = QtWidgets.QPushButton('Find')
        find.setToolTip('Look for a slippi-ai folder on your Desktop, Documents and Downloads')
        find.clicked.connect(lambda: self.models_dir.setText(local_models.guess_folder() or self.models_dir.text()))
        browse_dir = QtWidgets.QPushButton('Browse…')
        browse_dir.clicked.connect(lambda: self._pick_dir(self.models_dir, 'Your models folder'))
        folder_row.addWidget(self.models_dir, 1)
        folder_row.addWidget(find)
        folder_row.addWidget(browse_dir)
        form.addRow('Your models folder', folder_row)

        self.temperature = QtWidgets.QDoubleSpinBox()
        self.temperature.setRange(0.05, 2.0)
        self.temperature.setSingleStep(0.05)
        self.temperature.setDecimals(2)
        self.temperature.setValue(float(settings.get('temperature', 1.0)))
        form.addRow('Temperature', self.temperature)
        self.name_tag = QtWidgets.QLineEdit(settings.get('name_tag', ''))
        self.name_tag.setPlaceholderText("empty: the model's own (slippi-ai default)")
        form.addRow('Name tag (play style)', self.name_tag)

        self.provider = QtWidgets.QComboBox()
        self.provider.addItem('Automatic: the fastest on this PC (speed-tested once per bot)', '')
        for choice in getattr(parent, 'providers', []):
            self.provider.addItem(choice.label, choice.provider)
        want = settings.get('provider', '')
        if want and self.provider.findData(want) < 0:
            self.provider.addItem(f'{want} (not available here)', want)
        self.provider.setCurrentIndex(max(0, self.provider.findData(want)))
        form.addRow('Runs on', self.provider)

        dolphin_row = QtWidgets.QHBoxLayout()
        self.dolphin_path = QtWidgets.QComboBox()
        self.dolphin_path.setEditable(True)
        self.dolphin_path.addItem("Slippi Launcher's (its release channel)", '')
        for name, label in (('netplay', 'Stable'), ('netplay-beta', 'Beta (Mainline)')):
            folder = common.SLIPPI_LAUNCHER / name
            if common.dolphin_exe(folder):
                self.dolphin_path.addItem(f'{label}: {folder}', str(folder))
        cur = settings.get('dolphin_path', '')
        if cur and self.dolphin_path.findData(cur) < 0:
            self.dolphin_path.addItem(cur, cur)
        self.dolphin_path.setCurrentIndex(max(0, self.dolphin_path.findData(cur)))
        browse_d = QtWidgets.QPushButton('Browse…')
        browse_d.clicked.connect(self._pick_dolphin)
        dolphin_row.addWidget(self.dolphin_path, 1)
        dolphin_row.addWidget(browse_d)
        form.addRow("Bot's Dolphin", dolphin_row)

        self.local_delay = QtWidgets.QSpinBox()
        self.local_delay.setRange(-1, 30)
        self.local_delay.setSpecialValueText('Auto (2, like slippi-ai\'s app)')
        self.local_delay.setValue(int(settings.get('local_delay', -1)))
        form.addRow('Console delay on this PC', self.local_delay)

        self.threads = QtWidgets.QSpinBox()
        self.threads.setRange(0, 32)
        self.threads.setSpecialValueText('Auto (from the speed test)')
        self.threads.setValue(int(settings.get('threads', 0)))
        form.addRow('CPU threads for the bot', self.threads)
        self.catch_up = QtWidgets.QCheckBox("Keep the game at full speed if the PC is briefly too slow "
                                            "(the bot holds its last input for that frame)")
        self.catch_up.setChecked(bool(settings.get('catch_up', True)))
        form.addRow('', self.catch_up)
        self.retest = QtWidgets.QPushButton('Run the speed test again')
        self.retest.clicked.connect(lambda: (common.DATA / 'speed.json').unlink(missing_ok=True)
                                    or self.retest.setText('Speed test will run at the next Start'))
        form.addRow('', self.retest)

        self.boost = QtWidgets.QCheckBox("Raise the bot's Dolphin to Above Normal priority")
        self.boost.setChecked(bool(settings.get('boost_priority', True)))
        form.addRow('', self.boost)
        self.unthrottle = QtWidgets.QCheckBox("Keep Windows from slowing the bot's Dolphin in the background")
        self.unthrottle.setChecked(bool(settings.get('unthrottle', True)))
        form.addRow('', self.unthrottle)
        self.trace = QtWidgets.QCheckBox('Write a per-frame trace (for tools\\compare.ps1)')
        self.trace.setChecked(bool(settings.get('trace', False)))
        form.addRow('', self.trace)
        reset = QtWidgets.QPushButton("Reset to slippi-ai's defaults")
        reset.clicked.connect(self._defaults)
        form.addRow('', reset)

        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Save | QtWidgets.QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def _browse(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, 'Melee ISO', '', 'Disc images (*.iso *.gcm *.ciso)')
        if path:
            self.iso.setText(path)

    def _pick_dir(self, edit, title):
        path = QtWidgets.QFileDialog.getExistingDirectory(self, title, edit.text())
        if path:
            edit.setText(path)

    def _pick_dolphin(self):
        path = QtWidgets.QFileDialog.getExistingDirectory(self, 'The folder with Slippi Dolphin.exe')
        if path:
            if not common.dolphin_exe(path):
                QtWidgets.QMessageBox.warning(self, "Bot's Dolphin", 'That folder has no Slippi Dolphin program.')
                return
            self.dolphin_path.addItem(path, path)
            self.dolphin_path.setCurrentIndex(self.dolphin_path.count() - 1)

    def _dolphin_value(self) -> str:
        i, text = self.dolphin_path.currentIndex(), self.dolphin_path.currentText().strip()
        if i >= 0 and text == self.dolphin_path.itemText(i):
            return self.dolphin_path.itemData(i) or ''
        return text  # typed in

    def _defaults(self):
        d = common.DEFAULTS
        self.delay.setValue(d['online_delay'])
        self.temperature.setValue(d['temperature'])
        self.name_tag.setText(d['name_tag'])
        self.provider.setCurrentIndex(0)
        self.dolphin_path.setCurrentIndex(0)
        self.local_delay.setValue(d['local_delay'])
        self.boost.setChecked(d['boost_priority'])
        self.threads.setValue(d['threads'])
        self.catch_up.setChecked(d['catch_up'])
        self.unthrottle.setChecked(d['unthrottle'])
        self.minimize.setChecked(d['minimize_dolphin'])

    def _match_play(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, 'Your play script', self.models_dir.text(), 'Scripts (*.bat *.cmd *.ps1 *.sh *.py *.txt);;All files (*)')
        if not path:
            return
        try:
            result = playsetup.parse_file(path)
        except OSError as e:
            QtWidgets.QMessageBox.warning(self, 'Match my play setup', f'Could not read it: {e}')
            return
        s = result['settings']
        if 'temperature' in s:
            self.temperature.setValue(s['temperature'])
        if 'online_delay' in s:
            self.delay.setValue(s['online_delay'])
        if 'name_tag' in s:
            self.name_tag.setText(s['name_tag'])
        if 'iso' in s:
            self.iso.setText(s['iso'])
        if 'provider' in s:
            i = self.provider.findData(s['provider'])
            if i < 0:
                self.provider.addItem(s['provider'], s['provider'])
                i = self.provider.count() - 1
            self.provider.setCurrentIndex(i)
        if 'dolphin_path' in s:
            self.dolphin_path.addItem(s['dolphin_path'], s['dolphin_path'])
            self.dolphin_path.setCurrentIndex(self.dolphin_path.count() - 1)
        if not self.models_dir.text():
            self.models_dir.setText(str(Path(s['model_file']).parent) if 'model_file' in s else str(Path(path).parent))
        self.matched = s
        QtWidgets.QMessageBox.information(self, 'Match my play setup', playsetup.describe(result))

    def _save(self):
        self.settings.update(iso=self.iso.text().strip(), stage=self.stage.currentData(),
                             save_replays=self.replays.isChecked(), minimize_dolphin=self.minimize.isChecked(),
                             online_delay=self.delay.value(),
                             local_models_dir=self.models_dir.text().strip(),
                             temperature=round(self.temperature.value(), 3),
                             name_tag=self.name_tag.text().strip(),
                             provider=self.provider.currentData() or '',
                             dolphin_path=self._dolphin_value(),
                             local_delay=self.local_delay.value(),
                             boost_priority=self.boost.isChecked(), unthrottle=self.unthrottle.isChecked(),
                             threads=self.threads.value(), catch_up=self.catch_up.isChecked(),
                             trace=self.trace.isChecked())
        matched = getattr(self, 'matched', {})
        if matched.get('model_file'):
            self.settings['model_file'] = matched['model_file']
        if matched.get('character'):
            self.settings['character'] = matched['character']
        if matched.get('opponent_code'):
            self.settings['opponent_code'] = matched['opponent_code']
        self.accept()


class BotAccountDialog(QtWidgets.QDialog):
    """Saves the Slippi account the bot plays as over Direct."""

    def __init__(self, parent, your_code: str):
        super().__init__(parent)
        self.setWindowTitle("The bot's Slippi account")
        self.setMinimumWidth(600)
        self.your_code = your_code
        v = QtWidgets.QVBoxLayout(self)
        v.setContentsMargins(24, 22, 24, 20)
        v.setSpacing(12)
        title = QtWidgets.QLabel("The bot's Slippi account")
        title.setObjectName('h2')
        v.addWidget(title)
        text = QtWidgets.QLabel(
            'Over Slippi Direct, the bot logs in to Slippi like any player, so it needs <b>its own free '
            'Slippi account</b>, not the one you play with (you can\'t search for yourself).'
            '<br><br><b>Making one (2 minutes):</b>'
            '<ol style="margin-left:-20px">'
            '<li>In Slippi Launcher, log out (your profile, top right).</li>'
            '<li>Create a new account (any email and name, e.g. "MyPhillip") and log in with it.</li>'
            '<li>Click <b>Use Slippi Launcher\'s account</b> below.</li>'
            '<li>Log out of Slippi Launcher and back in with your own account.</li>'
            '</ol>'
            'The launcher keeps its own copy of the bot\'s login, on this PC only.')
        text.setWordWrap(True)
        text.setTextFormat(QtCore.Qt.RichText)
        v.addWidget(text)
        acct = common.launcher_account()
        self.now = QtWidgets.QLabel(
            f'Slippi Launcher is logged in to: <b>{acct[0]} ({acct[1]})</b>' if acct
            else 'Slippi Launcher is not logged in on this PC right now.')
        self.now.setObjectName('info')
        self.now.setTextFormat(QtCore.Qt.RichText)
        v.addWidget(self.now)
        row = QtWidgets.QHBoxLayout()
        use = QtWidgets.QPushButton("Use Slippi Launcher's account")
        use.setObjectName('primary')
        use.setEnabled(acct is not None)
        use.clicked.connect(lambda: self._take(common.launcher_account_file()))
        pick = QtWidgets.QPushButton('Choose a user.json file…')
        pick.clicked.connect(self._choose)
        row.addWidget(use, 2)
        row.addWidget(pick, 1)
        v.addLayout(row)
        cancel = QtWidgets.QPushButton('Cancel')
        cancel.clicked.connect(self.reject)
        v.addWidget(cancel, 0, QtCore.Qt.AlignRight)

    def _choose(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, 'A Slippi user.json', '', 'user.json (*.json)')
        if path:
            self._take(path)

    def _take(self, path):
        account = common.read_account(path)
        if not account:
            QtWidgets.QMessageBox.warning(self, 'Not a Slippi account', 'That file is not a Slippi account (user.json).')
            return
        if self.your_code and common.normalize_code(account[1]) == common.normalize_code(self.your_code):
            QtWidgets.QMessageBox.warning(
                self, 'That is your account',
                f'{account[1]} is the code you play with. The bot needs a different account: follow the steps '
                'to make a second one.')
            return
        common.set_bot_account(path)
        self.accept()


# ---- the window ----------------------------------------------------------------------

STEPS = {
    'direct': [('model', 'Get the model'), ('dolphin', 'Start the bot\'s Dolphin'), ('menus', 'Open Direct mode'),
               ('searching', 'Search for you')],
    'pc': [('model', 'Get the model'), ('dolphin', 'Start Dolphin'), ('menus', 'Open the character screen'),
           ('pick', 'Your turn: pick a character')],
}


class Main(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = common.load_settings()
        self.models: list = []
        self.infos = []
        self.selected = None
        self.process = None
        self.dolphin_pid = None
        self.workers = []
        self.run_id = 0  # one per Start/Stop: late results of an older Start never start a bot
        self.pending_launch = None
        self.star = None
        self.cards = []
        self.games = 0
        self.stop_file = common.DATA / 'stop.flag'
        common.LOG_DIR.mkdir(parents=True, exist_ok=True)
        self.log_file = None

        self.setWindowTitle(common.APP_NAME)
        self.setWindowIcon(QtGui.QIcon(str(common.ASSETS / 'icon.png')))
        screen = QtGui.QGuiApplication.primaryScreen().availableGeometry()
        self.resize(min(1180, screen.width() - 40), min(800, screen.height() - 60))
        root = QtWidgets.QWidget()
        self.setCentralWidget(root)
        outer = QtWidgets.QVBoxLayout(root)
        outer.setContentsMargins(22, 18, 22, 16)
        outer.setSpacing(14)

        # header
        header = QtWidgets.QHBoxLayout()
        titles = QtWidgets.QVBoxLayout()
        titles.setSpacing(0)
        t = QtWidgets.QLabel('Phillip')
        t.setObjectName('title')
        s = QtWidgets.QLabel("Practice Melee against slippi-ai's bots: on this PC, or from your Wii over Slippi Direct")
        s.setObjectName('subtitle')
        titles.addWidget(t)
        titles.addWidget(s)
        header.addLayout(titles)
        header.addStretch(1)
        gear = QtWidgets.QPushButton('⚙')
        gear.setObjectName('icon')
        gear.setToolTip('Settings')
        gear.clicked.connect(self.open_settings)
        header.addWidget(gear)
        outer.addLayout(header)

        body = QtWidgets.QHBoxLayout()
        body.setSpacing(16)
        outer.addLayout(body, 1)

        # left: the models
        left = QtWidgets.QWidget()
        left.setObjectName('panel')
        lv = QtWidgets.QVBoxLayout(left)
        lv.setContentsMargins(16, 16, 16, 12)
        lv.setSpacing(10)
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText('Search models…')
        self.search.textChanged.connect(self.refresh_list)
        lv.addWidget(self.search)
        filters = QtWidgets.QHBoxLayout()
        self.bot_filter = QtWidgets.QComboBox()
        self.you_filter = QtWidgets.QComboBox()
        for combo, label in ((self.bot_filter, 'Bot plays: any'), (self.you_filter, 'You play: any')):
            combo.addItem(label, '')
            combo.currentIndexChanged.connect(self.refresh_list)
        self.bot_filter.currentIndexChanged.connect(self._bot_filter_chosen)
        filters.addWidget(self.bot_filter, 1)
        filters.addWidget(self.you_filter, 1)
        lv.addLayout(filters)
        self.show_old = QtWidgets.QCheckBox('Show older versions')
        self.show_old.toggled.connect(self.rebuild_models)
        lv.addWidget(self.show_old)
        self.show_more = QtWidgets.QCheckBox('Show more (imitation bots, Bronze to Gold)')
        self.show_more.setToolTip('Imitation bots copy human players, SDs included, and the low tiers are weak on '
                                  'purpose: hidden unless you want them.')
        self.show_more.setChecked(bool(self.settings.get('show_more')))
        self.show_more.toggled.connect(self._show_more_toggled)
        lv.addWidget(self.show_more)
        self.list = QtWidgets.QListWidget()
        self.list.setVerticalScrollMode(QtWidgets.QAbstractItemView.ScrollPerPixel)
        self.list.currentRowChanged.connect(self.model_chosen)
        lv.addWidget(self.list, 1)
        self.list_status = QtWidgets.QLabel('Loading models…')
        self.list_status.setObjectName('muted')
        status_row = QtWidgets.QHBoxLayout()
        status_row.addWidget(self.list_status, 1)
        self.all_button = QtWidgets.QPushButton('Download all bots')
        self.all_button.setObjectName('link')
        self.all_button.setToolTip('Download every bot now, so none has to download when you pick it')
        self.all_button.setCursor(QtCore.Qt.PointingHandCursor)
        self.all_button.clicked.connect(self.download_all_or_cancel)
        self.all_button.setVisible(False)
        status_row.addWidget(self.all_button)
        lv.addLayout(status_row)
        self.all_worker = None
        self.list_stale = False
        body.addWidget(left, 11)

        # right: the chosen model, and playing
        right_panel = QtWidgets.QWidget()
        right_panel.setObjectName('panel')
        rp = QtWidgets.QVBoxLayout(right_panel)
        rp.setContentsMargins(1, 1, 1, 1)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        scroll.setStyleSheet('QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }')
        rp.addWidget(scroll)
        self.scroll = scroll
        right = QtWidgets.QWidget()
        scroll.setWidget(right)
        rv = QtWidgets.QVBoxLayout(right)
        rv.setContentsMargins(22, 20, 22, 18)
        rv.setSpacing(12)
        self.d_title = QtWidgets.QLabel('Pick a model')
        self.d_title.setObjectName('h2')
        self.d_desc = QtWidgets.QLabel('Choose who to practice against on the left.')
        self.d_desc.setObjectName('muted')
        self.d_desc.setWordWrap(True)
        self.setup_banner = QtWidgets.QLabel()
        self.setup_banner.setObjectName('warn')
        self.setup_banner.setWordWrap(True)
        self.setup_banner.setTextFormat(QtCore.Qt.RichText)
        self.setup_banner.setOpenExternalLinks(True)
        self.setup_banner.setVisible(False)
        rv.addWidget(self.setup_banner)
        rv.addWidget(self.d_title)
        rv.addWidget(self.d_desc)
        grid = QtWidgets.QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(6)
        self.d_fields = {}
        for row, (key, label) in enumerate((('plays', 'Plays'), ('against', 'Trained against'),
                                            ('reaction', 'Reaction time'), ('buffer', "Bot's own buffer"), ('kind', 'Type'),
                                            ('size', 'Download'), ('file', 'Model file'))):
            l = QtWidgets.QLabel(label)
            l.setObjectName('muted')
            v = QtWidgets.QLabel('–')
            v.setWordWrap(True)
            grid.addWidget(l, row, 0, QtCore.Qt.AlignTop)
            grid.addWidget(v, row, 1)
            self.d_fields[key] = v
        grid.setColumnStretch(1, 1)
        self.details_box = QtWidgets.QWidget()
        self.details_box.setLayout(grid)
        grid.setContentsMargins(0, 0, 0, 0)
        rv.addWidget(self.details_box)
        char_row = QtWidgets.QHBoxLayout()
        cl = QtWidgets.QLabel('Bot plays as')
        cl.setObjectName('muted')
        self.char_combo = QtWidgets.QComboBox()
        self.char_combo.currentIndexChanged.connect(self._character_chosen)
        char_row.addWidget(cl)
        char_row.addWidget(self.char_combo, 1)
        rv.addLayout(char_row)
        self.matchup_note = QtWidgets.QLabel()
        self.matchup_note.setWordWrap(True)
        self.matchup_note.setTextFormat(QtCore.Qt.RichText)
        rv.addWidget(self.matchup_note)
        self.auto_pick = QtWidgets.QCheckBox('Auto-pick: each game, play the bot trained against your character')
        self.auto_pick.setToolTip('Reads your character when a game starts and loads the newest specialist trained '
                                  'against it (the bot you picked plays if there is none). Downloads them first.')
        self.auto_pick.setChecked(bool(self.settings.get('auto_pick')))
        self.auto_pick.toggled.connect(lambda on: (self.settings.__setitem__('auto_pick', bool(on)),
                                                   common.save_settings(self.settings)))
        rv.addWidget(self.auto_pick)

        seg = QtWidgets.QHBoxLayout()
        seg.setSpacing(8)
        self.mode_buttons = {}
        group = QtWidgets.QButtonGroup(self)
        for key, text in (('pc', '🖥  On this PC'), ('direct', '🎮  Over Slippi Direct (Wii, other PC)')):
            b = QtWidgets.QPushButton(text)
            b.setObjectName('seg')
            b.setCheckable(True)
            group.addButton(b)
            b.clicked.connect(lambda _=False, k=key: self.set_mode(k))
            seg.addWidget(b, 1 if key == 'pc' else 2)
            self.mode_buttons[key] = b
        rv.addLayout(seg)

        # On this PC: your port
        self.pc_box = QtWidgets.QWidget()
        pcv = QtWidgets.QHBoxLayout(self.pc_box)
        pcv.setContentsMargins(0, 0, 0, 0)
        pl = QtWidgets.QLabel('Your controller port')
        pl.setObjectName('muted')
        self.port_combo = QtWidgets.QComboBox()
        for n in (1, 2, 3, 4):
            self.port_combo.addItem(f'Port {n}', n)
        self.port_combo.setCurrentIndex(max(0, self.port_combo.findData(int(self.settings.get('human_port', 1)))))
        self.port_combo.currentIndexChanged.connect(self._port_chosen)
        pcv.addWidget(pl)
        pcv.addWidget(self.port_combo, 1)
        rv.addWidget(self.pc_box)

        # Over Slippi Direct: your code, the bot's account
        self.direct_box = QtWidgets.QWidget()
        dg = QtWidgets.QGridLayout(self.direct_box)
        dg.setContentsMargins(0, 0, 0, 0)
        dg.setHorizontalSpacing(12)
        dg.setVerticalSpacing(6)
        yl = QtWidgets.QLabel('Your connect code')
        yl.setObjectName('muted')
        self.code_edit = QtWidgets.QLineEdit(self.settings.get('opponent_code', ''))
        self.code_edit.setPlaceholderText('the code you play with, e.g. ABCD#123')
        self.code_edit.textChanged.connect(self._code_changed)
        bl = QtWidgets.QLabel("Bot's account")
        bl.setObjectName('muted')
        self.bot_label = QtWidgets.QLabel()
        self.bot_button = QtWidgets.QPushButton()
        self.bot_button.setObjectName('link')
        self.bot_button.setCursor(QtCore.Qt.PointingHandCursor)
        self.bot_button.clicked.connect(self.edit_bot_account)
        brow = QtWidgets.QHBoxLayout()
        brow.setSpacing(12)
        brow.addWidget(self.bot_label)
        brow.addWidget(self.bot_button)
        brow.addStretch(1)
        dg.addWidget(yl, 0, 0)
        dg.addWidget(self.code_edit, 0, 1)
        dg.addWidget(bl, 1, 0)
        dg.addLayout(brow, 1, 1)
        dg.setColumnStretch(1, 1)
        rv.addWidget(self.direct_box)

        self.start_button = QtWidgets.QPushButton('Start')
        self.start_button.setObjectName('primary')
        self.start_button.setEnabled(False)
        self.start_button.clicked.connect(self.start_or_stop)
        rv.addWidget(self.start_button)

        # playing
        self.play_box = QtWidgets.QWidget()
        pv = QtWidgets.QVBoxLayout(self.play_box)
        pv.setContentsMargins(0, 4, 0, 0)
        pv.setSpacing(8)
        self.step_labels = {}
        for i in range(4):
            lab = QtWidgets.QLabel()
            self.step_labels[i] = lab
            pv.addWidget(lab)
        self.progress = QtWidgets.QProgressBar()
        self.progress.setVisible(False)
        pv.addWidget(self.progress)
        self.ready = QtWidgets.QLabel()
        self.ready.setObjectName('ready')
        self.ready.setWordWrap(True)
        self.ready.setTextFormat(QtCore.Qt.RichText)
        self.ready.setVisible(False)
        pv.addWidget(self.ready)
        self.now = QtWidgets.QLabel('')
        self.now.setWordWrap(True)
        pv.addWidget(self.now)
        gl = QtWidgets.QHBoxLayout()
        self.gpu_label = QtWidgets.QLabel('Checking the GPU…')  # what the bot runs on, and why not the GPU
        self.gpu_label.setWordWrap(True)
        self.gpu_label.setTextFormat(QtCore.Qt.RichText)
        self.gpu_label.setOpenExternalLinks(True)
        gl.addWidget(self.gpu_label, 1)
        self.gpu_fix = QtWidgets.QPushButton('Fix')
        self.gpu_fix.setVisible(False)
        self.gpu_fix.clicked.connect(self.fix_gpu)
        gl.addWidget(self.gpu_fix)
        pv.addLayout(gl)
        self.perf_label = QtWidgets.QLabel('')  # the bot too slow, or guessed frames over Direct
        self.perf_label.setWordWrap(True)
        self.perf_label.setTextFormat(QtCore.Qt.RichText)
        pv.addWidget(self.perf_label)
        self.banner = QtWidgets.QLabel()
        self.banner.setObjectName('banner')
        self.banner.setWordWrap(True)
        self.banner.setVisible(False)
        pv.addWidget(self.banner)
        tools = QtWidgets.QHBoxLayout()
        self.show_dolphin = QtWidgets.QPushButton('Show Dolphin')
        self.show_dolphin.clicked.connect(self.restore_dolphin)
        self.show_dolphin.setEnabled(False)
        self.log_toggle = QtWidgets.QPushButton('Show log')
        self.log_toggle.setCheckable(True)
        self.log_toggle.toggled.connect(lambda on: (self.log.setVisible(on),
                                                    self.log_toggle.setText('Hide log' if on else 'Show log')))
        tools.addWidget(self.show_dolphin)
        tools.addWidget(self.log_toggle)
        tools.addStretch(1)
        pv.addLayout(tools)
        self.log = QtWidgets.QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(4000)
        self.log.setVisible(False)
        pv.addWidget(self.log, 1)
        rv.addWidget(self.play_box, 1)
        self.play_box.setVisible(False)
        rv.addStretch(0)
        body.addWidget(right_panel, 10)

        # footer
        self.footer = QtWidgets.QLabel()
        self.footer.setObjectName('muted')
        self.footer.setTextFormat(QtCore.Qt.RichText)
        self.footer.setOpenExternalLinks(True)
        outer.addWidget(self.footer)
        self.set_mode(self.settings.get('mode', 'pc'))
        self.update_footer()

        self.providers = []
        self.load_models()
        self.load_providers()
        self.diagnose_gpu()

    def load_models(self):
        w = Worker(load_index, self.settings.get('local_models_dir', ''))
        w.done.connect(self.models_loaded)
        w.failed.connect(lambda e: self.list_status.setText(f'Could not load the model list: {e}'))
        self._run(w)

    # ---- helpers
    def _run(self, worker):
        self.workers.append(worker)
        worker.finished.connect(lambda: self.workers.remove(worker) if worker in self.workers else None)
        worker.start()

    def iso(self) -> str:
        return self.settings['iso'] or common.launcher_iso()

    def update_footer(self):
        parts = []
        folder = common.dolphin_folder(self.settings.get('dolphin_path', ''))
        if folder:
            parts.append('Slippi Dolphin (Beta) ✓' if common.is_mainline(folder) else 'Slippi Dolphin ✓')
        else:
            parts.append('⚠ Slippi Launcher not found')
        iso = self.iso()
        parts.append(f'Melee: {Path(iso).name}' if iso and Path(iso).is_file() else '⚠ No Melee ISO')
        parts.append(f'v{common.VERSION}')
        parts.append(f'<a style="color:#b9a5ff" href="{common.REPO}#readme">Help</a>')
        self.footer.setText('   ·   '.join(parts))
        self.update_setup()

    def update_setup(self):
        """What's missing before anyone can play, at the top of the panel."""
        problems = []
        if not common.dolphin_folder(self.settings.get('dolphin_path', '')):
            problems.append('<b>Install Slippi Launcher</b> (<a style="color:#ffd76a" href="https://slippi.gg">'
                            'slippi.gg</a>), open it and click Play once: the bot plays in its Dolphin.')
        iso = self.iso()
        if not (iso and Path(iso).is_file()):
            problems.append('<b>Set your Melee ISO</b> (NTSC 1.02) in Settings (⚙), or in Slippi Launcher.')
        self.setup_banner.setText('<br>'.join(problems))
        self.setup_banner.setVisible(bool(problems))

    # ---- mode
    def set_mode(self, mode):
        mode = mode if mode in STEPS else 'pc'
        self.mode = mode
        self.settings['mode'] = mode
        self.mode_buttons[mode].setChecked(True)
        self.pc_box.setVisible(mode == 'pc')
        self.direct_box.setVisible(mode == 'direct')
        self.update_bot_account()
        self.reset_steps()
        if getattr(self, 'selected', None) is not None:
            self.update_model_notes()
        common.save_settings(self.settings)

    def _port_chosen(self, _):
        self.settings['human_port'] = self.port_combo.currentData()
        common.save_settings(self.settings)

    def _code_changed(self, text):
        self.settings['opponent_code'] = common.normalize_code(text)
        common.save_settings(self.settings)

    def update_bot_account(self):
        acct = common.bot_account()
        if acct:
            self.bot_label.setText(f'{acct[0]} ({acct[1]})' if acct[0] else acct[1])
            self.bot_label.setStyleSheet('')
            self.bot_button.setText('Change')
        else:
            self.bot_label.setText('none yet')
            self.bot_label.setStyleSheet('color:#ffd76a')
            self.bot_button.setText('Set up →')

    def edit_bot_account(self):
        if BotAccountDialog(self, self.settings.get('opponent_code', '')).exec():
            self.update_bot_account()

    # ---- models
    def models_loaded(self, infos):
        self.infos = infos
        plain = [i[0] if isinstance(i, tuple) else i for i in infos]
        chars = sorted({c for i in plain for c in i.characters}, key=common.character_name)
        opps = sorted({c for i in plain for c in i.opponents}, key=common.character_name)
        for combo, items, prefix in ((self.bot_filter, chars, 'Bot plays'), (self.you_filter, opps, 'You play')):
            combo.blockSignals(True)
            while combo.count() > 1:  # reloads (a new models folder) refill the lists
                combo.removeItem(1)
            for c in items:
                combo.addItem(f'{prefix}: {common.character_name(c)}', c)
            combo.blockSignals(False)
        idx = self.you_filter.findData(self.settings.get('you_play', ''))
        if idx > 0:
            self.you_filter.setCurrentIndex(idx)
        want_file = self.settings.pop('model_file', '')
        if want_file:  # from "Match my play setup": pick that file from your folder
            for i in infos:
                if isinstance(i, tuple) and os.path.normcase(os.path.abspath(i[1])) == os.path.normcase(
                        os.path.abspath(want_file)):
                    self.settings['model'] = i[0].name + '@local'
                    break
            common.save_settings(self.settings)
        for line in UNREADABLE:
            self.log.appendPlainText(f'Could not read a model in your folder: {line}')
        self.rebuild_models()

    def rebuild_models(self):
        self.models = build_models(self.infos, self.show_old.isChecked())
        ladder = [m for m in self.models if m.level]
        self.star = max(ladder, key=lambda m: (m.level, m.version)).key if ladder else None
        self.refresh_list()

    def refresh_list(self):
        text = self.search.text().strip().lower()
        bot, you = self.bot_filter.currentData(), self.you_filter.currentData()
        self.settings['you_play'] = you or ''
        shown = []
        for m in self.models:
            if m.hidden_by_default() and not self.show_more.isChecked() and m.key != self.settings.get('model'):
                continue
            if bot and bot not in m.info.characters:
                continue
            if you and you not in m.info.opponents:
                continue
            hay = ' '.join([m.name, m.title(), m.plays(), m.against(), m.info.description]).lower()
            if text and text not in hay:
                continue
            shown.append(m)
        # Bots trained against your character first (within each section), then the rest.
        sections = {}
        for m in shown:
            sections.setdefault(m.section(), len(sections))
        shown.sort(key=lambda m: (sections[m.section()], not m.specialist_for(you), not m.trained_against(you)))
        self.list.blockSignals(True)
        self.list.clear()
        self.cards = []
        keep = -1
        rows = {}
        section = None
        for m in shown:
            if m.section() != section:
                section = m.section()
                head = QtWidgets.QListWidgetItem()
                head.setFlags(QtCore.Qt.NoItemFlags)
                label = QtWidgets.QLabel(section.upper())
                label.setStyleSheet('color:#7c8293; font-size:8.5pt; font-weight:700; letter-spacing:1px;'
                                    'padding: 10px 4px 2px 4px;')
                head.setSizeHint(label.sizeHint())
                self.list.addItem(head)
                self.list.setItemWidget(head, label)
                self.cards.append(None)
            item = QtWidgets.QListWidgetItem()
            card = ModelCard(m, m.key == self.star)
            item.setSizeHint(card.sizeHint())
            item.setData(QtCore.Qt.UserRole, m)
            self.list.addItem(item)
            self.list.setItemWidget(item, card)
            self.cards.append(card)
            rows[m.key] = self.list.count() - 1
            if m.key == (self.selected.key if self.selected else self.settings.get('model')):
                keep = self.list.count() - 1
        self.list.blockSignals(False)
        if self.all_worker is None:
            text = f'{len(shown)} models' if shown else 'No models match.'
            if UNREADABLE:
                text += f' ({len(UNREADABLE)} files in your folder could not be read: see the log)'
            self.list_status.setText(text)
        self.update_all_button()
        if keep < 0 and shown:
            keep = rows[shown[0].key] if you else rows.get(self.star, rows[shown[0].key])
        if keep >= 0:
            self.list.setCurrentRow(keep)
            self.model_chosen(keep)

    # ---- download all
    def _show_more_toggled(self, on):
        self.settings['show_more'] = bool(on)
        common.save_settings(self.settings)
        self.refresh_list()

    def missing_models(self) -> list:
        return [m for m in self.models if not m.downloaded]

    def update_all_button(self):
        if self.all_worker is not None:
            return
        missing = self.missing_models()
        self.all_button.setVisible(bool(missing))
        if missing:
            size = sum(m.info.size for m in missing) / 1e9
            self.all_button.setText(f'Download all ({len(missing)}, {size:.1f} GB)')

    def download_all_or_cancel(self):
        if self.all_worker is not None:
            self.all_worker.cancel.set()
            self.all_button.setEnabled(False)
            self.all_button.setText('Stopping…')
            return
        missing = self.missing_models()
        if not missing:
            return
        size = sum(m.info.size for m in missing) / 1e9
        answer = QtWidgets.QMessageBox.question(
            self, 'Download all bots',
            f"Download the {len(missing)} bots you don't have yet ({size:.1f} GB)?\n\n"
            'They download one after another, and you can keep playing meanwhile. You can stop at any time; '
            'the ones already downloaded stay.',
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.Cancel, QtWidgets.QMessageBox.Yes)
        if answer != QtWidgets.QMessageBox.Yes:
            return
        w = Worker(download_all, [m.info for m in missing])
        w.status.connect(self._all_status)
        w.progress.connect(self._all_progress)
        w.done.connect(self._all_done)
        w.failed.connect(lambda e: self._all_done((0, [e])))
        self.all_worker = w
        self.all_state = (0, len(missing), '')
        self.all_button.setText('Stop downloading')
        self._run(w)

    def _all_status(self, n, total, name):
        self.all_state = (n, total, name)
        self.list_status.setText(f'Downloading bot {n} of {total}…')

    def _all_progress(self, done, total):
        n, count, _ = self.all_state
        pct = f' {100 * done // total}%' if total else ''
        self.list_status.setText(f'Downloading bot {n} of {count}…{pct}')

    def _all_done(self, result):
        done, failed = result
        self.all_worker = None
        self.all_button.setEnabled(True)
        text = f'Downloaded {done} bot{"s" if done != 1 else ""}.'
        if failed:
            text += f' {len(failed)} could not download: try again later.'
        if self.start_button.text() == 'Start':  # no bot running or starting
            self.refresh_list()
        else:
            self.list_stale = True  # the list refreshes once the bot stops
        self.list_status.setText(text)
        self.update_all_button()

    def model_chosen(self, row):
        for i, card in enumerate(getattr(self, 'cards', [])):
            if card is not None:
                card.set_selected(i == row)
        item = self.list.item(row) if row >= 0 else None
        m = item.data(QtCore.Qt.UserRole) if item else None
        if m is None:
            return
        self.selected = m
        self.settings['model'] = m.key
        self.d_title.setText(m.title())
        if m.level:
            desc = (f'Level {m.level} of {len(LADDER)} on the difficulty ladder: one model that plays and '
                    f'faces {len(m.info.characters)} characters.')
        elif m.multi:
            desc = m.info.description or (f'An older bot that plays and faces {len(m.info.characters)} characters '
                                          '(not one of the difficulty levels).')
        else:
            desc = m.info.description or f'A {common.character_name(m.info.characters[0])} specialist.'
        self.d_desc.setText(f'{desc} Published {m.info.published or "?"}.')
        self.d_fields['plays'].setText(', '.join(common.character_name(c) for c in m.info.characters))
        self.d_fields['against'].setText(m.against())
        self.d_fields['reaction'].setText(f'{m.info.delay} frames ({m.info.delay * 1000 // 60} ms)')
        self.d_fields['kind'].setText(m.kind())
        self.d_fields['size'].setText('In your folder' if m.local_path else (
            'Downloaded' if m.downloaded else f'{m.info.size / 1e6:.0f} MB, once'))
        src = m.local_path or m.info.url
        self.d_fields['file'].setText(f'<span style="font-family:Consolas">{m.info.sha256[:12]}</span> · '
                                      f'{Path(src.split("?")[0]).name}')
        self.d_fields['file'].setToolTip(f'sha256 {m.info.sha256}\n{src}')
        self.update_model_notes()
        self.char_combo.blockSignals(True)
        self.char_combo.clear()
        for c in sorted(m.info.characters, key=common.character_name):
            self.char_combo.addItem(common.character_name(c), c)
        picked = self.bot_filter.currentData()
        want = picked if picked in m.info.characters else \
            self.settings.get('character') if self.settings.get('character') in m.info.characters else (
            'FOX' if 'FOX' in m.info.characters else m.info.characters[0])
        self.char_combo.setCurrentIndex(max(0, self.char_combo.findData(want)))
        self.char_combo.setEnabled(m.multi and self.process is None)
        self.char_combo.blockSignals(False)
        self.auto_pick.setEnabled(not m.multi and self.process is None)
        self.auto_pick.setToolTip(
            'Off for difficulty levels: they always play themselves, at their own strength.' if m.multi else
            'Reads your character when a game starts and loads the newest specialist trained against it '
            '(the bot you picked plays if there is none). Downloads them first.')
        if self.process is None:
            self.start_button.setEnabled(True)
        common.save_settings(self.settings)

    def console_delay(self, m) -> int:
        """The Dolphin (console) delay the bot will play with, like slippi-ai."""
        if self.mode == 'direct':
            return int(self.settings['online_delay'])
        local = int(self.settings.get('local_delay', -1))
        return min(2, m.info.delay) if local < 0 else local

    def update_model_notes(self):
        """The bot's leftover buffer, and whether it trained against your character."""
        m = self.selected
        if m is None:
            return
        console = self.console_delay(m)
        buffer = m.info.delay - console
        text = f'{buffer} frames ({m.info.delay} reaction − {console} console delay)'
        if buffer < 0:
            text = f'<span style="color:#ff8f8f">None: the console delay ({console}) is more than the bot\'s ' \
                   f'reaction time ({m.info.delay}). Lower it in Settings.</span>'
        elif buffer < 3:
            text = f'<span style="color:#ffd76a">{text}: under 3 frames, a slow PC can make it late. ' \
                   f'Lower the console delay in Settings.</span>'
        self.d_fields['buffer'].setText(text)
        you = self.you_filter.currentData()
        if not you:
            note = '<span style="color:#ffd76a">Choose <b>You play</b> (top left) so the right bot is picked.</span>'
        elif m.specialist_for(you):
            note = f'<span style="color:#8ff0b0">✓ Trained against {common.character_name(you)}.</span>'
        elif m.trained_against(you):
            note = f'<span style="color:#8ff0b0">✓ Trained against {common.character_name(you)} ' \
                   f'(and others).</span>'
        else:
            note = f'<span style="color:#ff8f8f">⚠ Never trained against {common.character_name(you)}: expect ' \
                   f'odd play and SDs. Pick a bot listed first, or tick Auto-pick.</span>'
        if m.needs_convert:
            note += '<br><span style="color:#ffd76a">This is a .pkl checkpoint: convert it to .onnx with ' \
                    'tools\\convert_pkl.ps1 first.</span>'
        self.matchup_note.setText(note)

    def _character_chosen(self, _):
        c = self.char_combo.currentData()
        if c:
            self.settings['character'] = c
            common.save_settings(self.settings)
            # keep "Bot plays" (left) in step with "Bot plays as" (right)
            if self.bot_filter.currentData() and self.bot_filter.currentData() != c:
                i = self.bot_filter.findData(c)
                if i > 0:
                    self.bot_filter.setCurrentIndex(i)

    def _bot_filter_chosen(self, _):
        """Bot plays (left) sets Bot plays as (right) when the selected bot can play it."""
        c = self.bot_filter.currentData()
        if not c:
            return
        self.settings['character'] = c
        i = self.char_combo.findData(c)
        if i >= 0 and i != self.char_combo.currentIndex():
            self.char_combo.blockSignals(True)
            self.char_combo.setCurrentIndex(i)
            self.char_combo.blockSignals(False)
        common.save_settings(self.settings)

    # ---- settings
    def open_settings(self):
        old_dir = self.settings.get('local_models_dir', '')
        dialog = SettingsDialog(self, self.settings)
        if dialog.exec():
            self.settings = dialog.settings
            common.save_settings(self.settings)
            self.update_footer()
            if self.settings.get('local_models_dir', '') != old_dir or self.settings.get('model_file'):
                self.list_status.setText('Loading models…')
                self.load_models()
            self.update_model_notes()

    def diagnose_gpu(self):
        """Main window: what the bot will run on, and if not the GPU, why and the fix."""
        pythons = common.bot_pythons()
        if not pythons:
            self.gpu_label.setText('')
            return
        w = Worker(lambda _w: [common.run_speed_tool(py, 'diagnose', timeout=120) for py in pythons])
        w.done.connect(self.show_diagnosis)
        w.failed.connect(lambda e: self.gpu_label.setText(f'<span style="color:#ffd76a">GPU check failed: '
                                                          f'{html.escape(e[-300:])}</span>'))
        self._run(w)

    def show_diagnosis(self, infos):
        self.diagnosis = infos
        gpus = ', '.join(g.get('Name', '?') for g in infos[0].get('gpus', [])) or 'unknown'
        fast = [label for i in infos for p, label in i.get('choices', [])
                if p in ('NvTensorRTRTXExecutionProvider', 'CUDAExecutionProvider')]
        log = f"PC: {infos[0].get('windows', {}).get('name')} · GPU {gpus} · {infos[0].get('cpu_cores')} CPU threads"
        for i in infos:
            log += f" · {i.get('package')} onnxruntime {i.get('onnxruntime')}: {[l for _, l in i.get('choices', [])]}"
            for wmsg in i.get('warnings', []):
                self.write_log('GPU check: ' + wmsg)
        self.write_log(log)
        if fast:
            self.gpu_label.setText(f'<span style="color:#8ff0b0">GPU ready: {html.escape(fast[0])}</span>')
            self.gpu_fix.setVisible(False)
            return
        advice = [a for i in infos[:1] for a in i.get('advice', [])]
        self.gpu_fixes = [a['fix'] for a in advice if a['fix']]
        text = ' '.join(a['text'] for a in advice) or 'The bot runs on the CPU here.'
        self.gpu_advice = text
        self.gpu_label.setText(f'<span style="color:#ffd76a">⚠ GPU not used. {html.escape(text)}</span>')
        names = {'gpu_runtime': 'Install GPU support', 'cuda': 'Install CUDA support',
                 'driver': 'Update NVIDIA driver'}
        if self.gpu_fixes:
            self.gpu_fix.setText(names[self.gpu_fixes[0]])
            self.gpu_fix.setVisible(True)

    def fix_gpu(self):
        fix = (getattr(self, 'gpu_fixes', None) or [''])[0]
        root = common.HERE.parent
        if fix == 'driver':
            QtGui.QDesktopServices.openUrl(QtCore.QUrl('https://www.nvidia.com/en-us/geforce/drivers/'))
            return
        bat = root / ('Install GPU support.bat' if fix == 'gpu_runtime' else 'Install CUDA support.bat')
        if not bat.exists():
            QtWidgets.QMessageBox.warning(self, 'Not found', f'{bat} is missing.')
            return
        os.startfile(str(bat))  # its own window; restart the launcher when it's done
        QtWidgets.QMessageBox.information(
            self, bat.stem, f'{bat.name} is running in its own window. When it says it is done, close the '
            'launcher and start it again: the speed test then picks the fastest option.')

    def load_providers(self):
        """What the bot can run on here (Settings > Runs on). Starting Windows ML can take a moment."""
        def find(_worker):
            from slippi_ai import onnx_policies
            return onnx_policies.provider_choices()
        w = Worker(find)
        w.done.connect(lambda choices: setattr(self, 'providers', choices))
        w.failed.connect(lambda e: setattr(self, 'providers', []))
        self._run(w)

    # ---- playing
    def set_step(self, current, done=()):
        steps = STEPS[self.mode]
        order = [k for k, _ in steps]
        for i, (key, text) in enumerate(steps):
            lab = self.step_labels[i]
            if key in done or (current in order and order.index(key) < order.index(current)):
                lab.setText(f'<span style="color:#8ff0b0">✓</span>&nbsp;&nbsp;{text}')
            elif key == current:
                lab.setText(f'<span style="color:{ACCENT}">●</span>&nbsp;&nbsp;<b>{text}</b>')
            else:
                lab.setText(f'<span style="color:#4a5060">○</span>&nbsp;&nbsp;<span style="color:#7c8293">{text}</span>')

    def reset_steps(self):
        self.set_step(None)

    def start_or_stop(self):
        if self.process is not None or any(isinstance(w, Worker) and w.fn is download_model for w in self.workers):
            self.stop()
            return
        self.start()

    def start(self):
        m = self.selected
        if not m:
            return
        you = self.you_filter.currentData()
        if not you:
            QtWidgets.QMessageBox.information(
                self, 'Who do you play?',
                'Choose your character under "You play" (top left) first: bots trained against your character '
                'play much better, and the launcher lists them first.')
            self.you_filter.setFocus()
            self.you_filter.showPopup()
            return
        if m.needs_convert:
            QtWidgets.QMessageBox.warning(
                self, 'Convert this model first',
                f'{Path(m.local_path).name} is a .pkl checkpoint (JAX/TensorFlow). The launcher runs .onnx '
                'models: convert it with tools\\convert_pkl.ps1 (see tools\\README.md), then put the .onnx '
                'file in your models folder.')
            return
        if self.console_delay(m) > m.info.delay:
            QtWidgets.QMessageBox.warning(
                self, 'Console delay too high',
                f'The console delay ({self.console_delay(m)}) is more than this bot\'s reaction time '
                f'({m.info.delay} frames). Lower it in Settings.')
            return
        buffer = m.info.delay - self.console_delay(m)
        if self.mode == 'direct' and buffer < 3:
            fixed = max(0, m.info.delay - 6)
            answer = QtWidgets.QMessageBox.question(
                self, 'Give the bot time to think',
                f"The bot's input delay is {self.console_delay(m)} frames and this bot reacts in {m.info.delay}, "
                f"so it has only {buffer} frame(s) to work out each move. Every frame then waits for the model, "
                f"which slows the bot's game: lag over Direct, and moves that don't match what you're doing.\n\n"
                f"Use {fixed} (slippi-ai's setting for this bot, {m.info.delay - fixed} frames of buffer)? "
                f"The bot's reaction time stays {m.info.delay} frames either way.",
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No, QtWidgets.QMessageBox.Yes)
            if answer == QtWidgets.QMessageBox.Yes:
                self.settings['online_delay'] = fixed
                common.save_settings(self.settings)
                self.update_model_notes()
                self.write_log(f"Bot's input delay set to {fixed} (buffer {m.info.delay - fixed} frames).")
        if not m.trained_against(you) and not self.auto_pick_on(m):
            answer = QtWidgets.QMessageBox.question(
                self, 'Not trained against your character',
                f'{m.title()} never trained against {common.character_name(you)}, so it may play oddly and SD. '
                f'Play it anyway?\n\n(Bots trained against {common.character_name(you)} are listed first, or '
                f'tick Auto-pick.)')
            if answer != QtWidgets.QMessageBox.Yes:
                return
        self.update_setup()
        if self.setup_banner.isVisible():
            QtWidgets.QMessageBox.warning(self, common.APP_NAME, 'First, see the yellow box: something is missing.')
            return
        if self.mode == 'direct':
            code = common.normalize_code(self.code_edit.text())
            if not common.valid_code(code):
                QtWidgets.QMessageBox.warning(
                    self, 'Your connect code',
                    'Type the connect code you play with (the one on your Wii or your other PC), e.g. ABCD#123. '
                    'The bot searches for it.')
                self.code_edit.setFocus()
                return
            acct = common.bot_account()
            if not acct:
                self.edit_bot_account()
                if not common.bot_account():
                    return
                acct = common.bot_account()
            if common.normalize_code(acct[1]) == code:
                QtWidgets.QMessageBox.warning(
                    self, 'Same account',
                    f"The bot's account is {acct[1]}, the code you play with. The bot needs its own account: "
                    "click Change next to Bot's account.")
                return
        close_leftover_dolphins()
        if not self.free_dolphin():
            return
        self.run_id += 1
        rid = self.run_id
        self.games = 0
        self.perf_label.setText('')
        self.running_info = ''
        self.banner.setVisible(False)
        self.ready.setVisible(False)
        self.now.setText('')
        self.play_box.setVisible(True)
        self.start_button.setText('Stop')
        self.start_button.setObjectName('danger')
        self.start_button.style().unpolish(self.start_button)
        self.start_button.style().polish(self.start_button)
        self.char_combo.setEnabled(False)
        self.list.setEnabled(False)
        self.set_running_controls(False)
        self.details_box.setVisible(False)
        self.d_desc.setVisible(False)
        stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
        self.log_file = open(common.LOG_DIR / f'bot-{stamp}.log', 'w', encoding='utf-8')
        self.log.clear()
        self.set_step('model')
        self.auto_file = ''
        needed = [m] if not m.downloaded else []
        if self.auto_pick_on(m):
            plan = self.auto_pick_plan(m)
            self.auto_plan = plan
            needed += [x for x in plan.values() if not x.downloaded and x not in needed]
            self.write_log('Auto-pick: ' + (', '.join(f'vs {common.character_name(o)}: {x.name}'
                                                       for o, x in sorted(plan.items())) or 'no specialists'))
        else:
            self.auto_plan = {}
        if not needed:
            self.launch(m.path(), rid)
            return
        if len(needed) > 1 or needed[0] is not m:
            self.progress.setVisible(True)
            self.progress.setValue(0)
            w = Worker(download_all, [x.info for x in needed])
            w.progress.connect(lambda d, t: (self.progress.setMaximum(max(t, 1)), self.progress.setValue(d),
                                             self.progress.setFormat(f'{d / 1e6:.0f} / {t / 1e6:.0f} MB')))
            w.status.connect(lambda n, total, name: self.now.setText(f'Downloading {name} ({n} of {total})…'))

            def after(result):
                self.progress.setVisible(False)
                self.now.setText('')
                if not m.downloaded:
                    self.failed('Could not download the model.')
                    return
                self.launch(m.path(), rid)
            w.done.connect(after)
            w.failed.connect(lambda e: self.failed(f'Could not download the models: {e}'))
            self.download_worker = w
            self._run(w)
            return
        self.progress.setVisible(True)
        self.progress.setValue(0)
        w = Worker(download_model, m.info)
        w.progress.connect(lambda d, t: (self.progress.setMaximum(max(t, 1)), self.progress.setValue(d),
                                         self.progress.setFormat(f'{d / 1e6:.0f} / {t / 1e6:.0f} MB')))
        w.done.connect(lambda path: (self.progress.setVisible(False), self.launch(path, rid)))
        w.failed.connect(lambda e: self.failed(f'Could not download the model: {e}'))
        self.download_worker = w
        self._run(w)

    def auto_pick_on(self, m) -> bool:
        """Auto-pick swaps in specialists, which are much stronger than the low difficulty tiers, so
        it only applies to specialists: a difficulty-ladder bot (Bronze, Gold, ...) always plays itself."""
        return self.auto_pick.isChecked() and not m.multi

    def auto_pick_plan(self, m) -> dict:
        """{opponent character: Model} for Auto-pick: for the character the bot plays, the newest
        RL specialist trained against each opponent, preferring the chosen bot's delay."""
        me = self.char_combo.currentData()
        best = {}
        for x in build_models(self.infos, show_old=False):
            if x.needs_convert or x.info.agent_type != 'RL' or x.info.characters != [me] or len(x.info.opponents) != 1:
                continue
            opp = x.info.opponents[0]
            rank = (x.info.delay == m.info.delay, bool(x.local_path), x.info.published, x.version)
            if opp not in best or rank > best[opp][0]:
                best[opp] = (rank, x)
        return {opp: x for opp, (_, x) in best.items()}

    def launch(self, model_path, run_id=None):
        run_id = self.run_id if run_id is None else run_id
        if self.start_button.text() != 'Stop' or run_id != self.run_id or self.process is not None:
            return  # stopped (or started again) while downloading or testing
        model_path = str(model_path)
        s = self.settings
        if not s.get('provider') and common.bot_pythons() and getattr(self, 'speed', (None,))[0] != model_path:
            self.now.setText('Testing which is fastest on this PC: GPU or CPU, and how many threads '
                             '(once per bot size, about 30 seconds; Stop cancels)…')
            self.write_log('Speed test: testing GPU and CPU for this bot (first time only)…')
            self.pending_launch = (run_id, model_path)
            running = getattr(self, 'speed_worker', None)
            if running is not None and running.isRunning() and running.path == model_path:
                return  # the test already running launches the bot when it's done

            def resume():
                # Only the Start that is still current launches the bot: after a Stop (or another
                # Start of a different bot) the result is only kept for next time.
                pending, self.pending_launch = self.pending_launch, None
                if pending and pending[1] == model_path:
                    self.launch(model_path, pending[0])

            w = Worker(lambda _w: common.speed_choice(model_path))
            w.path = model_path
            self.speed_worker = w

            def tested(c):
                self.speed = (model_path, c)
                self.show_speed(c)
                resume()

            def untested(e):
                self.speed = (model_path, None)
                self.write_log('Speed test failed, using slippi-ai\'s default: ' + e)
                resume()
            w.done.connect(tested)
            w.failed.connect(untested)
            self._run(w)
            return
        self.now.setText('')
        self.set_step('dolphin', done=('model',))
        try:
            self.stop_file.unlink()
        except FileNotFoundError:
            pass
        s = self.settings
        command = common.runner_command()
        provider, threads = s.get('provider', ''), int(s.get('threads', 0))
        choice = getattr(self, 'speed', (None, None))[1] if not provider else None
        if choice:
            provider = choice['provider']
            threads = threads or choice['threads']
            command = [choice['python']] + command[1:]
        if getattr(self, 'auto_plan', None):
            auto = {o: str(x.path()) for o, x in self.auto_plan.items() if x.path()}
            self.auto_file = common.DATA / 'auto-models.json'
            self.auto_file.write_text(json.dumps(auto, indent=1), encoding='utf-8')
        stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
        args = command[1:] + [
            '--mode', self.mode,
            '--model-path', model_path,
            '--character', self.char_combo.currentData(),
            '--iso', self.iso(),
            '--dolphin', str(common.dolphin_folder(self.settings.get('dolphin_path', ''))),
            '--stage', s['stage'],
            '--stop-file', str(self.stop_file),
            '--temperature', str(s.get('temperature', 1.0)),
            '--name-tag', s.get('name_tag', ''),
            '--provider', provider,
            '--threads', str(threads),
            '--catch-up', '1' if s.get('catch_up', True) else '0',
            '--boost-priority', '1' if s.get('boost_priority', True) else '0',
            '--unthrottle', '1' if s.get('unthrottle', True) else '0']
        if s.get('trace'):
            self.trace_file = common.LOG_DIR / f'trace-{self.mode}-{stamp}.jsonl'
            args += ['--trace', str(self.trace_file)]
        if self.auto_file:
            args += ['--auto-models', str(self.auto_file)]
        if self.mode == 'pc' and int(s.get('local_delay', -1)) >= 0:
            args += ['--local-delay', str(int(s['local_delay']))]
        if self.mode == 'direct':
            args += ['--connect-code', common.normalize_code(self.code_edit.text()),
                     '--account', str(common.BOT_ACCOUNT),
                     '--online-delay', str(s['online_delay']),
                     '--save-replays', '1' if s['save_replays'] else '0',
                     '--minimize', '1' if s['minimize_dolphin'] else '0']
        else:
            args += ['--human-port', str(self.port_combo.currentData())]
        p = QtCore.QProcess(self)
        p.setWorkingDirectory(str(common.DATA))
        if hasattr(p, 'setCreateProcessArgumentsModifier'):  # no console window for the bot
            def no_window(a):
                a.flags |= 0x08000000  # CREATE_NO_WINDOW
            p.setCreateProcessArgumentsModifier(no_window)
        env = QtCore.QProcessEnvironment.systemEnvironment()
        env.insert('PYTHONUNBUFFERED', '1')
        env.insert('PYTHONIOENCODING', 'utf-8')
        p.setProcessEnvironment(env)
        p.readyReadStandardOutput.connect(self.read_stdout)
        p.readyReadStandardError.connect(self.read_stderr)
        p.finished.connect(self.process_finished)
        p.errorOccurred.connect(lambda err: self.write_log(f'Bot process error: {err} ({p.errorString()}) '
                                                           f'starting {command[0]}'))
        self.process = p
        self._out = b''
        p.start(command[0], args)

    def write_log(self, text):
        self.log.appendPlainText(text.rstrip())
        if self.log_file:
            self.log_file.write(text if text.endswith('\n') else text + '\n')
            self.log_file.flush()

    def read_stderr(self):
        self.write_log(bytes(self.process.readAllStandardError()).decode('utf-8', 'replace'))

    def read_stdout(self):
        self._out += bytes(self.process.readAllStandardOutput())
        while b'\n' in self._out:
            line, self._out = self._out.split(b'\n', 1)
            text = line.decode('utf-8', 'replace').strip()
            if not text:
                continue
            try:
                event = json.loads(text)
            except ValueError:
                self.write_log(text)
                continue
            self.write_log('» ' + text)
            self.on_event(event)

    def on_event(self, e):
        kind = e.get('event')
        if kind == 'status':
            if e['step'] == 'switch':
                self.now.setText(e.get('text', ''))
            else:
                self.set_step(e['step'], done=('model',))
        elif kind == 'model':
            if e.get('auto'):
                self.write_log(f"Auto-pick: vs {e.get('opponent_character')}: {Path(e['path']).name} "
                               f"(sha256 {e['sha256'][:12]})")
            else:
                self.running_info = (f"{Path(e['path']).name} · sha256 {e['sha256'][:12]} · reaction "
                                     f"{e['delay']}f, console delay {e['console_delay']}f, buffer {e['buffer']}f · "
                                     f"temperature {e['temperature']} · name tag {e['name_tag']} · runs on "
                                     f"{e['provider']}")
                self.write_log('Running: ' + self.running_info)
        elif kind == 'perf':
            if e['level'] != 'ok' or e.get('held'):
                self.perf_warning(e)
        elif kind == 'game_perf':
            self.perf_warning(e, game_end=True)
        elif kind == 'warning':
            self.write_log('⚠ ' + e.get('message', ''))
        elif kind == 'account':
            self.bot_code = e['code']
        elif kind == 'dolphin':
            self.dolphin_pid = e['pid']
            self.show_dolphin.setEnabled(True)
        elif kind == 'menu':
            state = e['state']
            if state in ('searching', 'pick'):
                self.set_step(None, done=[k for k, _ in STEPS[self.mode]])
                if self.mode == 'direct':
                    code = getattr(self, 'bot_code', '?')
                    self.ready.setText(
                        f'<div style="font-size:12pt;color:#8ff0b0"><b>Ready!</b></div>'
                        f'<div style="color:#c9cfdb;margin-top:4px">On your Wii (SlippWii) or other PC: '
                        f'<b>Online Play → Direct</b>, then enter</div>'
                        f'<div style="font-family:Cascadia Mono,Consolas;font-size:26pt;font-weight:700;color:white;'
                        f'margin:6px 0">{code}</div>'
                        f'<div style="color:#9aa1b1">The bot is searching for {self.code_edit.text().strip().upper()}.</div>')
                else:
                    port = self.port_combo.currentData()
                    self.ready.setText(
                        f'<div style="font-size:12pt;color:#8ff0b0"><b>Ready!</b></div>'
                        f'<div style="color:#c9cfdb;margin-top:4px">In Dolphin, with your controller (port {port}): '
                        f'pick your character, press Start, and pick the stage. The bot picks its own '
                        f'character.</div>'
                        f'<div style="color:#9aa1b1;margin-top:6px">Your controller works as in your own Slippi '
                        f'Dolphin (its controller settings).</div>')
                if getattr(self, 'running_info', ''):
                    self.ready.setText(self.ready.text() + f'<div style="color:#7c8293;margin-top:6px;'
                                       f'font-size:8.5pt">{self.running_info}</div>')
                self.ready.setVisible(True)
                QtCore.QTimer.singleShot(60, lambda: self.scroll.ensureWidgetVisible(self.ready))
                self.now.setText(f'Games played: {self.games}' if self.games else '')
            elif state == 'stage_select':
                self.now.setText('Picking a stage…')
            elif state == 'postgame':
                self.now.setText(f'Game over. Games played: {self.games}.'
                                 + (' The bot will search again.' if self.mode == 'direct' else ''))
            else:
                if not self.ready.isVisible():
                    self.set_step('menus', done=('model', 'dolphin'))
        elif kind == 'game_start':
            self.ready.setVisible(False)
            stage = e.get('stage', '').replace('_', ' ').title()
            who = e.get('opponent') or 'you'
            self.now.setText(f'<b>Playing</b> vs {who} '
                             f'({common.character_name(e.get("opponent_character", ""))}) on {stage}'
                             + (f' · bot: {e["model"]}' + (' (auto-picked)' if e.get('auto') else '')
                                if e.get('model') else ''))
        elif kind == 'game_end':
            self.games = e.get('games', self.games + 1)
            self.now.setText(f'Game over. Games played: {self.games}.')
        elif kind == 'stuck':
            self.failed(e.get('message', 'Stuck in the menus.'))
        elif kind == 'error':
            self.failed(e.get('message', 'Something went wrong.'))
            if e.get('trace'):
                self.write_log(e['trace'])

    def show_speed(self, c):
        name = {'NvTensorRTRTXExecutionProvider': 'GPU (TensorRT-RTX)', 'CUDAExecutionProvider': 'GPU (CUDA)',
                'DmlExecutionProvider': 'GPU (DirectML)', 'CPUExecutionProvider': 'CPU'}
        label = name.get(c['provider'], c['provider'])
        if c['provider'] == 'CPUExecutionProvider':
            label += f", {c['threads'] or 'all'} threads"
        rows = sorted((r for r in c['results'] if 'error' not in r), key=lambda r: r['p95'] + r['median'])
        others = '; '.join(f"{name.get(r['provider'], r['provider'])}"
                           f"{' ' + str(r['threads']) + 't' if r['provider'] == 'CPUExecutionProvider' else ''}"
                           f" {r['median']} ms" for r in rows[1:4])
        ok = c['p95'] <= 12
        color = '#8ff0b0' if ok else ('#ffd76a' if c['p95'] <= 16.7 else '#ff8f8f')
        self.gpu_label.setText(f'<span style="color:{color}">Bot runs on {label}: {c["median"]} ms per frame '
                               f'(worst 5%: {c["p95"]} ms; a frame is 16.7 ms).</span>'
                               + ('' if ok or not getattr(self, 'gpu_advice', '') else
                                  f' <span style="color:#ffd76a">Too close to a frame. GPU not used: '
                                  f'{html.escape(self.gpu_advice)}</span>'))
        self.write_log(f'Speed test: {label} {c["median"]} ms (p95 {c["p95"]}) · others: {others}'
                       + (f" · errors: {c['errors']}" if c.get('errors') else ''))
        for r in c['results']:
            if 'error' in r:
                self.write_log(f"Speed test: {r['provider']} failed: {r['error']}")

    def perf_warning(self, e, game_end=False):
        """Shows when the bot is too slow, or (over Direct) reacted to guessed frames."""
        parts = []
        ms = e.get('infer_ms') or e['avg_ms']
        if game_end:
            self.write_log(f"Game speed: model {e.get('infer_ms')} ms avg / {e.get('infer_max_ms')} ms max, loop "
                           f"{e['avg_ms']} ms avg / {e['max_ms']} max, held {e.get('held', 0)}, skipped "
                           f"{e.get('skipped', 0)}, guessed {e.get('guessed', 0)} of {e.get('frames')} frames")
        if e['level'] == 'too_slow':
            parts.append(f'<span style="color:#ff8f8f">⚠ The bot is too slow on this PC: the model takes {ms} ms '
                         f'per frame (one frame is 16.7 ms). Use the GPU fix above, close other programs, and '
                         f'plug in a laptop.</span>')
        elif e['level'] == 'slow':
            parts.append(f'<span style="color:#ffd76a">The bot is close to too slow: {ms} ms per frame '
                         f'(limit 16.7).</span>')
        if e.get('held'):
            n = max(1, e.get('frames', 1))
            parts.append(f'<span style="color:#ffd76a">Catch-up: the bot held its input on {e["held"]} of {n} '
                         f'frames ({e["held"] / n:.1%}) to keep the game at full speed.</span>')
        if game_end and e.get('frames'):
            guessed = e.get('guessed', 0) / max(1, e['frames'])
            if guessed > 0.05:
                parts.append(f'<span style="color:#ffd76a">{guessed:.0%} of frames were guessed (your inputs '
                             f'arrived late over Direct), so the bot reacted to where you might be. Raise your own '
                             f'input delay by 1 or 2 frames.</span>')
            if e.get('skipped'):
                parts.append(f'{e["skipped"]} frames skipped.')
        if parts:
            self.perf_label.setText(' '.join(parts))

    def failed(self, message):
        self.banner.setText(f'⚠ {message}')
        self.banner.setVisible(True)
        self.progress.setVisible(False)
        if self.process is None:
            self.reset_buttons()

    def stop(self):
        self.run_id += 1  # a speed test or download still running won't start the bot now
        self.pending_launch = None
        w = getattr(self, 'download_worker', None)
        if w is not None and w.isRunning():
            w.cancel.set()
        if self.process is None:
            self.reset_buttons()
            return
        self.now.setText('Stopping…')
        self.start_button.setEnabled(False)
        self.stop_file.touch()
        QtCore.QTimer.singleShot(10000, self.kill)

    def kill(self):
        if self.process is not None:
            self.process.kill()
        if self.dolphin_pid:
            subprocess.run(['taskkill', '/F', '/T', '/PID', str(self.dolphin_pid)], capture_output=True,
                           creationflags=0x08000000)

    def process_finished(self, *_):
        if self.process is not None:
            p = self.process
            self.write_log(f'Bot process ended: exit code {p.exitCode()} '
                           f'({"crashed" if p.exitStatus() == QtCore.QProcess.CrashExit else "normal exit"}).')
        if self.process is not None and not self.banner.isVisible() and self.process.exitCode() not in (0,):
            self.failed('The bot stopped unexpectedly (see the log).')
        self.process = None
        self.dolphin_pid = None
        if self.log_file:
            self.log_file.close()
            self.log_file = None
        self.reset_buttons()
        self.ready.setVisible(False)
        self.show_dolphin.setEnabled(False)
        if not self.banner.isVisible():
            self.now.setText(f'Stopped. Games played: {self.games}.' if self.games else 'Stopped.')
        self.reset_steps()

    def reset_buttons(self):
        self.start_button.setText('Start')
        self.start_button.setObjectName('primary')
        self.start_button.style().unpolish(self.start_button)
        self.start_button.style().polish(self.start_button)
        self.start_button.setEnabled(self.selected is not None)
        self.list.setEnabled(True)
        self.set_running_controls(True)
        self.details_box.setVisible(True)
        self.d_desc.setVisible(True)
        if self.selected:
            self.char_combo.setEnabled(self.selected.multi)
            self.model_chosen(self.list.currentRow())
        if self.list_stale:
            self.list_stale = False
            self.refresh_list()

    def free_dolphin(self) -> bool:
        """Another Slippi Dolphin holds the bot's controller pipes: offer to close it."""
        for _ in range(8):  # a leftover bot Dolphin that was just closed takes a moment to go
            if not common.bot_pipes_taken():
                return True
            QtCore.QThread.msleep(250)
        answer = QtWidgets.QMessageBox.question(
            self, 'Slippi Dolphin is open',
            'Slippi Dolphin is open on this PC. The bot can\'t control its own Dolphin while another one is '
            'open.\n\nClose Slippi Dolphin now? (Anything unsaved in it, such as a game in progress, is lost.)',
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.Cancel, QtWidgets.QMessageBox.Yes)
        if answer != QtWidgets.QMessageBox.Yes:
            return False
        close_slippi_dolphins()
        for _ in range(40):  # its pipes go with it
            if not common.bot_pipes_taken():
                return True
            QtCore.QThread.msleep(250)
        QtWidgets.QMessageBox.warning(self, 'Slippi Dolphin is open',
                                      'Slippi Dolphin is still open: close it yourself, then press Start again.')
        return False

    def set_running_controls(self, enabled: bool):
        for b in self.mode_buttons.values():
            b.setEnabled(enabled)
        for w in (self.port_combo, self.code_edit, self.bot_button):
            w.setEnabled(enabled)
        self.auto_pick.setEnabled(enabled and not (self.selected is not None and self.selected.multi))

    def restore_dolphin(self):
        if not self.dolphin_pid:
            return
        user32 = ctypes.WinDLL('user32')
        pid = self.dolphin_pid

        @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
        def cb(hwnd, _):
            owner = wt.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            if owner.value == pid and user32.IsWindowVisible(hwnd):
                user32.ShowWindow(hwnd, 9)  # SW_RESTORE
                user32.SetForegroundWindow(hwnd)
            return True

        user32.EnumWindows(cb, 0)

    def closeEvent(self, event):
        common.save_settings(self.settings)
        self.run_id += 1
        for w in list(self.workers):  # downloads stop at their next chunk
            w.cancel.set()
        if self.all_worker is not None:
            self.all_worker.wait(5000)
        if self.process is not None:
            self.stop_file.touch()
            self.process.waitForFinished(8000)
            self.kill()
        event.accept()


def install_crash_log():
    """Writes any crash (Python error, Qt fatal message, or a native crash) to logs/app-crash.log,
    and shows Python errors instead of closing, so a crash always leaves a reason."""
    import faulthandler
    import traceback
    common.LOG_DIR.mkdir(parents=True, exist_ok=True)
    path = common.LOG_DIR / 'app-crash.log'
    f = open(path, 'a', encoding='utf-8')
    f.write(f'==== {datetime.datetime.now():%Y-%m-%d %H:%M:%S} {common.VERSION} ====\n')
    f.flush()
    faulthandler.enable(f, all_threads=True)

    def report(kind, exc_type, exc, tb):
        text = ''.join(traceback.format_exception(exc_type, exc, tb))
        f.write(f'{datetime.datetime.now():%H:%M:%S} {kind}:\n{text}\n')
        f.flush()
        sys.__stderr__ and sys.__stderr__.write(text)
        try:
            QtWidgets.QMessageBox.critical(None, 'Something went wrong',
                                           f'{exc_type.__name__}: {exc}\n\nDetails were saved to {path}.')
        except Exception:
            pass
    sys.excepthook = lambda t, e, tb: report('error', t, e, tb)
    threading.excepthook = lambda a: report(f'error in thread {a.thread and a.thread.name}',
                                            a.exc_type, a.exc_value, a.exc_traceback)

    def qt_messages(mode, _context, message):
        if mode in (QtCore.QtMsgType.QtCriticalMsg, QtCore.QtMsgType.QtFatalMsg, QtCore.QtMsgType.QtWarningMsg):
            f.write(f'{datetime.datetime.now():%H:%M:%S} Qt: {message}\n')
            f.flush()
    QtCore.qInstallMessageHandler(qt_messages)


def main():
    try:
        install_crash_log()
    except Exception:
        pass
    try:  # its own taskbar icon; the mutex tells the installer the app is open
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('SSBMPhillipLauncher')
        main.mutex = ctypes.windll.kernel32.CreateMutexW(None, False, 'SSBMPhillipLauncher')
    except Exception:
        pass
    app = QtWidgets.QApplication(sys.argv)
    app.setStyle('Fusion')
    app.setStyleSheet(STYLE)
    window = Main()
    window.show()
    code = app.exec()
    # Not sys.exit(): Python's shutdown destroys Qt threads that are still working (a speed test,
    # the GPU check, a download), and Qt then ends the program with a crash ("QThread: Destroyed
    # while thread is still running"). closeEvent already saved settings and stopped the bot.
    for f in (sys.stdout, sys.stderr):
        try:
            f and f.flush()
        except Exception:
            pass
    os._exit(code)


if __name__ == '__main__':
    import multiprocessing
    multiprocessing.freeze_support()
    main()
