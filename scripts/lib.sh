#!/usr/bin/env bash

find_esphome() {
  local candidate="${ESPHOME:-/opt/esphome-steinel/bin/esphome}"
  if [[ -x "$candidate" ]]; then
    printf '%s\n' "$candidate"
    return 0
  fi
  candidate="$(command -v esphome 2>/dev/null || true)"
  if [[ -n "$candidate" && -x "$candidate" ]]; then
    printf '%s\n' "$candidate"
    return 0
  fi
  echo "ERROR: ESPHome was not found. Run scripts/01_install_esphome.sh" >&2
  return 1
}

# Columns: CLI name, IDF target, ESP image chip ID, ESPHome build folder, flash MiB.
BOARD_LIST="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/boards.txt"
LICHTPFAD_BOARDS=()
while read -r board _; do
  LICHTPFAD_BOARDS+=("$board")
done < "$BOARD_LIST"
[[ ${#LICHTPFAD_BOARDS[@]} -gt 0 ]] || { echo "Empty board list" >&2; exit 1; }

select_lichtpfad_board() {
  local name target chip folder flash
  while read -r name target chip folder flash; do
    if [[ "$1" == "$name" ]]; then
      BOARD_CONFIG="lichtpfad-$name.yaml"
      BOARD_FLASH="${flash}MB"
      BOARD_TARGET="$target"
      BUILD_DIR=".esphome/build/$folder/build"
      return 0
    fi
  done < "$BOARD_LIST"
  echo "Expected board: ${LICHTPFAD_BOARDS[*]}" >&2
  return 1
}
