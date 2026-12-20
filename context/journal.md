# Journal

## Keep sixteen confirmed changes on the gateway

**Id:** 6227f983-6c60-4534-b244-ca65141d3735
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Source:** docs/decisions/ADR-20261220-confirmed-changes.md
**Revisit when:** poll intervals or persistent write frequency increase

Manager can be offline during edits. A Manager-only log would miss those
changes, while an unlimited log would exhaust gateway storage. One 512-byte
NVS blob bounds storage. A matching readback after the write provides
evidence that a send alone cannot supply. Manager reports overwritten
events as gaps. History never authorizes automatic writes.

## Distinguish a submitted edit from a verified result

**Id:** 1e84d766-acff-43d2-8d42-17529aac87c8
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Source:** lichtpfad_manager/src/editorCheck.ts and tests/readings.mjs
**Revisit when:** the gateway returns durable editor job identifiers

An idle queue can follow success or failure. Compare stored schedules
in their wire units and require a matching result from every selected
light for a mode change. Poll with reads only. A timeout is inconclusive,
and replaying the command could duplicate a real change.
