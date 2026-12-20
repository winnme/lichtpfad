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

## Storage prototype

The C++ store writes 512-byte blocks in an inactive NVS slot and switches
one selector only after a verifier accepts the stored bytes. Reopen after
an uncertain selector write. Discard invalidates the pending transaction
in RAM. It does not erase encrypted inactive blocks, which consume space
until reused. Capacity is a conservative estimate and writes can still fail.

The host test substitutes an in-memory NVS and compares against the exact
Manager ciphertext. Production authentication, pairing, active Mesh import
and HTTP routes remain pending. The prototype is deliberately disconnected
from the running firmware. This test is not a hardware recovery test.
