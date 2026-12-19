# ADR-20261219-mesh-manager

## Kontext

Steinel Connect exports and live Composition Page 0 provide different evidence. Installed gateways use a fixed-size NVS catalog.

## Problemdefinition

Preserve older catalogs and avoid treating model presence as proof of AppKey binding.

## Kriterienkatalog

Scores range from 1 to 5. Safe control has weight 5, upgrade compatibility 3 and memory cost 2.

## Top 3 Varianten

1. Keep the existing catalog prefix, add scene reservations and mark explicit binding conflicts.
2. Require reimport.
3. Infer all bindings from model presence.

## Tabellarische Gegenüberstellung

| Criterion | Weight | Prefix | Reimport | Inference |
|---|---:|---:|---:|---:|
| Safe control | 5 | 4 | 5 | 1 |
| Upgrade compatibility | 3 | 5 | 1 | 5 |
| Memory cost | 2 | 4 | 4 | 5 |

## Gewichtete Bewertung

The weighted sums are 43, 36 and 30 respectively.

## Begründete Entscheidung

Keep the prefix. Load the previous blob length when the new length fails. An old catalog or export without Setup retains the existing property path through 130F. Explicit 1310 on another element or without a matching binding blocks that path. Missing live setup data alone does not invalidate OnOff. A fresh export is required to learn new binding and scene evidence.

## Konsequenzen

Reserve scenes 1 through 3, fallback 6, device defaults and up to 64 additional distinct numbers from steinel.profiles, groupInfos and reservedSceneNumbers. Reject overflow during import. The three array names are compatibility assumptions awaiting confirmation against real exports. Recall remains possible. The extended blob requires a new import when downgrading to a firmware that only understands the original length. Keep the original backup. The app evidence does not establish exact retry timing or authorize vendor writes.

## Add-on and commissioning

FastAPI, Vue and SQLite are specified by the approved plan. The browser only uses relative Ingress paths. Supervisor options contain gateway credentials. SQLite separates project and network records, current inventory, desired profiles and directed links, and write history. The backend accepts a fixed list of operations so the browser cannot choose a gateway URL or submit an arbitrary Mesh payload. The ESP32 owns all Mesh keys.

One diagnostic slot bounds memory and avoids concurrent requests for the same property. The local vendor model uses 0563:1000 as a client registration for both opcode pairs. Its interoperability requires a live test. Inventory snapshots hold up to 512 bytes each on the heap. Sixteen complete pages need approximately 8 KiB plus allocation and snapshot overhead.

Commissioning uses ESP-IDF PB-ADV only for locally created networks. The gateway occupies address 1. A separate allocation record contains the network UUID, pending device and next block. Reserving 256 addresses per attempt prevents overlap before element count is available. The device capacity remains 16. The tradeoff is that a lost reservation consumes address space. The gateway blocks further commissioning while a reservation remains unresolved. Backup of Mesh security state requires an independently validated recovery design for device keys, IV Index, sequence numbers and replay protection.

## ESP32 recovery and model control in 2.8.0

A Mesh security snapshot must include the provisioner database, gateway preferences, allocation cursor, keys, IV Index, sequence and replay state together. The normal editor archive remains independent.

| Criterion | Weight | USB snapshot | HTTP key export | Editor archive |
|---|---:|---:|---:|---:|
| Captures the same persisted state across both storage layers | 5 | 1 | 0 | 0 |
| Keeps Mesh keys off the gateway HTTP interface | 4 | 1 | 0 | 1 |
| Supports unattended remote use | 1 | 0 | 1 | 1 |

USB scores 9 of 10, HTTP 1 and the editor archive 5. Use esptool in the bootloader, authenticate the snapshot with AES-GCM and derive the key with scrypt in an isolated Python environment. The full NVS includes administrator credentials. The firmware digest and partition layout restrict recovery to an identical installation. No automatic check can establish that a disconnected source has remained offline. Treat the snapshot as a maintenance handover, invalidate it on any subsequent boot and require explicit confirmation. No live network cloning or rollback is supported.

For device models use the SDK clients and one bounded asynchronous job. Limit schedule edits to locally managed networks because the app may own the entire register. Reserve the existing address block after a node leaves. Persist the acknowledged reset before SDK deletion so a second explicit confirmation can finish an interrupted deletion. Power loss before the acknowledgment reaches storage leaves the entry for manual inspection. The commissioning journal contains only identity and address information. A factory login may inspect diagnostics but cannot start these new administrative writes.
