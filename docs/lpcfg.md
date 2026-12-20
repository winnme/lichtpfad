# LPCF 1 portable backup, schemas 1 and 2

Draft for Manager 2.0.0-alpha.1. All integers are unsigned little endian.
Limit input and output to 4 MiB each. Preserve the recovery passphrase
separately. This portable file has no provisioned gateway identity.

The authenticated header is the concatenation of ASCII LPCF, u16 version 1,
u16 schema, 16 UUID bytes in canonical display order, u64 revision starting
at 1, 16 random salt bytes and 12 random nonce bytes. The entire header is
AAD. Append AES-256-GCM ciphertext and the 16-byte tag. Derive 32 bytes
with scrypt (N=131072, r=8, p=1) from 12–512 UTF-8 bytes without normalization.
Generate fresh salt and nonce on each export. Authenticate before parsing.

## Records

Each TLV starts with u16 field number and u32 byte count. Preserve optional
tags 32768–65535 including duplicates. Reject unknown mandatory tags.
Operating records follow source order within each type. Verify against the
projection of the archived original before returning it.

1. Network name as UTF-8
2. Area (id, name)
3. Zone (id, area id, group)
4. Product (address, name, group, zone id, firmware)
5. Group functions (group, default scene, leader element, switch, dim,
   control, scene, motion, lux)
6. Profile (id, name, scene, addresses, mode, main, seconds, base,
   base seconds, lux, constant)
7. Sensor (kind, node, element, enabled)
8. Scene (number, name, members)
9. Technical group addresses
10. Network key (u16 index, 16 bytes)
11. Application key (u16 index, u16 network index, 16 bytes)
12. Product key (u16 address, 16 bytes)
13. Model (u16 node, u16 element, u32 model, u16 binding count,
    bound u16 indices, remaining u16 subscriptions)
14. One gzip stream with the original UTF-8 JSON

Schema 2 adds the following records after type 8 and before type 9.
The manager emits schema 2 and can still recover schema 1 backups.

- Tag 15 Directed neighbor (source group, target group)
- Tag 16 Reaction (profile id, level, backlight)
- Tag 17 Window (profile id, kind, enabled, start, end)
- Tag 18 Temporary scene (node, scene id, profile id, start, end, first scheduler
  index, last scheduler index)
- Tag 19 Sequence (address, action, profile id, weekdays, start, end, first
  scheduler index, last scheduler index)
- Tag 20 Subscene (address, DALI channel, levels 1 through 5, base light after)

Records 2–8 and 15–20 contain TLVs numbered consecutively from 1 as listed.
Omit nulls without renumbering. Names, ids, firmware, mode and kind are
UTF-8. Address lists including function targets are packed u16 arrays.
Window and temporary scene times, actions and weekdays are UTF-8.
Sequence times are u32 in source units. Other scalars use u32 including
boolean 0 or 1. No scheduling or Mesh writes occur on file import.
Local overrides have no operational encoding in this draft.

Run the synthetic reference and corruption tests with
`make manager-check`. Set `LICHTPFAD_REFERENCE` to an absolute private
backup path for the additional offline round trip. Set LICHTPFAD_SOURCES
to the private source directory for the optional APK, vendor catalog,
terminology and schema checks. Keep both inputs outside the repository.

## Storage on a provisioned gateway

The C++ store writes 512-byte blocks in an inactive NVS slot and switches
one selector only after a verifier accepts the stored bytes. Reopen after
an uncertain selector write. Discard invalidates the pending transaction
in RAM. It does not erase encrypted inactive blocks, which consume space
until reused. Capacity is a conservative estimate and writes can still fail.

The host test substitutes an in-memory NVS and compares against the exact
Manager ciphertext. The host test does not replace a hardware recovery test.

### Gateway API in 3.0.0-rc.1

All routes below are relative to /api/v2/config/ and require Digest
authentication. The only active change is which archive is available.
Use a trusted LAN and change the default administrator password.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | status | Revision, capacity, phase and received bytes |
| GET | info | As above plus a fresh challenge when idle |
| POST | import | Stage an application/octet-stream body |
| POST | validate | Read staged blocks back and check header and digest |
| POST | commit | Select a verified archive |
| POST | discard | Drop the pending operation |
| GET | export | Download the selected encrypted file |
| GET | changes | Report journal capability and archive revision |

Phases 0 through 4 mean idle, receiving, complete, validated and error.
A challenge lasts five minutes. Requesting info again while idle replaces
the challenge. The Manager confirmation token expires after 270 seconds.
A new file must have the current network UUID and a higher revision.

The pairing context is ASCII LPCF-pair-v1/{device}/{network}. Use lowercase
hex without separators for the six MAC bytes and the sixteen UUID bytes.
Derive a device key with HMAC-SHA256 using the active application key and
this context. Send the lowercase SHA-256 digest of the complete file in
X-LP-SHA256 on import. X-LP-Proof is lowercase HMAC-SHA256 under the device
key over ASCII {action}/{challenge}/{digest}, using import, commit or discard
as the action. The manager authenticates the AES-GCM envelope separately.
The ESP never receives the recovery passphrase. See the
[decision record](decisions/ADR-20261220-gateway-archive.md) for limitations.

