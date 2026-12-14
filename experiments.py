"""Reproduce every experiment in the report (chapter 7).

    python experiments.py cost            # search cost: nodes and time per depth
    python experiments.py games random    # 6 games per setting against a random player
    python experiments.py games greedy    # 6 games per setting against a greedy player
    python experiments.py plots           # rebuild the four figures from the CSV
    python experiments.py all             # all of the above, in order

Every number in the report's tables (1 and 2) comes out of this file, and the raw rows are
written to ``experiments/experiments.csv``. A run that is interrupted can simply be started
again: rows that are already in the CSV are skipped, so nothing is measured twice.

What is measured
----------------
The four experiments the project brief asks for are the four combinations of the two
algorithms and the two heuristics:

    minimax    with h1 (territory)      config 2
    minimax    with h2 (mobility)       config 3
    alpha-beta with h1 (territory)      config 5
    alpha-beta with h2 (mobility)       config 6

Configs 1 and 4 are the same searches with no heuristic at all (every leaf scores 0), and
configs 7-9 add the heuristics together and then the optimisations, so the table also shows
what each piece contributes.

Fairness rules (the brief asks for equal conditions)
----------------------------------------------------
* the same three positions for every setting: a seeded random game, cut after 6, 7 and 8
  plies (``random_position``), so every variant sees exactly the same boards;
* the same depth for every setting in a row of the table;
* the same search function, ``fixed_depth_search``: full width, no time limit, so node counts
  and times are comparable (the shipped player in config 9 uses the selective widening that
  the UI uses, which is why it is the last row and not mixed into the comparison);
* six games per setting and the same six seeds, alternating who moves first.

Board size: 6x6, the size the course guide suggests for experiments. The full game is 10x10
and is measured separately in ``verify_ai.py``.
"""
import argparse
import csv
import random
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
for _path in (ROOT, ROOT / "Search"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from amazons.adapters import EngineAdapter                      # noqa: E402
from amazons.ordering import no_ordering, order_moves          # noqa: E402
from amazons.players import RandomPlayer                       # noqa: E402
from amazons.search import best_move, fixed_depth_search       # noqa: E402
from engine_config import PLAYERS                              # noqa: E402
from game_engine.board import PLAYER_A, PLAYER_B, Board        # noqa: E402
from heuristics.board_adapter import BoardAdapter              # noqa: E402
from heuristics.search_evaluator import search_evaluate        # noqa: E402
from heuristics.territory import (                             # noqa: E402
    calculate_territory_score,
    get_distances,
    get_player_positions,
)

FIRST, SECOND = PLAYER_A, PLAYER_B
CSV_PATH = ROOT / "experiments" / "experiments.csv"
FIELDS = ["experiment", "config", "size", "depth", "position", "game", "nodes", "seconds",
          "reached_depth", "score", "baseline", "result", "moves"]


# ------------------------------------------------------------------ the two heuristics
def evaluate_zero(board, player):
    """No heuristic at all: every leaf scores 0. This is the 'search alone' baseline."""
    return 0


def evaluate_territory(board, player):
    """h1: queen-distance territory (the BFS in heuristics/territory.py)."""
    adapter = BoardAdapter(board.to_grid())
    opponent = 3 - player
    mine = get_distances(adapter, get_player_positions(adapter, player), player)
    theirs = get_distances(adapter, get_player_positions(adapter, opponent), opponent)
    return calculate_territory_score(adapter, mine, theirs)


def evaluate_mobility(board, player):
    """h2: mobility, i.e. how many legal moves each side has (heuristics/mobility.py)."""
    opponent = 3 - player
    return board.mobility(player) - board.mobility(opponent)


def evaluate_full(board, player):
    """The shipped evaluator: mobility of the queens plus the space around them."""
    return search_evaluate(board, player)


# name, pruning, evaluate, orderer, branch
CONFIGS = [
    ("1. Minimax (no heuristic)", False, evaluate_zero, no_ordering, None),
    ("2. Minimax + h1 territory", False, evaluate_territory, no_ordering, None),
    ("3. Minimax + h2 mobility", False, evaluate_mobility, no_ordering, None),
    ("4. Alpha-Beta (no heuristic)", True, evaluate_zero, no_ordering, None),
    ("5. Alpha-Beta + h1 territory", True, evaluate_territory, no_ordering, None),
    ("6. Alpha-Beta + h2 mobility", True, evaluate_mobility, no_ordering, None),
    ("7. Alpha-Beta + h1 + h2", True, evaluate_full, no_ordering, None),
    ("8. Alpha-Beta + h1 + h2 + move ordering", True, evaluate_full, order_moves, None),
    ("9. Shipped player (+ selective widening)", True, evaluate_full, order_moves, 8),
]
CONFIG_BY_INDEX = {index + 1: config for index, config in enumerate(CONFIGS)}


# ------------------------------------------------------------------ helpers
def random_position(size, plies, seed):
    """A real position from a seeded random game: the same seed always gives the same board."""
    rng = random.Random(seed)
    board = EngineAdapter(Board(size), players=PLAYERS)
    side = FIRST
    for _ in range(plies):
        moves = board.legal_moves(side)
        if not moves:
            break
        board.apply(rng.choice(moves))
        side = board.opponent(side)
    return board, side


def read_rows(path=CSV_PATH):
    if not path.exists():
        return []
    with path.open(newline="") as handle:
        return [row for row in csv.DictReader(handle)]


def write_rows(rows, path=CSV_PATH):
    """Append rows to the CSV, creating it with a header the first time."""
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        if new:
            writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in FIELDS})


