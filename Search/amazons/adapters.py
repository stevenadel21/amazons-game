"""Glue between the search and any game engine.

`EngineAdapter` wraps a game engine so it offers the interface the search
expects, without editing either side. `check_engine` tells you what is still missing.

Example. Suppose the engine class is `GameState`, its moves are integer triples, it calls its
methods get_moves(side) / make_move(move) / undo_move(), and its sides are 1 and 2:

    engine = GameState(10)
    board = EngineAdapter(engine, players=(1, 2),
                          legal_moves='get_moves', apply='make_move', undo='undo_move')
    best_move(board, 1, time_limit=2.0)

Moves are passed through untouched, so their format does not matter to the search.

If the engine keeps track of whose turn it is and its move-listing method takes no side
argument, pass moves_take_player=False. The search always asks for the side to move, so it
still works, but then supply your own evaluator (the placeholder one needs moves for both sides).
"""
import random
import time


def _resolve(engine, spec):
    """spec is either the name of an engine method or a ready-made function."""
    return spec if callable(spec) else getattr(engine, spec)


class EngineAdapter:
    def __init__(self, engine, players, legal_moves='legal_moves', apply='apply', undo='undo',
                 has_moves=None, queen_mobility=None, moves_take_player=True):
        players = tuple(players)
        if len(players) != 2:
            raise ValueError('players must be the two side identifiers, e.g. (1, 2)')
        self._engine = engine
        self._players = players
        self._takes_player = moves_take_player
        self._legal = _resolve(engine, legal_moves)
        # has_moves() and queen_mobility() are optional, but if the engine already has them
        # they must be used: without has_moves() every leaf of the search would generate the
        # whole move list just to learn whether the side can move, which is 20-30x slower.
        if has_moves:
            self._has_moves = _resolve(engine, has_moves)
        else:
            self._has_moves = getattr(engine, 'has_moves', None)
            if not callable(self._has_moves):
                self._has_moves = None
        self.apply = _resolve(engine, apply)
        self.undo = _resolve(engine, undo)
        if queen_mobility:
            self.queen_mobility = _resolve(engine, queen_mobility)
        elif callable(getattr(engine, 'queen_mobility', None)):
            self.queen_mobility = engine.queen_mobility

    def legal_moves(self, player):
        moves = self._legal(player) if self._takes_player else self._legal()
        return list(moves)

    def has_moves(self, player):
        if self._has_moves is None:
            return bool(self.legal_moves(player))
        return bool(self._has_moves(player) if self._takes_player else self._has_moves())

    def opponent(self, player):
        first, second = self._players
        return second if player == first else first

    def __getattr__(self, name):
        # Anything else (grid, size, drawing helpers ...) is passed through to the engine,
        # except queen_mobility: the placeholder evaluator must not pick up a different meaning.
        if name.startswith('_') or name == 'queen_mobility':
            raise AttributeError(name)
        return getattr(self._engine, name)


def _fingerprint(board, players):
    return [list(board.legal_moves(p)) for p in players]


def check_engine(board, players, plies=20, seed=0):
    """Check that `board` can be used by the search.

    `players` = (side that moves first, other side). Returns (errors, warnings), two lists of
    text. The search will not work correctly while `errors` is not empty.
    """
    errors, warnings = [], []
    first, second = players

    for name in ('legal_moves', 'apply', 'undo', 'opponent'):
        if not callable(getattr(board, name, None)):
            errors.append(f'missing method: {name}()')
    if errors:
        return errors, warnings

    try:
        if board.opponent(first) != second or board.opponent(second) != first:
            errors.append(f'opponent() must map {first!r} <-> {second!r}')
        start = time.perf_counter()
        moves = board.legal_moves(first)
        generation_ms = (time.perf_counter() - start) * 1000
        if not isinstance(moves, (list, tuple)):
            errors.append(f'legal_moves() should return a list, not {type(moves).__name__}')
        elif not moves:
            errors.append('legal_moves() is empty in the starting position')
        else:
            try:
                hash(moves[0])
            except TypeError:
                warnings.append('moves are not hashable (e.g. lists); use tuples or ints if '
                                'move ordering needs killer/history tables')
            if moves[0] not in moves:
                errors.append('a move does not compare equal to itself; the root search needs ==')
            if len(set(map(repr, moves))) != len(moves):
                errors.append('legal_moves() returned duplicate moves')
        if generation_ms > 50:
            warnings.append(f'legal_moves() took {generation_ms:.0f} ms in the opening; '
                            'search depth will be very limited')

        # Play random moves, then undo them all: the position must come back exactly.
        before = _fingerprint(board, players)
        rng, side, played = random.Random(seed), first, 0
        for _ in range(plies):
            moves = board.legal_moves(side)
            if not moves:
                break
            board.apply(rng.choice(moves))
            side, played = board.opponent(side), played + 1
        if callable(getattr(board, 'has_moves', None)):
            for p in players:
                if bool(board.has_moves(p)) != bool(board.legal_moves(p)):
                    errors.append(f'has_moves({p!r}) disagrees with legal_moves({p!r})')
        for _ in range(played):
            board.undo()
        if _fingerprint(board, players) != before:
            errors.append(f'apply() x{played} then undo() x{played} did not restore the position')
    except Exception as error:
        errors.append(f'{type(error).__name__}: {error}  (is legal_moves(player) the right call? '
                      'wrap the engine in EngineAdapter)')
        return errors, warnings

    if not callable(getattr(board, 'has_moves', None)):
        warnings.append('no has_moves(): leaf nodes fall back to legal_moves() (slower)')
    if not callable(getattr(board, 'queen_mobility', None)):
        warnings.append('no queen_mobility(): the placeholder evaluator counts whole moves '
                        '(slower); a real evaluator replaces it anyway')
    return errors, warnings
