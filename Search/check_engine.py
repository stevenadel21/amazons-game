"""Check that the engine chosen in engine_config.py works with the search.

    python check_engine.py
"""
import sys

from amazons.adapters import check_engine
from engine_config import new_board, PLAYERS, SUPPORTS_SMALL_BOARDS

board = new_board(6 if SUPPORTS_SMALL_BOARDS else 10)
errors, warnings = check_engine(board, PLAYERS)

for message in errors:
    print('ERROR   ', message)
for message in warnings:
    print('warning ', message)
if not errors:
    print('OK: the search can use this engine.' + ('' if not warnings else ' (see warnings)'))
sys.exit(1 if errors else 0)
