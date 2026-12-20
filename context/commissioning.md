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
