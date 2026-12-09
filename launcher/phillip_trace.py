"""Per-frame tracing and speed checks for the bot, shared by bot_runner.py
and tools/official_trace.py, so both write the same kind of trace and the
two can be compared with tools/compare_traces.py.

Perf counts, per game and every PERF_EVERY frames:
  step time     how long the bot took to choose its buttons (ms). Above
                16.7 ms (one frame at 60 fps) it can't keep up.
  skipped       in-game frame numbers the bot never saw (gaps).
  guessed       rollback frames: Dolphin re-ran frames after a late input
                from the other player (over Slippi Direct). libmelee skips
                the corrected versions, so the bot reacted to the guess.

Trace lines (JSONL, one per in-game frame the bot saw):
  {"f": frame, "g": game, "ms": step ms, "p": [bot port, opponent port],
   "b": [x, y, action, percent, stocks, on_ground, facing, jumps_left],
   "o": [same for the opponent], "in": [buttons, main x, main y, c x, c y,
   shoulder] (the bot's controller as the game reports it this frame),
   "rb": guessed frames since the previous line}
"""
import json
import time

PERF_EVERY = 30 * 60  # frames: one report every 30 seconds of game
SLOW_MS = 12.0         # warning: getting close to a frame
TOO_SLOW_MS = 1000 / 60  # one frame: can't keep up

def player_row(p):
    if p is None:
        return None
    return [round(float(p.position.x), 2), round(float(p.position.y), 2), getattr(p.action, 'name', str(p.action)),
            int(p.percent), int(p.stock), bool(p.on_ground), bool(p.facing), int(getattr(p, 'jumps_left', 0))]


def controller_row(player):
    """What a player's controller pressed this frame, as the game reports it
    (libmelee's controller_state): the same for any program running the bot."""
    try:
        c = player.controller_state
        names = {'BUTTON_A': 'A', 'BUTTON_B': 'B', 'BUTTON_X': 'X', 'BUTTON_Y': 'Y', 'BUTTON_Z': 'Z',
                 'BUTTON_L': 'L', 'BUTTON_R': 'R'}
        buttons = ''.join(short for b, short in names.items()
                          if any(getattr(k, 'name', str(k)) == b and v for k, v in c.button.items()))
        return [buttons, round(float(c.main_stick[0]), 3), round(float(c.main_stick[1]), 3),
                round(float(c.c_stick[0]), 3), round(float(c.c_stick[1]), 3),
                round(max(float(c.l_shoulder), float(c.r_shoulder)), 3)]
    except Exception:  # an unexpected layout: don't break play over a trace
        return None


class RollbackCounter:
    """Counts the frames libmelee skipped as rollbacks.

    melee.Console.step() flushes the bot's controller once, then, in
    blocking mode, once more for every rollback frame it skips (and once at
    game start). So extra flushes inside one step() are guessed frames."""

    def __init__(self, console, controller):
        self.count = 0
        self._flushes = None
        flush, step = controller.flush, console.step

        def counted_flush(*a, **k):
            if self._flushes is not None:
                self._flushes += 1
            return flush(*a, **k)

        def counted_step(*a, **k):
            self._flushes = 0
            try:
                gamestate = step(*a, **k)
            finally:
                extra, self._flushes = self._flushes - 1, None
            if gamestate is not None and getattr(gamestate, 'frame', None) == -123:
                extra -= 1  # the game-start flush
            self.count += max(0, extra)
            return gamestate

        controller.flush = counted_flush
        console.step = counted_step


