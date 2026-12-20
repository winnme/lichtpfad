#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=lib.sh
source "$ROOT_DIR/scripts/lib.sh"
ESPHOME_BIN="$(find_esphome)"
cd "$ROOT_DIR/esphome"
for board in "${LICHTPFAD_BOARDS[@]}"; do
  select_lichtpfad_board "$board"
  "$ESPHOME_BIN" compile "$BOARD_CONFIG"
  python3 "$ROOT_DIR/scripts/boards.py" "$board"
done
