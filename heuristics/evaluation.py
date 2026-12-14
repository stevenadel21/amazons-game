from .territory import get_player_positions, get_distances, calculate_territory_score
from .mobility import count_legal_moves

def evaluate_board(adapter, player):
    opponent = 3 - player
    territory_weight = 1.0
    mobility_weight = 1.0

    player_positions = get_player_positions(adapter, player)
    opponent_positions = get_player_positions(adapter, opponent)

    player_distances = get_distances(adapter, player_positions, player)
    opponent_distances = get_distances(adapter, opponent_positions, opponent)

    territory_score = calculate_territory_score(adapter, player_distances, opponent_distances)

    # if player == 2:
    #     territory_score *= -1

    player_mobility =  count_legal_moves(adapter, player)
    opponent_mobility = count_legal_moves(adapter, opponent)

    if player_mobility == 0:
        return -100000

    if opponent_mobility == 0:
        return 100000

    mobility_score = player_mobility - opponent_mobility

    return (territory_weight * territory_score) + (mobility_weight * mobility_score)
