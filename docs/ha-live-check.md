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
trusted LAN. Keep the same registry path for both runs.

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
