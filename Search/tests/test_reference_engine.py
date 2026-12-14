"""Tests for the reference engine in amazons/board.py only (not for another engine)."""
import random

from amazons.board import Board, WHITE, BLACK, other
from amazons.search import fixed_depth_search, best_move, WIN


def snapshot(board):
    return (tuple(board.grid), tuple(sorted(board.queens[WHITE])),
            tuple(sorted(board.queens[BLACK])))


def random_position(n, plies, seed):
    rng = random.Random(seed)
    board, player = Board(n), WHITE
    for _ in range(plies):
        moves = board.legal_moves(player)
        if not moves:
            break
        board.apply(rng.choice(moves))
        player = other(player)
    return board, player


# Black's only free neighbour square is (1, 1), so White can trap it at once.
TRAP = ['B X . .',
        'X . . .',
        '. . . .',
        '. . . W']
# Black's queen has no free neighbour at all.
TRAPPED_BLACK = ['B X . .',
                 'X X . .',
                 '. . . .',
                 '. . . W']


def test_opening_move_count_on_10x10():
    assert len(Board(10).legal_moves(WHITE)) == 2176       # known value for Amazons


def test_moves_are_three_integers():
    move = Board(6).legal_moves(WHITE)[0]
    assert len(move) == 3 and all(isinstance(square, int) for square in move)


def test_apply_accepts_a_plain_tuple():
    board = Board(6)
    move = tuple(board.legal_moves(WHITE)[0])
    before = snapshot(board)
    board.apply(move)
    board.undo()
    assert snapshot(board) == before


def test_undo_restores_the_board_exactly():
    board, _ = random_position(6, 0, 0)
    before = snapshot(board)
    rng, player, played = random.Random(1), WHITE, 0
    for _ in range(25):
        moves = board.legal_moves(player)
        if not moves:
            break
        board.apply(rng.choice(moves))
        player, played = other(player), played + 1
    for _ in range(played):
        board.undo()
    assert snapshot(board) == before


def test_arrow_may_land_on_the_square_the_queen_just_left():
    board = Board.from_rows(['W . . .',
                             '. . . .',
                             '. . . .',
                             '. . . B'])
    sq = board.to_square
    assert any(m.src == sq(0, 0) and m.dst == sq(0, 2) and m.arrow == sq(0, 0)
               for m in board.legal_moves(WHITE))


def test_has_moves_matches_legal_moves():
    for seed in range(20):
        board, _ = random_position(5, 30, seed)
        for side in (WHITE, BLACK):
            assert board.has_moves(side) == bool(board.legal_moves(side))


def test_finds_the_move_that_traps_the_opponent():
    board = Board.from_rows(TRAP)
    result = fixed_depth_search(board, WHITE, 1)
    assert result.score == WIN - 1                          # won one turn from the root
    board.apply(result.move)
    assert not board.has_moves(BLACK)


def test_player_with_no_moves_gets_no_move_and_a_loss():
    result = best_move(Board.from_rows(TRAPPED_BLACK), BLACK, time_limit=0.5)
    assert result.move is None
    assert result.score == -WIN


def test_faster_win_scores_higher_than_slower_win():
    board = Board.from_rows(TRAP)
    assert fixed_depth_search(board, WHITE, 1).score == WIN - 1
    assert fixed_depth_search(board, WHITE, 3).score == WIN - 1   # still the quickest win


class StrippedEngine:
    """The reference engine with everything optional removed: only the four methods the
    search needs. This is the situation of an engine that has no queen_mobility() or
    has_moves(), as happens when an engine without those helpers meets the search code."""

    def __init__(self, n):
        self._board = Board(n)
        self.legal_moves = self._board.legal_moves
        self.apply = self._board.apply
        self.undo = self._board.undo
        self.opponent = self._board.opponent


def test_engine_without_has_moves_or_queen_mobility_still_works():
    engine = StrippedEngine(5)
    assert not hasattr(engine, 'has_moves') and not hasattr(engine, 'queen_mobility')
    before = snapshot(engine._board)
    result = best_move(engine, WHITE, time_limit=0.5, max_depth=2)   # placeholder evaluator
    assert result.move in engine._board.legal_moves(WHITE)
    assert result.depth >= 1
    assert snapshot(engine._board) == before
    # the same search finds the quickest win using only the four required methods
    trap = StrippedEngine(5)
    trap._board = Board.from_rows(['B X . . .', 'X . . . .', '. . . . .', '. . . . .', '. . . . W'])
    for name in ('legal_moves', 'apply', 'undo', 'opponent'):
        setattr(trap, name, getattr(trap._board, name))
    assert fixed_depth_search(trap, WHITE, 1).score == WIN - 1
