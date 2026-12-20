# LPCFG migration status, 2026-12-20

For the latest results, see [final rc.9 acceptance](#final-rc9-acceptance-on-2026-12-20).

Manager 2.0.0-alpha.15 supports offline editing and recovery. Gateway 2.12.1 at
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

The private reference produced 8807 bytes from 55118 input bytes in schema 2 of
the [portable format](lpcfg.md). Manager recovery after simulated NVS storage
preserved every byte. The [field inventory](steinel-matrix.md) records
observed keys and separately lists 181 extra app schema columns.
A simulated confirmed product threshold changed just
one field in the reconstructed JSON. The account flow used mocked responses.

## Hardware check for 3.0.0-rc.1

| Target | OTA bytes | Slot used |
| --- | ---: | ---: |
| C3 | 1685328 | 91.84% |
| WROOM-32 | 1577936 | 85.99% |
| S3 | 1546368 | 84.27% |
| C6 | 1931712 | 49.13% |
| C5 | 1932976 | 49.16% |
| C61 | 1887408 | 48.00% |
| S31 | 1781392 | 45.30% |

A WROOM-32 accepted OTA and confirmed its new image. The native API retained
all 61 identifiers. The legacy editor export was identical before and after.
The Manager staged, discarded and committed an archive on the live gateway.
A separate process recovered the exact original from flash. A subsequent
corrupted upload failed validation and left revision 1 intact.

This test covers archive storage on a provisioned network. No production
lamp settings, active sender identity or cloud data were changed. The read
comparison intentionally excludes stale LC properties. Some properties
could not be confirmed on each poll. Both products reported 20 lx and
120 seconds during the test, but the final comparison rejected a stale
threshold for product 0002. Offline simulation moved the reference from
element 0005 to 0009 while preserving C001 and both motion elements.
The account flow used mock responses.

## Local check for 3.0.0-rc.2 and Manager 2.0.0-alpha.2

The active WROOM-32 was left on rc.1. No hardware run or Home Assistant
deployment was performed for rc.2. The opt-in [area mapping](lpcfg.md)
adds reachability and, if configured, motion and illuminance. It leaves
the native node and editor group entities untouched.

| Target | OTA bytes | Slot used |
| --- | ---: | ---: |
| C3 | 1689216 | 92.05% |
| WROOM-32 | 1581536 | 86.19% |
| S3 | 1549904 | 84.46% |
| C6 | 1935760 | 49.23% |
| C5 | 1936944 | 49.26% |
| C61 | 1891376 | 48.10% |
| S31 | 1784864 | 45.39% |

The compiler reported 800 to 944 bytes for the configuration handler
and 448 to 592 bytes for area decryption. The WROOM-32 figures were 896
and 480 bytes respectively. These individual frames exclude callees and
do not establish the free stack during a live HTTP operation.

The real archive produced 66 bytes of area data. The C++ parser accepted
the two reference products, leader 0005 and motion elements 0004 and 0008
after the production importer rebuilt the catalog on a host with both
products selected. Tests cover catalog reordering, stale
readings, rejected sensor groups and a missing leader without failover.
A synthetic Manager transfer was authenticated using the production PSA
reader on Linux with simulated NVS. A changed envelope or archive was
rejected. The native API encoder was tested with up to 48 devices.
The container passed an offline startup and Ingress middleware check
with an empty options file containing no gateways.

## Local check for 3.0.0-rc.3 and Manager 2.0.0-alpha.9

The WROOM-32 was on rc.1 during this check. The linked Docker Manager exercised all
11 views and the simulation editor against the live read-only proxy.
Both 390 and 1260 pixel viewports exposed 97 editable fields without
horizontal overflow. The gateway journal is new in rc.3. Its production
readback, NVS and response logic ran on a host with simulated flash.
A reboot preserved both settings. A failed commit returned HTTP 503.
See the [journal design](decisions/ADR-20261220-confirmed-changes.md).

| Target | OTA bytes | Slot used | Change from 2.12.1 in bytes | Static RAM bytes |
| --- | ---: | ---: | ---: | ---: |
| C3 | 1691968 | 92.20% | +12144 | 156096 |
| WROOM-32 | 1584000 | 86.32% | +11568 | 92524 |
| S3 | 1552464 | 84.60% | +11536 | 151835 |
| C6 | 1938560 | 49.30% | +12912 | 200766 |
| C5 | 1939680 | 49.33% | +12656 | 188132 |
| C61 | 1894128 | 48.17% | +12656 | 177858 |
| S31 | 1787328 | 45.45% | +11328 | 166910 |

The C5 ESPHome summary skips DRAM because the IDF map uses HP SRAM.
The project report reads HP SRAM directly. Its separate static RAM
regression check compares C3 and WROOM-32 with the older project budget.
Runtime heap and stack headroom on rc.3 still need hardware measurements.

A new Manager container without network, mounts or prior state restored
the 8807-byte encrypted export from rc.1 to all 55118 original bytes.
In an independent three-edit run the fourth revision occupied 13129 bytes
including the first original. Each revision recovered the exact original.
An offline browser test also checked changed JSON and the original as
distinct downloads with both synthetic and private reference inputs.

The installation model exercised 2400 scenarios. When packet loss was
enabled, 96 manual-command scenarios missed at least one lamp. All
loss-free manual-on scenarios reached all three simulated lamps. The
captured cycle comparison remains conditional. Physical behavior under
loss and real timing require separate validation.

## Local check for 3.0.0-rc.4 and Manager 2.0.0-alpha.11

| Target | OTA bytes | Slot used | Static RAM bytes |
| --- | ---: | ---: | ---: |
| C3 | 1694816 | 92.36% | 156096 |
| WROOM-32 | 1586608 | 86.46% | 92524 |
| S3 | 1555136 | 84.75% | 151835 |
| C6 | 1941488 | 49.37% | 200766 |
| C5 | 1942496 | 49.40% | 188132 |
| C61 | 1896928 | 48.24% | 177858 |
| S31 | 1789904 | 45.52% | 166910 |

The static RAM figures match rc.3. WROOM-32 is 32 bytes below the
project regression threshold. The largest compiler-reported
frame for the configuration handler was 944 bytes. Runtime heap and stack
remain unmeasured.

The [profile design](decisions/ADR-20261220-profile-activation.md) keeps
the archive and its comparison targets together. A host test passed
Manager-generated data through the firmware decryption and catalog
checks using simulated NVS. A restart before commit selected the previous
archive. After commit, the two run times were 180 and 120 seconds.
The test rejected a changed UUID, publication group and damaged envelope.
The Manager refused an older gateway and discarded a mismatched product
count. Profile transfer over HTTP and HA Ingress were simulated. The Docker recovery
test reproduced all 55118 original bytes from the rc.1 export.

The physical gateway was still on rc.1. A separate read-only Docker run
verified all 11 tabs, refreshing readings, increasing uptime and rejection
of profile uploads by the proxy. The temporary containers were removed.
Sensor reassignments can be
rehearsed offline. The firmware requires matching installed publications.
No real lamp settings or sender credentials were transferred.

Of 2400 installation simulations, 480 exercised manual switch-on. The
table counts scenarios in which at least one of three lamps never turned
on. Both group mechanisms had the same counts. These deterministic test
cases do not estimate the failure probability of the physical installation.

| Packet loss | Missed scenarios | Total |
| --- | ---: | ---: |
| None | 0 | 96 |
| Replies only, 25% or 50% | 0 | 192 |
| Both directions, 25% | 24 | 96 |
| Both directions, 50% | 72 | 96 |

## Local check for 3.0.0-rc.5 and Manager 2.0.0-alpha.13

| Target | OTA bytes | Slot used | Static RAM bytes |
| --- | ---: | ---: | ---: |
| C3 | 1695584 | 92.40% | 156096 |
| WROOM-32 | 1587488 | 86.51% | 92524 |
| S3 | 1555920 | 84.79% | 151835 |
| C6 | 1942272 | 49.39% | 200766 |
| C5 | 1943264 | 49.42% | 188132 |
| C61 | 1897696 | 48.26% | 177858 |
| S31 | 1790656 | 45.54% | 166910 |

The largest compiler-reported configuration handler frame increased
from 944 to 1088 bytes. See the WROOM-32 hardware measurements below.
The C5 value comes from the IDF HP SRAM map. WROOM-32 retains 32 bytes
of headroom against the static RAM regression threshold.

The [USB pairing workflow](decisions/ADR-20261220-archive-pairing.md)
generated an encrypted NVS bundle for each board. A simulated serial
connection checked the factory images, target MAC and full readback,
then rejected a second write to occupied NVS. A separate host test used
the firmware configuration handlers and PSA Crypto with simulated HTTP
and NVS. It rejected the wrong key, discarded a pending transfer, committed
a new one and returned the exact reference JSON after decryption.
The paired empty board accepts archives only.

The Manager resolved default settings for each lamp, including product
overrides. Simulated writes covered single-use confirmation, stale data,
changed identity or archive, expiry, fresh readback and absent replies.
A live Docker check against rc.1 covered all eleven tabs and read-only
refresh. The proxy rejected profile writes. No physical lamp was changed.

The [manual On change](decisions/ADR-20261220-manual-on.md) reduced
incomplete manual switch-on scenarios from 96 to 24 out of 480 in the
same 2400-case installation model.

| Loss | Earlier incomplete | rc.5 incomplete | Cases |
| --- | ---: | ---: | ---: |
| None | 0 | 0 | 96 |
| Replies only | 0 | 0 | 192 |
| Both directions at 25% | 24 | 0 | 96 |
| Both directions at 50% | 72 | 24 | 96 |

With no loss the slowest simulated switch-on stayed at 1090 ms.
The slowest confirmation increased from 2370 to 3570 ms. Actual radio
delivery remains unverified. Captured-cycle compatibility is conditional.

## Hardware check for 3.0.0-rc.5

The WROOM-32 accepted the local rc.5 build over OTA from rc.1 and
confirmed the new firmware. The operator retained the rc.1 image and
verified the local build digest. The signed distribution path was outside
this test. Both selected addresses and UUIDs matched after startup.
Both devices reported verified composition and availability. All 61 native
ESPHome identifiers matched the baseline.

The editor records and all 8807 encrypted bytes at revision 1 survived
the update unchanged. A fresh Docker Manager reproduced the original
55118 bytes. The gateway reported area and profile format 1, an empty
change journal and unchanged pairing state. No lamp commands were sent.

The read-only Docker Manager 2.0.0-alpha.13 passed all 11 tabs, refresh
and write rejection. After 131 seconds the gateway reported 71064 free
heap bytes, a minimum of 36508 and zero allocation failures. Minimum free
stack was 5052 bytes for the loop and 2084 for HTTP. This short check
does not cover sustained load.

## Gates before switching the gateway

1. Preserve the active gateway state, original backup and separate recovery
   material. Verify restore on an isolated test network.
2. Verify empty collections against populated exports and validate original-app
   import. The seven external reference files have been inspected. The base APK
   fingerprint matches the schema and all 52 vendor properties match the catalog.
3. Validate USB pairing on a blank gateway. Verify local sender identity
   migration and atomic activation of the operating configuration.
4. Test physical power loss and rejection of duplicate sender identities on
   isolated hardware. Host simulations alone do not cover these cases.
5. Verify the encrypted first boot on blank hardware.
   Verify the 61 existing entity identifiers and new capability-based entities.
6. Limit each hardware test to 30 minutes. Test disconnected operation on
   isolated hardware and compare resource consumption with the baseline.
7. Test queued changes, three-way conflict handling and restore in a separate
   test installation. Keep production cloud writes disabled until verified.

## Local check for 3.0.0-rc.6 and Manager 2.0.0-alpha.14

The [cloud removal decision](decisions/ADR-20261220-cloud-removal.md)
describes the remaining local commissioning path. Source and image checks
exclude the account discovery and installation endpoints and Steinel host.
The build used the C5 HP SRAM map because its normal DRAM summary is absent.

| Target | OTA bytes | Slot used | Static RAM bytes |
| --- | ---: | ---: | ---: |
| C3 | 1681872 | 91.65% | 156040 |
| WROOM-32 | 1575280 | 85.85% | 92468 |
| S3 | 1543776 | 84.13% | 151771 |
| C6 | 1928400 | 49.04% | 200710 |
| C5 | 1929504 | 49.07% | 188076 |
| C61 | 1883936 | 47.91% | 177802 |
| S31 | 1778304 | 45.22% | 166854 |

The Manager compared saved archives with the open file and rejected a
foreign network. The simulated flash test reopened the active archive after
each block and interrupted each block commit in turn. The prior archive
remained readable. The USB handover test rejected a stale source, a partial
write and a second local reservation. These checks cover simulated flash.

## WROOM-32 OTA from rc.5 to rc.6

The locally built image was checked against its SHA-256 digest and ESP
image checksum. The operator retained rc.5 as the fallback. The board
confirmed rc.6 and served all 184253 decompressed page bytes matching the
embedded page. The selected lamp UUIDs and addresses, encrypted configuration
and editor records matched before and after the reboot. Both lamps were
available with verified composition. The native API retained all 61 baseline
entity identifiers. A fresh Manager container recovered 55118 original
bytes from 8807 encrypted bytes. The local comparison also matched both
the JSON and the encrypted copy. No lamp commands or cloud changes were
issued during acceptance.

The live read-only Docker Manager passed all eleven tabs, refresh and write
rejection. At 129 seconds the gateway reported 71920 free heap bytes, a
minimum of 52444, and zero allocation failures. Minimum stack reserves were
5052 bytes on the loop task and 2144 on HTTP. This short run did not test
physical power interruption, onboarding or real radio command delivery.

## Local check for 3.0.0-rc.7 and Manager 2.0.0-alpha.15

The original JSON parser is a host-only compatibility fixture. The new
[Manager projection](lpcfg.md#paired-mesh-commissioning-in-300-rc7)
reproduced the reference network and application keys, device keys, UUIDs,
addresses, scene defaults, element capabilities and sensor publications.
The native handlers tested wrong keys, validation, discard, commit and
reopening the committed projection with simulated NVS. Tests interrupted
the preference saves and sync operations and retried with Mesh disabled.

| Target | OTA bytes | Slot used | Static RAM bytes |
| --- | ---: | ---: | ---: |
| C3 | 1669296 | 90.97% | 156000 |
| WROOM-32 | 1562928 | 85.17% | 92428 |
| S3 | 1531392 | 83.45% | 151739 |
| C6 | 1915760 | 48.72% | 200670 |
| C5 | 1916816 | 48.75% | 188044 |
| C61 | 1871296 | 47.59% | 177762 |
| S31 | 1766544 | 44.93% | 166822 |

C5 uses the HP SRAM figure from the IDF map. All images passed the host
and legacy endpoint checks. The largest image occupied 90.97% of its slot.

### Live tests before the rc.7 update

On rc.6, the ESP acknowledged manual lamp output through its Mesh readback
after 2.66 seconds for On and 2.63 seconds for Off, including polling.
The second lamp retained automatic mode. Staging and discarding two profile
targets preserved revision 1. Restoring the encrypted archive created revision
2. The readback and fresh Docker recovery reproduced all 55118 original
bytes. The [temporary Home Assistant check](ha-live-check.md) registered
61 entities with 59 enabled and available.

### Live acceptance after the rc.7 update

The WROOM-32 received one OTA upload. Its HTTP response timed out after
120 seconds. The initial upload log therefore records an unconfirmed
operation. A separate read-only verification confirmed rc.7 with validation
complete, incoming Mesh messages, both selected addresses and UUIDs, all
81 editor pages and the unchanged encrypted revision 2 archive. The rc.6
rollback image and encrypted backups were retained outside Git. The release
tool now runs the same post-update checks after a response timeout without
repeating the POST. A simulated archive mismatch still fails verification.

The served page matched the embedded 184448 bytes. Both profile targets
were staged and discarded on rc.7. Revision 2 stayed byte-identical.
All 61 native entities and registry IDs matched the baseline. All 59 enabled
entities were available in temporary Home Assistant Core. Lamp 0002 initially
reported an unknown output even after refresh. A manual Off command confirmed
the pre-update state in 2.79 seconds. The subsequent Core service calls
confirmed On in 3.26 seconds and Off in 10.28 seconds. These timings include
polling. Lamp 0006 retained automatic mode. Both lamps ended Off with zero
pending commands. Availability alone cannot establish a known output state.

The standalone Manager passed all 11 live read-only views, uptime and
write-rejection checks. After container shutdown the gateway reported
72048 bytes free heap, a 49128-byte minimum, loop and HTTP stack minima
of 5052 and 1936 bytes and zero allocation failures at 257 seconds uptime.
This run did not exercise Supervisor Ingress, a physical power cut, USB
commissioning, migration to a different sender or cloud writes.

### USB acceptance on the spare WROOM-32

A separate 4 MiB ESP32-D0WD-V3 on COM3 booted the same rc.7 application
after a verified USB flash. The original ESP-AT dump was checked against
flash and stored encrypted outside Git. The Manager used a temporary
2.4 GHz Windows hotspot for this test.

The blank paired board reported pairing 1 and bootstrap format 1. The
Manager rejected an occupied address and the board rejected an incorrect
pairing proof. An archive-only commit reproduced all 55118 source bytes.
A USB EN reset during validated staging, before commit, retained revision 1
and cleared the pending state. A subsequent discard also preserved revision 1.
After commit and reset the board reported revision 2, the new sender,
Mesh disabled and all devices unselected. The Manager rejected repeat
allocation in the same data directory. Keep that reservation when moving
the Manager data. The test did not interrupt power during a flash write.

After device selection the spare reported Mesh ready but received zero
Mesh messages during the short observation. Neither lamp was verified
on the spare. The production gateway continued to receive messages.
Radio acceptance on the spare remains open. The final USB write replaced
the test NVS with the original pairing-only image. The flash hash and
rc.7 boot were verified and the temporary network stopped.

### WLAN commissioning and rc.8 on the spare WROOM-32

Both boards were placed together. The original stayed active on rc.7.
The Manager compared the original gateway export with the saved archive,
reserved a fresh address distinct from both previous senders, then verified
the spare's revision 1 against all 55118 original bytes. The paired spare
had no active catalog or editor entries. The encrypted archive and matching
rc.7 image were saved before uploading rc.8 to the spare only.

The OTA restart activated the pending configuration. Firmware validation
completed and the encrypted archive remained byte-identical. The new
restart endpoint rejected the configured board with HTTP 409. Successful
first-setup restart authorization was tested using the production handlers
with simulated NVS and HTTP. The live restart came from OTA.

After selection, both gateways identified the same two device UUIDs and
verified both lamp compositions. Both reported the lamps off, with manual
mode on the first and automatic mode on the second. The spare confirmed
the IV index and received Mesh replies. Software restarts and temporary
WLAN outages occurred while ESPHome discovered additional functions.
No physical power cut or switch of the production HA integration occurred.

The replacement registered 47, then 57, then 60 native entities. All 60
object IDs and keys matched the original baseline. The 61-entity check
timed out. The first lamp's brightness was missing after 11 unanswered
level reads during the last boot. A separate Home Assistant Core instance
registered 60 entries with all 58 enabled entities available. This does
not verify registry continuity across different gateway MAC addresses.

The last comparison found both lamps verified on both controllers and
zero pending commands. The original reported an unknown output for the
first lamp at that point. Both controllers experienced Mesh timeouts.
Keep the original in service pending reliable readback and entity parity.

### USB startup diagnosis on rc.8 and rc.9

After power-up on USB the spare running rc.8 exposed all 61 native entities,
including brightness for the first lamp. The previous missing entity had
been persisted by then. The local Home Assistant Core check registered 61
entries with 59 enabled and available. This is separate from fresh Mesh
responses. At the USB location neither lamp initially replied.

A serial boot trace showed the direct Mesh path initializing Bluedroid
before ESPHome processed its queued BLE enable request. ESPHome then
reported initialization error 259 and marked its BLE component failed.
The Mesh stack could still bind keys, so that message alone does not
explain the earlier WLAN outage.

In rc.9 ESPHome owns Bluetooth initialization. The direct startup path
waits for the active host and gives Wi-Fi up to 12 seconds to connect.
It can start Mesh offline after that deadline. The host regression test
covers delayed readiness, single startup, missing BLE and a wrapping timer.

The complete pre-update flash image matched the chip digest before the
USB write to the active application slot. NVS matched afterward. Three
rc.9 boots showed no duplicate initialization error. Two boots showed
Wi-Fi authentication timeouts before Mesh startup. After repositioning
the board, Wi-Fi connected before Mesh startup. The encrypted archive,
selection, 61 native object IDs and keys, and Home Assistant registry
digest matched the spare's rc.8 baseline.

### Parallel WROOM-32 field check on rc.7 and rc.9

After a power cycle the rc.9 spare rejoined Wi-Fi and confirmed both lamp
compositions and the IV index. Both encrypted archives matched their
respective saved copies. The gateways selected the same two device UUIDs.
All 61 native entities matched the baseline. An isolated Home Assistant
Core instance matched the spare's registry digest with 59 enabled entities
available.

At 18:00 CET the spare reported both lamps off at zero brightness, the
first in manual mode and the second in automatic mode. Each lamp had at
least one successful read in each of the three categories since boot.
The test included two manual state refreshes on the spare. No lamp writes
were issued. During a client-only Wi-Fi interruption, five consecutive
two-second TCP probes failed. The spare reconnected without an uptime
reset and the Mesh receive counter advanced. Archive and selection checks
passed again.

The original stayed reachable over HTTP throughout the ten-minute sample.
It reported Mesh ready even as the receive counter stalled at 2887 and
both lamps became unavailable. In consecutive samples spanning 179.882
seconds, transmit attempts increased without a single new receive. The
timing coincided with the spare joining. This alone does not establish
the cause. Defer production migration pending sustained readback.

The last rc.9 sample at 18:01:11 CET recorded the following successful
reads and misses since boot. The two refresh requests are part of the
observation window, so these numbers do not represent idle traffic.

| Lamp address | On/off (ok/missed) | Brightness (ok/missed) | Mode (ok/missed) |
| --- | --- | --- | --- |
| 2 | 32/34 | 8/7 | 1/5 |
| 6 | 54/8 | 2/4 | 4/1 |

A status refresh on the original at 18:02:25 and removal of power from
the spare occurred within seconds of each other. By 18:02:56 both lamps
were available again on the original with output off and zero brightness.
The first lamp's mode remained unknown at that point. A second refresh
followed at 18:03:45. Neither device received a lamp control command or a
firmware update during this comparison. The close timing prevents isolating
the effect of removing the second sender.

From 18:03:38 through 18:09:38 CET with only the original powered, the
first lamp answered 1 of 13 on/off reads, 0 of 13 brightness reads and
0 of 8 mode reads. The second answered 10 of 34, 4 of 19 and 4 of 8
respectively. This interval included repositioning and manual refreshes.
Poor readback therefore also occurred with the spare off. Compare placement
and reception before attributing the difference to either firmware version.

By 18:11:27 CET both lamps again had known output, brightness and mode
values without a gateway restart. The first eight minutes of the original
gateway's solo log included only one successful mode read in eleven attempts
for lamp 2. A later on/off transition on lamp 6 had no simultaneous brightness
read. Treat the measurements as independent observations. A single complete
snapshot does not establish reliable readback.

At 18:11:38 CET lamp 6 reported on while its last brightness was still
zero. At 18:12:18 a new successful brightness read showed 65535. This
roughly 40-second observation gap measures readback, not physical fade time.

## Final rc.9 acceptance on 2026-12-20

The original WROOM-32 confirmed the guarded rc.9 update. A follow-up read
after a dropped HTTP connection verified the editor, original archive,
selected devices and sender identity. All 61 native keys matched the
baseline. See the [two-controller check](ha-live-check.md).

Before resetting the spare's Mesh configuration, we verified a complete
4 MiB image against flash and tested encrypted backup recovery. The test
kept Wi-Fi and USB pairing. Manager rejected a reserved sender and accepted
a fresh one. Finishing the import triggered a restart. The next boot
reported revision 1 with Mesh disabled and no selected devices. Archive
recovery reproduced all 55,118 source bytes. Restoring the original NVS
returned the entire flash image to its saved digest before restart. Both
controllers then returned their own saved selections and archives.

Weak reception at the installed position is an accepted constraint until
the antenna change. These results cover rc.9 on WROOM-32. The final 3.0.0
artifacts were built locally and have not been installed on either board.
