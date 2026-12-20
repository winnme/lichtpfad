# ADR-20261220 ESP32 gateway profiles

## Context

The gateway needs Wi-Fi, Bluedroid and ESP-BLE-MESH provisioning. ESPHome 2026.12.1 and ESP-IDF 6.1.1 build the gateway for ESP32, C3, S3, C5, C6, C61 and S31. A single release serves all seven chips.

## Problem

The existing 4 MiB layout provides two 1,835,008-byte OTA slots. C5, C6 and C61 exceed that capacity. S31 exceeds the project's 95% limit. Changing existing layouts over OTA would leave the installed partition table unchanged.

## Criteria

Prioritize safe updates, compatibility with existing hardware and coverage of the available targets. Scores range from 1 to 5.

## Alternatives

1. Keep 4 MiB for classic ESP32, C3 and S3. Use 8 MiB for C5, C6, C61 and S31.
2. Require 8 MiB for every target.
3. Keep only targets that fit the 4 MiB layout.

## Comparison

| Criterion | Weight | Mixed | All 8 MiB | Only 4 MiB |
|---|---:|---:|---:|---:|
| Two OTA slots with headroom | 40% | 5 | 5 | 5 |
| Existing device compatibility | 35% | 5 | 1 | 5 |
| Chip coverage | 25% | 5 | 5 | 2 |

## Weighted score

The weighted sums are 5.00 for mixed profiles, 3.60 for 8 MiB and 4.25 for 4 MiB.

## Decision

Use the mixed profiles. Keep one release prefix per chip and both original filenames. The build, release and upload scripts read the same board list. Tests compare it with the firmware release channels and esptool chip identifiers.

## Consequences

The 8 MiB layout provides two 3,932,160-byte slots. Both layouts reserve 0x70000 bytes for NVS after the slots. Recovery checks the known partition table and active application digest. New hardware still needs a physical test of USB installation, Mesh operation, OTA and rollback.