def done_keys(rows):
    """(config, depth, position) and (config, baseline, game) already measured."""
    keys = set()
    for row in rows:
        if row["experiment"] == "cost":
            keys.add(("cost", row["config"], int(row["depth"]), int(row["position"])))
        elif row["experiment"] == "games":
            keys.add(("games", row["config"], row["baseline"], int(row["game"])))
    return keys


# ------------------------------------------------------------------ experiment 1: cost
def run_cost(indices, budget=None, dry=False, size=6, plies_per_position=6, positions=3,
             depths=(1, 2, 3, 4)):
    """Nodes and seconds for one fixed-depth search per setting, depth and position."""
    rows = read_rows()
    known = done_keys(rows)
    started_run = time.perf_counter()
    for index in indices:
        name, pruning, evaluate, orderer, branch = CONFIG_BY_INDEX[index]
        previous_seconds, previous_nodes = 0.0, 0
        for depth in depths:
            # keep the whole run bounded: the tree grows ~100x per ply at 6x6
            if previous_seconds > 4 or previous_nodes > 400_000:
                print(f"  {name:<44} depth {depth}: skipped (previous depth too slow)")
                break
            totals_nodes = totals_seconds = 0
            for position in range(positions):
                key = ("cost", name, depth, position)
                if key in known:
                    continue
                if budget is not None and time.perf_counter() - started_run > budget:
                    print(f"  {name:<44} depth {depth}: stopped (time budget)")
                    return
                board, side = random_position(size, plies_per_position + position, seed=position)
                started = time.perf_counter()
                result = fixed_depth_search(board, side, depth, use_pruning=pruning,
                                            orderer=orderer, evaluate=evaluate,
                                            max_branch=branch)
                seconds = time.perf_counter() - started
                totals_nodes += result.nodes
                totals_seconds += seconds
                row = {"experiment": "cost", "config": name, "size": size, "depth": depth,
                       "position": position, "game": "", "nodes": result.nodes,
                       "seconds": round(seconds, 4), "reached_depth": result.depth,
                       "score": result.score, "baseline": "", "result": "", "moves": ""}
                print(f"  {name:<44} depth {depth} position {position}: "
                      f"{result.nodes:>9,} nodes {seconds:7.3f} s", flush=True)
                if not dry:
                    write_rows([row])
            if totals_nodes:
                previous_seconds = totals_seconds / positions
                previous_nodes = totals_nodes / positions


