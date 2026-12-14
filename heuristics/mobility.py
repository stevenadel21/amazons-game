from .territory import get_player_positions


def count_legal_moves(adapter, player):
    total_moves = 0

    original_board = adapter.board
    adapter.board = [row[:] for row in original_board]

    try:
        player_positions = get_player_positions(adapter, player)

        for row, col in player_positions:
            amazon_moves = adapter.get_all_reachable_squares(
                row, col, player
            )

            for new_row, new_col in amazon_moves:
                adapter.board[row][col] = 0
                adapter.board[new_row][new_col] = player

                arrow_moves = adapter.get_all_reachable_squares(
                    new_row, new_col, player
                )

                total_moves += len(arrow_moves)

                adapter.board[row][col] = player
                adapter.board[new_row][new_col] = 0

        return total_moves

    finally:
        adapter.board = original_board


def count_legal_moves_fast(adapter, player):
    """Same number as count_legal_moves(), counted without building any list.

    count_legal_moves() asks the adapter for lists of reachable squares at every step, which
    allocates two lists per candidate move. This version walks the same directions with plain
    index arithmetic and only increments a counter, and it edits the board in place (putting
    every square back before it moves on) instead of copying the whole board first.
    """
    board = adapter.board
    rows = adapter.get_rows()
    cols = adapter.get_cols()
    directions = adapter.directions.values()
    total = 0

    for row in range(rows):
        for col in range(cols):
            if board[row][col] != player:
                continue
            board[row][col] = 0                      # the amazon leaves: the arrow may land here

            for dr, dc in directions:
                new_row, new_col = row + dr, col + dc
                while 0 <= new_row < rows and 0 <= new_col < cols and board[new_row][new_col] == 0:
                    for arrow_dr, arrow_dc in directions:
                        arrow_row, arrow_col = new_row + arrow_dr, new_col + arrow_dc
                        while (0 <= arrow_row < rows and 0 <= arrow_col < cols
                               and board[arrow_row][arrow_col] == 0):
                            total += 1
                            arrow_row += arrow_dr
                            arrow_col += arrow_dc
                    new_row += dr
                    new_col += dc

            board[row][col] = player                 # put the amazon back
    return total
