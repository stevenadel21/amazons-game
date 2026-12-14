"""The evaluator the search actually calls (step 3, wired into step 2).

Two versions of the same idea live in this folder:

* ``evaluation.evaluate_board`` (used by ``benchmark_evaluation.py`` and the report) is the
  readable one. It is built on ``BoardAdapter`` and counts whole legal moves, which costs
  about 3 ms per call. Fine for a report, far too slow inside a search that calls it tens of
  thousands of times.
* ``search_evaluate`` below is the same evaluation computed straight on the engine's flat
  ``cells`` list: about 0.03 ms per call, roughly 100x faster. That difference is what makes
  a real search depth possible inside the UI's time limits.

What the score means
--------------------
Amazons is a game of space: you win by taking squares away from the opponent. Two cheap
measures stand in for "space" and both are symmetric, as negamax requires:

    mobility  the number of squares a side's queens can slide to (arrows not counted).
              Whoever can go more places has more room to manoeuvre and more choices.
    space     the number of empty squares touching (8-neighbourhood) a side's queens.
              A queen with open neighbours is alive; a queen walled in by arrows is dying.

    score = 2 * (my mobility - their mobility) + 1 * (my space - their space)

Both numbers are small (tens), so the score always stays far below search.WIN (1,000,000).
The function never touches the board: no copies, no apply/undo, nothing to restore.
"""
from .board_adapter import BoardAdapter
from .evaluation import evaluate_board

MOBILITY_WEIGHT = 2
SPACE_WEIGHT = 1

_NEIGHBOURS = {}


def _neighbours(n):
    """neighbours[sq] = tuple of the up-to-8 squares touching sq (computed once per size)."""
    table = _NEIGHBOURS.get(n)
    if table is None:
        table = []
        for r in range(n):
            for c in range(n):
                near = []
                for dr in (-1, 0, 1):
                    for dc in (-1, 0, 1):
                        if dr or dc:
                            rr, cc = r + dr, c + dc
                            if 0 <= rr < n and 0 <= cc < n:
                                near.append(rr * n + cc)
                table.append(tuple(near))
        table = tuple(table)
        _NEIGHBOURS[n] = table
    return table


def _mobility(cells, rays, queens):
    """Squares the given queens can slide to (the arrow part of a move is not counted)."""
    total = 0
    for queen in queens:
        for ray in rays[queen]:
            for square in ray:
                if cells[square]:
                    break            # a queen or an arrow blocks the rest of this line
                total += 1
    return total


def _space(cells, neighbours, queens):
    """Empty squares touching this side's queens."""
    total = 0
    for queen in queens:
        for square in neighbours[queen]:
            if not cells[square]:
                total += 1
    return total


def _layout(board):
    """(cells, rays, size, amazons) for the engines this project supports, or None.

    The engine in ``Search/amazons/board.py`` keeps ``cells`` (flat list) and ``amazons``;
    the one in ``game_engine/board.py`` keeps ``grid`` and ``queens``. Anything else returns
    None and gets the readable-but-slow path instead of an error.
    """
    cells = getattr(board, 'cells', None)
    if cells is not None:
        return cells, board.rays, board.size, board.amazons
    grid = getattr(board, 'grid', None)
    if grid is not None:
        return grid, board.rays, board.n, board.queens
    return None


def search_evaluate(board, player):
    """Score `board` from `player`'s point of view. This is the search's `evaluate`."""
    layout = _layout(board)
    if layout is None:
        # Unknown engine: fall back to the adapter version so the search still works.
        return evaluate_board(BoardAdapter(board.to_grid()), player)

    cells, rays, size, amazons = layout
    opponent = board.opponent(player) if callable(getattr(board, 'opponent', None)) else 3 - player
    mine, theirs = amazons[player], amazons[opponent]

    score = MOBILITY_WEIGHT * (_mobility(cells, rays, mine) - _mobility(cells, rays, theirs))
    neighbours = _neighbours(size)
    score += SPACE_WEIGHT * (_space(cells, neighbours, mine) - _space(cells, neighbours, theirs))
    return score
