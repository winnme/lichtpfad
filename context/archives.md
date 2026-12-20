# Archives

## Preserve the vendor backup separately from runtime data

**Id:** 272c2b9f-757b-4082-b564-c7abc910858d
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Source:** docs/decisions/ADR-20261220-lpcfg.md
**Revisit when:** the vendor format or ESP storage budget changes

Manager retains the compressed original in an encrypted archive and
projects only the operational data the gateway needs. Keeping just the
projection would discard unknown extensions needed for recovery. Parsing
the full backup on every ESP costs scarce memory. Recovery therefore
depends on keeping the archive password separately.
