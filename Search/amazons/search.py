"""Step 2: minimax and alpha-beta search, with iterative deepening and a time limit.

The big idea
------------
Minimax looks ahead: "if I play A, the opponent's best reply is B, then my best reply is C ..."
and picks the move whose worst case is best. At the end of the lookahead, `evaluate` scores
the position.

This file uses the negamax form of minimax. Both players want the same thing ("make the
score good for the side to move"), so instead of two functions (one maximising, one
minimising) there is one function and the score is negated each time we hand over to the
opponent:  my score = - (opponent's score).  It is exactly minimax, with half the code.

Alpha-beta pruning is switched on with `use_pruning=True`. With it off, the same function
is plain minimax, which is handy for experiments (nodes visited with and without pruning).

    alpha = the best score I am already guaranteed somewhere else in the tree
    beta  = the best score the opponent is already guaranteed
    If a move scores >= beta, the opponent would never let the game reach this position,
    so the remaining sibling moves are not worth looking at: a "cut-off".

Iterative deepening searches depth 1, then 2, then 3 ... until time runs out and keeps the
answer from the last finished depth. It always has a legal move ready, and the previous
best move is tried first at the next depth, which makes pruning better.

Making it fast enough to reach a useful depth
---------------------------------------------
Amazons has a huge branching factor: about 2,200 legal moves in the empty start position.
Full-width search therefore only reaches depth 1 in a couple of seconds, whatever the
evaluation does. Three standard techniques, all of them in `best_move`, are what turn that
into depth 4-6 during a real game (see verify_ai.py for the measurements):

* move ordering at the root (ordering.order_moves): the moves that take the most space away
  from the opponent are tried first, and the best move of the previous iteration is always
  tried before them;
* aspiration windows: from depth 2 on, each iteration searches a narrow window around the
  score the previous iteration found. Almost every move then fails low after one or two
  replies. A result outside the window is re-searched with a wider window, so the score is
  still the exact minimax score;
* selective widening (`max_branch`): below the root a node looks at `max_branch` moves
  spread evenly over its move list instead of all of them. This is the one deliberate
  approximation, it is off in `fixed_depth_search` (the reference search used by the tests
  and the experiments) and it is what makes depth 3+ affordable in a pure-Python search.

What the search needs from an engine
------------------------------------
Only four methods, and it never looks inside a move, so moves can be integers, tuples
or objects, and player ids can be anything:

    board.legal_moves(player)   list of moves for `player`
    board.apply(move)           make the move
    board.undo()                take back the last move made
    board.opponent(player)      the other side

Optional: board.has_moves(player) is used at leaf nodes if present (otherwise the search
falls back to legal_moves, which is 20-30x slower). If an engine's method names or
arguments differ, wrap it in amazons.adapters.EngineAdapter instead of editing this file.
Run check_engine.py to see what is missing.

Public functions
----------------
    best_move(board, player, time_limit=2.0, ...)   what the AI player calls (all of the above)
    fixed_depth_search(board, player, depth, ...)   one search, no time limit, full width and
                                                   exact: the reference used by the tests
"""
import time
from dataclasses import dataclass, field

from .evaluation import evaluate as default_evaluate
from .ordering import no_ordering, order_moves

WIN = 1_000_000          # score of a won game. Real evaluations stay far below this.
INF = 10 * WIN           # bigger than any score, used as "minus infinity / plus infinity"
WIN_BAND = 1000          # a score above WIN - WIN_BAND means "forced win found"
ASPIRATION = 60          # how far the next iteration may drift from the last score (see best_move)
PLAY_BRANCH = 8          # moves looked at per node below the root when playing (see SearchContext)


class SearchTimeout(Exception):
    """Raised inside the search when the time limit is reached."""


