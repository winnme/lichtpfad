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
