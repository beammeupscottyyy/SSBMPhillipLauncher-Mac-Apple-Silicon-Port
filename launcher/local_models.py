"""Models from a folder on this PC, such as the models of xpilot's own
slippi-ai setup, listed next to the online index.

.onnx files are read with slippi-ai's own info_from_file() (delay,
characters, opponents and format come from the file). .pkl checkpoints
(JAX/TensorFlow) are listed too, but the app runs ONNX only: convert them
with tools/convert_pkl.ps1 (slippi-ai's scripts/export_onnx.py).

Results are cached by path, size and modification time in
local-models.json, since reading a model file takes a moment.
"""
import json
import os
from pathlib import Path

import common

CACHE = common.DATA / 'local-models.json'
EXTENSIONS = ('.onnx', '.pkl')
MAX_FILES = 500


def _load_cache() -> dict:
    try:
        return json.loads(CACHE.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def _save_cache(cache: dict):
    common.DATA.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(cache, indent=1), encoding='utf-8')


def _info_dict(path: Path) -> dict:
    """An index-style entry for a local model file (may raise)."""
    from slippi_ai import models as model_index
    if path.suffix == '.onnx':
        info = model_index.info_from_file(str(path), name=path.stem, url=path.as_uri(),
                                          description=f'From your folder: {path}')
        d = info.to_json()
    else:
        from slippi_ai import eval_lib, saving
        state = saving.load_state_from_disk(str(path))
        s = eval_lib.AgentSummary.from_state(state)
        d = dict(name=path.stem, url=path.as_uri(), sha256=common.sha256_file(path), size=path.stat().st_size,
                 format_version=-1, batch_size=1, agent_type=s.type.name,
                 characters=[c.name for c in s.characters], opponents=[c.name for c in s.opponents],
                 delay=s.delay, description=f'From your folder: {path} (needs converting to .onnx)')
    return d


def scan(folder) -> list:
    """[(ModelInfo, local path, error or '')] for the model files in folder."""
    from slippi_ai import models as model_index
    if not folder or not Path(folder).is_dir():
        return []
    cache = _load_cache()
    out, changed = [], False
    files = []
    for root, _, names in os.walk(folder):
        files += [Path(root) / n for n in names if n.lower().endswith(EXTENSIONS)]
        if len(files) > MAX_FILES:
            break
    for path in sorted(files)[:MAX_FILES]:
        st = path.stat()
        key = str(path)
        stamp = [st.st_size, int(st.st_mtime)]
        entry = cache.get(key)
        if not entry or entry.get('stamp') != stamp:
            try:
                entry = {'stamp': stamp, 'info': _info_dict(path), 'error': ''}
            except Exception as e:  # shown next to the file in the list
                entry = {'stamp': stamp, 'info': None, 'error': f'{type(e).__name__}: {e}'}
            cache[key] = entry
            changed = True
        if entry['info']:
            out.append((model_index.ModelInfo.from_json(entry['info']), key, ''))
        else:
            out.append((None, key, entry['error']))
    if changed:
        _save_cache(cache)
    return out


def guess_folder() -> str:
    """A slippi-ai folder on this PC (searched 2 levels under Desktop,
    Documents and Downloads), e.g. Desktop\\local phillip\\slippi-ai_windows,
    or ''. scan() searches it recursively for model files."""
    home = Path.home()
    for base in (home / 'Desktop', home / 'Documents', home / 'Downloads'):
        try:
            level1 = [d for d in base.iterdir() if d.is_dir()]
        except OSError:
            continue
        for d in level1:
            if d.name.lower().startswith('slippi-ai'):
                return str(d)
        for d in level1:
            try:
                for sub in d.iterdir():
                    if sub.is_dir() and sub.name.lower().startswith('slippi-ai'):
                        return str(sub)
            except OSError:
                continue
    return ''
