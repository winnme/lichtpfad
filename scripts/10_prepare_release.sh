#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=lib.sh
source "$ROOT_DIR/scripts/lib.sh"
CONFIG="$ROOT_DIR/esphome/steinel-c3.yaml"
ESPHOME_BIN="$(find_esphome)"
[[ $# -le 1 ]] || { echo 'Usage: 10_prepare_release.sh [version]' >&2; exit 1; }
DEFAULT_VERSION="$(sed -n 's/^[[:space:]]*project_version:[[:space:]]*"\([^"]*\)"/\1/p' "$CONFIG")"
VERSION="${1:-$DEFAULT_VERSION}"
[[ "$VERSION" =~ ^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-rc\.[1-9][0-9]*)?$ && ${#VERSION} -le 23 ]] || {
  echo "Invalid project version: ${VERSION:-missing}" >&2
  exit 1
}

cd "$ROOT_DIR/esphome"
python3 "$ROOT_DIR/scripts/generate_steinel_page.py"
bash "$ROOT_DIR/scripts/00_self_test.sh"
RELEASE_DIR="$ROOT_DIR/output/v$VERSION"
mkdir -p "$RELEASE_DIR"
files=()
for board in steinel-c3 steinel-wroom-32; do
  if [[ "$board" == steinel-c3 ]]; then
    BUILD_DIR=".esphome/build/nightmatiq-gateway/build"
    BASE_NAME="steinel-mesh-esp32-c3-gateway-v$VERSION"
  else
    BUILD_DIR=".esphome/build/steinel-wroom-32/build"
    BASE_NAME="steinel-mesh-esp32-wroom-32-gateway-v$VERSION"
  fi
  env -u IDF_PATH -u IDF_TOOLS_PATH -u IDF_PYTHON_ENV_PATH "$ESPHOME_BIN" -s project_version "$VERSION" clean "$board.yaml"
  env -u IDF_PATH -u IDF_TOOLS_PATH -u IDF_PYTHON_ENV_PATH "$ESPHOME_BIN" -s project_version "$VERSION" compile "$board.yaml"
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
