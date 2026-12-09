"""Speed: GPU diagnosis, a per-PC speed test, ONNX thread tuning, and catch-up.

CLI (run as a subprocess by the app, so a crashing GPU driver can't take the
window down):
  python speed.py diagnose            -> one JSON line: GPUs, Windows, Windows ML state, advice
  python speed.py test --model M.onnx -> one JSON line: ms per step for each option, best first
"""
import argparse
import json
import logging
import os
import platform
import queue
import statistics
import subprocess
import sys
import time

CPU = 'CPUExecutionProvider'
CUDA = 'CUDAExecutionProvider'
DML = 'DmlExecutionProvider'
TRT_RTX = 'NvTensorRTRTXExecutionProvider'
COREML = 'CoreMLExecutionProvider'  # Apple GPU / Neural Engine (macOS)
FRAME_MS = 1000 / 60
WIN11_24H2 = 26100


# ---- ONNX session tuning ---------------------------------------------------------

def tune_onnxruntime(threads: int = 0, spinning: bool = True):
    """Makes every onnxruntime session use `threads` intra-op threads (0 = onnxruntime's
    default, one per core). For one small recurrent step per frame, 1-4 threads are
    often faster than all cores, and leave cores free for Dolphin."""
    import onnxruntime as ort
    base = getattr(ort.InferenceSession, '_phillip_base', ort.InferenceSession)

    class Tuned(base):
        _phillip_base = base

        def __init__(self, path_or_bytes, sess_options=None, *a, **kw):
            if sess_options is None:
                sess_options = ort.SessionOptions()
            if threads:
                sess_options.intra_op_num_threads = threads
            sess_options.inter_op_num_threads = 1
            sess_options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
            sess_options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            sess_options.add_session_config_entry('session.intra_op.allow_spinning', '1' if spinning else '0')
            super().__init__(path_or_bytes, sess_options, *a, **kw)

    ort.InferenceSession = Tuned


# ---- catch-up ----------------------------------------------------------------------

class CatchUp:
    """Keeps the game at full speed when the PC is briefly too slow.

    slippi-ai's async agent waits for the model's answer, and Dolphin waits for the
    bot (blocking input), so a slow step slows the bot's whole game: over Direct that
    shows up as lag and as the bot reacting to guessed frames. With catch-up, if the
    answer isn't ready within `wait_ms`, the bot holds its last input for that frame
    and skips one observation, which is how slippi-ai's own timeout works (it sends a
    neutral controller instead of holding). Answers are never reordered.
    Also times each model step (`infer`), which is the number that matters.
    """

    def __init__(self, async_agent, wait_ms: float = 10.0, enabled: bool = True):
        self.a = async_agent
        self.wait = wait_ms / 1000
        # With under 2 frames of buffer every answer is late by design: holding would drop
        # most inputs, so wait like slippi-ai does (the app asks to raise the buffer).
        self.enabled = enabled and getattr(async_agent, 'delay', 6) >= 2
        self.last = None
        self.held = 0
        self.infer_ms = []
        inner = async_agent._agent
        step = inner.step

        def timed(*args, **kw):
            t = time.perf_counter()
            try:
                return step(*args, **kw)
            finally:
                self.infer_ms.append((time.perf_counter() - t) * 1000)
        inner.step = timed
        async_agent.step = self.step

    def step(self, game, needs_reset):
        a = self.a
        if needs_reset.any():
            a._skipped_outputs = 0  # never skip the first frame of a game
            self.last = None
        a.push(game, needs_reset)
        if not self.enabled or self.last is None:
            out = a._output_queue.get()
        else:
            try:
                out = a._output_queue.get(timeout=self.wait)
            except queue.Empty:
                a._skipped_outputs += 1
                self.held += 1
                return self.last
        self.last = out
        return out

    def take(self):
        """(held frames, avg and max model ms) since the last call."""
        ms, self.infer_ms = self.infer_ms, []
        held, self.held = self.held, 0
        if not ms:
            return held, 0.0, 0.0
        return held, sum(ms) / len(ms), max(ms)


def wrap(agent, wait_ms=10.0, enabled=True):
    """Installs CatchUp on an eval_lib.Agent built with async_inference=True."""
    inner = agent._agent
    if not hasattr(inner, '_output_queue'):
        return None
    return CatchUp(inner, wait_ms, enabled)


