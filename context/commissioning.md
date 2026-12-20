# Commissioning

## Reserve a fresh sender before activating a blank gateway

**Id:** 7d93bc84-4f88-430a-b42e-43594fdd9bdd
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Source:** docs/decisions/ADR-20261220-mesh-bootstrap.md
**Revisit when:** controllers share a complete address registry

A blank gateway has no sender history. Restoring raw NVS could duplicate
another controller's identity. Manager seals a projection for a USB-paired
board and records attempted activations. The gateway starts with devices
disabled to avoid unintended switching. Reservations only cover controllers
visible to Manager or the backup. Recovering the original identity requires
the offline snapshot workflow.

## Keep separate Home Assistant baselines per controller

**Id:** 99fe5d33-1642-4d1f-8aae-c2ced1ab949f
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Source:** docs/ha-live-check.md, isolated registry comparison on 2026-12-20
**Revisit when:** Home Assistant changes ESPHome entity identity handling

Compare registry digests across firmware updates on the same board.
A replacement needs a separate baseline and a review of automation
references. Reusing the original digest would flag a hardware identity
change as a firmware regression. All 61 native keys matched on the test
pair, yet substituting the spare MAC changed all 61 computed unique IDs.

## Keep Home Assistant pairing separate from Manager access

**Id:** ead2ebc0-95f4-4896-89f3-714e70e5b1c6
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Source:** approved 3.1.0 plan and docs/decisions/ADR-20261220-ha-access.md
**Revisit when:** ESPHome changes its provisioning or action response semantics

HA owns the native key. A shared default would give every installation
the same authority. A short pairing window limits first-controller access
without requiring HA for local operation. Manager gets a separate revocable
credential over the paired connection. Reading HA secrets or reusing the
web password would prevent independent revocation. A revoked grant must
stay disabled during automatic rediscovery.

## Require provisioner evidence for imported device changes

**Id:** d19fd7f6-c707-461d-bbb9-395c3e2d57fb
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Source:** esphome/components/steinel_mesh/steinel_commission.cpp and lichtpfad_manager/roster.py
**Revisit when:** imported networks expose coordinated allocation and removal proofs

Only local commissioning persists an allocation cursor. Inventing one from
an imported node list can reuse a reserved or retired address. Accept
changes from a fresh full export and compare identity and element ranges.
Carry individual settings across compatible replacements, leaving the
incoming device keys and model bindings intact.

## Keep private HTTPS provisioning separate from public artifacts

**Id:** d82b80e3-be88-4798-8e81-cb8054e0295e
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Revisit when:** hardware provisioning can issue a key without embedding it

A shared firmware image would expose a shared TLS key. Generate one
private USB build per reserved IP. Pin the public certificate and check
the HA binding when available. Keep administrative logs bounded and
exclude bodies, URLs and query values because they can contain credentials.

## Keep lamp targets independent of the last successful sample

**Id:** 23cfbe56-7da4-445d-99ca-18ac5cedb84b
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Revisit when:** neighbour brightness has a verified encoding and readback

Repeated reads must preserve the baseline. Bind targets to the hardware,
element and model so replacements cannot inherit a write. Vendor status
and profile widths disagree, so preserve raw bytes and limit restoration
to validated LC properties after a new preview.

## Authenticate recovery media before choosing a restore procedure

**Id:** 874e0665-c267-4f05-b069-ad3fd16bb4ea
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Revisit when:** recovery media use a single restore policy

Pairing media and full NVS have the same size. Authenticate the envelope
before classifying either, and check handover evidence offline. A successful
Manager envelope check alone cannot prove the nested LPCFG password.

## Limit the first beta to existing networks

**Id:** e086d96f-6872-4414-9860-74872360179f
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Revisit when:** a separate lamp is available for destructive acceptance

Simulator results do not prove physical recovery from reset or interrupted
firmware transfer. Keep lab commissioning and reset unavailable on the
installed add-on, including direct API calls. Keep offline comparison
available without requiring a second lamp.

## Distinguish imported model bindings from live device evidence

**Id:** cab62307-da52-4ae7-96f2-945eab21e15e
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Revisit when:** legacy catalogs can be upgraded without replacing sender state

The original export retains AppKey indices for models that older catalogs
omit. A confirmed live binding permits a diagnostic read. An explicit
negative overrides stale catalog data. Keep writes gated by the imported
model, matching UUID and a fresh observation. Preserve directed neighbour
edges in offline copies and keep unknown manufacturer values as raw bytes.

## Stop an approved LC restoration on the first uncertain result

**Id:** b212856e-2eee-4e45-8636-e25047b72e85
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Revisit when:** the gateway supports atomic multi-property writes

Long-running synchronous restores can lose the connection after a successful
write. Issue one short-lived token at a time and require fresh proof for
every field. Never repeat an unconfirmed action. Preserve each completed
field so a later device read can reconcile a partial restore.

## Keep manufacturer write rehearsals outside the real gateway API

**Id:** 5fa56a80-dc3d-4caa-90be-64ad7c1986d3
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Source:** lichtpfad_manager/tests/test_vendor_simulation.py
**Revisit when:** an isolated compatible lamp has passed write and restore checks

An app encoder can establish the packet layout. It cannot establish that
a given lamp accepts a write or safely returns to its old state. Use an
in-memory model with a synthetic baseline and no gateway address. Bind a
single-use confirmation to that model and the Ingress user. Keep missing
readbacks unconfirmed. A restore needs a fresh matching read and its own
approval so stale values cannot overwrite a later change.
