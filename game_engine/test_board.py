"""pytest unit tests for board.py  -  run with:  pytest -v"""
import copy
import random

import pytest

try:                        # pytest from the project root: game_engine is a package
    from game_engine.board import ARROW, DIRS, EMPTY, PLAYER_A, PLAYER_B, Board, random_game
except ImportError:         # pytest from inside game_engine/: the module is just "board"
    from board import ARROW, DIRS, EMPTY, PLAYER_A, PLAYER_B, Board, random_game


# --------------------------------------------------------------------- helpers
def brute_force_moves(b: Board, player: int) -> set:
    """Slow reference generator written independently (row/col arithmetic and a
    real board copy for every queen move).  The fast generator must agree with it."""
    N = b.size
    grid = [[b.cells[r * N + c] for c in range(N)] for r in range(N)]

    def slide(g, r, c):
        out = []
        for dr, dc in DIRS:
            rr, cc = r + dr, c + dc
            while 0 <= rr < N and 0 <= cc < N and g[rr][cc] == EMPTY:
                out.append((rr, cc))
                rr += dr
                cc += dc
        return out

    moves = set()
    for r in range(N):
        for c in range(N):
            if grid[r][c] != player:
                continue
            for tr, tc in slide(grid, r, c):
                g2 = copy.deepcopy(grid)
                g2[r][c] = EMPTY
                g2[tr][tc] = player
                for ar, ac in slide(g2, tr, tc):
                    moves.add((r * N + c, tr * N + tc, ar * N + ac))
    return moves


def random_position(size, plies, seed):
    rng = random.Random(seed)
    b = Board(size)
    for _ in range(plies):
        if b.is_terminal():
            break
        b.apply(rng.choice(b.legal_moves()))
    return b


def snapshot(b: Board):
    return (list(b.cells), {p: list(s) for p, s in b.amazons.items()}, b.to_move, b.ply)


# ----------------------------------------------------------------- setup tests
def test_initial_setup_10x10():
    b = Board()
    assert b.size == 10 and len(b.cells) == 100
    assert sorted(b.amazons[PLAYER_A]) == sorted(b.sq(r, c) for r, c in [(9, 3), (9, 6), (6, 0), (6, 9)])
    assert sorted(b.amazons[PLAYER_B]) == sorted(b.sq(r, c) for r, c in [(0, 3), (0, 6), (3, 0), (3, 9)])
    assert b.cells.count(PLAYER_A) == 4 and b.cells.count(PLAYER_B) == 4
    assert b.cells.count(ARROW) == 0
    assert b.to_move == PLAYER_A and b.ply == 0
    assert not b.is_terminal() and b.winner() is None


def test_initial_move_count_matches_known_value():
    # 2176 legal first moves is the well-known figure for the 10x10 start position
    assert len(Board().legal_moves()) == 2176
    assert Board().mobility(PLAYER_A) == 2176


def test_to_numpy_matches_cells():
    b = random_position(10, 12, 3)
    arr = b.to_numpy()
    assert arr.shape == (10, 10)
    assert arr.flatten().tolist() == b.cells


# ------------------------------------------------------------ move generation
@pytest.mark.parametrize("size,plies,seed", [(6, p, s) for p in (0, 3, 8, 14) for s in range(4)]
                         + [(10, 0, 0), (10, 6, 1), (10, 20, 2)])
def test_generator_matches_brute_force(size, plies, seed):
    b = random_position(size, plies, seed)
    for player in (PLAYER_A, PLAYER_B):
        fast = b.legal_moves(player)
        assert len(fast) == len(set(fast)), "duplicate moves"
        assert set(fast) == brute_force_moves(b, player)
        assert b.mobility(player) == len(fast)


def test_arrow_can_land_on_the_square_the_amazon_left():
    b = Board(6)
    frm = b.amazons[PLAYER_A][0]
    moves = b.legal_moves()
    # find a queen move for that amazon, then check shooting straight back is allowed
    to = next(t for f, t, a in moves if f == frm)
    assert (frm, to, frm) in moves