class SearchContext:
    """Settings and counters shared by every call of one search."""

    def __init__(self, board, deadline=None, use_pruning=True, orderer=None, evaluate=None,
                 max_branch=None):
        self.deadline = deadline          # time.perf_counter() value, or None for no limit
        self.use_pruning = use_pruning
        self.orderer = orderer or no_ordering
        self.evaluate = evaluate or default_evaluate
        # Selective widening: below the root a node may look at only this many of its moves
        # (spread evenly over the move list). None = every move, the textbook full-width search.
        self.max_branch = max_branch
        # Resolved once per search, so the engine's details are looked up only here.
        self.opponent = board.opponent
        has_moves = getattr(board, 'has_moves', None)
        self.has_moves = has_moves if has_moves is not None else (
            lambda player: bool(board.legal_moves(player)))
        self.nodes = 0                    # positions visited
        self.cutoffs = 0                  # how many times alpha-beta cut a branch
        self.root_best = None             # (move, score) of the best root move finished so far


@dataclass
class IterationInfo:
    depth: int
    score: float
    move: object
    nodes: int
    seconds: float


@dataclass
class SearchResult:
    move: object = None                   # the chosen move (None if the player has no moves)
    score: float = 0                      # its score from the point of view of the player to move
    depth: int = 0                        # deepest iteration that finished completely
    nodes: int = 0
    cutoffs: int = 0
    seconds: float = 0.0
    timed_out: bool = False               # True if an iteration was cut off by the time limit
    iterations: list = field(default_factory=list)


def negamax(board, depth, alpha, beta, player, ply, ctx):
    """Score of the position for `player`, who is to move, searching `depth` more turns.

    `ply` is the distance from the root. It is used so that a quicker win scores higher
    than a slower one and a slower loss scores higher than a quicker one.
    """
    ctx.nodes += 1
    if ctx.deadline is not None and time.perf_counter() > ctx.deadline:
        raise SearchTimeout()

    if depth == 0:
        # Leaf. Only ask "does the player have any move?" (cheap) instead of listing them all.
        if not ctx.has_moves(player):
            return -(WIN - ply)
        return ctx.evaluate(board, player)

    moves = board.legal_moves(player)
    if not moves:
        return -(WIN - ply)               # the side to move is trapped, so it has lost

    moves = ctx.orderer(board, moves, player, ply)
    if ctx.max_branch is not None and ply and len(moves) > ctx.max_branch:
        # Wide node: keep `max_branch` moves spread evenly over the generated list, so every
        # queen and every distance still gets looked at, instead of only the first queen's.
        step = len(moves) // ctx.max_branch
        moves = moves[::step][:ctx.max_branch]

    best = -INF
    for move in moves:
        board.apply(move)
        try:
            # The opponent's score is the negative of mine, and the window flips too.
            score = -negamax(board, depth - 1, -beta, -alpha, ctx.opponent(player), ply + 1, ctx)
        finally:
            board.undo()                  # also runs when a timeout is propagating up

        if score > best:
            best = score
        if ctx.use_pruning:
            if score > alpha:
                alpha = score
            if alpha >= beta:
                ctx.cutoffs += 1
                break                     # cut-off: skip the remaining moves
    return best


def search_root(board, player, depth, ctx, first_move=None, alpha=-INF, beta=INF):
    """Search every root move to `depth` inside the window (alpha, beta).

    Returns (best_move, best_score). `first_move` (the best move from the previous iteration)
    is tried first. Returns (None, -WIN) if the player has no legal move at all.

    The score is exact only when it lies strictly inside the window. A score <= alpha means
    "at most this much", a score >= beta means "at least this much"; `best_move` widens the
    window and searches again, so the answer never depends on the window.
    """
    moves = board.legal_moves(player)
    if not moves:
        return None, -WIN
    moves = list(ctx.orderer(board, moves, player, 0))
    if first_move is not None and first_move in moves:
        moves.remove(first_move)
        moves.insert(0, first_move)

    best_move_found, best_score = None, -INF
    ctx.root_best = None
    for move in moves:
        board.apply(move)
        try:
            score = -negamax(board, depth - 1, -beta, -alpha, ctx.opponent(player), 1, ctx)
        finally:
            board.undo()
        if score > best_score:            # strict ">" keeps the first of equally good moves
            best_move_found, best_score = move, score
            ctx.root_best = (move, score)  # finished moves only, so safe to use after a timeout
        if ctx.use_pruning and score > alpha:
            alpha = score
            if alpha >= beta:
                break                     # already better than the whole window: fail high
    return best_move_found, best_score