# ------------------------------------------------------------------ experiment 2: games
def run_games(indices, games_per_config=6, time_limit=0.15, baseline="random",
              budget=None, dry=False, size=6):
    """Six games per setting against a fixed opponent, alternating who moves first."""
    rows = read_rows()
    known = done_keys(rows)
    started_run = time.perf_counter()
    for index in indices:
        name, pruning, evaluate, orderer, branch = CONFIG_BY_INDEX[index]
        new_rows, wins, depths, nodes = [], 0, [], []
        missing = [game for game in range(games_per_config)
                   if ("games", name, baseline, game) not in known]
        if not missing:
            print(f"  {name:<44} {baseline}: already in the CSV")
            continue
        started_config = time.perf_counter()
        for game in missing:
            if budget is not None and time.perf_counter() - started_run > budget:
                print(f"  {name:<44} {baseline}: stopped (time budget)")
                if new_rows and not dry:
                    write_rows(new_rows)
                return
            board = EngineAdapter(Board(size), players=PLAYERS)
            side = FIRST
            ai_side = FIRST if game % 2 == 0 else SECOND      # alternate who moves first
            opponent = RandomPlayer(seed=100 + game) if baseline == "random" else None
            plies = 0
            while plies < 120:
                if not board.legal_moves(side):
                    break
                if side == ai_side:
                    result = best_move(board, side, time_limit, use_pruning=pruning,
                                       orderer=orderer, evaluate=evaluate, max_branch=branch)
                    move = result.move
                    depths.append(result.depth)
                    nodes.append(result.nodes)
                elif opponent is not None:
                    move = opponent.choose_move(board, side)
                else:
                    # greedy: one ply, scored with the shipped evaluator
                    move = fixed_depth_search(board, side, 1, evaluate=evaluate_full).move
                if move is None:
                    break
                board.apply(move)
                plies += 1
                side = board.opponent(side)
            winner = board.opponent(side) if not board.legal_moves(side) else None
            won = 1 if winner == ai_side else 0
            wins += won
            new_rows.append({"experiment": "games", "config": name, "size": size, "depth": "",
                             "position": "", "game": game, "nodes": "", "seconds": "",
                             "reached_depth": "", "score": "", "baseline": baseline,
                             "result": "win" if won else "loss", "moves": plies})
        if not dry:
            write_rows(new_rows)
        # once all six games of a block are in the CSV, add its summary row
        if not dry:
            stored = read_rows()
            block = [row for row in stored if row["experiment"] == "games"
                     and row["config"] == name and row["baseline"] == baseline]
            summary = [row for row in stored if row["experiment"] == "games_summary"
                       and row["config"] == name and row["baseline"] == baseline]
            if len(block) == games_per_config and not summary:
                won = sum(1 for row in block if row["result"] == "win")
                write_rows([{"experiment": "games_summary", "config": name, "size": size,
                             "depth": "", "position": "", "game": games_per_config, "nodes": "",
                             "seconds": "", "reached_depth": "",
                             "score": "", "baseline": baseline,
                             "result": f"{won}/{games_per_config}", "moves": ""}])
        print(f"  {name:<44} {baseline}: {wins}/{len(missing)} wins this run  "
              f"{time.perf_counter() - started_config:5.1f}s", flush=True)