def test_amazons_cannot_jump_over_blockers():
    # 6x6, A at (5,0); an arrow at (3,0) blocks the column, B amazon at (5,3) blocks the row
    grid = [[0] * 6 for _ in range(6)]
    grid[5][0] = PLAYER_A
    grid[3][0] = ARROW
    grid[5][3] = PLAYER_B
    b = Board.from_grid(grid)
    tos = {t for f, t, a in b.legal_moves(PLAYER_A)}
    sq = b.sq
    assert sq(4, 0) in tos                       # one step up is fine
    assert sq(3, 0) not in tos and sq(2, 0) not in tos   # arrow blocks, nothing behind it
    assert sq(5, 2) in tos and sq(5, 3) not in tos and sq(5, 4) not in tos
    assert sq(4, 1) in tos and sq(3, 2) in tos   # diagonal is free


def test_arrow_cannot_pass_over_amazons_or_arrows():
    grid = [[0] * 6 for _ in range(6)]
    grid[5][0] = PLAYER_A
    grid[0][5] = PLAYER_B
    grid[2][0] = ARROW
    b = Board.from_grid(grid)
    # A moves (5,0)->(4,0); arrow upward is blocked by the arrow at (2,0)
    arrows = {a for f, t, a in b.legal_moves(PLAYER_A) if t == b.sq(4, 0)}
    assert b.sq(3, 0) in arrows and b.sq(2, 0) not in arrows and b.sq(1, 0) not in arrows


def test_is_legal_agrees_with_generator_on_every_triple():
    for seed in range(3):
        b = random_position(6, 5 + 4 * seed, seed)
        legal = set(b.legal_moves())
        for f in range(b.n):
            for t in range(b.n):
                for a in range(b.n):
                    assert b.is_legal((f, t, a)) == ((f, t, a) in legal)


def test_cannot_move_opponents_amazon():
    b = Board(6)
    opp = b.amazons[PLAYER_B][0]
    assert not any(f == opp for f, _, _ in b.legal_moves(PLAYER_A))
    assert not b.is_legal((opp, opp + 6, opp + 12), PLAYER_A)


# ---------------------------------------------------------------- make / undo
def test_apply_updates_board():
    b = Board(6)
    move = b.legal_moves()[0]
    f, t, a = move
    b.apply(move)
    assert b.cells[t] == PLAYER_A and b.cells[a] in (ARROW,)
    assert b.cells[f] in (EMPTY, ARROW)          # ARROW only if the arrow went back to f
    assert t in b.amazons[PLAYER_A] and f not in b.amazons[PLAYER_A]
    assert b.to_move == PLAYER_B and b.ply == 1 and b.cells.count(ARROW) == 1


def test_arrow_back_on_origin_square():
    b = Board(6)
    frm = b.amazons[PLAYER_A][0]
    to = next(t for f, t, a in b.legal_moves() if f == frm)
    b.apply((frm, to, frm))
    assert b.cells[frm] == ARROW and b.cells[to] == PLAYER_A
    b.undo()
    assert b.cells[frm] == PLAYER_A and b.cells[to] == EMPTY


@pytest.mark.parametrize("size", [6, 10])
def test_undo_restores_exact_state(size):
    rng = random.Random(42)
    b = Board(size)
    start = snapshot(b)
    seen = [start]
    for _ in range(40):
        if b.is_terminal():
            break
        b.apply(rng.choice(b.legal_moves()))
        seen.append(snapshot(b))
    # unwind step by step and compare with the state recorded on the way forward
    for expected in reversed(seen[:-1]):
        b.undo()
        assert snapshot(b) == expected
    assert snapshot(b) == start


def test_apply_undo_inside_a_move_loop_leaves_board_unchanged():
    """This is exactly how the search will use the board."""
    b = random_position(10, 10, 7)
    before = snapshot(b)
    for m in b.legal_moves()[:300]:
        b.apply(m)
        b.undo()
    assert snapshot(b) == before


