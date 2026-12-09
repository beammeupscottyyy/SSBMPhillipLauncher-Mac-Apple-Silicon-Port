"""Reads the settings out of a play script, such as the `play` script of
xpilot's slippi-ai setup, so the launcher can run the bot the same way
("Match my play setup" in Settings).

It looks for slippi-ai style flags (--p2.ai.sample_temperature=0.8,
--dolphin.online_delay 15, --agent.path model.onnx, ...) in any text file:
.bat, .cmd, .ps1, .sh or .py. Flags it doesn't know are reported, not used.
"""
import re
from pathlib import Path

FLAG = re.compile(r'(?<![\w-])--([A-Za-z_][\w.]*)(?:[= ]+("[^"]*"|\'[^\']*\'|[^\s"\'`^]+))?')

# flag name suffix -> launcher setting
KNOWN = [
    ('sample_temperature', 'temperature', float),
    ('temperature', 'temperature', float),
    ('online_delay', 'online_delay', int),
    ('console_delay', 'online_delay', int),
    ('dolphin.path', 'dolphin_path', str),
    ('dolphin_path', 'dolphin_path', str),
    ('dolphin.iso', 'iso', str),
    ('iso', 'iso', str),
    ('ai.name', 'name_tag', str),
    ('agent.name', 'name_tag', str),
    ('providers', 'provider', str),
    ('ai.path', 'model_file', str),
    ('agent.path', 'model_file', str),
    ('ai.model', 'model_name', str),
    ('agent.model', 'model_name', str),
    ('model', 'model_name', str),
    ('character', 'character', str),
    ('char', 'character', str),
    ('connect_code', 'opponent_code', str),
]
PROVIDERS = {'tensorrt': 'NvTensorRTRTXExecutionProvider', 'cuda': 'CUDAExecutionProvider',
             'cpu': 'CPUExecutionProvider', 'directml': 'DmlExecutionProvider', 'dml': 'DmlExecutionProvider'}


def _absolute(v: str) -> bool:
    return Path(v).is_absolute() or bool(re.match(r'^([A-Za-z]:[\\/]|\\\\|/)', v))


def _unquote(v):
    if v and v[0] in '"\'' and v[-1] == v[0]:
        return v[1:-1]
    return v


def parse_text(text: str, base_dir: str = '') -> dict:
    """{'settings': {...}, 'unknown': [flags], 'found': [(flag, value)]}"""
    settings, unknown, found = {}, [], []
    # Drop comment lines (rem, ::, #).
    lines = [ln for ln in text.splitlines()
             if not re.match(r'\s*(rem\b|::|#)', ln, re.I)]
    for m in FLAG.finditer('\n'.join(lines)):
        flag, value = m.group(1), _unquote(m.group(2) or '')
        found.append((flag, value))
        low = flag.lower()
        for suffix, key, kind in KNOWN:
            if low == suffix or low.endswith('.' + suffix):
                if key in settings:  # first one wins (e.g. p2 is usually the AI; p1 human)
                    break
                try:
                    v = kind(value) if kind is not str else value
                except ValueError:
                    break
                if key == 'provider':
                    v = PROVIDERS.get(v.split(',')[0].strip().lower(), v.split(',')[0].strip())
                if key == 'character':
                    v = v.upper()
                if key in ('model_file', 'dolphin_path', 'iso') and v and base_dir and not _absolute(v):
                    v = str(Path(base_dir) / v)
                settings[key] = v
                break
        else:
            if low.split('.')[-1] not in ('type', 'help', 'list'):
                unknown.append(flag)
    return {'settings': settings, 'unknown': unknown, 'found': found}


def parse_file(path) -> dict:
    p = Path(path)
    text = p.read_text(encoding='utf-8', errors='replace')
    result = parse_text(text, str(p.parent))
    result['path'] = str(p)
    return result


def describe(result: dict) -> str:
    s = result['settings']
    if not s:
        return ('No slippi-ai settings found in that file. If `play` is a program (.exe) rather than a '
                'script, send its `-help` output instead.')
    names = {'temperature': 'Temperature', 'online_delay': 'Console delay', 'dolphin_path': 'Dolphin',
             'iso': 'ISO', 'name_tag': 'Name tag', 'provider': 'Runs on', 'model_file': 'Model file',
             'model_name': 'Model', 'character': 'Bot character', 'opponent_code': 'Connect code'}
    lines = [f'{names.get(k, k)}: {v}' for k, v in s.items()]
    if result['unknown']:
        lines.append('Not used: ' + ', '.join('--' + u for u in result['unknown'][:12]))
    return '\n'.join(lines)
