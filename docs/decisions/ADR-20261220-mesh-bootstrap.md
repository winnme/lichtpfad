# ADR-20261220 – Commission a paired gateway from Lichtpfad Manager

## Context

The Manager can reconstruct the original backup, while firmware rc.6
still needs the original JSON for device selection. A blank controller
has no trusted network key and no history of used sender addresses.

## Problem

The gateway needs a device catalog and network credentials on first boot
without duplicating a sender or accidentally enabling a lamp.

## Criteria and alternatives

1. Seal a device-specific projection beside the portable archive (chosen).
2. Restore the entire raw NVS partition over HTTP.
3. Keep the vendor JSON parser on every gateway.

Scores range from 1 to 5. Higher scores indicate a better fit.

| Criterion | Weight | Projection | Raw partition | JSON |
| --- | ---: | ---: | ---: | ---: |
| Sender isolation | 40% | 5 | 1 | 3 |
| Portability across boards | 25% | 5 | 1 | 5 |
| Confidentiality in transit | 20% | 5 | 3 | 1 |
| Simple first setup | 15% | 2 | 3 | 4 |
| Weighted score | 100% | 4.55 | 1.7 | 3.25 |

## Decision

Require a USB-paired, unconfigured board and an explicitly reserved
address. Reuse the encrypted projection transport and the existing archive
slot selector. Validate on staging and again at boot. Persist the disabled
configuration under the import guard before allowing manual selection.
Record each attempted sender activation durably in the Manager.

## Consequences

The Manager can only detect collisions visible in its local reservations
and the supplied backup. Operators need to account for other controllers.
A new sender starts without prior sequence or replay state. The original
controller identity requires the offline snapshot workflow. An installed
gateway retains its sender, selections and keys through an OTA update.
