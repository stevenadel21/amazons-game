"""Engine-independent tests. They use only legal_moves / apply / undo / opponent, so they run
against whichever engine engine_config.py selects (the reference engine, or another one).
"""
import random
import time

import pytest

from amazons.adapters import EngineAdapter, check_engine
from amazons.ordering import no_ordering, reverse_order, seeded_shuffle, validate_ordering
from amazons.players import AIPlayer, RandomPlayer
from amazons.search import best_move, fixed_depth_search, WIN
from engine_config import new_board, PLAYERS, SUPPORTS_SMALL_BOARDS

FIRST, SECOND = PLAYERS

# Add each orderer to this list. Ordering must never change the score.
ORDERERS = [no_ordering, reverse_order, seeded_shuffle(1), seeded_shuffle(2)]

needs_small_boards = pytest.mark.skipif(
    not SUPPORTS_SMALL_BOARDS, reason='engine only supports 10x10')


def size(n):
    return n if SUPPORTS_SMALL_BOARDS else 10


def fingerprint(board):
    """A picture of the position that needs no knowledge of engine internals."""
    return [list(board.legal_moves(p)) for p in PLAYERS]


def random_position(n, plies, seed):
    """Play `plies` random turns from the start. Returns (board, side to move)."""
    rng = random.Random(seed)
    board, side = new_board(n), FIRST
    for _ in range(plies):
        moves = board.legal_moves(side)
        if not moves:
            break
        board.apply(rng.choice(moves))
        side = board.opponent(side)
    return board, side


# ----- the engine -----------------------------------------------------------------------

def test_engine_meets_the_contract():
    errors, _warnings = check_engine(new_board(size(6)), PLAYERS)
    assert errors == []


def test_undo_restores_the_position():
    board = new_board(size(6))
    before = fingerprint(board)
    rng, side, played = random.Random(1), FIRST, 0
    for _ in range(25):
        moves = board.legal_moves(side)
        if not moves:
            break
        board.apply(rng.choice(moves))
        side, played = board.opponent(side), played + 1
    for _ in range(played):
        board.undo()
    assert fingerprint(board) == before


# ----- minimax and alpha-beta ------------------------------------------------------------

def test_minimax_and_alpha_beta_agree():
    # The most important test: pruning must never change the answer, only the cost.
    cases = [(5, 1), (5, 2), (4, 3)] if SUPPORTS_SMALL_BOARDS else [(10, 1)]
    for n, depth in cases:
        for seed in range(5):
            board, side = random_position(n, 4, seed)
            before = fingerprint(board)
            plain = fixed_depth_search(board, side, depth, use_pruning=False)
            pruned = fixed_depth_search(board, side, depth, use_pruning=True)
            assert plain.score == pruned.score
            assert plain.move == pruned.move
            assert pruned.nodes <= plain.nodes
            assert fingerprint(board) == before             # the search leaves the board alone


@needs_small_boards
def test_alpha_beta_visits_far_fewer_nodes():
    board = new_board(6)
    plain = fixed_depth_search(board, FIRST, 2, use_pruning=False)
    pruned = fixed_depth_search(board, FIRST, 2, use_pruning=True)
    assert plain.score == pruned.score
    assert pruned.nodes < plain.nodes / 2
    assert pruned.cutoffs > 0 and plain.cutoffs == 0


def test_time_limit_returns_a_legal_move_and_restores_the_board():
    board = new_board(size(8))
    before = fingerprint(board)
    legal = board.legal_moves(FIRST)
    start = time.perf_counter()
    result = best_move(board, FIRST, time_limit=0.3)
    elapsed = time.perf_counter() - start
    assert result.move in legal
    assert result.depth >= 1
    assert result.timed_out
    assert fingerprint(board) == before
    assert elapsed < 5.0                                    # generous: depth 1 always finishes


@needs_small_boards
def test_iterative_deepening_reaches_deeper_levels_when_time_allows():
    result = best_move(new_board(4), FIRST, time_limit=5.0, max_depth=3)
    assert result.depth == 3
    assert [it.depth for it in result.iterations] == [1, 2, 3]
    assert not result.timed_out


