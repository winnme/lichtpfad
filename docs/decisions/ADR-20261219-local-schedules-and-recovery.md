# ADR-20261219-local-schedules-and-recovery

## Kontext

The 4 MB C3 and WROOM share Mesh credentials, local editor records and a constrained HTTP request buffer. Lamps can have different scheduler models and packet loss.

## Problemdefinition

Choose where to execute weekly actions and how to recover configuration without replaying lamp commands.

## Kriterienkatalog

Score 0–5 for independent operation, predictable recovery and firmware footprint.

## Top 3 Varianten

### 1) Local SNTP clock and per-record NVS (chosen)

Use ESPHome SNTP, Berlin civil time and an at-most-once dispatch marker. Keep UUID-bound recovery records. Transfer small checksummed records using the existing authenticated form handler.

### 2) Lamp scheduler

Independent of gateway power, but requires compatible models, time synchronization and confirmed remote updates on every lamp.

### 3) Home Assistant automation

Smallest firmware cost. An external controller must stay online and own the schedule.

## Tabellarische Gegenüberstellung

| Criterion | Weight | Gateway | Lamp | Home Assistant |
|---|---:|---:|---:|---:|
| Independent operation | 40% | 4 | 5 | 1 |
| Recovery | 40% | 5 | 2 | 4 |
| Firmware footprint | 20% | 3 | 2 | 5 |

## Gewichtete Bewertung

The weighted scores are 4.2, 3.2 and 3.0.

## Begründete Entscheidung

The gateway can retain the existing command queue and authentication. Per-record updates fit the HTTP limit and preserve an inspectable partial state. The browser performs the batch loop to limit gateway memory. Imported metadata cannot establish scene ownership.

## Konsequenzen

A reboot can skip a dispatch. Retired slots consume local capacity. A restore is a sequence of individually confirmed updates. Retain the original network export. Treat schedule coordinates as private. Keep the OTA partitions unchanged and measure each board separately.
