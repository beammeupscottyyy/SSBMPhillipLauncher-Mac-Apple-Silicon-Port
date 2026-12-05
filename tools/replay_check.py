"""Offline check: feeds a saved replay (.slp) through one or two model files
and compares, frame by frame, what they would press with what the bot
really pressed in that game. No Dolphin needed.

  python tools/replay_check.py game.slp --model A.onnx [--model2 B.onnx]
        [--bot-port 2] [--offsets 12]

What it reports:
  1. Same model, same runtime? With --model2 (for example the launcher's
     copy and the one your play script loads), the two models' outputs
     (logits) on the same frames: a tiny difference means they are the same
     bot; a big one means different files, versions or precision.
  2. Did the bot act on the frames the replay shows? The model's pick for
     each frame is compared with the bot's real inputs, shifted by -N..+N
     frames. The best match should be at shift 0. A best match at +k means
     the real inputs landed k frames late (a slow PC, or guessed frames
     over Direct): that is the "does things that have nothing to do with my
     gameplay" problem, measured.

Sampling is near-greedy (temperature 0.001) so the comparison is stable:
the same model then picks the same input on about 99% of frames, whether
it runs as .onnx or as the original .pkl (tested on slippi-ai's demo model).
For a .pkl model, install slippi-ai with the jax extra (see README).
"""
import argparse
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'launcher'))


def read_replay(path):
    import melee
    console = melee.Console(path=path, is_dolphin=False, allow_old_version=True)
    console.connect()
    states = []
    while True:
        g = console.step()
        if g is None:
            break
        if g.menu_state in (melee.Menu.IN_GAME, melee.Menu.SUDDEN_DEATH):
            states.append(g)
    return states


