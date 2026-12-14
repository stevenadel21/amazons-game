from collections import deque


def get_distances(adapter, amazon_positions, player):
    rows = adapter.get_rows()
    cols = adapter.get_cols()
    board = adapter.board
    directions = adapter.directions

    distances = {}
    queue = deque()

    for position in amazon_positions:
        distances[position] = 0
        queue.append(position)

    while queue:
        row, col = queue.popleft()
        new_distance = distances[(row, col)] + 1

        for dr, dc in directions.values():
            next_row = row + dr
            next_col = col + dc

            while (
                0 <= next_row < rows
                and 0 <= next_col < cols
                and board[next_row][next_col] == 0
            ):
                position = (next_row, next_col)

                if position not in distances:
                    distances[position] = new_distance
                    queue.append(position)

                next_row += dr
                next_col += dc

    return distances


def get_player_positions(adapter, player):
    positions = []

    for row in range(adapter.get_rows()):
        for col in range(adapter.get_cols()):
            if adapter.get_cell(row, col) == player:
                positions.append((row, col))
    return positions


def calculate_territory_score(adapter, player1_distances, player2_distances):

    player1_score = 0
    player2_score = 0

    for row in range(adapter.get_rows()):
        for col in range(adapter.get_cols()):

            position = (row, col)

            if adapter.get_cell(row, col) == 0:
                player1_distance = player1_distances.get(position)
                player2_distance = player2_distances.get(position)

                if player1_distance is not None and player2_distance is not None:

                    if player1_distance < player2_distance:
                        player1_score += 1
                    elif player1_distance > player2_distance:
                        player2_score += 1

                elif player1_distance is not None :
                    player1_score += 1

                elif player2_distance is not None:
                    player2_score += 1

    return player1_score - player2_score
        