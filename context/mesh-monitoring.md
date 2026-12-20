# Mesh monitoring

## Verify readback independently of gateway readiness

**Id:** af23649a-6053-4892-a70f-9b2940561f98
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Source:** docs/lpcfg-migration.md, parallel WROOM-32 field check on 2026-12-20
**Revisit when:** the gateway exposes per-lamp response freshness directly

Require new read responses for each selected lamp before accepting a
replacement gateway. Track consecutive transmit intervals with no new
receives separately from HTTP availability. Exclude missing samples and
idle periods because they provide no evidence of unanswered transmissions.

**Reason:** the original gateway remained reachable with Mesh ready while
both lamp states expired. The spare also retained all native entity IDs
across a reboot before fresh brightness and mode responses arrived. A
registry match alone would have passed both checks prematurely.

## Bound field tests on the installed ESP32

**Id:** 5f78d1eb-4408-456d-bccd-96a7a97c67ea
**Type:** constraint
**Status:** active
**Evidence:** confirmed
**Source:** Maintainer guidance, 2026-12-20
**Revisit when:** hardware with an external antenna is installed

Accept the current placement and weak reception as site constraints.
Defer antenna and placement work until the planned hardware change.
Continue testing startup, recovery, state expiry and data integrity.
Keep missing responses visible as unknown values. Limit individual
monitoring runs to 30 minutes unless the maintainer changes that limit.

## Keep vendor status decoding separate from write support

**Id:** 8c7a3e52-8421-4234-96bd-81c730aba09f
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Source:** docs/mesh-matrix.md, Connect 4.2.3-101 comparison
**Revisit when:** a controlled device test verifies the round trip

The neighbour brightness profile scales values to 16 bits, while the
registered status decoder for property 0x0007 checks one byte. Reversing
that decoder to construct a write could select the wrong brightness.
Keep the value diagnostic and preserve an empty status as missing.

## Retain composition and verify model bindings independently

**Id:** 4cbd2765-7c35-4000-bc9c-1ec509ec65ce
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Revisit when:** imported catalogs carry independently verified bindings for every model

The group scan previously marked the device identity as verified while
discarding the model list needed by property reads. Keep the validated
page from either discovery path. A repeated identical page retains
binding evidence. A changed page replaces it. A full scan clears prior
positive results before any request, so even an identity timeout cannot
present an old success as a new confirmation. Keep explicit denials
until contradicted and preserve replies when resuming the same scan. Retry a failed page
allocation after one minute to avoid the six-hour identity interval.

Legacy imports can lack LC Setup and vendor capability flags. A model
listed in composition can still lack the active AppKey. Query the model
AppKey list during group scans and match source, element, company,
model and key index. A confirmed match permits reads on older imports.
A confirmed absence blocks reads and writes. LC writes still require
matching import evidence. Expose live and imported evidence separately
so consumers can distinguish unknown status from a negative reply.
