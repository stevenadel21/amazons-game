"""Reference engine for the Game of the Amazons: a small stand-in so the search can run.

Moves are three integers (src, dst, arrow): flat square indices, row * n + col.
Plain tuples of three ints work too, so this matches an engine that represents a move
as an integer triple.

The search only needs these four methods (see search.py). Anything else is optional:

    legal_moves(player)     list of moves
    apply(move), undo()     make a move / take it back (a stack: last made, first undone)
    opponent(player)        the other side
    has_moves(player)       optional speed-up for leaf nodes
    queen_mobility(player)  optional speed-up for the placeholder evaluation

Inside the class the grid is a flat list, because indexing a Python list is faster than
indexing a NumPy array one cell at a time.
"""
from collections import namedtuple

EMPTY, WHITE, BLACK, ARROW = 0, 1, 2, 3
Move = namedtuple('Move', 'src dst arrow')          # three ints: flat square indices
DIRS = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
SYMBOLS = {EMPTY: '.', WHITE: 'W', BLACK: 'B', ARROW: 'X'}
FROM_SYMBOL = {'W': WHITE, 'B': BLACK, 'X': ARROW}


def other(player):
    return BLACK if player == WHITE else WHITE


_RAY_CACHE = {}


def _rays_for(n):
    """For every square, the straight lines leaving it, as tuples of flat indices.

    rays[sq] is a tuple of up to 8 rays; each ray lists the squares in order of distance.
    Pre-computing these once makes move generation much faster.
    """
    if n not in _RAY_CACHE:
        rays = []
        for r in range(n):
            for c in range(n):
                square_rays = []
                for dr, dc in DIRS:
                    ray, rr, cc = [], r + dr, c + dc
                    while 0 <= rr < n and 0 <= cc < n:
                        ray.append(rr * n + cc)
                        rr += dr
                        cc += dc
                    if ray:
                        square_rays.append(tuple(ray))
                rays.append(tuple(square_rays))
        _RAY_CACHE[n] = tuple(rays)
    return _RAY_CACHE[n]


class Board:
    def __init__(self, n=10, setup=True):
        self.n = n
        self.grid = [EMPTY] * (n * n)
        self.queens = {WHITE: [], BLACK: []}        # flat indices of each side's queens
        self.history = []                           # undo stack
        self.rays = _rays_for(n)
        self.rc = [divmod(i, n) for i in range(n * n)]   # flat index -> (row, col)
        if setup:
            self._place_start_position()

    # ----- setup helpers -------------------------------------------------------------

    def _place_start_position(self):
        """Standard 10x10 start; other sizes use the same pattern scaled down (n >= 4)."""
        n = self.n
        if n < 4:
            raise ValueError('board must be at least 4x4')
        k, last = n // 3, n - 1
        black = [(0, k), (0, last - k), (k, 0), (k, last)]
        white = [(last, k), (last, last - k), (last - k, 0), (last - k, last)]
        for player, squares in ((BLACK, black), (WHITE, white)):
            for r, c in squares:
                self.grid[r * n + c] = player
                self.queens[player].append(r * n + c)

    @classmethod
    def from_rows(cls, rows):
        """Build a position from text rows: '.' empty, 'W'/'B' queens, 'X' arrow."""
        rows = [row.replace(' ', '') for row in rows]
        n = len(rows)
        if any(len(row) != n for row in rows):
            raise ValueError('board must be square')
        board = cls(n, setup=False)
        for r, row in enumerate(rows):
            for c, ch in enumerate(row):
                if ch == '.':
                    continue
                value = FROM_SYMBOL[ch]
                board.grid[r * n + c] = value
                if value in (WHITE, BLACK):
                    board.queens[value].append(r * n + c)
        return board

    def copy(self):
        clone = Board(self.n, setup=False)
        clone.grid = self.grid[:]
        clone.queens = {WHITE: self.queens[WHITE][:], BLACK: self.queens[BLACK][:]}
        return clone

    # ----- rules ---------------------------------------------------------------------

    def legal_moves(self, player):
        """All (queen move + arrow) turns for `player`."""
        grid, rays = self.grid, self.rays
        moves = []
        for src in self.queens[player]:
            grid[src] = EMPTY               # lift the queen: its old square is free for the arrow
            for ray in rays[src]:
                for dst in ray:
                    if grid[dst] != EMPTY:
                        break
                    for arrow_ray in rays[dst]:
                        for arrow in arrow_ray:
                            if grid[arrow] != EMPTY:
                                break
                            moves.append(Move(src, dst, arrow))
            grid[src] = player              # put the queen back
        return moves

    def has_moves(self, player):
        """Cheap test. A queen can move iff a neighbouring square is empty, and then it can
        always shoot its arrow back onto the square it just left."""
        grid, rays = self.grid, self.rays
        for q in self.queens[player]:
            for ray in rays[q]:
                if grid[ray[0]] == EMPTY:
                    return True
        return False

    def queen_mobility(self, player):
        """Number of squares the player's queens can slide to (no arrows counted)."""
        grid, rays = self.grid, self.rays
        count = 0
        for q in self.queens[player]:
            for ray in rays[q]:
                for sq in ray:
                    if grid[sq] != EMPTY:
                        break
                    count += 1
        return count

    def apply(self, move):
        src, dst, arrow = move                       # a Move or any plain (src, dst, arrow) tuple
        player = self.grid[src]
        self.grid[src] = EMPTY
        self.grid[dst] = player
        self.grid[arrow] = ARROW                     # may be the square the queen just left
        queens = self.queens[player]
        queens[queens.index(src)] = dst
        self.history.append((src, dst, arrow, player))

    def undo(self):
        src, dst, arrow, player = self.history.pop()
        self.grid[arrow] = EMPTY
        self.grid[dst] = EMPTY
        self.grid[src] = player
        queens = self.queens[player]
        queens[queens.index(dst)] = src

    def opponent(self, player):
        return other(player)

    # ----- helpers for UI and printing (the search never uses these) -----------------

    def to_rc(self, square):
        return self.rc[square]

    def to_square(self, row, col):
        return row * self.n + col

    def describe_move(self, move):
        (r1, c1), (r2, c2), (r3, c3) = (self.rc[sq] for sq in move)
        return f'({r1},{c1}) -> ({r2},{c2}), arrow ({r3},{c3})'

    def __str__(self):
        n = self.n
        return '\n'.join(
            ' '.join(SYMBOLS[self.grid[r * n + c]] for c in range(n)) for r in range(n))
