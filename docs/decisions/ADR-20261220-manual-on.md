# ADR-20261220 – Bounded repetitions for manual switch-on

## Context

The gateway sends unacknowledged writes followed by independent reads.
A lost downlink can leave an individual lamp off even when the SDK accepts
the command. A missing reply alone does not establish a lost write.

## Problem

Increase delivery within the same transaction without reapplying an old
intent, restarting a transition or starving the polling queue.

## Criteria and alternatives

We compared one, two and three repetitions after the initial switch-on.
The exploratory model used 100 deterministic seeds per loss rate with
three lamps, zero fade and no diagnostics. Counts give scenarios with at
least one missing lamp. They describe the simulation only.

| Loss | One repeat | Two repeats | Three repeats |
| --- | ---: | ---: | ---: |
| 0% | 0 | 0 | 0 |
| 25% | 16 | 5 | 1 |
| 50% | 70 | 43 | 23 |

| Criterion | Weight | One repeat | Two repeats | Three repeats |
| --- | ---: | ---: | ---: | ---: |
| Delivery under loss | 60% | 1 | 3 | 5 |
| Low airtime | 20% | 5 | 4 | 3 |
| Short confirmation latency | 20% | 5 | 4 | 3 |
| Weighted score out of 5 | 100% | 2.6 | 3.4 | 4.2 |

## Decision

Allow up to three repetitions for manual On. Use the same transaction ID.
Only queue the extra copies while fewer than four entries are waiting
and the intent is younger than four seconds. Check the pending value
again at dispatch and reject an extra copy after five seconds. Fresh
commands take priority. Superseding output commands remove pending copies.
Off, level, mode, LC settings and group writes retain their prior budgets.

## Consequences

The [full installation simulation](../lpcfg-migration.md) exercises
diagnostics, fades and two group mechanisms. More airtime can delay
the first verification read. An accepted write cannot confirm output
without a device reading. A physical radio test remains outstanding.
