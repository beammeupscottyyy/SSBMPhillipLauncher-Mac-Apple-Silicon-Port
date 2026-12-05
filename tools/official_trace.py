"""Plays the bot with xpilot's (vladfi1's) own slippi-ai code path and
writes the same per-frame trace as the launcher, for tools/compare_traces.py.

  On this PC (slippi_ai.session, the loop behind eval_two.py and the
  official app):
    python tools/official_trace.py --mode pc --model <file.onnx> --char FALCO
        --human-port 1 --trace official-pc.jsonl

  Over Slippi Direct (the loop of slippi-ai's scripts/netplay.py):
    python tools/official_trace.py --mode direct --model <file.onnx> --char FALCO
        --connect-code ABCD#123 --user-json <bot's user.json> --trace official-direct.jsonl

Nothing here is the launcher's code: only slippi-ai's, plus the tracer.
Use the same flags your play script uses (--temperature, --name,
--online-delay) so the run matches it.
"""
import argparse
import json
import multiprocessing
import os
import sys
import time
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'launcher'))


def emit(event, **data):
    print(json.dumps({'event': event, **data}), flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--mode', choices=('pc', 'direct'), required=True)
    ap.add_argument('--model', required=True, help='model file (.onnx, or .pkl with jax installed)')
    ap.add_argument('--char', default='FOX')
    ap.add_argument('--trace', required=True)
    ap.add_argument('--dolphin-path', default=None, help='Slippi Dolphin folder; default: found by libmelee')
    ap.add_argument('--iso', default=None)
    ap.add_argument('--temperature', type=float, default=1.0)
    ap.add_argument('--name', default=None, help='name tag; default: the model\'s own')
    ap.add_argument('--games', type=int, default=None, help='stop after this many games')
    # pc
    ap.add_argument('--human-port', type=int, default=1)
    ap.add_argument('--copy-home', type=int, default=1, help='use your own Dolphin settings and controller')
    # direct
    ap.add_argument('--connect-code')
    ap.add_argument('--user-json')
    ap.add_argument('--online-delay', type=int, default=15, help='direct: netplay.py default 15')
    args = ap.parse_args()

    import melee
    from slippi_ai import dolphin as dolphin_lib
    from slippi_ai import eval_lib, saving, session, utils
    import phillip_trace as trace

    agent_kwargs = {'path': args.model, 'sample_temperature': args.temperature, 'async_inference': True}
    if args.name:
        agent_kwargs['name'] = args.name

    if args.mode == 'pc':
        # Exactly what slippi-ai's app builds (gui/app.py _session_config).
        defaults = utils.map_nt(lambda item: item.default, session.player_flags())
        ai = utils.map_nt(lambda x: x, defaults)
        ai['type'] = 'ai'
        ai['character'] = melee.Character[args.char]
        ai['ai'].update(path=args.model, sample_temperature=args.temperature)
        if args.name:
            ai['ai']['name'] = args.name
        human = utils.map_nt(lambda x: x, defaults)
        human['type'] = 'human'
        ai_port = 2 if args.human_port == 1 else 1
        dolphin = session.default_dolphin_config()
        if args.dolphin_path:
            dolphin.path = args.dolphin_path
        if args.iso:
            dolphin.iso = args.iso
        delay = eval_lib.AgentSummary.from_state(saving.load_state_from_disk(args.model)).delay
        dolphin.online_delay = min(dolphin.online_delay, delay)
        dolphin.copy_home_directory = bool(args.copy_home)
        if dolphin.copy_home_directory:
            dolphin.fullscreen = None
            dolphin.save_replays = None
        config = session.SessionConfig(players={ai_port: ai, args.human_port: human}, dolphin=dolphin,
                                       num_games=args.games)
        with session.Session(config) as s:
            rollbacks = trace.RollbackCounter(s.dolphin.console, s.dolphin.controllers[ai_port])
            perf = trace.Perf(emit, args.trace, rollbacks)
            try:
                for frame in s.frames():
                    g = frame.gamestate
                    if g.frame == dolphin_lib.INITIAL_FRAME:
                        perf.new_game()
                    perf.frame(g, frame.step_time, (ai_port, args.human_port))
            except KeyboardInterrupt:
                pass
            finally:
                perf.close()
        return

    # Over Slippi Direct: scripts/netplay.py's loop, with the tracer. (netplay.py also passes
    # run_on_cpu=True, which today's ONNX and JAX agents reject, so it's left out.)
    if not (args.connect_code and args.user_json):
        ap.error('--connect-code and --user-json are needed over Direct')
    eval_lib.disable_gpus()
    port = 1
    state = saving.load_state_from_disk(args.model)
    player = dolphin_lib.AI(character=melee.Character[args.char])
    eval_lib.update_character(player, state['config'])
    dolphin_kwargs = dict(path=args.dolphin_path, iso=args.iso, online_delay=args.online_delay,
                          connect_code=args.connect_code, user_json_path=args.user_json)
    dolphin = dolphin_lib.Dolphin(players={port: player},
                                  **{k: v for k, v in dolphin_kwargs.items() if v is not None})
    agent_kwargs.pop('path')
    agent = eval_lib.build_agent(controller=dolphin.controllers[port], opponent_port=None,
                                 console_delay=args.online_delay, state=state,
                                 **agent_kwargs)
    with open(args.user_json, encoding='utf-8') as f:
        display_name = json.load(f)['displayName']
    rollbacks = trace.RollbackCounter(dolphin.console, dolphin.controllers[port])
    perf = trace.Perf(emit, args.trace, rollbacks)
    games = 0
    try:
        agent.start()
        while True:
            gamestate = dolphin.step()
            if gamestate.frame == dolphin_lib.INITIAL_FRAME or perf.game == 0:
                name_to_port = {unicodedata.normalize('NFKC', p.displayName): n
                                for n, p in gamestate.players.items()}
                actual = name_to_port[display_name]
                others = [n for n in gamestate.players if n != actual]
                agent.players = (actual, others[0])
                if perf.game:
                    games += 1
                    if args.games and games >= args.games:
                        break
                perf.new_game()
            t = time.perf_counter()
            agent.step(gamestate)
            perf.frame(gamestate, time.perf_counter() - t, agent.players)
    except KeyboardInterrupt:
        pass
    finally:
        perf.close()
        agent.stop()
        dolphin.stop()


if __name__ == '__main__':
    multiprocessing.freeze_support()
    main()
