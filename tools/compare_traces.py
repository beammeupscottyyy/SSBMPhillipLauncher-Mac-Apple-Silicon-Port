"""Compares per-frame traces of the bot side by side.

  python tools/compare_traces.py launcher.jsonl official.jsonl [more.jsonl] [--out report.md]

Traces come from the launcher (Settings > Advanced > Write a per-frame
trace; saved in %LOCALAPPDATA%\\SSBMPhillipLauncher\\logs) or from
tools/official_trace.py (xpilot's own code path). Same model, same stage,
same mode, a few games each, then compare:

  step ms        how long the bot took per frame (over 16.7 ms = too slow)
  skipped        frames the bot never saw
  guessed        frames re-run after a late input over Direct (rollbacks)
  SDs            deaths with no hit taken in the 4 seconds before
  odd attacks    attacks started while the opponent was over 45 units away
  idle           frames with nothing pressed and the stick in the middle
"""
import argparse
import json
import math
import sys
from pathlib import Path

FAR = 45.0  # units: about half of Battlefield's main platform
SD_WINDOW = 240  # frames (4 s): a death with no damage taken in this window is an SD
ATTACK_WORDS = ('ATTACK', 'SMASH', 'NAIR', 'FAIR', 'BAIR', 'UAIR', 'DAIR', 'TILT', 'NEUTRAL_B', 'SWORD_DANCE',
                'DOLPHIN_SLASH', 'SHIELD_BREAKER', 'GRAB')


def is_attack(action: str) -> bool:
    a = (action or '').upper()
    return any(w in a for w in ATTACK_WORDS) and 'LANDING' not in a and 'GRABBED' not in a


def load(path):
    rows = []
    with open(path, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    pass
    return rows


def pct(xs, q):
    if not xs:
        return 0.0
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))]


def analyze(rows) -> dict:
    ms = [r['ms'] for r in rows if r.get('ms') is not None]
    games = sorted({r['g'] for r in rows})
    skipped = guessed = deaths = sds = odd = attacks = idle = 0
    dist_sum, dist_n = 0.0, 0
    by_game = {}
    for r in rows:
        by_game.setdefault(r['g'], []).append(r)
    for g, rs in by_game.items():
        last_f = None
        last_hit = -10 ** 9
        prev = None
        for r in rs:
            f = r['f']
            if last_f is not None and f > last_f + 1:
                skipped += f - last_f - 1
            last_f = f
            guessed += r.get('rb', 0) or 0
            b, o = r.get('b'), r.get('o')
            if not b or not o:
                prev = r
                continue
            d = math.hypot(b[0] - o[0], b[1] - o[1])
            dist_sum += d
            dist_n += 1
            if prev and prev.get('b'):
                pb = prev['b']
                if b[3] > pb[3]:
                    last_hit = f
                if b[4] < pb[4]:
                    deaths += 1
                    if f - last_hit > SD_WINDOW:
                        sds += 1
                if is_attack(b[2]) and not is_attack(pb[2]):
                    attacks += 1
                    if d > FAR:
                        odd += 1
            inp = r.get('in')
            if inp and not inp[0] and abs(inp[1] - 0.5) < 0.05 and abs(inp[2] - 0.5) < 0.05:
                idle += 1
            prev = r
    minutes = max(len(rows) / 3600, 1e-9)
    return {
        'games': len(games),
        'frames': len(rows),
        'minutes': round(len(rows) / 3600, 1),
        'step ms avg': round(sum(ms) / len(ms), 2) if ms else 0,
        'step ms p95': round(pct(ms, 0.95), 2),
        'step ms max': round(max(ms), 2) if ms else 0,
        'frames over 16.7 ms': f'{sum(1 for x in ms if x > 1000 / 60) / max(1, len(ms)):.1%}',
        'skipped frames': skipped,
        'guessed frames': f'{guessed} ({guessed / max(1, len(rows)):.1%})',
        'deaths': deaths,
        'SDs (no hit in 4 s)': sds,
        'SDs per game': round(sds / max(1, len(games)), 2),
        'attacks per minute': round(attacks / minutes, 1),
        'odd attacks (opponent > 45 away)': f'{odd} ({odd / max(1, attacks):.0%} of attacks)',
        'avg distance to opponent': round(dist_sum / max(1, dist_n), 1),
        'idle frames': f'{idle / max(1, len(rows)):.0%}',
    }


def verdicts(results: dict) -> list:
    out = []
    for name, r in results.items():
        avg = r['step ms avg']
        if avg > 1000 / 60:
            out.append(f'- {name}: the bot is too slow ({avg} ms per frame): it presses buttons late. Use the GPU.')
        elif avg > 12:
            out.append(f'- {name}: the bot is close to too slow ({avg} ms per frame).')
        g = float(r['guessed frames'].split('(')[1].rstrip('%)')) / 100
        if g > 0.05:
            out.append(f'- {name}: {g:.0%} of frames were guessed over Direct: raise your own input delay.')
        if r['skipped frames']:
            out.append(f'- {name}: {r["skipped frames"]} frames skipped.')
    names = list(results)
    if len(names) >= 2:
        a, b = results[names[0]], results[names[1]]
        if a['SDs per game'] > b['SDs per game'] + 0.5:
            out.append(f'- {names[0]} SDs more than {names[1]} ({a["SDs per game"]} vs {b["SDs per game"]} per game).')
        if b['SDs per game'] > a['SDs per game'] + 0.5:
            out.append(f'- {names[1]} SDs more than {names[0]} ({b["SDs per game"]} vs {a["SDs per game"]} per game).')
    return out or ['- No speed or timing problems found in these traces.']


def report(paths) -> str:
    results = {Path(p).name: analyze(load(p)) for p in paths}
    keys = list(next(iter(results.values())).keys())
    lines = ['| | ' + ' | '.join(results) + ' |', '| --- |' + ' --- |' * len(results)]
    for k in keys:
        lines.append(f'| {k} | ' + ' | '.join(str(r[k]) for r in results.values()) + ' |')
    return '\n'.join(['## Traces', '', *lines, '', '## What stands out', '', *verdicts(results), ''])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('traces', nargs='+')
    ap.add_argument('--out')
    args = ap.parse_args(argv)
    text = report(args.traces)
    if args.out:
        Path(args.out).write_text(text, encoding='utf-8')
    print(text)


if __name__ == '__main__':
    sys.exit(main())
