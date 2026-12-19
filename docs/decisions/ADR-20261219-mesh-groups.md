# ADR-20261219-mesh-groups

## Kontext

Two garage lamps should respond to either sensor when the gateway is off.

## Problemdefinition

A Connect export describes earlier assignments. Reapplying it could overwrite unrelated lighting settings.

## Kriterienkatalog

Offline operation, recovery and confidence in the live settings matter most. Scores range from 0 to 5.

## Top 3 Varianten

### 1) Verified model changes (chosen)

Read the target first and persist the prior publication or the inverse subscription operation separately.

### 2) Gateway forwarding

A running gateway relays motion to each output.

### 3) Import replay

Reapply assignments from an edited export.

## Tabellarische Gegenüberstellung

| Criterion | Weight | Verified changes | Forwarding | Replay |
|---|---:|---:|---:|---:|
| Offline | 50% | 5 | 0 | 5 |
| Recovery | 30% | 5 | 5 | 2 |
| Live evidence | 20% | 5 | 3 | 0 |

## Gewichtete Bewertung

Multiplying each score by its weight and adding gives 5.0, 2.1 and 3.1 respectively.

## Begründete Entscheidung

Targeted changes preserve the network import and retain existing timers and light levels. The gateway needs no continuous motion forwarding.

## Konsequenzen

Four pair slots bound storage. Garage retains a dedicated diagnostic snapshot for native API control. The other slots share a working snapshot. Unsupported models require vendor configuration. A live test remains necessary to confirm autonomous operation.
