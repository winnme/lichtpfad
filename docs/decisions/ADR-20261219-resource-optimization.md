# ADR-20261219-resource-optimization

## Kontext

Firmware 2.3.0 left 344 bytes of measured HTTP stack on one WROOM. The 448 KiB NVS partition also holds Mesh and ESPHome state. Storing 1,280 copies of the 312-byte editor identity would cost 399,360 bytes before payloads and NVS overhead. The 4 MiB boards must retain dual OTA, TLS, all four languages and existing Mesh limits.

## Problemdefinition

Bound temporary memory during HTTP requests and protect the last committed editor data during updates. Preserve the authenticated API, archive version 1 and UUID-based recovery across catalog reordering.

## Kriterienkatalog

Scores range from 1 to 5. The weights prioritize recoverability, followed by peak memory, writes and implementation cost. The scores express engineering judgment.

## Top 3 Varianten

### 1) Immutable catalogs and per-record generations (chosen)

One catalog per distinct identity. Group the five recovery steps for each address and node. Switch a record only after verification.

### 2) Two complete snapshots

A global switch simplifies consistency across records. Updating a single schedule would rewrite unrelated records.

### 3) Inline identity on every record

The existing format makes individual records self-contained. Its full-capacity footprint exceeds the partition once NVS overhead is included.

## Tabellarische Gegenüberstellung

| Criterion | Weight | Per record | Full snapshots | Inline |
|---|---:|---:|---:|---:|
| Recovery | 40% | 5 | 5 | 3 |
| Peak memory | 30% | 5 | 3 | 2 |
| Write volume | 20% | 5 | 1 | 2 |
| Implementation cost | 10% | 3 | 2 | 5 |

## Gewichtete Bewertung

Multiplying each score by its weight and summing yields 4.8, 3.3 and 2.7 respectively.

## Begründete Entscheidung

The existing 0x220001 identity version describes the immutable catalog layout. The catalog key uses CRC32 for lookup. Creation compares the complete identity on key reuse and rejects collisions. A read validates the catalog CRC, version, count and the record checksum, key and generation. Matching uses the full identity or the existing network, application and unambiguous 128-bit UUID mapping. The backup mask distinguishes a cleared step from a step still stored in a legacy record.

The editor writes the inactive slot, commits and compares the bytes read back. It then commits a 32-bit generation and checks it. An interrupted staging write leaves the old marker authoritative. A damaged active slot can fall back to the immediately preceding generation. Before reusing a damaged slot the writer republishes the verified predecessor. Each transaction covers one logical key. A multi-page restore retains its existing preview and confirmation protocol.

The 2.1 binding importer remains available. Legacy 2.2 and 2.3 blobs are read in place and upgraded on explicit writes. Reads issue no new lamp commands. The storage layer never schedules an action. Old blobs and immutable catalogs remain available for recovery. No background deletion runs on boot. The inactive slot is reused only while another committed copy is available.

HTTP requests own their buffers. The editor lock protects the snapshot and is released before transmission. The same 256-byte JSON writer handles groups, scenes and recovery exports. Independent requests never share mutable output buffers. Diagnostics allocate their packet, composition and trace buffers on demand. A stopped or expired session keeps its final sample for 60 seconds so the browser can finish downloading. Trace reset releases it immediately. Cloud import builds directly into the caller's unpublished catalog.

Terser minifies scripts without renaming globals. Zopfli emits standard gzip. Both are pinned development dependencies that run only during page generation or verification. The page revision is derived from minified content. The firmware retains its original compiler flags, partitions, radio buffers and HTTP task allocation.

## Konsequenzen

A maximum archive needs 672 logical keys including restore shadows. The test charges two five-entry blobs and one integer per key, plus 12 entries for the catalog. That gives 7,404 entries. The journal and selection rollback can add another 22. This estimate excludes old records, namespaces, other users and page fragmentation. Long-lived systems with many previous networks may run out of space earlier. Check live NVS stats before migration. A failed stage leaves committed data intact. Automatic catalog reclamation would require proof that neither slot nor a rollback record references it.

Static compiler frames provide regression evidence. A load test on each device must still establish the 1,024-byte HTTP low-water mark, radio reliability and stability over 24 hours. Installation and live migration require separate approval.
