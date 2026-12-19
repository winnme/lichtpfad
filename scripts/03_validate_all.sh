#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=lib.sh
source "$ROOT_DIR/scripts/lib.sh"

"$ROOT_DIR/scripts/00_self_test.sh"
ESPHOME_BIN="$(find_esphome)"

cd "$ROOT_DIR/esphome"
"$ESPHOME_BIN" config lichtpfad-c3.yaml
echo 'Steinel Mesh ESPHome configuration passed validation.'

# Compatibility entry points must still resolve to their original board.
for legacy in steinel-c3.yaml nightmatiq-c3.yaml steinel-wroom-32.yaml; do
  resolved="$("$ESPHOME_BIN" config "$legacy")"
  variant=ESP32C3
  if [[ "$legacy" == steinel-wroom-32.yaml ]]; then variant=ESP32; fi
  grep -Fxq "  variant: $variant" <<< "$resolved"
  grep -Fxq '  name: nightmatiq-gateway' <<< "$resolved"
  grep -Fxq '  project_name: winnme.steinel_mesh_gateway' <<< "$resolved"
done
