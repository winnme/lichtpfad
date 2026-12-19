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

# Keep the selected YAML and the directory used for uploads together.
select_lichtpfad_board() {
  case "$1" in
    c3) BOARD_CONFIG=lichtpfad-c3.yaml; BUILD_NAME=lichtpfad-gateway ;;
    wroom-32) BOARD_CONFIG=lichtpfad-wroom-32.yaml; BUILD_NAME=lichtpfad-wroom-32 ;;
    *) echo 'Expected board c3 or wroom-32' >&2; return 1 ;;
  esac
  BUILD_DIR=".esphome/build/$BUILD_NAME/build"
}
