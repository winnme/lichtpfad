# Temporary Home Assistant Core check

Run `make ha-live-check` in a dedicated Home Assistant Core Python
environment. The test uses a new temporary configuration, binds HTTP to
loopback on port 18127 and connects to the ESPHome native API through a
local TCP relay. It sends no lamp commands. It never opens the production
Home Assistant configuration directory.

The tested environment used Python 3.13, Home Assistant Core 2026.2.3 and
the dependency versions from its ESPHome integration manifest, including
the transitive component requirements. Install those dependencies and
FFmpeg before the check. The test skips automatic package installation.
The native Bluetooth integration may warn about missing adapter privileges
under WSL. This check uses TCP and requires no local Bluetooth adapter.

Set these environment variables for an existing unencrypted native API on a
trusted LAN. Reuse the registry path only for repeated checks of the same board.
Use a separate baseline for each replacement board.

| Variable | Value |
| --- | --- |
| HA_TEST_HOST | Private IPv4 address of the gateway |
| HA_TEST_SOURCE | Optional outbound IPv4 interface address for WSL |
| HA_TEST_MAC | Expected station MAC, hex with optional colons |
| HA_TEST_COUNT | Expected number of registered entities including disabled entities |
| HA_TEST_REGISTRY | New private file path in an existing directory on the first run |

The first run stores a digest of sorted unique IDs and entity IDs. A later
run rejects changes to that list, an unexpected gateway or missing enabled
entities. The check distinguishes unavailable entities from unknown values.
A successful result does not establish that every sensor has a fresh value.
The check stops after 90 seconds. Private API encryption, production
Supervisor Ingress and automations require separate acceptance.

## Replacing a gateway

Home Assistant Core 2026.2.3 includes the device MAC in ESPHome unique
IDs. On the original WROOM-32 all 61 native object IDs and keys matched
the saved baseline. The spare passed the same native comparison. Their
isolated registry digests differed. Recomputing the original's 61 IDs
with only the MAC changed to the spare's value changed all 61 unique IDs.

Compare the entity list and enabled states on each board. Verify references
in automations, scenes and dashboards before switching over. A changed
unique ID does not by itself establish which user-facing entity IDs change.

## WROOM-32 acceptance on 2026-12-20

With both rc.9 boards registered simultaneously in isolated Core, all 61
unique IDs matched after MAC normalization. The two sets of entity IDs
were disjoint. Unloading the original left 59 enabled entities available
on the spare. Reloading the original restored its previous entity IDs
and 59 available entities. Production retained the original controller.

The solar automation selected the expected morning and evening scenes in
isolated Core using a simulated scene service. A read-only review found
no direct controller or entity references in eight dashboards, 28 readable
automation configurations or 145 selected YAML files. One automation
configuration was unavailable via the API. Dynamic references and physical
scene execution remain outside this check.

## Supervisor Ingress on 2026-12-20

Home Assistant OS 18.5 on Raspberry Pi 4 built and started the local
Manager 2.0.0-alpha.16 package. Supervisor Ingress rejected an anonymous
request with HTTP 401. A Supervisor session over its Unix socket returned
the HTML, both bundled assets and an empty project list. No gateway
credentials were added. The separate read-only Docker check covered all
11 tabs with live data through an Ingress proxy.
