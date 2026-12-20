# ADR-20261220 – Activate area targets with a verified archive

## Context

An installed gateway already has a catalog, local sender identity and
two archive slots. An area mapping depends on the exact archive digest.
Operators want to compare live observations with the selected revision.

## Problem

A separate area update after commit leaves a window where restarting the
gateway loses the mapping. Replacing the device catalog could redirect
commands or duplicate sender state.

## Criteria and alternatives

1. Store a sealed projection per archive slot and reuse its selector (chosen).
2. Commit the archive and upload the projection independently.
3. Replace the whole operating configuration during archive import.

Scores range from 1 to 5. Higher scores indicate a better fit.

| Criterion | Weight | Per slot | Independent | Full replacement |
| --- | ---: | ---: | ---: | ---: |
| Consistency through restart | 40% | 5 | 2 | 4 |
| Preservation of sender state | 40% | 5 | 5 | 1 |
| Low storage cost | 20% | 3 | 5 | 2 |
| Weighted score | 100% | 4.6 | 3.8 | 2.4 |

## Decision

Reuse the existing selector because it already defines when a revision
becomes active. The Manager resolves profiles and authenticates a bounded
projection. The gateway checks it against its installed catalog and reads
the stored bytes back before the Manager offers commit.

## Consequences

Each slot can use up to 1732 additional payload bytes plus NVS overhead.
Archive-only transfers remain available. On a restart, mismatched data
cannot create an area from a different revision. The comparison exposes
observed threshold and run time differences. Physical commissioning,
sender migration and changing lamp settings remain separate operations.
