# ADR-20261219-scene-ownership

## Kontext

A Mesh scene number can refer to unrelated states on different lamps. Its register contains no controller identity or restorable payload.

## Problemdefinition

Decide which scenes the gateway may overwrite or delete after partial writes, power loss and imports.

## Kriterienkatalog

Score from 0 to 5 for protection of third-party scenes, recovery after interruption and storage efficiency.

## Top 3 Varianten

### 1) Per-device evidence in versioned NVS (chosen)

Persist planned targets first. Add ownership bits only after acknowledged creation and a separate register read. Bind records to the catalog identity.

### 2) Ownership by global number

A shared number cannot distinguish targets with lost replies.

### 3) Read-only register

Safe for existing scenes but cannot support recovery of newly created scenes.

## Tabellarische Gegenüberstellung

| Criterion | Weight | Per-device | Number | Read-only |
|---|---:|---:|---:|---:|
| Protection | 50% | 5 | 1 | 5 |
| Recovery | 35% | 5 | 1 | 0 |
| Storage | 15% | 3 | 5 | 5 |

## Gewichtete Bewertung

Weighted sums are 4.70, 1.60 and 3.25 respectively.

## Begründete Entscheidung

Versioned records preserve the existing network import layout. Fixed slot IDs keep ESPHome automation references stable across renames. Live Setup Server evidence stays separate from the imported capability mask.

## Konsequenzen

An unconfirmed write can leave a protected entry. No pending Mesh action is automatically replayed on startup. A controller changing content under an existing number without an observable deletion remains undetectable.
