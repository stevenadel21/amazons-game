"""Tests for heuristics/territory.py: BFS distances and the territory score.

The original file was a script that printed a comparison against an older BFS. The same
comparison is kept here as assertions, so a broken BFS fails the suite instead of scrolling
past in the output.
"""
import pytest

from .board_adapter import BoardAdapter
from .territory import calculate_territory_score, get_distances, get_player_positions

BOARD = [
    [1, 0, 0, 0, 0],
    [0, 0, 0, 0, 0],
    [0, 0, 3, 0, 0],
    [0, 0, 0, 0, 0],
    [0, 0, 0, 0, 2],
]


def old_get_distances(adapter, amazon_positions, player):
    """The first BFS, kept as the reference: it asks the adapter for reachable squares."""
    from collections import deque

    queue = deque()
    distances = {}
    for position in amazon_positions:
        queue.append(position)
        distances[position] = 0

    while queue:
        row, col = queue.popleft()
        current = distances[(row, col)]
        for position in adapter.get_all_reachable_squares(row, col, player):
            if position not in distances:
                distances[position] = current + 1
                queue.append(position)
    return distances


@pytest.fixture
def adapter():
    return BoardAdapter([row[:] for row in BOARD])


def test_player_positions_are_found(adapter):
    assert get_player_positions(adapter, 1) == [(0, 0)]
    assert get_player_positions(adapter, 2) == [(4, 4)]


def test_new_bfs_matches_the_old_one(adapter):
    for player in (1, 2):
        positions = get_player_positions(adapter, player)
        assert get_distances(adapter, positions, player) == old_get_distances(
            adapter, positions, player)


def test_the_arrow_is_never_crossed(adapter):
    distances = get_distances(adapter, get_player_positions(adapter, 1), 1)
    assert (2, 2) not in distances          # the arrow square itself is not empty
    assert (2, 3) in distances              # but the squares behind it are reachable the long way


def test_territory_score_is_zero_for_a_symmetric_board():
    symmetric = [
        [1, 0, 0, 0, 2],
        [0, 0, 0, 0, 0],
        [0, 0, 3, 0, 0],
        [0, 0, 0, 0, 0],
        [2, 0, 0, 0, 1],
    ]
    mirror = BoardAdapter(symmetric)
    score = calculate_territory_score(
        mirror,
        get_distances(mirror, get_player_positions(mirror, 1), 1),
        get_distances(mirror, get_player_positions(mirror, 2), 2),
    )
    assert score == 0


def test_a_central_amazon_owns_more_squares_than_a_corner_one():
    board = [
        [0, 0, 0, 0, 0],
        [0, 1, 0, 0, 0],          # player 1 in the middle of the board
        [0, 0, 0, 0, 0],
        [0, 0, 0, 0, 0],
        [0, 0, 0, 0, 2],          # player 2 in the corner
    ]
    adapter = BoardAdapter(board)
    one = get_distances(adapter, get_player_positions(adapter, 1), 1)
    two = get_distances(adapter, get_player_positions(adapter, 2), 2)
    assert calculate_territory_score(adapter, one, two) == 3
    assert calculate_territory_score(adapter, two, one) == -3
