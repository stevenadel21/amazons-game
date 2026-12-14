"""The one place that says which engine everything uses.

demo_search.py, check_engine.py and the tests all call new_board(size) from here, so switching
engines means editing only this file.

Right now it uses the reference engine in amazons/board.py. To use a different engine,
replace the two definitions below. Example (the names after the = signs are placeholders
for whatever that engine really calls things):

    from amazons.adapters import EngineAdapter
    from my_engine import GameState

    PLAYERS = (1, 2)                      # (side that moves first, other side)

    def new_board(size=10):
        return EngineAdapter(GameState(size), players=PLAYERS,
                             legal_moves='get_moves', apply='make_move', undo='undo_move')

Then run  python check_engine.py  to see what still needs fixing.
"""

import sys
from pathlib import Path

# Project directories
PROJECT_ROOT = Path(__file__).resolve().parents[1]
SEARCH_DIR = Path(__file__).resolve().parent

# Add directories to Python's import path
for path in (PROJECT_ROOT, SEARCH_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from amazons.adapters import EngineAdapter
from game_engine.board import Board, PLAYER_A, PLAYER_B

PLAYERS = (PLAYER_A, PLAYER_B)

SUPPORTS_SMALL_BOARDS = False


def new_board(size=10):
    engine = Board(size)

    return EngineAdapter(
        engine,
        players=PLAYERS
    )

