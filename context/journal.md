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