# ---- diagnosis ---------------------------------------------------------------------

def provider_choices() -> list:
    """slippi-ai's providers here, plus Apple's CoreML on a Mac (slippi-ai doesn't list it)."""
    from slippi_ai import onnx_policies
    choices = list(onnx_policies.provider_choices())
    if sys.platform == 'darwin':
        import onnxruntime as ort
        if COREML in ort.get_available_providers() and all(c.provider != COREML for c in choices):
            choices.insert(0, onnx_policies.ProviderChoice(COREML, 'Apple GPU / Neural Engine (CoreML)'))
    return choices


def _gpus():
    if sys.platform == 'darwin':
        try:
            out = subprocess.run(['system_profiler', 'SPDisplaysDataType', '-json'], capture_output=True,
                                 text=True, timeout=20).stdout
            return [{'Name': d.get('sppci_model') or d.get('_name', 'GPU'),
                     'Cores': d.get('sppci_cores', '')} for d in json.loads(out).get('SPDisplaysDataType', [])]
        except Exception:
            return []
    if sys.platform != 'win32':
        return []
    try:
        out = subprocess.run(
            ['powershell', '-NoProfile', '-Command',
             'Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion,AdapterRAM | ConvertTo-Json'],
            capture_output=True, text=True, timeout=20, creationflags=0x08000000).stdout
        data = json.loads(out or '[]')
        return data if isinstance(data, list) else [data]
    except Exception:
        return []


def _windows():
    if sys.platform == 'darwin':
        return {'name': 'macOS ' + platform.mac_ver()[0] + ' (' + platform.machine() + ')', 'build': 0}
    if sys.platform != 'win32':
        return {'name': platform.platform(), 'build': 0}
    build = sys.getwindowsversion().build
    name = 'Windows 11' if build >= 22000 else 'Windows 10'
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\Microsoft\Windows NT\CurrentVersion') as k:
            name += ' ' + winreg.QueryValueEx(k, 'DisplayVersion')[0]
    except Exception:
        pass
    return {'name': name, 'build': build}


class _Capture(logging.Handler):
    def __init__(self):
        super().__init__(logging.WARNING)
        self.messages = []

    def emit(self, record):
        self.messages.append(record.getMessage())


def nvidia_driver_major(version: str) -> int:
    """Windows reports e.g. 32.0.15.6614 for NVIDIA 566.14."""
    digits = version.replace('.', '')
    try:
        return int(digits[-5:-2])
    except ValueError:
        return 0


def diagnose() -> dict:
    cap = _Capture()
    logging.getLogger().addHandler(cap)
    info = {'windows': _windows(), 'gpus': _gpus(), 'python': sys.version.split()[0],
            'cpu_cores': os.cpu_count()}
    try:
        import onnxruntime as ort
        info['onnxruntime'] = ort.__version__
        info['package'] = ('coreml' if COREML in ort.get_available_providers() else 'cpu') if sys.platform == 'darwin' else (
            'gpu' if CUDA in ort.get_available_providers() else ('windowsml' if _has('winui3') else 'cpu'))
        if sys.platform == 'win32':
            from slippi_ai import winml
            info['winml_installed'] = winml.installed()
        info['choices'] = [[c.provider, c.label] for c in provider_choices()]
    except Exception as e:
        info['error'] = f'{type(e).__name__}: {e}'
        info.setdefault('choices', [])
    info['warnings'] = cap.messages
    info['advice'] = advice(info)
    return info


def _has(module):
    import importlib.util
    return importlib.util.find_spec(module) is not None


