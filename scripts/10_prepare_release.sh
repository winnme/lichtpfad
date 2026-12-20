#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=lib.sh
source "$ROOT_DIR/scripts/lib.sh"
CONFIG="$ROOT_DIR/esphome/lichtpfad-c3.yaml"
ESPHOME_BIN="$(find_esphome)"
clean=true
if [[ ${1:-} == --incremental ]]; then clean=false; shift; fi
[[ $# -le 1 ]] || { echo 'Usage: 10_prepare_release.sh [--incremental] [version]' >&2; exit 1; }
DEFAULT_VERSION="$(sed -n 's/^[[:space:]]*project_version:[[:space:]]*"\([^"]*\)"/\1/p' "$CONFIG")"
VERSION="${1:-$DEFAULT_VERSION}"
[[ "$VERSION" =~ ^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-(beta|rc)\.[1-9][0-9]*)?$ && ${#VERSION} -le 23 ]] || {
  echo "Invalid project version: ${VERSION:-missing}" >&2
  exit 1
}

cd "$ROOT_DIR/esphome"
python3 "$ROOT_DIR/scripts/generate_steinel_page.py"
bash "$ROOT_DIR/scripts/00_self_test.sh"
RELEASE_DIR="$ROOT_DIR/output/v$VERSION"
mkdir -p "$RELEASE_DIR"
files=()
for board in "${LICHTPFAD_BOARDS[@]}"; do
  select_lichtpfad_board "$board"
  BASE_NAME="lichtpfad-esp32-$board-gateway-v$VERSION"
  if "$clean"; then
    env -u IDF_PATH -u IDF_TOOLS_PATH -u IDF_PYTHON_ENV_PATH "$ESPHOME_BIN" -s project_version "$VERSION" clean "$BOARD_CONFIG"
  fi
  env -u IDF_PATH -u IDF_TOOLS_PATH -u IDF_PYTHON_ENV_PATH "$ESPHOME_BIN" -s project_version "$VERSION" compile "$BOARD_CONFIG"
  python3 "$ROOT_DIR/scripts/boards.py" "$board"
  cp "$BUILD_DIR/firmware.factory.bin" "$RELEASE_DIR/$BASE_NAME-factory.bin"
  cp "$BUILD_DIR/firmware.ota.bin" "$RELEASE_DIR/$BASE_NAME-ota.bin"
  files+=("$BASE_NAME-factory.bin" "$BASE_NAME-ota.bin")
done

cd "$RELEASE_DIR"
if command -v sha256sum >/dev/null 2>&1; then
  sha256sum "${files[@]}" > SHA256SUMS
else
  shasum -a 256 "${files[@]}" > SHA256SUMS
fi

printf 'Release files prepared in %s\n' "$RELEASE_DIR"
cat SHA256SUMS
