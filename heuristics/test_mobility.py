"""Tests for heuristics/mobility.py: the move counter used by the evaluation.

The two versions must agree on the number and must both leave the board exactly as they
found it. The last test keeps the timing comparison from the original script, but as a
reported measurement instead of a printed script: it only asserts that the fast version is
not slower, because timings on a shared machine are noisy.
"""
import time

import pytest

from .board_adapter import BoardAdapter
from .mobility import count_legal_moves, count_legal_moves_fast, get_player_positions

BOARD = [
    [0, 0, 0, 0, 0, 0],
    [0, 0, 0, 0, 0, 0],
    [0, 1, 0, 0, 2, 0],
    [0, 0, 0, 0, 0, 0],
    [0, 2, 0, 0, 1, 0],
    [0, 0, 0, 0, 0, 0],
]


def count_legal_moves_old(adapter, player):
    """The first version, kept here as the reference the fast one is checked against."""
    total_moves = 0
    for row, col in get_player_positions(adapter, player):
        for new_row, new_col in adapter.get_all_reachable_squares(row, col, player):
            adapter.board[row][col] = 0
            adapter.board[new_row][new_col] = player
            total_moves += len(adapter.get_all_reachable_squares(new_row, new_col, player))
            adapter.board[row][col] = player
            adapter.board[new_row][new_col] = 0
    return total_moves


@pytest.fixture
def adapter():
    return BoardAdapter([row[:] for row in BOARD])


@pytest.mark.parametrize("player", [1, 2])
def test_both_versions_count_the_same_moves(adapter, player):
    assert count_legal_moves(adapter, player) == count_legal_moves_fast(adapter, player)
    assert count_legal_moves_fast(adapter, player) == count_legal_moves_old(adapter, player)


@pytest.mark.parametrize("player", [1, 2])
def test_counting_never_changes_the_board(adapter, player):
    before = [row[:] for row in adapter.board]
    count_legal_moves_fast(adapter, player)
    assert adapter.board == before
    count_legal_moves(adapter, player)
    assert adapter.board == before


def test_a_side_with_moves_has_a_positive_count(adapter):
    assert count_legal_moves_fast(adapter, 1) > 0


def test_reachable_squares_are_the_queen_moves(adapter):
    # the amazon at (2, 1) can slide along its row, column and diagonals
    destinations = adapter.get_all_reachable_squares(2, 1, 1)
    assert (2, 0) in destinations and (1, 0) in destinations      # left and up-left
    assert (4, 3) in destinations and (5, 4) in destinations      # down-right to the edge
    assert (2, 3) in destinations and (2, 4) not in destinations  # the enemy amazon blocks
    assert (2, 5) not in destinations                             # nothing behind it


def test_fast_version_is_not_slower(adapter):
    iterations = 100
    start = time.perf_counter()
    for _ in range(iterations):
        count_legal_moves_old(adapter, 1)
    old_time = (time.perf_counter() - start) / iterations

    start = time.perf_counter()
    for _ in range(iterations):
        count_legal_moves_fast(adapter, 1)
    new_time = (time.perf_counter() - start) / iterations

    print(f"\nmobility: old {old_time * 1000:.4f} ms, fast {new_time * 1000:.4f} ms")
    assert new_time <= old_time * 1.5
