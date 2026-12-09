"""Runs a Phillip (slippi-ai) model for the launcher (app.py), in one of two
ways:

  --mode pc      You and the bot on this PC: Dolphin with your settings and
                 controller on --human-port, the bot on the other port. No
                 Slippi account or internet needed (like slippi-ai's own app).
  --mode direct  The bot plays over Slippi Direct (for a Wii running SlippWii,
                 or another PC): its Dolphin logs in with --account, goes to
                 Online Play > Direct and searches for --connect-code, again
                 after every game (like slippi-ai's scripts/netplay.py).

Either way Dolphin is Slippi Launcher's, started with a temporary profile,
so the player's own Dolphin settings are never changed.

It reports what it is doing as one JSON object per line on stdout
({"event": ...}). Creating the --stop-file ends it cleanly (Dolphin closes).
(Not a "stop" line on stdin: on Windows a thread waiting on the stdin pipe
stalled libmelee's start-up until the line came.)
"""
import argparse
import json
import logging
import multiprocessing
import os
import sys
import threading
import time
import traceback
import unicodedata

START = time.monotonic()
stop = threading.Event()


def emit(event, **data):
    print(json.dumps({'event': event, 't': round(time.monotonic() - START, 1), **data}), flush=True)


def watch_stop_file(path):
    while not stop.is_set():
        if os.path.exists(path):
            stop.set()
        time.sleep(0.25)


def interrupt_on_stop(dolphin):
    """A Dolphin that stopped sending frames (paused, exited) would keep the
    main loop waiting: make that wait end."""
    stop.wait()
    try:
        dolphin.interrupt()
    except Exception:
        pass


def _retry_slippi_connect(attempts=6):
    """On macOS, Dolphin's Slippi server ignores the first ENet connection attempt
    (found by testing: the 2nd succeeds, even to the same address), so libmelee's
    single try fails. Try again with a fresh ENet host. This runs when the module
    is imported, because libmelee's connection runs in a spawned worker process
    (macOS "spawn") that imports this script again."""
    import enet
    from melee import slippstream
    original = slippstream.SlippstreamWorker.connect

    def connect(self):
        for _ in range(attempts):
            if original(self):
                return True
            self._host = enet.Host(None, 1, 0, 0)
        return False

    slippstream.SlippstreamWorker.connect = connect


if sys.platform == 'darwin':
    _retry_slippi_connect()


class _AsFirstFrame:
    """A gamestate that reports frame -123 (the first frame of a game)."""

    def __init__(self, gamestate):
        self._g = gamestate

    def __getattr__(self, k):
        return -123 if k == 'frame' else getattr(self._g, k)


