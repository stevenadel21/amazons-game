#!/usr/bin/env bash
# Rebuild the browser version.
#
# pygbag packs one directory, so the game modules are copied into this app folder,
# built with pygbag, and the result is published into ../docs (served by GitHub Pages).
set -e
cd "$(dirname "$0")"

rm -rf game_engine Search heuristics __pycache__ build
cp ../amazons_ui_animated.py ../ui_adapter.py .
mkdir -p game_engine Search heuristics
cp ../game_engine/*.py game_engine/
rm -f game_engine/test_board.py
cp ../Search/engine_config.py Search/
cp -r ../Search/amazons Search/amazons
cp ../heuristics/*.py heuristics/
rm -f heuristics/test_*.py heuristics/benchmark_evaluation.py
find . -name __pycache__ -prune -exec rm -rf {} +

python3 -m pygbag --build --width 1060 --height 760 \
  --app_name "Game of the Amazons" --title "Game of the Amazons" --ume_block 0 .

rm -rf ../docs
mkdir -p ../docs
cp build/web/* ../docs/
echo "built: $(pwd)/build/web -> $(cd ../docs && pwd)"
