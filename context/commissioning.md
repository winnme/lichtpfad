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
