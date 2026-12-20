# Archives

## Preserve the vendor backup separately from runtime data

**Id:** 272c2b9f-757b-4082-b564-c7abc910858d
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Source:** docs/decisions/ADR-20261220-lpcfg.md
**Revisit when:** the vendor format or ESP storage budget changes

Manager retains the compressed original in an encrypted archive and
projects only the operational data the gateway needs. Keeping just the
projection would discard unknown extensions needed for recovery. Parsing
the full backup on every ESP costs scarce memory. Recovery therefore
depends on keeping the archive password separately.

## Bind local recovery to the original network

**Id:** 86249256-3ce0-449a-a4f7-e784f5fdbd6f
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Source:** lichtpfad_manager/administration.py and tests/test_administration.py
**Revisit when:** the gateway can safely recover sender state online

Renaming a gateway must preserve its inventory and backup history. Use the
original network key for lookup and authenticated encryption, then verify
device and network identity before replacing local settings. Keep the
archive and editor separate from sender state because replaying an old
sender counter could invalidate subsequent Mesh traffic. The local key
lives in add-on data, so a complete HA backup also needs protection.

## Make snapshots portable without transferring sender authority

**Id:** 7d239dcb-39b2-44b8-830b-636a336d94af
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Source:** lichtpfad_manager/recovery.py, gateway_config.py and tests/test_steinel.py
**Revisit when:** the controller exposes an authoritative cross-controller sender registry

Loss of the add-on data also loses its snapshot key. Wrapping a verified
snapshot with the archive passphrase makes a separately saved copy usable
on another installation. Check the original export after migration because
resealing on a replacement changes the ciphertext and revision. Leave editor
replay separate because the recorded node slots can belong to other devices.

## Reserve a replacement credential before submitting rotation

**Id:** 7925f08a-059e-497d-b364-1cf3123812b6
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Revisit when:** the gateway provides transactional credential recovery

A reboot can interrupt a successful response. Persist the new credential
before the first write and verify it after reconnecting to the pinned
certificate. Repeating the change blindly could lock out the operator.

## Rehearse portable migration using the real sender projection

**Id:** 52c4af7a-077b-49ef-a3fd-99f2f1920cee
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Revisit when:** the controller can prove sender allocation across installations

Checking the outer archive alone misses address overlap and model errors.
Build the same LPM1 bytes as staging without reserving or sending them.
Check local reservation files again at staging and reserve only on commit.

## Require evidence before transferring settings or firmware

**Id:** 5fde65b3-8b97-4407-92fe-98b9d4a018ad
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Revisit when:** physical bootloader recovery and device replacement are validated

Matching model names can hide missing bindings on both devices. Require
a shared LC binding before copying an individual lighting profile. Exercise
every data object in the virtual receiver after losing uncommitted bytes.
That replay policy still needs independent validation on physical lamps.

## Keep missing binding replies distinct from negative replies

**Id:** 2076ffef-038a-4a5b-a6b6-201cbd2d5c17
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Revisit when:** the gateway exposes per-model read retries

A new scan clears prior positive evidence. An explicit retry resumes
the recent scan and skips known answers, including denials. Tie each
request to the revision the operator checked. A lost acknowledgement
does not justify sending another request without fresh operator intent.

## Keep gateway slots independent of delegated access

**Id:** 9e0caab3-b9a8-457b-b8a8-349d2951e3ba
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Source:** lichtpfad_manager/tests/test_discovery.py
**Revisit when:** Home Assistant supplies an atomic discovery snapshot

Zeroconf events can arrive while a subscription changes. Ignoring a late
addition makes an existing slot appear offline. Ignoring a removal can
select a stale address. Apply both until the matching acknowledgement.
A stored slot justifies one fresh lookup for a missing announcement.
It never justifies retaining a prior credential or retrying a denial.

## Compare Connect profile exports within the browser

**Id:** 5c88c0ad-81bd-4da6-a662-536180e40ab3
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Source:** lichtpfad_manager/tests/manufacturerComparison.mjs
**Revisit when:** Connect changes its assignment format or introduces stable replacement mappings

The existing Cloud download already supplies a JSON file in the browser.
Compare it there with a local reference because both exports contain Mesh
credentials. Keep only the selected numeric and boolean results for display.
Match the network, profile, scene, address and device or group identities
before comparing. Replacing a lamp can preserve its address while changing
its identity. Equal export values alone cannot verify a device readback or
establish a reversible vendor encoding.