def fixed_depth_search(board, player, depth, use_pruning=True, orderer=None, evaluate=None,
                       max_branch=None):
    """One search to a fixed depth, with no time limit.

    `max_branch` is off by default: this is the reference search the tests and the
    experiments compare against, so it must stay full width and exact.
    """
    ctx = SearchContext(board, None, use_pruning, orderer, evaluate, max_branch)
    start = time.perf_counter()
    move, score = search_root(board, player, depth, ctx)
    seconds = time.perf_counter() - start
    return SearchResult(move=move, score=score, depth=depth, nodes=ctx.nodes,
                        cutoffs=ctx.cutoffs, seconds=seconds,
                        iterations=[IterationInfo(depth, score, move, ctx.nodes, seconds)])


def best_move(board, player, time_limit=2.0, max_depth=64, use_pruning=True,
              orderer=None, evaluate=None, aspiration=ASPIRATION, max_branch=PLAY_BRANCH):
    """Iterative deepening with a time limit. This is what the AI player calls.

    `evaluate` and `orderer` are the plug-in points for steps 3 and 4. When they are left at
    None the search uses `ordering.order_moves` at the root (best moves first) and the
    placeholder evaluator, so a caller that only asks for a move still gets a real search.
    The board is left exactly as it was received.

    Aspiration windows. From depth 2 on, each iteration first searches a narrow window around
    the score of the previous iteration instead of the whole number line. Almost every move
    then fails low after one or two replies, which is what makes depth 3-4 affordable; if a
    search comes back outside the window it is simply run again with the window widened, so
    the returned score is still the exact minimax score.
    """
    start = time.perf_counter()
    deadline = start + time_limit
    ctx = SearchContext(board, None, use_pruning, orderer or order_moves, evaluate, max_branch)
    result = SearchResult()
    chosen, chosen_score, previous_best, previous_score = None, -WIN, None, 0

    for depth in range(1, max_depth + 1):
        # Depth 1 ignores the deadline, so there is always a legal move to return.
        ctx.deadline = None if depth == 1 else deadline
        nodes_before, iteration_start = ctx.nodes, time.perf_counter()
        alpha, beta = -INF, INF
        if aspiration and depth > 1:
            alpha, beta = previous_score - aspiration, previous_score + aspiration
        try:
            while True:
                move, score = search_root(board, player, depth, ctx,
                                          first_move=previous_best, alpha=alpha, beta=beta)
                if move is None:
                    break
                if ctx.use_pruning and alpha > -INF and score <= alpha:
                    alpha = -INF          # failed low: the window was too high, widen downwards
                    continue
                if ctx.use_pruning and beta < INF and score >= beta:
                    beta = INF            # failed high: widen upwards and search again
                    continue
                break
        except SearchTimeout:
            result.timed_out = True
            # The iteration was cut off, but root moves that already finished were searched
            # to full depth and the previous best was searched first, so the best of them
            # is at least as good as last iteration's choice. Use it.
            if ctx.root_best is not None:
                chosen, chosen_score = ctx.root_best
            break

        if move is None:                  # no legal move at all
            chosen, chosen_score = None, -WIN
            break
        chosen, chosen_score, previous_best, previous_score = move, score, move, score
        result.depth = depth
        result.iterations.append(IterationInfo(
            depth, score, move, ctx.nodes - nodes_before,
            time.perf_counter() - iteration_start))

        if score >= WIN - WIN_BAND:       # forced win found: going deeper cannot improve it
            break
        if time.perf_counter() >= deadline:
            result.timed_out = True
            break

    result.move, result.score = chosen, chosen_score
    result.nodes, result.cutoffs = ctx.nodes, ctx.cutoffs
    result.seconds = time.perf_counter() - start
    return result
