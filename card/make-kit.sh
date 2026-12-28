#!/usr/bin/env bash
# Makes a folder whose contents go straight onto the SD card's boot drive:
#   card/make-kit.sh OUTPUT_FOLDER
# Your own config.toml, test results and cache are never included.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
OUT=${1:?Give an output folder}
[ ! -e "$OUT" ] || { echo "$OUT already exists"; exit 1; }
mkdir -p "$OUT/flight-board"
OUT=$(cd "$OUT" && pwd)   # still right after changing folders below
cp "$ROOT/card/vendor-data" "$ROOT/card/flight-board.txt" "$OUT/"
cd "$ROOT"
cp -r board web tools card tests plugins ./*.sh ./*.md LICENSE VERSION config.example.toml "$OUT/flight-board/"
find "$OUT/flight-board/plugins" -mindepth 1 -maxdepth 1 ! -name README.md ! -name examples -exec rm -rf {} +   # the owner's own may hold keys
find "$OUT" -name __pycache__ -prune -exec rm -rf {} +
