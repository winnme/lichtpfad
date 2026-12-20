#!/usr/bin/env bash
set -euo pipefail
[[ $# -eq 1 || $# -eq 2 ]] || { echo "Usage: $0 IP_OR_HOSTNAME [board]"; exit 1; }

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=lib.sh
source "$ROOT_DIR/scripts/lib.sh"
TARGET="$1"
board="${2-c3}"
select_lichtpfad_board "$board"
ESPHOME_BIN="$(find_esphome)"

cd "$ROOT_DIR/esphome"
"$ESPHOME_BIN" clean "$BOARD_CONFIG"
"$ESPHOME_BIN" compile "$BOARD_CONFIG"
python3 "$ROOT_DIR/scripts/boards.py" "$board"

FIRMWARE="$BUILD_DIR/firmware.ota.bin"
[[ -n "$FIRMWARE" && -f "$FIRMWARE" ]] || {
  echo 'Compiled firmware.ota.bin was not found.' >&2
  exit 1
}

if [[ "$TARGET" == http://* || "$TARGET" == https://* ]]; then
  BASE_URL="${TARGET%/}"
else
  BASE_URL="http://${TARGET%/}"
fi

# Authenticate both requests without putting the password in argv or on disk.
set +x
IFS= read -r -s -p 'Gateway administrator password: ' password
printf '\n' >&2
[[ -n "$password" && "$password" != *$'\r'* ]] || exit 1
password=${password//\\/\\\\}
password=${password//\"/\\\"}
gateway_request() {
  printf 'user = "admin:%s"\n' "$password" |
    curl --config - --silent --fail --show-error --digest "$@"
}

gateway_request "$BASE_URL/steinel/status" |
  python3 "$ROOT_DIR/scripts/boards.py" "$board" --device
result=$(gateway_request --form "update=@${FIRMWARE};type=application/octet-stream" "$BASE_URL/update")
# The ESPHome handler returns HTTP 200 on both success and failure.
if [[ "$result" != 'Update Successful!' ]]; then
  echo 'Gateway did not confirm the upload. Check its status before retrying.' >&2
  exit 1
fi
echo 'Upload accepted. Confirm the new version after reboot.'
