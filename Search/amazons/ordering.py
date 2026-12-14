"""Move ordering: the plug-in point for the move ordering.

Alpha-beta prunes more when the best moves are tried first. The search calls an "orderer":

    orderer(board, moves, player, ply) -> list of the same moves in the order to try them

Rules an orderer must follow (the tests check them with `validate_ordering`):
    * return exactly the moves it was given, only reordered: none added, none dropped
      (dropping moves is a different technique, a "beam", and changes the result);
    * leave the board as it found it (no apply() without a matching undo());
    * be fast: it runs at every internal node of the search.

Because ordering only changes the order, it must NEVER change the score alpha-beta
returns, only how many nodes it visits. That is the best test of a new orderer.

Plug it in with  AIPlayer(orderer=my_orderer)  or  best_move(..., orderer=my_orderer).
"""
import random
from collections import Counter


_NEIGHBOURS = {}


def _neighbours(size):
    """neighbours[sq] = tuple of the up-to-8 squares touching sq (built once per size)."""
    table = _NEIGHBOURS.get(size)
    if table is None:
        table = []
        for row in range(size):
            for col in range(size):
                near = []
                for dr in (-1, 0, 1):
                    for dc in (-1, 0, 1):
                        if dr or dc:
                            r, c = row + dr, col + dc
                            if 0 <= r < size and 0 <= c < size:
                                near.append(r * size + c)
                table.append(tuple(near))
        table = tuple(table)
        _NEIGHBOURS[size] = table
    return table


def no_ordering(board, moves, player, ply):
    """Default: keep the order the engine generated."""
    return moves


def order_moves(board, moves, player, ply):
    """Play-strength ordering: try the moves that take the most space away first.

    In Amazons the arrow is the attacking part of a move: an arrow that lands next to an
    enemy amazon is what walls her in. So a move is scored by

        +8  for every enemy amazon touching the arrow square,
        +2  for every enemy amazon touching the square the queen moved to,
        +1  for every empty square the arrow takes away around the enemy (space lost).

    Only the root is reordered. Below the root a node holds ~1,000-2,000 moves and scoring
    them all costs more than the cut-offs it saves (alpha-beta already refutes a move after
    about two replies), so the engine's order is kept there. `ply` is the distance from the
    root, so `ply == 0` is exactly the root.

    Works on any engine that exposes a flat board (`cells` or `grid`) plus the two sides'
    amazon lists; anything else (Nim, an unknown engine) simply keeps the engine's order.
    """
    if ply > 0 or len(moves) < 2:
        return moves

    cells = getattr(board, 'cells', None)
    amazons = getattr(board, 'amazons', None)
    size = getattr(board, 'size', None)
    if cells is None or amazons is None or size is None:
        return moves                      # an engine we cannot read: no reordering

    opponent = board.opponent(player) if callable(getattr(board, 'opponent', None)) else None
    if opponent is None or opponent not in amazons:
        return moves

    enemy = amazons[opponent]
    enemy_squares = set(enemy)
    neighbours = _neighbours(size)

    def score(move):
        _source, destination, arrow = move
        value = 0
        for square in neighbours[arrow]:
            if square in enemy_squares:
                value += 8
            elif not cells[square]:
                value += 1
        for square in neighbours[destination]:
            if square in enemy_squares:
                value += 2
        return value

    try:
        return sorted(moves, key=score, reverse=True)
    except (TypeError, ValueError):
        return moves                      # moves that are not (source, destination, arrow)



def reverse_order(board, moves, player, ply):
    """Test helper: the engine's order, backwards. Not meant for real play."""
    return list(reversed(moves))


def seeded_shuffle(seed=0):
    """Test helper: a random but repeatable order. Not meant for real play."""
    rng = random.Random(seed)

    def shuffled(board, moves, player, ply):
        moves = list(moves)
        rng.shuffle(moves)
        return moves

    return shuffled


def validate_ordering(board, player, orderer, ply=0):
    """Check an orderer on the current position. Returns a list of problems (empty = fine)."""
    moves = list(board.legal_moves(player))
    try:
        ordered = list(orderer(board, list(moves), player, ply))
    except Exception as error:                         # report instead of crashing the check
        return [f'orderer raised {type(error).__name__}: {error}']

    problems = []
    if len(ordered) != len(moves):
        problems.append(f'returned {len(ordered)} moves but was given {len(moves)}')
        return problems
    try:
        same = Counter(ordered) == Counter(moves)      # needs hashable moves (tuples, ints)
    except TypeError:
        same = all(m in moves for m in ordered) and all(m in ordered for m in moves)
    if not same:
        problems.append('returned different moves than it was given (must only reorder)')
    return problems
