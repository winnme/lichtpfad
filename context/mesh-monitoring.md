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

A read-only field check returned two zero bytes for property 0x0007.
The exported profile contained a positive percentage and no active
neighbour relationships. This observation leaves the meaning of the
stored percentage and the encoding for a write unverified.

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

## Sample the job clock after acquiring its lock

**Id:** dd8a9d50-3ce4-4952-af03-acce0ffd5f35
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Source:** tests/test_property_api.py, tests/test_commission.py
**Revisit when:** job admission and dispatch share a single execution context

HTTP can submit a property, model or commissioning request one tick
after the loop samples its clock. Subtracting the later start time from
the earlier loop time yields a large unsigned age and can expire the
request immediately. Read the clock under the same lock as the job.
Keep unsigned subtraction so real counter rollover still works.

The regression tests reproduce premature expiry before dispatch. A
field trace also showed a request reaching the sent state before timing
out. That sequence requires separate investigation. Keep radio deadlines
and write retry behaviour unchanged.

## Limit vendor SET simulation to independently reversible representations

**Id:** 76f2c996-7338-4526-9870-806079135cc5
**Type:** decision
**Status:** active
**Evidence:** confirmed
**Source:** docs/mesh-matrix.md, lichtpfad_manager/tests/test_vendor_codec.py
**Revisit when:** another Connect version changes its adapters or controlled hardware readback resolves a conflict

Follow each SET adapter in Connect 4.2.3-101 separately from its STATUS
decoder. Two fields lose information. Neighbour lightness 0x0007 sends a
16-bit value. Nightmatic 0x0016 sends one of four mode IDs. Both response
decoders check a Boolean. Keep both fields available for diagnostic GET
and reject typed SET and value-bearing simulated STATUS for them.

The alternate 100E response path also dispatches NightMatic to the same
Boolean decoder. Counting two transport paths as independent readbacks
would overstate the evidence. Keep model presence, exported bindings
and fresh AppKey confirmation separate. An unknown binding justifies a
read-only list query. It does not justify a configuration write.

The gateway 3.2.2 read-only sample in `docs/mesh-matrix.md` confirmed
all four model bindings after retries. Only six of 23 property requests
returned values. Three neighbour lightness reads across two lamps gave
zero despite the 40% profile level. Two NightMatic reads on one lamp
agreed with inactive mode under full automation. This checks only one
mode. Preserve raw bytes and separate timeouts from empty or zero values.
Never use the exported level as a restore point for either lamp.

For the other 50 fields the offline simulator uses a reversible subset.
Require exact integer scales and canonical list padding. Reject fractional
responses and unknown sentinels to prevent a rounded or missing value
from becoming a simulated restore point. Test complete Access frames
against fixed fixtures because a simulator using the same codec as its
client could otherwise confirm a shared encoding error.

Keep these codecs separate from the gateway transport. A matching export,
model binding or account establishes no product-specific write range.
Production vendor writes remain disabled.
