# Mesh Manager integration verification

Local candidate builds on 2026-12-19 used ESPHome 2026.7.3 and the existing 1,835,008-byte OTA slots. Run `make build size-report` to reproduce.

| Target | Static RAM in bytes | OTA bytes | OTA usage | Bytes free | Commission frame | Property frame |
|---|---:|---:|---:|---:|---:|---:|
| ESP32-C3 | 154434 | 1687600 | 91.97% | 147408 | 672 | 528 |
| ESP32 WROOM | 89804 | 1559712 | 85.00% | 275296 | 672 | 496 |

Both images pass the 95% limit. Both exceed the aspirational 90% and 83% targets. Frame sizes are individual compiler estimates. Live HTTP stack headroom of at least 1,024 bytes under concurrent traffic still requires hardware measurements.

## What was exercised

- Firmware checks including L 840 report replay, loss, delayed replies, editor archives and recovery. The 280 closed-loop scenarios passed the model assertions. The 2,400 installation scenarios include 96 cases in which at least one lamp missed a command. This is a known limit of the simulated delivery results.
- Host tests of address reservation, interrupted commissioning, composition and binding replies, bounded property jobs, old catalog layout, metadata imports and scene reservations.
- Manager checks covering seven backend tests, including source address enforcement, transactional rollback, sensor identity, preview replay, partial replies and imported-network protection. Chromium exercised ten pages across four languages under a simulated Ingress prefix. Gateway responses were synthetic.
- npm audit for both Node projects, pip-audit for the manager runtime and Gitleaks on repository files including new sources.

## Open acceptance items

No images were installed. A Docker daemon, live Supervisor ingress and test Mesh were unavailable for validation. Before any deployment, exercise read-only requests first. Perform writes, lost-link recovery and provisioning only on the separate lab network. Check callback timing, binding evidence, controller restart, NVS retention, worst-case heap and stack headroom with a full catalog. Do not rely on the candidate for encrypted network recovery, node removal, device schedules, Mesh time synchronization, CTL or HSL control. Lamp updates and unconfirmed vendor writes stay disabled.