## Read-only area transfer (LPA1)

Manager 2.0.0-alpha.2 and firmware 3.0.0-rc.2 add a separate operation for
gateways advertising `areaFormat: 1`. The portable file remains unchanged.
The Manager requests info, downloads the active archive and checks its
authentication, network UUID and revision. It presents a preview valid for
270 seconds. Explicit confirmation sends a binary POST to
`/api/v2/config/areas` using the existing administrator authentication.

Derive the AES-256-GCM key using HMAC-SHA256 with the selected application
key over ASCII `LPA1/{device}/{network}/{digest}`. The digest is SHA-256 of
the exact active archive. Use lowercase hexadecimal without separators.
Transmit the 16 raw challenge bytes as authenticated additional data,
followed by a fresh random 12-byte nonce, ciphertext and 16-byte tag.
The ESP checks the current challenge at upload. On startup it verifies the
saved envelope against the local device, network, active archive and catalog.
No recovery password or sender state is transmitted.

The plaintext starts with ASCII LPA1 and a u8 area count from 1 to 16.
Each area contains the following fields in order.

| Type | Meaning |
| --- | --- |
| u16 × 3 | Zone, motion and illuminance publication groups |
| u8 × 2 | Name byte length and product count |
| UTF-8 | Name, 1 to 32 bytes |
| 20 bytes each | u16 primary address, UUID bytes, lux and motion u8 offsets |

A missing publication group is zero. A missing sensor offset is 255.
Each product can occur once and must be selected. Offsets must point to a
Sensor Server with the matching publication group. There can be at most one
lux reference per zone. The implementation accepts one zone per area and
up to 16 products overall. Maximum plaintext size is 965 bytes.

The ESP writes a single sealed NVS blob and reads it back before confirming.
A new plan becomes effective at the next startup. Replacing the archive
invalidates the saved plan for the next startup, even if the new archive
contains the same JSON. An invalid plan prevents area registration. The
existing devices, command routes and sender identity remain unchanged.

### Confirmed node changes in 3.0.0-rc.3

GET `/api/v2/config/changes` adds `journalSupported`, `sequence` and
`changes`. Sequence numbers start at one and belong to the gateway and
Mesh network. They are independent of archive revisions. One NVS blob
retains the last 16 events in chronological order across restarts. A
different network starts a new stream on its first write. A storage error
makes the endpoint return 503 for the rest of the boot. A power cut before
the NVS commit can lose the latest observation.

Events identify the product address and UUID, field, previous observation
and confirmed value. Thresholds use centilux and run times milliseconds.
The previous value 16777215 means unknown. Only node control fields 3
and 4 qualify after a matching, newer readback within the confirmation
window. Switches, temporary overrides, sensor readings, raw property jobs
and group commands without node control readback are outside this journal.

The Manager stores each event once, exposes gaps and refuses conflicting
overlaps. A selected event can enter the three-way comparison after
checking device and network origin. The existing profile, UUID, freshness
and prior-value checks still apply. The journal cannot be used directly
for the unverified JSON export.

### Original in edited archives

Manager 2.0.0-alpha.9 adds an optional record 0x8101 with prefix
`LPO1` and a single gzip payload containing the exact initial JSON bytes.
Record 14 continues to represent the current configuration. The editor
copies the initial source once and preserves the extension on every later
revision. For original recovery it rejects duplicate matching records,
expanded data above 4 MiB and inconsistent network UUIDs. Other optional
records retain their order and content. Older readers see the current
configuration and should preserve the optional record on export.

### Area profiles in 3.0.0-rc.4

When info advertises `profileFormat` 1, the Manager can post an encrypted
LPA2 message to the areas endpoint after validating the pending archive.
Use the LPA1 envelope, challenge and key derivation with the **pending**
archive digest. The plaintext limit is 1688 bytes. Integers are little-endian.

1. ASCII LPA2, u16 length and that many bytes of LPA1.
2. ASCII LPR1, network UUID and revision copied from archive bytes 8 to 31,
   then a u8 product count from 1 to 16.
3. Exactly one 43-byte row for each mapped product in the following layout.

| Type | Meaning |
| --- | --- |
| 16 bytes | Product UUID |
| u16 × 6 | Primary address, zone, default scene, source address, lux leader element, motion element |
| u8 × 4 | Semi-automatic flag, main and base percentages, constant-light flag |
| u16 × 2 | Run time and base time in seconds |
| u32 | Twilight threshold in lux |
| u8 × 3 | Element count, lux and motion bit masks relative to the primary address |

A zero leader or motion address means absent. The Manager resolves the
product profile first, then the zone profile for the same scene. Ambiguous
or incomplete results prevent staging. The gateway checks the archive
header, installed identities, sensor elements, membership and publications.
It reads back the sealed mapping in the inactive slot before acknowledging
the pending revision and profile count. On mismatch the Manager requests
discard. Explicit commit switches the archive slot. A reboot before commit
still selects the previous slot.

