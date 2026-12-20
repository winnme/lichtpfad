# ADR-20261220 Confirmed setting changes

## Context

The gateway can operate while the Manager is offline. The Manager needs
evidence of a persistent setting change to compare it with a saved profile.
Sensor traffic and unacknowledged sends provide insufficient evidence.

## Problem

Retain recent confirmations across normal restarts while keeping RAM and
flash costs bounded. Never initiate a lamp or cloud write during collection.

## Criteria

Score each option from 1 to 5. We give offline recovery and bounded resource
use equal weight. Simplicity accounts for the remaining fifth.

## Alternatives

1. **Bounded NVS journal and Manager history**. Persist a rolling window and
   copy observations into SQLite on explicit request or scheduled polling.
2. **Manager history only**. Record successful transactions in the Manager.
   Changes made independently of the Manager disappear.
3. **Unbounded ESP history**. Keep all confirmed changes on the gateway.
   Exhaustion would eventually compete with configuration storage.

## Evaluation

| Criterion | Weight | Bounded | Manager only | Unbounded |
| --- | ---: | ---: | ---: | ---: |
| Offline recovery | 40% | 4 | 1 | 5 |
| Resource bounds | 40% | 5 | 5 | 1 |
| Simplicity | 20% | 3 | 5 | 2 |
| Weighted total | 100% | 4.2 | 3.4 | 2.8 |

## Decision

Use a single NVS blob of at most 512 bytes for 16 events. Retain the
native 24-bit representation of the prior reading and readback. Record
only a matching observation newer than the completed node write.
Scope the history by configured project, network, host, ESP identity and
Mesh UUID. Reject sequence regressions and inconsistent overlapping rows.

## Consequences

The gateway can overwrite old entries before a poll. The Manager reports
the gap. A flash failure prevents further journal reads during that boot.
Each change rewrites one bounded blob. Actual flash wear depends on how
often users edit permanent settings. Archive and journal revisions advance
independently. A journal entry can participate in a verified local
comparison. It never authorizes an automatic write.