def new_game_step(agent, gamestate):
    """Agent.step for a game whose first frame (-123) the bot missed.

    slippi_ai's Agent.step starts a new game (new parser with this game's
    ports, policy memory reset) only on frame -123, so a missed first frame
    would crash the first game or reuse the last game's ports. Passing the
    frame as -123 once runs exactly Agent.step's own new-game path. (The
    parser reads .frame only for Yoshi's Story's Randall: one frame off.)"""
    return agent.step(_AsFirstFrame(gamestate))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mode', choices=('pc', 'direct'), required=True)
    ap.add_argument('--model-path', required=True)
    ap.add_argument('--character', required=True)
    ap.add_argument('--iso', required=True)
    ap.add_argument('--dolphin', required=True, help="Slippi Launcher's netplay Dolphin folder")
    ap.add_argument('--stop-file', required=True)
    ap.add_argument('--stage', default='BATTLEFIELD')
    # pc
    ap.add_argument('--human-port', type=int, default=1)
    ap.add_argument('--test-cpu', type=int, default=0, help='testing: a level-N CPU in your port, games start by themselves')
    # direct
    ap.add_argument('--connect-code')
    ap.add_argument('--account', help="the bot's Slippi user.json")
    ap.add_argument('--online-delay', type=int, default=15)
    ap.add_argument('--save-replays', type=int, default=1)
    ap.add_argument('--minimize', type=int, default=1)
    # Matching xpilot's setup (the fork's Advanced settings)
    ap.add_argument('--local-delay', type=int, default=None,
                    help='this PC: console delay; default min(2, model delay), like slippi-ai\'s app')
    ap.add_argument('--temperature', type=float, default=1.0, help='sampling temperature (slippi-ai default 1.0)')
    ap.add_argument('--name-tag', default='', help='play style name tag; empty: the model\'s own')
    ap.add_argument('--threads', type=int, default=0, help='onnxruntime CPU threads; 0: its default')
    ap.add_argument('--catch-up', type=int, default=1,
                    help='hold the last input instead of slowing the game when an answer is late')
    ap.add_argument('--catch-up-ms', type=float, default=10.0)
    ap.add_argument('--provider', default='', help='onnxruntime provider; empty: slippi-ai\'s default')
    ap.add_argument('--boost-priority', type=int, default=1, help='Dolphin at Above Normal priority')
    ap.add_argument('--unthrottle', type=int, default=1, help='turn off Windows power throttling for Dolphin')
    ap.add_argument('--trace', default='', help='write a per-frame trace (JSONL) here')
    ap.add_argument('--auto-models', default='',
                    help='JSON file {opponent character: model path}: pick the model per opponent')
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format='%(asctime)s %(levelname)s %(message)s')
    threading.Thread(target=watch_stop_file, args=(args.stop_file,), daemon=True).start()

    emit('status', step='model', text='Loading the model')
    import melee
    from slippi_ai import dolphin as dolphin_lib
    from slippi_ai import eval_lib, saving, session

    import common
    import osplatform
    import phillip_trace as trace

    # libmelee tells Mainline (Beta) Slippi Dolphin from Ishiiruka by the
    # folder's name ('netplay-beta'); Mainline promoted to Stable lives in
    # 'netplay'. Tell them apart by the program in the folder instead.
    melee.console._is_mainline = common.is_mainline  # noqa: SLF001 (takes the folder or the program)

    eval_lib.disable_gpus()
    state = saving.load_state_from_disk(args.model_path)
    bot = dolphin_lib.AI(character=melee.Character[args.character])
    eval_lib.update_character(bot, state['config'])
    model_delay = eval_lib.AgentSummary.from_state(state).delay

    config = session.default_dolphin_config()  # 1x speed, graphics, stocks and time
    config.path = args.dolphin
    config.iso = args.iso
    config.stage = melee.Stage[args.stage]
    direct = args.mode == 'direct'
    if direct:
        account = common.read_account(args.account)
        if not account:
            raise RuntimeError("The bot's Slippi account is missing: add it in the launcher.")
        emit('account', name=account[0], code=account[1])
        bot_port, human_port = 1, None  # netplay ports are known once a game starts
        config.online_delay = args.online_delay
        config.connect_code = args.connect_code
        config.user_json_path = args.account  # copied into the temporary profile
        config.save_replays = bool(args.save_replays)
        config.disable_audio = True
        players = {bot_port: bot}
    else:
        human_port = args.human_port
        bot_port = 2 if human_port == 1 else 1
        # Your controller and display settings, in a temporary copy.
        config.copy_home_directory = not os.environ.get('SSBM_CLEAN_PROFILE')  # (debugging: start from a clean profile)
        config.fullscreen = None
        config.save_replays = None
        config.online_delay = (min(2, model_delay) if args.local_delay is None
                               else args.local_delay)
        you = (dolphin_lib.CPU(character=melee.Character.FOX, level=args.test_cpu) if args.test_cpu
               else dolphin_lib.Human())
        players = {human_port: you, bot_port: bot}

    if config.online_delay > model_delay:
        raise RuntimeError(f'The console delay ({config.online_delay}) is more than the model\'s delay '
                           f'({model_delay}): lower it in Settings.')
    emit('model', path=args.model_path, sha256=common.sha256_file(args.model_path), delay=model_delay,
         console_delay=config.online_delay, buffer=model_delay - config.online_delay,
         temperature=args.temperature, name_tag=args.name_tag or '(model default)',
         provider=args.provider or '(default)', mode=args.mode)
    if common.bot_pipes_taken():
        raise RuntimeError('Slippi Dolphin is already open: close it, then press Start again '
                           '(the bot can\'t control its Dolphin while another one is open).')
    emit('status', step='dolphin', text="Starting Dolphin")
    dolphin = dolphin_lib.Dolphin(players=players, **config.to_kwargs())
    threading.Thread(target=interrupt_on_stop, args=(dolphin,), daemon=True).start()
    try:
        process = getattr(dolphin.console, '_process', None)
        if process is not None:
            osplatform.unthrottle(process.pid, throttling=bool(args.unthrottle),
                                  priority=bool(args.boost_priority))
            emit('dolphin', pid=process.pid)
            if direct and args.minimize:
                threading.Timer(4.0, osplatform.minimize_windows, args=(process.pid,)).start()

        agent_kwargs = dict(console_delay=config.online_delay, async_inference=True,
                            sample_temperature=args.temperature)
        if args.name_tag:
            agent_kwargs['name'] = args.name_tag
        if args.provider:
            from slippi_ai import onnx_policies
            agent_kwargs['onnx'] = dict(providers=list(dict.fromkeys([args.provider, onnx_policies.CPU])))
        controller = dolphin.controllers[bot_port]
        import speed
        speed.tune_onnxruntime(args.threads)

        agents = {}
        catchups = {}

        def get_agent(path, loaded_state=None):
            if path not in agents:
                agents[path] = eval_lib.build_agent(
                    controller=controller,
                    opponent_port=human_port or 2,  # direct: set for each game below
                    state=loaded_state or saving.load_state_from_disk(path),
                    **agent_kwargs)
                catchups[path] = speed.wrap(agents[path], args.catch_up_ms, bool(args.catch_up))
                agents[path].start()
            return agents[path]

        auto = {}
        if args.auto_models:
            with open(args.auto_models, encoding='utf-8') as f:
                auto = json.load(f)
        agent = get_agent(args.model_path, state)
        current_path = args.model_path
        rollbacks = trace.RollbackCounter(dolphin.console, controller)
        perf = trace.Perf(emit, args.trace or None, rollbacks,
                          extra=lambda: catchups.get(current_path))
        emit('status', step='menus', text='Opening Direct mode' if direct else 'Opening the character screen')

        gamestates = dolphin.iter_gamestates(skip_menu_frames=False)
        was_in_game = False
        last_menu = None
        games = 0
        menus_since = time.monotonic()  # stuck before the character screen?
        warned = False
        try:
            while not stop.is_set():
                gamestate = next(gamestates)
                in_game = dolphin_lib.is_game_state(gamestate)
                if in_game and not was_in_game:
                    if direct:
                        # Netplay ports: ours is the one with our connect code (or name).
                        def norm(s):
                            return unicodedata.normalize('NFKC', s or '').upper()
                        ours = next((p for p, s in gamestate.players.items()
                                     if norm(s.connectCode) == norm(account[1])), None)
                        if ours is None:
                            ours = next((p for p, s in gamestate.players.items()
                                         if norm(s.displayName) == norm(account[0])), None)
                        others = [p for p in gamestate.players if p != ours]
                        if ours is None or not others:
                            emit('error', message='Could not find the bot in the game.')
                            break
                        ports = (ours, others[0])
                        opponent = gamestate.players[others[0]]
                        name = opponent.displayName or opponent.connectCode
                    else:
                        ports = (bot_port, human_port)
                        opponent = gamestate.players.get(human_port)
                        name = 'you'
                    opp_char = opponent.character.name if opponent else ''
                    want = auto.get(opp_char, args.model_path) if auto else current_path
                    if want != current_path:
                        emit('status', step='switch', text=f'Loading the bot for {opp_char}')
                        agent = get_agent(want)
                        current_path = want
                        emit('model', path=want, sha256=common.sha256_file(want), auto=True,
                             opponent_character=opp_char)
                    agent.set_ports(*ports)
                    perf.new_game()
                    missed_start = gamestate.frame != dolphin_lib.INITIAL_FRAME
                    if missed_start:
                        emit('warning', message=f'Joined the game on frame {gamestate.frame}, not at the '
                                                'start: the bot resets itself now.')
                    emit('game_start', opponent=name, opponent_character=opp_char,
                         stage=gamestate.stage.name, model=os.path.basename(current_path),
                         auto=current_path != args.model_path)
                else:
                    missed_start = False
                if in_game:
                    with trace.Timer() as t:
                        new_game_step(agent, gamestate) if missed_start else agent.step(gamestate)
                    perf.frame(gamestate, t.s, agent.players)
                    menus_since = time.monotonic()
                elif was_in_game:
                    games += 1
                    emit('game_end', games=games)
                    perf.end_game()
                    last_menu = None
                if not in_game:
                    m = gamestate.menu_state
                    if m in (melee.Menu.CHARACTER_SELECT, melee.Menu.SLIPPI_ONLINE_CSS):
                        menu = 'searching' if direct else 'pick'
                    elif m == melee.Menu.STAGE_SELECT:
                        menu = 'stage_select'
                    elif m == melee.Menu.POSTGAME_SCORES:
                        menu = 'postgame'
                    else:
                        menu = 'menus'
                    if menu == 'menus' and not warned and time.monotonic() - menus_since > 45:
                        warned = True
                        emit('stuck', message="The bot can't get Dolphin to its character screen. If Dolphin "
                                              "says \"Required update available\", open Slippi Launcher so it "
                                              "updates Dolphin. Otherwise close any other Dolphin windows (and "
                                              "other bots or tools that control Dolphin). Then press Stop and "
                                              "Start again.")
                    if menu != 'menus':
                        menus_since = time.monotonic()
                    if (menu, m) != last_menu:
                        emit('menu', state=menu, raw=getattr(m, 'name', str(m)))
                        last_menu = (menu, m)
                was_in_game = in_game
        finally:
            perf.close()
            for a in agents.values():
                a.stop()
    finally:
        dolphin.stop()
        emit('stopped')


def run():
    try:
        main()
    except StopIteration:
        emit('stopped')
    except Exception as e:  # reported to the launcher
        if stop.is_set():
            emit('stopped')
            return
        message = str(e) or type(e).__name__
        if isinstance(e, TimeoutError):
            message = "Dolphin stopped responding (was its window closed?)."
        elif type(e).__name__ == 'EnetDisconnected':
            message = "Lost the connection to Dolphin (was its window closed?). Press Start to play again."
        emit('error', message=message, trace=traceback.format_exc())
        sys.exit(1)


if __name__ == '__main__':
    multiprocessing.freeze_support()  # libmelee starts a worker process
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    if len(sys.argv) > 1 and sys.argv[1] == '--speed':  # the .exe build's speed test / GPU check
        import speed
        sys.argv = [sys.argv[0]] + sys.argv[2:]
        speed.main()
    else:
        run()
