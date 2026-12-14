"""Players. Every player has the same method, so the UI and the experiments can treat
them all alike:

    player.choose_move(board, side) -> move
"""
import random

from .search import best_move


class RandomPlayer:
    """Baseline opponent: any legal move, chosen at random."""
    name = 'random'

    def __init__(self, seed=None):
        self.rng = random.Random(seed)

    def choose_move(self, board, side):
        return self.rng.choice(board.legal_moves(side))


class AIPlayer:
    """Search-based player.

    use_pruning=False gives plain minimax, for comparisons.
    evaluate and orderer are the plug-in points for the evaluation function and for the
    move ordering (None = the placeholders). One experiment variant is one AIPlayer:

        AIPlayer(use_pruning=False)                          # minimax
        AIPlayer()                                           # alpha-beta
        AIPlayer(orderer=order_moves)                        # + move ordering
        AIPlayer(evaluate=territory_eval, orderer=order_moves)   # the full AI
    """

    def __init__(self, time_limit=1.0, max_depth=64, use_pruning=True,
                 evaluate=None, orderer=None, name=None):
        self.time_limit = time_limit
        self.max_depth = max_depth
        self.use_pruning = use_pruning
        self.evaluate = evaluate
        self.orderer = orderer
        self.name = name or ('alpha-beta' if use_pruning else 'minimax')
        self.last_result = None           # SearchResult of the latest move, for statistics

    def choose_move(self, board, side):
        self.last_result = best_move(board, side, time_limit=self.time_limit,
                                     max_depth=self.max_depth, use_pruning=self.use_pruning,
                                     evaluate=self.evaluate, orderer=self.orderer)
        return self.last_result.move