def advice(info) -> list:
    """[{'text', 'fix'}]: why the GPU isn't used, and the fix ('gpu_runtime', 'cuda',
    'driver', 'gpu_pref' or '')."""
    out = []
    providers = {p for p, _ in info.get('choices', [])}
    names = ' / '.join(g.get('Name', '') for g in info.get('gpus', []))
    nvidia = [g for g in info.get('gpus', []) if 'nvidia' in g.get('Name', '').lower()]
    rtx = [g for g in nvidia if 'rtx' in g['Name'].lower()]
    build = info.get('windows', {}).get('build', 0)
    warn = ' '.join(info.get('warnings', []))
    if TRT_RTX in providers or CUDA in providers or COREML in providers:
        return out
    if sys.platform == 'darwin':
        return [{'text': 'CoreML is not available in this onnxruntime, so the bot runs on the CPU.', 'fix': ''}]
    if 'App SDK' in warn or 'MinVersion' in warn:
        out.append({'text': 'Windows ML could not start: the Windows App SDK Runtime is missing.',
                    'fix': 'gpu_runtime'})
    if rtx:
        if build and build < WIN11_24H2:
            out.append({'text': f'{rtx[0]["Name"]}: the TensorRT-RTX GPU path needs Windows 11 24H2 '
                                f'or newer (this PC: {info["windows"]["name"]}). CUDA works on any Windows.',
                        'fix': 'cuda'})
        elif nvidia_driver_major(rtx[0].get('DriverVersion', '')) and \
                nvidia_driver_major(rtx[0].get('DriverVersion', '')) < 570:
            out.append({'text': f'{rtx[0]["Name"]}: the NVIDIA driver is old for TensorRT-RTX; update it '
                                f'(GeForce Experience / NVIDIA App), or use CUDA.', 'fix': 'driver'})
        elif not out:
            out.append({'text': f'{rtx[0]["Name"]}: Windows ML did not offer TensorRT-RTX. CUDA is the '
                                f'other fast path for NVIDIA cards.', 'fix': 'cuda'})
    elif nvidia:
        out.append({'text': f'{nvidia[0]["Name"]} is not an RTX card, so Windows ML has no TensorRT-RTX '
                            f'for it. CUDA support makes it fast.', 'fix': 'cuda'})
    elif names:
        out.append({'text': f'{names}: no NVIDIA GPU. The speed test tries DirectML; if it is slower, '
                            f'the CPU is used with the fastest thread setting.', 'fix': ''})
    return out


# ---- speed test --------------------------------------------------------------------

def _time_agent(policy, providers, threads, steps):
    import numpy as np
    from slippi_ai import utils
    from slippi_ai.types import Game, reify_tuple_type
    tune_onnxruntime(threads)
    agent = policy.build_agent(batch_size=1, name_code=0, providers=providers)
    used = agent.runner.providers[0]
    game = utils.map_nt(lambda dtype: np.zeros([1], dtype), reify_tuple_type(Game))
    reset = np.full([1], False)
    for _ in range(30):
        agent.step(game, reset)
    ms = []
    for _ in range(steps):
        t = time.perf_counter()
        agent.step(game, reset)
        ms.append((time.perf_counter() - t) * 1000)
    ms.sort()
    return used, {'median': round(statistics.median(ms), 3), 'p95': round(ms[int(len(ms) * .95) - 1], 3),
                  'max': round(ms[-1], 3)}


def speed_test(model, steps=300):
    from slippi_ai import saving
    state = saving.load_state_from_disk(model)
    policy = saving.load_policy_from_state(state)
    choices = [c.provider for c in provider_choices()]
    cores = os.cpu_count() or 4
    options = [(p, 0) for p in choices if p != CPU]
    options += [(CPU, n) for n in sorted({1, 2, 4, min(8, max(1, cores // 2))}) if n <= cores] + [(CPU, 0)]
    results = []
    for provider, threads in options:
        gpu_ok = [r for r in results if 'error' not in r and r['provider'] != CPU and r['p95'] < 8]
        if gpu_ok and provider == CPU and threads not in (0,):
            continue  # a GPU is already fast: only time the CPU once, for the log
        try:
            used, r = _time_agent(policy, list(dict.fromkeys([provider, CPU])), threads, steps)
            if provider != CPU and used == CPU:
                r['error'] = f'fell back to {used}'
            results.append(dict(provider=provider, threads=threads, **r))
        except Exception as e:
            results.append(dict(provider=provider, threads=threads, error=f'{type(e).__name__}: {e}'[:300]))
    ok = sorted((r for r in results if 'error' not in r), key=lambda r: (r['p95'] + r['median']))
    return {'python': sys.executable, 'results': results, 'best': ok[0] if ok else None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('what', choices=['diagnose', 'test'])
    ap.add_argument('--model')
    ap.add_argument('--steps', type=int, default=150)
    args = ap.parse_args()
    logging.basicConfig(level=logging.WARNING)
    out = diagnose() if args.what == 'diagnose' else speed_test(args.model, args.steps)
    print('@@' + json.dumps(out), flush=True)


if __name__ == '__main__':
    main()
