"""Evaluation: the plug-in point for the evaluation function.

The search calls an evaluator at the leaves of the search tree:

    evaluate(board, player) -> number, positive when the position favours `player`

`player` is the side to move at that position. Rules for an evaluator:
    * return a plain number, from the point of view of `player`;
    * be symmetric: evaluate(board, A) should equal -evaluate(board, B) for the two sides
      (negamax relies on this; an evaluator that favours White regardless of `player`
      makes the AI play badly as Black);
    * stay far below search.WIN (1,000,000), which is reserved for won games;
    * leave the board as it found it, and be fast: it runs millions of times.

Plug it in with  AIPlayer(evaluate=my_evaluate)  or  best_move(..., evaluate=my_evaluate).

The function below is only a placeholder so the search can run before a real evaluator
is plugged in.
"""


def evaluate(board, player):
    opponent = board.opponent(player)
    queen_mobility = getattr(board, 'queen_mobility', None)
    if queen_mobility is not None:
        # Fast path: squares my queens can slide to minus squares the opponent's can.
        return queen_mobility(player) - queen_mobility(opponent)
    # Works on any engine, but much slower: counts whole moves (queen move + arrow).
    # Note: engines that only answer for the side to move cannot use this fallback,
    # so give those engines a real evaluator instead.
    return len(board.legal_moves(player)) - len(board.legal_moves(opponent))
