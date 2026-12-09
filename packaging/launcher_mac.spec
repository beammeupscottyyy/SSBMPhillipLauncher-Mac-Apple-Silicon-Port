# PyInstaller spec: "SSBM Phillip Launcher.app" for Apple Silicon (arm64).
#
#   pyinstaller --noconfirm packaging/launcher_mac.spec      (or packaging/build_mac.sh)
#
# One .app holds two programs in Contents/MacOS, sharing one set of libraries:
# "SSBM Phillip Launcher" (the window) and "phillip-bot" (the bot, started by
# the window; its JSON status lines reach the window through stdout).

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

ROOT = SPECPATH + '/..'

datas = (
    collect_data_files('melee')  # frame data CSVs, Gecko codes ini
    + [(f'{ROOT}/launcher/assets', 'assets')]
)
binaries = collect_dynamic_libs('onnxruntime')
hiddenimports = ['slippi_ai.onnx_policies', 'speed', 'enet']
# Imported lazily on the play path, and too large to bundle by accident.
excludes = ['jax', 'jaxlib', 'tensorflow', 'tensorflow_probability', 'wandb',
            'pandas', 'IPython', 'matplotlib', 'tkinter']

# (name, script, console): the window first, so it is the app's main program.
programs = [
    ('SSBM Phillip Launcher', 'launcher/app.py', False),
    ('phillip-bot', 'launcher/bot_runner.py', True),
]

analyses = []
exes = []
for name, script, console in programs:
    a = Analysis(
        [f'{ROOT}/{script}'],
        pathex=[f'{ROOT}/launcher'],
        hiddenimports=hiddenimports,
        binaries=binaries,
        datas=datas,
        excludes=excludes,
    )
    analyses.append(a)
    exes.append(EXE(
        PYZ(a.pure), a.scripts, [],
        exclude_binaries=True,
        name=name,
        console=console,
        target_arch='arm64',
    ))


def keep(entries):  # Qt's translations are not used by this window
    return [e for e in entries if 'translations' not in e[0]]


coll = COLLECT(
    *exes,
    *(keep(a.binaries) for a in analyses),
    *(keep(a.datas) for a in analyses),
    name='SSBMPhillipLauncher',
)

app = BUNDLE(
    coll,
    name='SSBM Phillip Launcher.app',
    icon=f'{ROOT}/build/icon.icns',
    bundle_identifier='com.ssbmphillip.launcher',
    info_plist={
        'CFBundleName': 'SSBM Phillip Launcher',
        'CFBundleDisplayName': 'SSBM Phillip Launcher',
        'NSHighResolutionCapable': True,
        'LSBackgroundOnly': False,  # PyInstaller's default makes a windowed app invisible: no Dock icon, no window
        'LSUIElement': False,
        'LSMinimumSystemVersion': '12.0',
        'LSApplicationCategoryType': 'public.app-category.games',
        'NSAppleEventsUsageDescription': 'Lets the launcher hide and show the bot\'s Dolphin window.',
    },
)