@needs_small_boards
def test_a_full_game_against_random_ends_with_a_winner():
    board = new_board(5)
    players = {FIRST: AIPlayer(time_limit=0.2, max_depth=3), SECOND: RandomPlayer(seed=3)}
    side = FIRST
    for _ in range(200):
        if not board.legal_moves(side):
            break
        board.apply(players[side].choose_move(board, side))
        side = board.opponent(side)
    assert not board.legal_moves(side)                      # the game finished by itself


# ----- plug-in points for the evaluation and the move ordering ---------------------------

@pytest.mark.parametrize('orderer', ORDERERS, ids=lambda f: getattr(f, '__name__', 'orderer'))
def test_orderers_follow_the_rules_and_never_change_the_score(orderer):
    n = size(5)
    board, side = random_position(n, 4, seed=7)
    assert validate_ordering(board, side, orderer) == []
    depth = 2 if SUPPORTS_SMALL_BOARDS else 1
    baseline = fixed_depth_search(board, side, depth)
    ordered = fixed_depth_search(board, side, depth, orderer=orderer)
    assert ordered.score == baseline.score


def test_validate_ordering_catches_a_broken_orderer():
    board = new_board(size(5))
    drops_moves = lambda b, moves, player, ply: moves[:-1]
    assert validate_ordering(board, FIRST, drops_moves) != []


def test_custom_evaluator_and_orderer_are_actually_used():
    calls = {'evaluate': 0, 'order': 0}

    def evaluate(board, player):
        calls['evaluate'] += 1
        return 0

    def orderer(board, moves, player, ply):
        calls['order'] += 1
        return moves

    board = new_board(size(5))
    ai = AIPlayer(time_limit=0.2, max_depth=2, evaluate=evaluate, orderer=orderer)
    move = ai.choose_move(board, FIRST)
    assert move in board.legal_moves(FIRST)
    assert calls['evaluate'] > 0 and calls['order'] > 0


# ----- an engine that looks nothing like the Amazons engine ------------------------------

class NimEngine:
    """Take 1-3 stones; whoever cannot move loses. Moves are plain ints, the engine tracks the
    turn itself, and it has no has_moves() or queen_mobility(). If a player is passed to
    moves(), it only answers for the side whose turn it is, like a strict engine would."""

    def __init__(self, stones, sides):
        self.stones, self.sides, self.turn, self.log = stones, sides, 0, []

    def moves(self, player=None):
        if player is not None and player != self.sides[self.turn]:
            return []
        return [k for k in (1, 2, 3) if k <= self.stones]

    def make(self, k):
        self.stones -= k
        self.log.append(k)
        self.turn = 1 - self.turn

    def unmake(self):
        self.stones += self.log.pop()
        self.turn = 1 - self.turn


# Two very different engine styles: sides 0/1 and no side argument, or sides 'A'/'B' that must
# be passed in. A search that assumed Amazons-style ids (1 and 2) would fail on both.
NIM_STYLES = [((0, 1), False), (('A', 'B'), True)]


def nim_board(stones, sides, takes_player):
    return EngineAdapter(NimEngine(stones, sides), players=sides, legal_moves='moves',
                         apply='make', undo='unmake', moves_take_player=takes_player)


@pytest.mark.parametrize('sides, takes_player', NIM_STYLES)
@pytest.mark.parametrize('use_pruning', [False, True])
def test_search_works_through_an_adapter_with_a_different_engine(sides, takes_player,
                                                                  use_pruning):
    board = nim_board(10, sides, takes_player)   # leaving a multiple of 4 wins, so take 2
    result = best_move(board, sides[0], time_limit=5.0, use_pruning=use_pruning,
                       evaluate=lambda b, p: 0)
    assert result.move == 2
    assert result.score == WIN - 5               # the opponent is stuck five turns from now
    assert board.stones == 10                    # board restored


def test_check_engine_accepts_the_adapter_and_names_what_is_missing():
    errors, warnings = check_engine(nim_board(10, ('A', 'B'), True), ('A', 'B'))
    assert errors == []
    assert any('queen_mobility' in w for w in warnings)

    class Incomplete:
        def legal_moves(self, player):
            return [1]

    errors, _ = check_engine(Incomplete(), (0, 1))
    assert 'missing method: apply()' in errors
    assert 'missing method: undo()' in errors
    assert 'missing method: opponent()' in errors
