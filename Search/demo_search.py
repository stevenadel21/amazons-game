"""Demo for step 2. Run it from this folder:

    python demo_search.py play  --size 6 --time 0.5     # alpha-beta AI (White) vs a random player
    python demo_search.py bench --size 6 --depth 3      # nodes and time: minimax vs alpha-beta

Use a small board (5 or 6) while developing. A full 10x10 game in pure Python is slow
until move ordering and a better evaluation (steps 3 and 4) are in.
"""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import argparse

from amazons.players import AIPlayer, RandomPlayer
from amazons.search import fixed_depth_search
from engine_config import new_board, PLAYERS
from heuristics.search_evaluator import search_evaluate

FIRST, SECOND = PLAYERS
NAMES = {FIRST: 'First player (alpha-beta AI)', SECOND: 'Second player (random)'}


def play(size, time_limit, seed):
    board = new_board(size)
    players = {
        FIRST: AIPlayer(time_limit=time_limit, evaluate=search_evaluate),
        SECOND: RandomPlayer(seed)
    }
    describe = getattr(board, 'describe_move', repr)      # works with any move format
    side, turn = FIRST, 1
    while board.legal_moves(side):
        move = players[side].choose_move(board, side)
        info = ''
        if side == FIRST:
            r = players[side].last_result
            info = f'   [depth {r.depth}, {r.nodes:,} nodes, {r.seconds:.2f}s, score {r.score}]'
        board.apply(move)
        print(f'{turn:>3}. {NAMES[side]:<28} {describe(move)}{info}')
        side, turn = board.opponent(side), turn + 1
    print('\n' + str(board))
    print(f'\n{NAMES[board.opponent(side)]} wins: {NAMES[side]} has no legal move.')


def bench(size, max_depth, minimax_max_depth):
    print(f'{size}x{size} opening position, first player to move\n')
    print(f'{"depth":>5}  {"search":<10} {"nodes":>12} {"cut-offs":>10} {"seconds":>8}  score')
    for depth in range(1, max_depth + 1):
        nodes = {}
        for pruning in (False, True):
            label = 'alpha-beta' if pruning else 'minimax'
            if not pruning and depth > minimax_max_depth:
                print(f'{depth:>5}  {label:<10} {"(skipped: too slow)":>34}')
                continue
            r = fixed_depth_search(new_board(size), FIRST, depth, use_pruning=pruning, evaluate=search_evaluate)
            nodes[pruning] = r.nodes
            print(f'{depth:>5}  {label:<10} {r.nodes:>12,} {r.cutoffs:>10,} '
                  f'{r.seconds:>8.2f}  {r.score}')
        if len(nodes) == 2:
            print(f'       alpha-beta visited {nodes[False] / nodes[True]:.1f}x fewer nodes')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)

    p_play = sub.add_parser('play', help='AI vs random player')
    p_play.add_argument('--size', type=int, default=6)
    p_play.add_argument('--time', type=float, default=0.5, help='seconds per AI move')
    p_play.add_argument('--seed', type=int, default=1, help='random player seed')

    p_bench = sub.add_parser('bench', help='minimax vs alpha-beta')
    p_bench.add_argument('--size', type=int, default=6)
    p_bench.add_argument('--depth', type=int, default=3)
    p_bench.add_argument('--minimax-max', type=int, default=2,
                         help='deepest level at which plain minimax is still run')

    args = parser.parse_args()
    if args.command == 'play':
        play(args.size, args.time, args.seed)
    else:
        bench(args.size, args.depth, args.minimax_max)