class Perf:
    """Step time, skipped and guessed frames; reports through emit()."""

    def __init__(self, emit, trace_path=None, rollbacks: RollbackCounter = None, extra=None):
        self.emit = emit
        self.extra = extra  # () -> speed.CatchUp or None: model ms and held frames
        self.rollbacks = rollbacks
        self.file = open(trace_path, 'w', encoding='utf-8') if trace_path else None
        self.game = 0
        self._reset_window()
        self._reset_game()

    def _reset_window(self):
        self.w_n = 0
        self.w_sum = 0.0
        self.w_max = 0.0
        self.w_slow = 0

    def _reset_game(self):
        self.g_n = 0
        self.g_sum = 0.0
        self.g_max = 0.0
        self.g_slow = 0
        self.g_skipped = 0
        self.g_held = 0
        self.g_infer = []  # (avg ms, max ms) per report
        self.g_guessed_start = self.rollbacks.count if self.rollbacks else 0
        self.last_frame = None
        self.last_rb = self.g_guessed_start

    def new_game(self):
        if self.g_n:
            self.end_game()
        self.game += 1
        self._reset_game()
        self._reset_window()

    def frame(self, gamestate, step_s, ports):
        ms = step_s * 1000
        f = int(gamestate.frame)
        if self.last_frame is not None and f > self.last_frame + 1:
            self.g_skipped += f - self.last_frame - 1
        self.last_frame = f
        for prefix in ('w', 'g'):
            setattr(self, f'{prefix}_n', getattr(self, f'{prefix}_n') + 1)
            setattr(self, f'{prefix}_sum', getattr(self, f'{prefix}_sum') + ms)
            setattr(self, f'{prefix}_max', max(getattr(self, f'{prefix}_max'), ms))
            if ms > TOO_SLOW_MS:
                setattr(self, f'{prefix}_slow', getattr(self, f'{prefix}_slow') + 1)
        rb_now = self.rollbacks.count if self.rollbacks else 0
        if self.file:
            players = gamestate.players
            try:  # a trace must never stop the bot
                row = {'f': f, 'g': self.game, 'ms': round(ms, 3), 'p': [int(p) for p in ports],
                       'b': player_row(players.get(ports[0])), 'o': player_row(players.get(ports[1])),
                       'in': controller_row(players.get(ports[0])), 'rb': int(rb_now - self.last_rb)}
                self.file.write(json.dumps(row, separators=(',', ':'), default=float) + '\n')
            except Exception as e:
                self.emit('warning', message=f'Trace stopped: {e}')
                self.file.close()
                self.file = None
        self.last_rb = rb_now
        if self.w_n >= PERF_EVERY:
            self.report('perf')
            self._reset_window()

    def guessed(self):
        return (self.rollbacks.count if self.rollbacks else 0) - self.g_guessed_start

    def report(self, event):
        n = self.w_n if event == 'perf' else self.g_n
        if not n:
            return
        total = self.w_sum if event == 'perf' else self.g_sum
        avg = total / n
        level = 'ok' if avg <= SLOW_MS else ('slow' if avg <= TOO_SLOW_MS else 'too_slow')
        cu = self.extra() if self.extra else None
        held, infer, infer_max = cu.take() if cu else (0, 0.0, 0.0)
        self.g_held += held
        if infer:
            self.g_infer.append((infer, infer_max))
        if event == 'perf':
            w_held = held
        else:
            w_held = self.g_held
            if self.g_infer:
                infer = sum(a for a, _ in self.g_infer) / len(self.g_infer)
                infer_max = max(m for _, m in self.g_infer)
        if infer:  # the model's own time: what decides if this PC keeps up
            level = 'ok' if infer <= SLOW_MS else ('slow' if infer <= TOO_SLOW_MS else 'too_slow')
        self.emit(event, game=self.game, frames=n, avg_ms=round(avg, 2),
                  max_ms=round(self.w_max if event == 'perf' else self.g_max, 2),
                  over_frame=self.w_slow if event == 'perf' else self.g_slow,
                  skipped=self.g_skipped, guessed=self.guessed(), level=level,
                  infer_ms=round(infer, 2), infer_max_ms=round(infer_max, 2), held=w_held)

    def end_game(self):
        self.report('game_perf')
        self.g_n = 0
        if self.file:
            self.file.flush()

    def close(self):
        if self.g_n:
            self.end_game()
        if self.file:
            self.file.close()
            self.file = None


class Timer:
    def __enter__(self):
        self.t = time.perf_counter()
        return self

    def __exit__(self, *_):
        self.s = time.perf_counter() - self.t
