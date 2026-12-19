# Firmware 2.4.0 resource measurements

Local builds on 2026-12-19 used ESPHome 2026.7.3, ESP-IDF 5.5.5 and the existing 4 MiB layouts. The comparison uses the 2.3.0 baseline at `088df6a`. Run `make build size-report` to reproduce the measurements. The IDF map summary supplies static DRAM. The actual OTA file length includes the image overhead omitted by the compiler's flash summary.

| Measurement | C3 2.3.0 | C3 2.4.0 | WROOM 2.3.0 | WROOM 2.4.0 |
|---|---:|---:|---:|---:|
| Static RAM in bytes | 157,170 | 153,946 | 92,556 | 89,324 |
| Static RAM utilization | 48.9% | 47.9% | 74.3% | 71.7% |
| OTA bytes | 1,668,288 | 1,667,520 | 1,545,424 | 1,543,072 |
| OTA slot utilization | 90.91% | 90.87% | 84.22% | 84.09% |
| Free OTA space in KiB | 162.8 | 163.6 | 282.8 | 285.1 |

Both images stay under the 95% limit for a 1,835,008-byte slot. They exceed the aspirational 90% and 83% targets. The largest component symbol on both targets is the embedded page. Terser and Zopfli reduced it from 54,619 to 48,993 bytes. The storage and monitoring changes consumed part of that saving. The first snapshot and diagnostic changes saved 2,728 bytes of static RAM per board. Moving composition storage to the session and completing the changes brought the savings to 3,224 and 3,232 bytes respectively. An active session still needs heap memory and an HTTP read may temporarily hold a second copy.

## Stack evidence

The report recompiles selected translation units in a temporary directory with their IDF command lines and `-fstack-usage`. Frame sizes are individual compiler estimates. Nested functions, interrupts, authentication, NVS and networking also use the task stack. The HTTP task allocation is unchanged.

| Compiler frame in bytes | C3 2.3.0 | C3 2.4.0 | WROOM 2.3.0 | WROOM 2.4.0 |
|---|---:|---:|---:|---:|
| HTTP dispatch | 576 | 32 | 592 | 48 |
| Groups and scenes | 592 | 480 | 608 | 496 |
| Backup handler | 640 | 592 | 640 | 592 |
| Recovery persistence | 768 | 48 | 768 | 64 |
| Largest editor record specialization | 800 | 176 | 800 | 192 |

## Verification and limits

The local checks used `make check`, `make build size-report` and the documentation link test. The browser suite ran against the source, then the main browser test ran again against the decompressed bytes from the generated header. Regeneration after a clean npm install yielded the identical header SHA-256 digest.

- Host tests cover a 16-node, 16-group, 32-scene and 32-schedule installation with 1,280 recovery entries. All 1,361 exported records round-trip through preview, confirmation and re-export. This fixture uses disabled schedules and no scene ownership. Separate tests check the intentional reset of those fields on restore.
- The [storage decision](decisions/ADR-20261219-resource-optimization.md) explains the 7,404-entry estimate with both slots. Tests inject failed writes, interruption before the generation switch, damaged read-back and failed repair. Actual free entries depend on prior catalogs, older records, Mesh data and NVS page usage.
- The host harness exercises two concurrent group requests, a disconnected client, a failed snapshot allocation and large responses. Browser tests cover all four languages.
- The L840 installation simulation records a conditional match against captured traffic. In 96 of 2,400 simulated cases at least one lamp missed a command. An earlier 2.3.0-era run recorded the same count and conditional match. All model assertions passed. The simulation cannot establish radio reliability on a physical installation.
- Gitleaks found no secrets in history or the current source tree. The locked npm development dependencies passed audit. A separate pip-audit scan reported 84 distinct package/advisory pairs in the isolated build environment after updating pip. ESPHome pins cryptography 49.0.0, filelock 3.29.0 and Pillow 12.3.0. PlatformIO constrains Starlette to a range that includes the installed 0.52.1. The suggested fixes exceed those constraints. Keep these tools isolated and recheck when upgrading ESPHome. These findings concern host dependencies. They do not determine the firmware's vulnerability status.

## WROOM installation on 2026-12-19

The WROOM gateway confirmed its OTA boot into 2.4.0 (commit `f05822a`). All 61 native API object IDs and keys matched the pre-update snapshot. The authenticated web page matched the embedded build. Anonymous group requests returned HTTP 401. Group and scene definitions and schedules were unchanged.

| Runtime measurement | Before update | After 533 seconds |
|---|---:|---:|
| Minimum free HTTP stack | 344 B | 1,268 B |
| Free internal heap | 74,088 B | 77,028 B |
| Largest free block | 65,536 B | 73,728 B |
| Heap fragmentation | 12% | 5% |

The HTTP stack reserve exceeded the 1,024-byte target during this short check. The two samples cover different uptimes. The gateway reported zero allocation failures and 124 Mesh timeouts after the update. Signal strength reached −99 dBm. After repeated reads, both lamps reported the same firmware (1.9.0), threshold (20 lux) and run time (120 seconds) as before installation.

## Remaining hardware checks

The C3 installation and the 24-hour load test on both boards remain pending. Exercise simultaneous Mesh and browser traffic with repeated backups and check that `httpStackFreeMin` stays at or above 1,024 bytes. Monitor `heap`, `heapFreeMin`, `largest`, `fragmentationPct`, `allocationFailures`, `loopStackFreeMin`, `cloudStackFreeMin`, `nvsFree` and `nvsUsed` at `/api/health`. Stack and heap values use bytes. Loop samples are taken every five seconds. The cloud field records the last completed cloud or local import worker and starts at zero. Verify reconnection, schedules, radio traffic and reset reasons.