def test_copy_is_independent():
    b = random_position(10, 8, 5)
    c = b.copy()
    assert snapshot(c)[:3] == snapshot(b)[:3]
    c.apply(c.legal_moves()[0])
    assert snapshot(c) != snapshot(b)
    assert c.cells != b.cells


# -------------------------------------------------------------------- terminal
def trapped_board(to_move):
    # B's only amazon in the corner (0,0) walled in by arrows; A far away with room to move
    grid = [[0] * 6 for _ in range(6)]
    grid[0][0] = PLAYER_B
    grid[0][1] = grid[1][0] = grid[1][1] = ARROW
    grid[5][5] = PLAYER_A
    return Board.from_grid(grid, to_move)


def test_player_without_moves_loses():
    b = trapped_board(PLAYER_B)
    assert b.legal_moves(PLAYER_B) == []
    assert b.is_terminal()
    assert b.winner() == PLAYER_A


def test_trapped_player_not_to_move_means_game_not_over():
    b = trapped_board(PLAYER_A)
    assert not b.is_terminal() and b.winner() is None


def test_has_moves_equals_nonempty_legal_moves():
    for seed in range(40):
        b = random_position(6, 10 + seed, seed)
        for p in (PLAYER_A, PLAYER_B):
            assert b.has_moves(p) == (len(b.legal_moves(p)) > 0)


def test_single_empty_neighbour_is_enough_to_move():
    grid = [[ARROW] * 6 for _ in range(6)]
    grid[0][0] = PLAYER_A
    grid[0][1] = EMPTY
    grid[5][5] = PLAYER_B
    b = Board.from_grid(grid)
    # only possible move: (0,0)->(0,1), arrow back onto (0,0)
    assert b.legal_moves() == [(0, 1, 0)]
    b.apply((0, 1, 0))
    assert b.cells[0] == ARROW and b.cells[1] == PLAYER_A


# ------------------------------------------------------------- whole games
@pytest.mark.parametrize("size", [6, 10])
def test_random_games_always_finish_with_a_winner(size):
    for seed in range(5):
        winner, plies = random_game(size, seed)
        assert winner in (PLAYER_A, PLAYER_B)
        assert plies <= size * size - 8          # every move fills one empty square


def test_winner_is_the_player_who_made_the_last_move():
    rng = random.Random(0)
    b = Board(6)
    last_mover = None
    while not b.is_terminal():
        last_mover = b.to_move
        b.apply(rng.choice(b.legal_moves()))
    assert b.winner() == last_mover


def test_player_alternation():
    b = Board(6)
    for i in range(6):
        assert b.to_move == (PLAYER_A if i % 2 == 0 else PLAYER_B)
        b.apply(b.legal_moves()[0])


# ------------------------------------------------------- coordinate / grid helpers
def test_move_rc_round_trip_for_every_opening_move():
    b = Board()
    for m in b.legal_moves():
        rc = b.move_to_rc(m)
        assert all(isinstance(x, tuple) and len(x) == 2 for x in rc)
        assert b.move_from_rc(rc) == m


def test_move_to_rc_known_values():
    b = Board()
    # square 93 = row 9, col 3 (player A's bottom-left back-rank amazon)
    assert b.move_to_rc((93, 83, 53)) == ((9, 3), (8, 3), (5, 3))
    assert b.move_from_rc(((9, 3), (8, 3), (5, 3))) == (93, 83, 53)


def test_to_grid_matches_cells_and_is_a_copy():
    b = Board()
    g = b.to_grid()
    assert len(g) == 10 and all(len(row) == 10 for row in g)
    assert [v for row in g for v in row] == b.cells
    assert g[9][3] == PLAYER_A and g[0][3] == PLAYER_B
    g[9][3] = EMPTY                      # editing the copy must not touch the board
    assert b.cells[93] == PLAYER_A
