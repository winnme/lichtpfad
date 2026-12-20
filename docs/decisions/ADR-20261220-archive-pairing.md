# ADR-20261220 – Pair archive access during blank-board setup

## Context

The previous archive proof depends on an installed Mesh application key.
An empty ESP has no such key. A portable backup must never start another
sender with the same sequence and replay state.

## Problem

The Manager needs an independent device credential before commissioning.
The existing web service uses local HTTP and can still use factory access.

## Criteria and alternatives

1. Provision a random per-device secret offline via USB (selected).
2. Keep the existing application-key derivation for all devices.
3. Enroll over the existing administrative web interface.

Scores range from 1 to 5. Higher scores indicate a better fit.

| Criterion | Weight | USB | Application key | Web |
| --- | ---: | ---: | ---: | ---: |
| Works before commissioning | 35% | 5 | 1 | 5 |
| Protects initial secret in transit | 35% | 5 | 5 | 1 |
| Independent device identity | 20% | 5 | 2 | 4 |
| Setup convenience | 10% | 2 | 5 | 5 |
| Weighted score | 100% | 4.7 | 3.0 | 3.4 |

## Decision

Use the existing ESP-IDF partition generator and guarded USB snapshot
workflow. Only the commissioning workstation handles the initial secret.
The board checks the Wi-Fi station MAC and network before using it. The
Manager checks the same identities before authorizing an archive change.

## Consequences

The USB operation requires a trusted host, exact firmware and blank NVS.
No partition changes are required. The credential needs separate custody.
A device-bound NVS backup cannot be handed to another board through the
snapshot tool. An existing unpaired installation keeps its previous path.
Archive authentication does not confer Mesh sender identity.
