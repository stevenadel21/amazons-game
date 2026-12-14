"""End-to-end check of the finished project (run this from the project root).

    python verify_ai.py

It answers the four questions a marker asks about an AI project, without a human playing:

1. Does the search return a *legal* move, every single time, and does a whole AI-vs-AI game
   finish with a winner?
2. How deep does the search get inside the UI's own time limits (Easy 0.2s, Medium 1.0s,
   Hard 3.0s)?
3. Does undo in the UI really put the position back, and does it hand the turn back to the
   human?
4. Are the time limits respected, so the window never freezes while the AI thinks?

It uses exactly the call the UI makes (ui_adapter.UIBoardAdapter -> EngineAdapter ->
amazons.search.best_move with heuristics.search_evaluator.search_evaluate).
"""
import statistics
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
SEARCH_DIR = PROJECT_ROOT / "Search"
for path in (PROJECT_ROOT, SEARCH_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from amazons.adapters import EngineAdapter
from amazons.search import best_move
from engine_config import PLAYERS
from game_engine.board import PLAYER_A, PLAYER_B, Board
from heuristics.search_evaluator import search_evaluate
from ui_adapter import UIBoardAdapter

DIFFICULTY = {"Easy": 0.2, "Medium": 1.0, "Hard": 3.0}
MAX_PLIES = 200


def engine_for(ui_board):
    """The same wrapper the UI builds for one AI turn."""
    return EngineAdapter(ui_board.engine, players=PLAYERS)


def play_game(time_limit, verbose=True):
    """AI vs AI to the end. Returns (winner, plies, depths, slowest_move_seconds)."""
    board = UIBoardAdapter(Board())
    side = PLAYER_A
    depths, times, plies = [], [], 0

    while plies < MAX_PLIES:
        if not board.engine.has_moves(side):
            winner = 3 - side
            break
        start = time.perf_counter()
        result = best_move(engine_for(board), side, time_limit, evaluate=search_evaluate)
        elapsed = time.perf_counter() - start
        move = result.move

        if move is None:                                   # no move for the side to move
            winner = 3 - side
            break
        if not board.engine.is_legal(move, side):           # independent legality check
            raise AssertionError(f"illegal move {move} from side {side} after {plies} plies")
        if elapsed > time_limit + 2.0:                      # deadline is honoured
            raise AssertionError(f"move took {elapsed:.2f}s with a {time_limit}s limit")

        board.engine.apply(move)
        depths.append(result.depth)
        times.append(elapsed)
        plies += 1
        side = 3 - side
        if verbose and plies % 10 == 0:
            print(f"    ... {plies} plies, depth {result.depth}, {elapsed:.2f}s")
    else:
        raise AssertionError("the game did not finish")

    return winner, plies, depths, max(times)


def check_opening_depths():
    print("\n2. Search depth inside each difficulty limit (empty 10x10 start position)")
    for name, limit in DIFFICULTY.items():
        board = UIBoardAdapter(Board())
        result = best_move(engine_for(board), PLAYER_A, limit, evaluate=search_evaluate)
        print(f"    {name:<7} {limit:>4.1f}s -> depth {result.depth}, "
              f"{result.nodes:>7,} nodes, {result.seconds:>5.2f}s")
        assert result.depth >= 1
        assert result.seconds < limit + 2.0


def check_undo():
    print("\n3. Undo in the UI")
    import amazons_ui_v4 as ui

    game = ui.Game()
    game.level = "Easy"
    start = game.board.engine.to_grid()

    move = game.board.engine.legal_moves(PLAYER_A)[0]
    source, destination, arrow = game.board.engine.move_to_rc(move)
    for square in (source, destination, arrow):          # the three human clicks
        game.click_square(square)

    deadline = time.time() + 20
    while game.phase == ui.AI_TURN and time.time() < deadline:
        game.poll_ai()
        time.sleep(0.01)

    assert game.ai_error is None, game.ai_error
    assert game.phase == ui.SELECT, f"expected the human's turn again, got {game.phase}"
    after_ai = game.board.engine.to_grid()
    assert after_ai != start, "the AI did not move"

    game.undo_round()
    assert game.board.engine.to_grid() == start, "undo did not restore the position"
    assert game.board.engine.to_move == PLAYER_A, "undo did not give the turn back to the human"
    assert game.phase == ui.SELECT
    print("    human move + AI reply + Undo restores the board and the turn: OK")


def main():
    print("1. Full AI vs AI game at Medium (1.0s per move), every move checked for legality")
    winner, plies, depths, slowest = play_game(DIFFICULTY["Medium"])
    print(f"    finished in {plies} plies, player {winner} wins, slowest move {slowest:.2f}s")
    print(f"    depth: min {min(depths)}, median {statistics.median(depths):.0f}, max {max(depths)}")
    deep = sum(1 for depth in depths if depth >= 3)
    print(f"    moves searched to depth 3 or more: {deep}/{plies}")

    check_opening_depths()
    check_undo()

    print("\nAll checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
