# LPCFG migration status, 2026-12-20

Manager 2.0.0-alpha.1 supports offline file conversion. Gateway 2.12.1 at
`a4d8b97` is the development baseline and still has the legacy import paths.
Keep the installed firmware image and existing gateway recovery material.
No firmware 3 release or production migration is approved by these tests.

## Verified baseline

| Target | OTA bytes | Slot used |
| --- | ---: | ---: |
| C3 | 1679824 | 91.54% |
| WROOM-32 | 1572432 | 85.69% |
| S3 | 1540928 | 83.97% |
| C6 | 1925648 | 48.97% |
| C5 | 1927024 | 49.01% |
| C61 | 1881472 | 47.85% |
| S31 | 1776000 | 45.17% |

The private reference produced 7466 bytes from 55118 input bytes in the
[portable format](lpcfg.md). Manager recovery after simulated NVS storage
preserved every byte. The [field inventory](steinel-matrix.md) records
observed keys only. A simulated confirmed product threshold changed just
one field in the reconstructed JSON. The account flow used mocked responses.

## Gates before switching the gateway

1. Preserve the active gateway state, original backup and separate recovery
   material. Verify restore on an isolated test network.
2. Check the external schema, vendor properties, app resources and prototypes.
   Resolve missing operational fields and validate original-app import.
3. Complete pairing, authenticated streaming, network and revision checks,
   local identity migration and atomic activation through the configuration API.
4. Verify the complete round trip through physical ESP flash and a clean
   Manager, including power loss and rejection of duplicate sender identities.
5. Remove the old firmware import paths and enforce the cloud hostname ban.
   Verify the 61 existing entity identifiers and new capability-based entities.
6. Measure heap, stack, latency and disconnected operation over 72 hours.
   Repeat the seven builds and compare with the table above.
7. Test queued changes, three-way conflict handling and restore in a separate
   test installation. Keep production cloud writes disabled until verified.
