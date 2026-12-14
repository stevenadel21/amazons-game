"""
Game of the Amazons - game engine

Public interface (agreed with the rest of the team):
    Board(size=10)                 new game, player A (1) moves first
    board.legal_moves(player=None) -> list[(from, to, arrow)]
    board.apply(move)              play a move for board.to_move   (O(1))
    board.undo()                   take back the last move         (O(1))
    board.is_terminal()            True if the player to move is stuck
    board.winner()                 1 / 2 if the game is over, else None
    board.mobility(player=None)    number of legal moves (no list built)
    board.has_moves(player=None)   O(1)-ish "can this player move at all?"
    board.is_legal(move)           validate one move (used for human clicks)
    board.copy()                   independent copy (history not copied)
    board.to_numpy() / to_grid()   10x10 numpy array / list-of-lists view
    board.move_to_rc(move) / move_from_rc(move)
                                   convert between square ints and (row, col) tuples

Representation
    * Squares are ints 0..size*size-1  (square = row * size + col).
      Row 0 is the TOP of the board (player B's side), like in the brief's picture.
    * Cell values: 0 = empty, 1 = player A, 2 = player B, 3 = arrow.
    * A move is a tuple (from_sq, to_sq, arrow_sq).
"""
from __future__ import annotations

import random
from functools import lru_cache
from typing import Iterable, List, Optional, Sequence, Tuple

EMPTY, PLAYER_A, PLAYER_B, ARROW = 0, 1, 2, 3
Move = Tuple[int, int, int]

# the 8 queen directions (d_row, d_col)
DIRS = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))

# starting squares as (row, col); B starts at the top, A at the bottom.
# The 6x6 setup is only for fast debugging (as suggested in the guide).
DEFAULT_SETUPS = {
    10: {PLAYER_B: [(0, 3), (0, 6), (3, 0), (3, 9)],
         PLAYER_A: [(9, 6), (9, 3), (6, 9), (6, 0)]},
    6: {PLAYER_B: [(0, 1), (0, 4), (2, 0), (2, 5)],
        PLAYER_A: [(5, 4), (5, 1), (3, 5), (3, 0)]},
}


@lru_cache(maxsize=None)
def _build_rays(size: int):
    """rays[sq] = tuple of rays; each ray is the tuple of squares you reach by
    walking from sq in one direction until the edge (closest square first).
    Precomputed once so move generation never does coordinate arithmetic."""
    rays = []
    for r in range(size):
        for c in range(size):
            per_sq = []
            for dr, dc in DIRS:
                ray, rr, cc = [], r + dr, c + dc
                while 0 <= rr < size and 0 <= cc < size:
                    ray.append(rr * size + cc)
                    rr += dr
                    cc += dc
                if ray:
                    per_sq.append(tuple(ray))
            rays.append(tuple(per_sq))
    return tuple(rays)


def other(player: int) -> int:
    """The opponent of player (1 <-> 2)."""
    return 3 - player