def stick_zone(x, y):
    """9 zones: neutral or one of 8 directions (sticks are 0..1, 0.5 = middle)."""
    dx, dy = x - 0.5, y - 0.5
    if math.hypot(dx, dy) < 0.2:
        return 'N'
    zones = ('E', 'NE', 'UP', 'NW', 'W', 'SW', 'DOWN', 'SE')
    return zones[int(((math.degrees(math.atan2(dy, dx)) + 360 + 22.5) % 360) // 45)]


def real_inputs(player):
    c = player.controller_state
    pressed = set()
    for k, v in c.button.items():
        name = getattr(k, 'name', str(k))
        if v and name in ('BUTTON_A', 'BUTTON_B', 'BUTTON_X', 'BUTTON_Y', 'BUTTON_Z', 'BUTTON_L', 'BUTTON_R'):
            pressed.add({'BUTTON_X': 'JUMP', 'BUTTON_Y': 'JUMP', 'BUTTON_L': 'SHIELD',
                         'BUTTON_R': 'SHIELD'}.get(name, name[-1]))
    if max(float(c.l_shoulder), float(c.r_shoulder)) > 0.3:
        pressed.add('SHIELD')
    return frozenset(pressed), stick_zone(*c.main_stick), stick_zone(*c.c_stick)


def model_inputs(ctrl):
    pressed = set()
    b = ctrl.buttons
    for name, short in (('A', 'A'), ('B', 'B'), ('X', 'JUMP'), ('Y', 'JUMP'), ('Z', 'Z'),
                        ('L', 'SHIELD'), ('R', 'SHIELD')):
        if bool(np.asarray(getattr(b, name, False)).reshape(-1)[0]):
            pressed.add(short)
    if float(np.asarray(ctrl.shoulder).reshape(-1)[0]) > 0.3:
        pressed.add('SHIELD')
    ms, cs = ctrl.main_stick, ctrl.c_stick
    f = lambda v: float(np.asarray(v).reshape(-1)[0])  # noqa: E731
    return frozenset(pressed), stick_zone(f(ms.x), f(ms.y)), stick_zone(f(cs.x), f(cs.y))


def run_model(path, states, ports, temperature, name=None):
    """The model's choice for each frame, and its logits (flattened)."""
    from slippi_ai import eval_lib, saving, utils
    state = saving.load_state_from_disk(path)
    names = list(state.get('name_map') or {})
    if name is None:  # slippi-ai's default name tag, as the launcher and eval_two.py use
        name = eval_lib.nametags.DEFAULT_NAME
        if names and name not in names:
            name = names[0]
    agent = eval_lib.build_delayed_agent(state, console_delay=0, batch_size=1, async_inference=False,
                                         sample_temperature=temperature, name=name)
    delay = agent.delay
    parser = eval_lib.Parser(ports=ports)
    choices, logits = [], []
    for i, g in enumerate(states):
        game = parser.get_game(g)
        game = utils.map_single_structure(lambda x: np.expand_dims(x, 0), game)
        out = agent.step(game, np.array([i == 0]))
        action = utils.map_single_structure(lambda x: np.asarray(x)[0], out.controller_state)
        choices.append(model_inputs(agent.decode_controller(action)))
        leaves = [np.asarray(x, dtype=np.float32).reshape(-1) for x in _leaves(out.logits)]
        logits.append(np.concatenate(leaves) if leaves else np.zeros(1, np.float32))
    return choices, logits, delay


def _leaves(tree):
    if hasattr(tree, '_fields'):
        for f in tree._fields:
            yield from _leaves(getattr(tree, f))
    elif isinstance(tree, (list, tuple)):
        for x in tree:
            yield from _leaves(x)
    elif isinstance(tree, dict):
        for x in tree.values():
            yield from _leaves(x)
    elif tree is not None:
        yield tree


def agreement(choices, real, shift, skip):
    """Share of frames where the model's pick at t matches the real input at t+shift."""
    n = ok = 0
    for t in range(skip, len(choices)):
        u = t + shift
        if 0 <= u < len(real):
            n += 1
            m, r = choices[t], real[u]
            ok += (m[0] == r[0]) + (m[1] == r[1]) + (m[2] == r[2])
    return ok / (3 * n) if n else 0.0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('replay')
    ap.add_argument('--model', required=True)
    ap.add_argument('--model2')
    ap.add_argument('--bot-port', type=int, default=None, help='default: the port whose character the model plays')
    ap.add_argument('--offsets', type=int, default=12)
    ap.add_argument('--temperature', type=float, default=0.001)
    ap.add_argument('--name', default=None, help='name tag, as in your play script')
    ap.add_argument('--out')
    args = ap.parse_args(argv)

    from slippi_ai import eval_lib, saving
    states = read_replay(args.replay)
    if not states:
        sys.exit('No game frames in that replay.')
    ports = sorted(states[0].players)
    if args.bot_port is None:
        chars = {c.name for c in eval_lib.AgentSummary.from_state(saving.load_state_from_disk(args.model)).characters}
        args.bot_port = next((p for p in ports if states[0].players[p].character.name in chars), ports[-1])
    opp = next(p for p in ports if p != args.bot_port)
    real = [real_inputs(g.players[args.bot_port]) for g in states]

    lines = [f'## Replay check: {os.path.basename(args.replay)}', '',
             f'{len(states)} frames, bot on port {args.bot_port}, opponent on port {opp}.', '']
    choices, logits, delay = run_model(args.model, states, (args.bot_port, opp), args.temperature, args.name)
    skip = delay + 1
    if args.model2:
        choices2, logits2, _ = run_model(args.model2, states, (args.bot_port, opp), args.temperature, args.name)
        same_pick = sum(a == b for a, b in zip(choices[skip:], choices2[skip:])) / max(1, len(choices) - skip)
        verdict = ('the same bot (differences are sampling noise only)' if same_pick >= 0.97 else
                   'close, but not the same (a different export or version)' if same_pick >= 0.85 else
                   'different bots (different file, version or settings)')
        lines += ['### Model vs model', '', f'- Same pick on {same_pick:.1%} of frames '
                  '(the same model scores about 99%)']
        both = [(a, b) for a, b in zip(logits[skip:], logits2[skip:]) if a.size > 1 and a.shape == b.shape]
        if both:  # only some runtimes return logits
            diffs = [float(np.max(np.abs(a - b))) for a, b in both]
            lines += [f'- Largest logit difference: {max(diffs):.4f}']
        lines += [f'- Verdict: **{verdict}**', '']
    scores = [(k, agreement(choices, real, k, skip)) for k in range(-args.offsets, args.offsets + 1)]
    best_k, best = max(scores, key=lambda x: x[1])
    lines += ['### Did the bot act on the frames the replay shows?', '',
              '| shift (frames) | match |', '| --- | --- |']
    lines += [f'| {k:+d}{" ←best" if k == best_k else ""} | {s:.1%} |' for k, s in scores]
    spread = best - min(s for _, s in scores)
    if best < 0.2 or spread < 0.02:
        lines += ['', 'No clear match at any shift: this model doesn\'t explain the inputs in this replay. Either '
                      'the bot in the replay was a different model (compare file hashes), or the wrong port was '
                      'picked (--bot-port).']
    elif best_k == 0:
        lines += ['', 'Best match at shift 0: the bot pressed what the model picks, on time.']
    elif best_k > 0:
        lines += ['', f'Best match at +{best_k}: the bot\'s inputs landed about {best_k} frames late. Check the '
                      'step time (too slow) and guessed frames (Direct) in the trace.']
    else:
        lines += ['', f'Best match at {best_k}: the inputs came early, which points to a different delay setting '
                      'than this model expects (console delay or model version).']
    lines += ['', f'(Match = buttons, main stick and C-stick direction all compared; model reaction delay {delay}. '
                  'A bot that played someone else entirely scores low at every shift.)', '']
    text = '\n'.join(lines)
    if args.out:
        with open(args.out, 'w', encoding='utf-8') as f:
            f.write(text)
    print(text)


if __name__ == '__main__':
    main()
