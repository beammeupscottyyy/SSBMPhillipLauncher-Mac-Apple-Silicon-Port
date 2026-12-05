# PyInstaller spec: a one-folder Windows build of SSBM Phillip Launcher.
#
#   pyinstaller --noconfirm packaging/launcher.spec      (or packaging/build.ps1)
#
# Produces dist/SSBMPhillipLauncher/ with "SSBM Phillip Launcher.exe" (the
# window) and phillip-bot.exe (the bot, started by the window with no
# console), sharing one _internal folder. Based on slippi-ai's own
# packaging/slippi_ai.spec.

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

ROOT = SPECPATH + '/..'

datas = (
    collect_data_files('melee')  # frame data CSVs, Gecko codes ini
    + [(f'{ROOT}/launcher/assets', 'assets')]
)
binaries = collect_dynamic_libs('onnxruntime')
hiddenimports = ['slippi_ai.onnx_policies', 'slippi_ai.winml', 'speed']
try:
    import winui3  # noqa: F401  (the winml extra: GPU through Windows ML)
except ImportError:
    pass
else:
    # Imported inside slippi_ai.winml.initialize, plus the Windows App SDK
    # bootstrap DLL next to them (as in slippi-ai's packaging/slippi_ai.spec).
    hiddenimports += collect_submodules('winui3')
    binaries += collect_dynamic_libs('winui3')
# CUDA build (packaging/build.ps1 uses .venv-cuda when it exists): bundle the
# NVIDIA CUDA/cuDNN DLLs from the nvidia-* pip packages, keeping their
# site-packages layout (_internal/nvidia/...), where onnxruntime.preload_dlls looks.
import glob, os
import onnxruntime as _ort
if 'CUDAExecutionProvider' in _ort.get_available_providers():
    site = os.path.dirname(os.path.dirname(_ort.__file__))
    for dll in glob.glob(os.path.join(site, 'nvidia', '**', '*.dll'), recursive=True):
        binaries.append((dll, os.path.relpath(os.path.dirname(dll), site)))
    print(f'CUDA build: {sum(1 for b in binaries if "nvidia" in b[1])} NVIDIA DLLs')
# Imported lazily on the play path, and too large to bundle by accident.
excludes = ['jax', 'jaxlib', 'tensorflow', 'tensorflow_probability', 'wandb',
            'pandas', 'IPython', 'matplotlib', 'tkinter']

# (name, script, console)
programs = [
    ('SSBM Phillip Launcher', 'launcher/app.py', False),
    # Console so that its JSON status lines reach the window through stdout;
    # the window starts it with CREATE_NO_WINDOW, so no console shows.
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
        icon=f'{ROOT}/launcher/assets/icon.ico',
    ))

# Not used by a Qt Widgets window: software OpenGL and Qt's translations.
def keep(entries):
    return [e for e in entries if 'opengl32sw' not in e[0] and 'translations' not in e[0].replace(chr(92), '/')]


coll = COLLECT(
    *exes,
    *(keep(a.binaries) for a in analyses),
    *(keep(a.datas) for a in analyses),
    name='SSBMPhillipLauncher',
)