At startup the gateway verifies the selected mapping against the archive
and catalog. It also accepts a matching legacy LPA1 entry. Saving sensors
alone replaces that slot's profile mapping. Only threshold and run time
contribute to the area comparison. The gateway never sends the projected
settings to lamps or changes its sender identity through this endpoint.

### USB archive pairing in 3.0.0-rc.5

A new board can accept encrypted archives before Mesh commissioning. Its
NVS namespace `lpcfg_v1` contains one binary `pair_v1` value of 42 bytes.
The installation tool uses a validated factory build and ESP-IDF's NVS
generator to create this record.

| Offset | Size | Meaning |
| ---: | ---: | --- |
| 0 | 4 | ASCII LPP1 |
| 4 | 6 | Wi-Fi station MAC in display order |
| 10 | 16 | Mesh UUID from the authenticated LPCFG header |
| 26 | 16 | Independent random key |

The Manager receives the entire record as 84 hex digits in the gateway's
`archive_pairing` password option. The device advertises `pairing` 1. Both
ends use the record key in place of the application key for archive proofs
and area encryption. The existing message formats remain unchanged. The
Manager refuses an explicit pairing with a legacy device, a missing key on
a paired device and mismatched device or network identifiers. A malformed
record or read failure blocks access. Only an absent record on a configured
gateway permits the original application-key path.

On rc.5 and rc.6 an unconfigured paired ESP reports `archiveOnly` true. Import, validation,
discard, commit, status and export work without a device catalog. The
gateway rejects area and journal operations in this state. No network
keys are extracted from LPCFG. No sender, address allocation, sequence,
IV index or replay data is restored. The previous Mesh commissioning path
remains necessary for actual control. A configured board must match the
record's network UUID.

The offline USB bundle uses the existing snapshot encryption and payload
layout with a distinct authenticated magic value `LPPNVS01`. Its passphrase
is the exact lowercase pairing value. The bundle contains the target MAC,
firmware digest and a fresh NVS image. An ordinary snapshot cannot be used
as a pairing bundle. Keep the two generated files private and separate.
The generated NVS record resides in plaintext on the ESP. Physical access
to flash can expose the key. Treat the Manager's options backup as secret.
The separate LPCFG recovery password is still required to recover JSON.

### Paired Mesh commissioning in 3.0.0-rc.7

On a blank USB-paired board, status advertises `bootstrapFormat: 1`.
The Manager accepts an explicitly reserved, unused unicast address.
The `stage-mesh` request to the Manager prefixes the file with the two
little-endian sender bytes after the passphrase. The Manager parses the
network and chooses the usable AppKey covering the most control functions
with preference for the most controllable nodes and then the lower index.
It rejects excluded nodes, overlapping addresses, key refresh and a sender
outside the first provisioner's ranges.

The Manager stages the encrypted portable archive first. It sends LPM1
through the existing AES-GCM projection transport to the areas endpoint
after validation. The sealed projection binds the challenge, device,
network and exact archive digest. The maximum projection plaintext is
2304 bytes. The fixed-width LPM1 layout uses little-endian integers.

| Field | Bytes |
| --- | ---: |
| ASCII LPM1 | 4 |
| NetKey index, AppKey index, new sender | 6 |
| Initial IV index | 4 |
| NetKey and AppKey | 32 |
| UTF-8 network name with zero padding | 48 |
| 64 reserved scene numbers | 128 |
| Node count from 1 to 16 | 1 |
| Each node | 121 |

Each node contains four 16-bit integers for unicast address, company,
product and preferred scene. One element-count byte precedes the 16-byte
UUID, 16-byte device key, 48-byte padded name and eight pairs of 16-bit
capability flags and sensor publication group. Unused elements are zero.
The Manager uses an explicit IV index when available, otherwise the
highest exclusion-list IV index or zero. The initial value is unconfirmed.

Only explicit commit selects the pending slot. A reboot authenticates
the selected projection before writing preferences. Interrupted writes
leave the guard set for a retry. A cleared configuration retains its
guard record to prevent automatic reactivation. The gateway starts with
Mesh disabled and all products unselected. The Manager keeps a local
reservation even when commit acknowledgement is lost. No old sender
sequence or replay records are imported.

See the [commissioning decision](decisions/ADR-20261220-mesh-bootstrap.md).

### First setup restart in 3.0.0-rc.8

A blank paired gateway advertises `setupRestart: true` alongside
`bootstrapFormat: 1`. After a successful Mesh setup commit the Manager
checks the revision and the full exported archive digest. Only then does
it POST an empty body to `/api/v2/config/restart` with the original
transaction proof calculated for the separate verb `restart`.

The endpoint requires gateway authentication and a committed setup on a
still unconfigured board. It returns HTTP 200 with `{"restarting":true}`
and schedules one restart after two seconds. A new challenge, the original
five-minute deadline or using the proof ends the window. A discarded setup,
an archive-only transfer and an already configured gateway cannot authorize
a restart. On a missing acknowledgement, retain the sender reservation
and verify the boot state before taking further action.