# ------------------------------------------------------------------ the four figures
def make_plots(path=CSV_PATH, outdir=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    outdir = Path(outdir) if outdir else ROOT / "experiments"
    rows = [row for row in read_rows(path) if row["experiment"] == "cost"]
    order = [config[0] for config in CONFIGS]
    short = {name: name.split(". ", 1)[1] for name in order}

    nodes = {}
    seconds = {}
    for row in rows:
        key = (row["config"], int(row["depth"]))
        nodes.setdefault(key, []).append(int(row["nodes"]))
        seconds.setdefault(key, []).append(float(row["seconds"]))

    depths = sorted({depth for _, depth in nodes})
    colors = plt.cm.viridis([index / max(len(order) - 1, 1) for index in range(len(order))])

    for values, label, filename, title in (
        (nodes, "nodes", "fig_nodes_by_depth.png", "Search nodes per depth (6x6 board)"),
        (seconds, "seconds", "fig_time_by_depth.png", "Search time per depth (6x6 board)"),
    ):
        figure, axes = plt.subplots(figsize=(9, 5.2))
        for colour, name in zip(colors, order):
            xs, ys = [], []
            for depth in depths:
                if (name, depth) in values:
                    xs.append(depth)
                    ys.append(statistics.mean(values[(name, depth)]))
            if xs:
                axes.plot(xs, ys, marker="o", color=colour, label=short[name])
        axes.set_yscale("log")
        axes.set_xticks(depths)
        axes.set_xlabel("search depth (plies)")
        axes.set_ylabel("mean " + label + " (log scale)")
        axes.set_title(title)
        axes.grid(True, which="both", alpha=0.3)
        axes.legend(fontsize=7, ncol=2)
        figure.tight_layout()
        figure.savefig(outdir / filename, dpi=170)
        plt.close(figure)

    # win rate and mean depth, from the games rows
    games = [row for row in read_rows(path) if row["experiment"] == "games_summary"]
    for field, filename, title in (
        ("result", "fig_win_rate.png", "Win rate against a fixed opponent (6 games, 6x6)"),
        ("reached_depth", "fig_depth_reached.png", "Mean depth reached inside 0.15 s per move"),
    ):
        figure, axes = plt.subplots(figsize=(9, 5.2))
        baselines = ["random", "greedy"]
        width = 0.4
        for offset, baseline in zip((-width / 2, width / 2), baselines):
            values = []
            for name in order:
                found = [row for row in games
                         if row["config"] == name and row["baseline"] == baseline]
                if not found:
                    values.append(0)
                elif field == "result":
                    won, played = found[-1]["result"].split("/")
                    values.append(100 * int(won) / int(played))
                elif found[-1]["reached_depth"]:
                    values.append(float(found[-1]["reached_depth"]))
                else:
                    values.append(0.0)
            positions = [index + offset for index in range(len(order))]
            axes.bar(positions, values, width, label="vs " + baseline)
        axes.set_xticks(range(len(order)))
        axes.set_xticklabels([short[name] for name in order], rotation=30, ha="right", fontsize=7)
        axes.set_title(title)
        axes.set_ylabel("win rate (%)" if field == "result" else "mean depth")
        axes.grid(True, axis="y", alpha=0.3)
        axes.legend(fontsize=8)
        figure.tight_layout()
        figure.savefig(outdir / filename, dpi=170)
        plt.close(figure)

    print(f"  figures written to {outdir}")


# ------------------------------------------------------------------ command line
def parse_indices(text):
    if not text:
        return [index + 1 for index in range(len(CONFIGS))]
    return [int(part) for part in text.split(",")]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", nargs="?", default="all",
                        choices=["cost", "games", "plots", "all"])
    parser.add_argument("--configs", default="", help="e.g. 2,3 (default: all nine)")
    parser.add_argument("--budget", type=float, default=None,
                        help="stop cleanly after this many seconds (the CSV keeps what finished)")
    parser.add_argument("--dry", action="store_true", help="measure but do not write the CSV")
    parser.add_argument("--depths", default="1,2,3,4", help="cost depths, e.g. 1,2,3 (default all)")
    args = parser.parse_args(argv)

    indices = parse_indices(args.configs)
    depths = tuple(int(part) for part in args.depths.split(","))
    if args.what in ("cost", "all"):
        print("1. cost: nodes and time per depth")
        run_cost(indices, depths=depths, budget=args.budget, dry=args.dry)
    if args.what in ("games", "all"):
        for baseline in ("random", "greedy"):
            print(f"2. strength: six games per setting against a {baseline} player")
            run_games(indices, baseline=baseline, budget=args.budget, dry=args.dry)
    if args.what in ("plots", "all"):
        print("3. figures")
        make_plots()
    return 0


if __name__ == "__main__":
    sys.exit(main())