class Board:
    def __init__(self, size: int = 10, setup: Optional[dict] = None):
        self.size = size
        self.n = size * size
        self.cells: List[int] = [EMPTY] * self.n          # flat list = fastest in pure Python
        self.rays = _build_rays(size)
        self.amazons = {PLAYER_A: [], PLAYER_B: []}        # squares of each player's amazons
        self.to_move = PLAYER_A
        self._history: List[Tuple[Move, int, int]] = []    # (move, player, index in amazons list)

        if setup is None:
            if size not in DEFAULT_SETUPS:
                raise ValueError(f"no default setup for size {size}; pass setup=")
            setup = DEFAULT_SETUPS[size]
        for player, squares in setup.items():
            for r, c in squares:
                sq = r * size + c
                self.cells[sq] = player
                self.amazons[player].append(sq)

    # ------------------------------------------------------------------ helpers
    def sq(self, row: int, col: int) -> int:
        return row * self.size + col

    def rc(self, sq: int) -> Tuple[int, int]:
        return divmod(sq, self.size)

    def square_name(self, sq: int) -> str:
        """'a1' = bottom-left, like chess."""
        r, c = divmod(sq, self.size)
        return f"{chr(ord('a') + c)}{self.size - r}"

    def move_str(self, move: Move) -> str:
        f, t, a = move
        return f"{self.square_name(f)}-{self.square_name(t)} x {self.square_name(a)}"

    def to_numpy(self):
        """10x10 numpy view of the board (for BFS / plotting code)."""
        import numpy as np
        return np.array(self.cells, dtype=np.int8).reshape(self.size, self.size)

    def to_grid(self) -> List[List[int]]:
        """size x size list-of-lists copy of the board (row 0 = top). Handy for UI code."""
        s = self.size
        return [self.cells[i:i + s] for i in range(0, self.n, s)]

    def move_to_rc(self, move: Move) -> Tuple[Tuple[int, int], Tuple[int, int], Tuple[int, int]]:
        """(from_sq, to_sq, arrow_sq) -> ((r, c), (r, c), (r, c)) for code that uses coordinates."""
        f, t, a = move
        return (divmod(f, self.size), divmod(t, self.size), divmod(a, self.size))

    def move_from_rc(self, move) -> Move:
        """Inverse of move_to_rc: ((r, c), (r, c), (r, c)) -> (from_sq, to_sq, arrow_sq)."""
        (fr, fc), (tr, tc), (ar, ac) = move
        return (fr * self.size + fc, tr * self.size + tc, ar * self.size + ac)

    @classmethod
    def from_grid(cls, grid: Sequence[Sequence[int]], to_move: int = PLAYER_A) -> "Board":
        """Build a board from a 2-D grid of 0/1/2/3 (handy for tests and puzzles)."""
        size = len(grid)
        b = cls.__new__(cls)
        b.size, b.n = size, size * size
        b.rays = _build_rays(size)
        b.cells = [int(v) for row in grid for v in row]
        b.amazons = {PLAYER_A: [], PLAYER_B: []}
        for sq, v in enumerate(b.cells):
            if v in (PLAYER_A, PLAYER_B):
                b.amazons[v].append(sq)
        b.to_move = to_move
        b._history = []
        return b

    def copy(self) -> "Board":
        """Independent copy (history is NOT copied - the copy can't undo past this point)."""
        b = Board.from_grid([self.cells[i:i + self.size] for i in range(0, self.n, self.size)],
                            self.to_move)
        b.amazons = {p: list(s) for p, s in self.amazons.items()}   # keep amazon order
        return b

    def __str__(self) -> str:
        sym = {EMPTY: ".", PLAYER_A: "A", PLAYER_B: "B", ARROW: "#"}
        lines = []
        for r in range(self.size):
            row = " ".join(sym[self.cells[r * self.size + c]] for c in range(self.size))
            lines.append(f"{self.size - r:>2} {row}")
        lines.append("   " + " ".join(chr(ord('a') + c) for c in range(self.size)))
        return "\n".join(lines)

    # ------------------------------------------------------------- move generation
    def _gen(self, player: int) -> Iterable[Move]:
        """Yield every legal (from, to, arrow).  Does NOT modify the board.
        Key rule: when the arrow is shot, the square the amazon just left is empty,
        so the arrow may pass through it / land on it (the `arrow != frm` test)."""
        cells, rays = self.cells, self.rays
        for frm in self.amazons[player]:
            for ray in rays[frm]:
                for to in ray:
                    if cells[to]:                      # blocked: stop this direction
                        break
                    for ray2 in rays[to]:
                        for arrow in ray2:
                            if cells[arrow] and arrow != frm:
                                break
                            yield (frm, to, arrow)

    def legal_moves(self, player: Optional[int] = None) -> List[Move]:
        """All legal moves as a list (safe to apply/undo while looping over it)."""
        return list(self._gen(player or self.to_move))

    def mobility(self, player: Optional[int] = None) -> int:
        """How many legal moves `player` has - counted without building the moves."""
        player = player or self.to_move
        cells, rays = self.cells, self.rays
        total = 0
        for frm in self.amazons[player]:
            for ray in rays[frm]:
                for to in ray:
                    if cells[to]:
                        break
                    for ray2 in rays[to]:
                        for arrow in ray2:
                            if cells[arrow] and arrow != frm:
                                break
                            total += 1
        return total

    def has_moves(self, player: Optional[int] = None) -> bool:
        """Fast check: a player can move iff one of their amazons has an EMPTY
        NEIGHBOUR (step there, shoot the arrow back onto the square you left)."""
        player = player or self.to_move
        cells, rays = self.cells, self.rays
        for frm in self.amazons[player]:
            for ray in rays[frm]:
                if not cells[ray[0]]:                  # ray[0] is the adjacent square
                    return True
        return False

    def is_legal(self, move: Move, player: Optional[int] = None) -> bool:
        """Validate a single move (used by the UI for human clicks)."""
        player = player or self.to_move
        frm, to, arrow = move
        if not all(0 <= s < self.n for s in move):
            return False
        if self.cells[frm] != player:
            return False
        if not self._line_clear(frm, to, ignore=None):
            return False
        # after moving, `frm` is empty and `to` is occupied by the mover
        return self._line_clear(to, arrow, ignore=frm)

    def _line_clear(self, a: int, b: int, ignore: Optional[int]) -> bool:
        """Is b reachable from a in a straight queen line with only empty squares
        in between and on b?  `ignore` is a square treated as empty."""
        for ray in self.rays[a]:
            if b in ray:
                for s in ray[:ray.index(b) + 1]:
                    if self.cells[s] and s != ignore:
                        return False
                return True
        return False

    # ----------------------------------------------------------------- make / undo
    def apply(self, move: Move) -> None:
        """Play `move` for the side to move.  O(1) - no board copying."""
        frm, to, arrow = move
        p = self.to_move
        cells = self.cells
        cells[frm] = EMPTY          # order matters: arrow may land on frm
        cells[to] = p
        cells[arrow] = ARROW
        lst = self.amazons[p]
        idx = lst.index(frm)
        lst[idx] = to
        self._history.append((move, p, idx))
        self.to_move = 3 - p

    def undo(self) -> Move:
        """Take back the last move and return it."""
        move, p, idx = self._history.pop()
        frm, to, arrow = move
        cells = self.cells
        cells[arrow] = EMPTY        # reverse order of apply()
        cells[to] = EMPTY
        cells[frm] = p
        self.amazons[p][idx] = frm
        self.to_move = p
        return move

    @property
    def ply(self) -> int:
        """Number of moves played so far (== number of arrows on the board)."""
        return len(self._history)

    # ---------------------------------------------------------------- terminal test
    def is_terminal(self) -> bool:
        """Game over when the player to move has no legal move (they lose)."""
        return not self.has_moves(self.to_move)

    def winner(self) -> Optional[int]:
        return other(self.to_move) if self.is_terminal() else None


# ------------------------------------------------------------------------- demo
def random_game(size: int = 10, seed: Optional[int] = None, verbose: bool = False) -> Tuple[int, int]:
    """Play random-vs-random to the end; returns (winner, number_of_moves)."""
    rng = random.Random(seed)
    b = Board(size)
    while not b.is_terminal():
        b.apply(rng.choice(b.legal_moves()))
    if verbose:
        print(b)
    return b.winner(), b.ply


if __name__ == "__main__":
    b = Board()
    print(b)
    print("moves for A at start:", b.mobility(PLAYER_A))
    w, n = random_game(seed=1, verbose=True)
    print(f"random game: player {w} wins after {n} moves")
