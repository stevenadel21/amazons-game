
import time

from .board_adapter import BoardAdapter
from .territory import (
    get_player_positions,
    get_distances,
    calculate_territory_score,
)
from .mobility import count_legal_moves


def benchmark_evaluation(board, player, iterations=100):
    timings = {
        "Position lookup": 0,
        "BFS distances": 0,
        "Territory score": 0,
        "Mobility": 0,
        "Total": 0,
    }

    for _ in range(iterations):
        adapter = BoardAdapter([row[:] for row in board])
        opponent = 3 - player

        start = time.perf_counter()

        player_positions = get_player_positions(adapter, player)
        opponent_positions = get_player_positions(adapter, opponent)
        t1 = time.perf_counter()

        player_distances = get_distances(adapter, player_positions, player)
        opponent_distances = get_distances(adapter, opponent_positions, opponent)
        t2 = time.perf_counter()

        territory_score = calculate_territory_score(
            adapter, player_distances, opponent_distances
        )
        t3 = time.perf_counter()

        player_mobility = count_legal_moves(adapter, player)
        opponent_mobility = count_legal_moves(adapter, opponent)
        t4 = time.perf_counter()

        timings["Position lookup"] += t1 - start
        timings["BFS distances"] += t2 - t1
        timings["Territory score"] += t3 - t2
        timings["Mobility"] += t4 - t3
        timings["Total"] += t4 - start

    print(f"Average over {iterations} iterations:")

    for name, elapsed in timings.items():
        print(f"{name}: {elapsed / iterations * 1000:.4f} ms")

    return territory_score + player_mobility - opponent_mobility


if __name__ == "__main__":
    board = [
        [0, 0, 0, 0, 0, 0],
        [0, 0, 0, 0, 0, 0],
        [0, 1, 0, 0, 2, 0],
        [0, 0, 0, 0, 0, 0],
        [0, 2, 0, 0, 1, 0],
        [0, 0, 0, 0, 0, 0]
    ]

    benchmark_evaluation(board, 1)