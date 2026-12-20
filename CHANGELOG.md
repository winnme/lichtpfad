# Changelog

All notable changes to this project are documented in this file.

## 3.2.2 - Unreleased

- Sample the job clock under the corresponding lock so newly submitted
  property, model and commissioning requests cannot expire on the next tick.

## 3.2.1 - Unreleased

- Retain the device model page after a group scan and retry missing pages.
- A group scan checks the active AppKey on LC Setup and Steinel LC and
  Sensor models. Each device model reports nullable `live_bound`. Confirmed
  live bindings permit property reads on legacy imports. LC writes still
  require matching import evidence, and a negative live result blocks both.

## 3.2.0 - Unreleased

- Extend delegated access to group, scene and schedule editing and guarded release management.
- Add [Manager administration and encrypted snapshots](docs/releases/v3.2.0.md) in 2.0.0-alpha.18.

## 3.1.0 - Unreleased

- Enable per-device ESPHome encryption with a ten-minute pairing window.
- Allow Home Assistant to authorize Manager 2.0.0-alpha.17 for automatic discovery and revocable gateway access.

## 3.0.0 - Unreleased

- **Breaking change:** use Lichtpfad Manager for Steinel account access and
  imports. Pair a blank controller over USB before commissioning it.
- Preserve the installed sender identity and selection on compatible OTA
  updates. Verify encrypted configuration and editor records after reboot.
- Record confirmed setting changes and expose optional area sensors.
- Let ESPHome initialize Bluetooth before Mesh starts. Allow offline startup
  after the Wi-Fi grace period.
- Track transmit intervals without new Mesh responses in the host monitor.

See the [local release checklist](docs/releases/v3.0.0.md) before deployment.

## 3.0.0-rc.9 - Unreleased

- Wait for ESPHome to enable Bluetooth before starting Mesh. Give Wi-Fi up to 12 seconds to connect on the direct startup path, then allow offline Mesh operation.

## 3.0.0-rc.8 - Unreleased

- Allow the paired Manager to restart a blank gateway after verifying a committed Mesh setup.

## 3.0.0-rc.7 - Unreleased

- Replace direct Steinel JSON uploads with encrypted Manager commissioning for USB-paired blank gateways. Preserve running Mesh identities.

## 3.0.0-rc.6 - Unreleased

- Move Steinel Cloud access exclusively to the Manager. Remove gateway sign-in, discovery and remote installation. Keep local file commissioning available.

## 3.0.0-rc.5 - Unreleased

- Preserve the encrypted gateway configuration alongside the editor backup and verify it across guarded 3.x updates.
- Accept a USB-provisioned, device-specific key for encrypted archive storage on a blank gateway. Mesh commissioning stays separate.
- Repeat manual switch-on up to three times with the original transaction ID. Newer commands supersede queued repetitions.

## 3.0.0-rc.4 - Unreleased

- Stage authenticated area mappings and default product profiles with their archive. Publish a read-only area comparison after restart.

## 3.0.0-rc.3 - Unreleased

- Record confirmed node threshold and run time changes locally for later Manager reconciliation.

## 3.0.0-rc.2 - Unreleased

- Add opt-in read-only area sensors for matching provisioned devices.

## 3.0.0-rc.1 - Unreleased

- Stage and verify encrypted Manager backups on an existing gateway. Preserve Mesh sender state and the 2.x migration paths.

## 2.12.1 - Unreleased

- Adapt idle polling and the first verification read to recent responses from the output element. Keep explicit controls, discovery and sensor polling independent.

## 2.12.0 - Unreleased

- Add per-device read results, response times and signal history. Reserve more stack for the web server and retry missing LC properties independently.

## 2.11.0 - Unreleased

- Add ESP32-S3 (4 MB), C5, C6, C61 and S31 (8 MB) to builds, releases, USB, OTA and offline recovery. Check the target chip and slot size before manual OTA uploads.

## 2.10.0 - Unreleased

- Add read-only lamp package checks and scheduled firmware discovery in Manager 1.4.0. Add an [offline DFU rehearsal](docs/dfu-lab.md) and BlueZ diagnostics for Spot ONE SC. Lamp installation remains locked.

## 2.9.1 - Unreleased

- Show device, step and timeout counts during group scans. Keep navigation available while reading.
- Limit automatic retries on weak links during scans. Missing values can be requested again. Writes and their verification retain the existing retry policy.

## 2.9.0 - Unreleased

- Move the repository and board-specific update channels to Lichtpfad. Retain the previous ESPHome names through compatibility configurations.
- Rename the manager, dashboards and downloads. Follow the [migration guide](docs/migration.md) before updating installed systems.

## 2.8.0 - Unreleased

- Introduce Lichtpfad branding for the gateway and manager. The first branding pass changed the interface only.

- Redesign the embedded interface with direct device controls, search, separate setup and automation views, and a responsive menu. Include simulated group, scene and schedule workflows in the local demo.

- Use project-owned firmware releases and package separate C3 and WROOM images. Remove the previous project’s website, analytics and sponsorship settings.
- Upgrade the firmware toolchain to ESPHome 2026.12.1 and ESP-IDF 6.1.1. Retain startup discovery for Mesh entities, migrate OTA verification to PSA SHA-256 and use ArduinoJson for cloud network selection.
- Read, confirm and verify combined CTL, HSL, Mesh time and scheduler changes through the authenticated model API. Device schedule writes are local-only.
- Bind supported Setup models, protect administrative changes with a custom password and require an acknowledged Node Reset before retiring a local device.
- Add an encrypted USB maintenance snapshot for the full gateway NVS with checks for matching firmware, empty destination and readback.

## 2.7.0-rc.1 - Unreleased

- Add experimental local network creation, PB-ADV discovery and model binding on empty test gateways.

## 2.6.0 - Unreleased

- Add standard Light LC property diagnostics and timestamps for profile verification.

## 2.5.0 - Unreleased

- Add authenticated composition inventory and bounded vendor property reads.

## 2.4.1 - Unreleased

- Separate Light LC Setup bindings and protect imported scene reservations.

## 2.4.0 - Unreleased

- Stream group responses, allocate diagnostic buffers on demand and expose resource metrics.
- Store editor changes in verified generations with shared identity catalogs.

## 2.3.0 - 2026-12-19

- Add adaptive editor retries, operation history, group telemetry and UUID remapping.
- Add local weekly and solar schedules, checked backup records and group controls in Home Assistant.
- Protect retired automation slots and journal partial scene writes.

## 2.2.0 - 2026-12-19

- Manage up to 16 groups with per-device roles, adoption, local removal and reversible Mesh changes.
- Add protected scene registers, verified storage, recall and deletion, stable ESPHome buttons and result sensors.
- Migrate 2.1 group backups and add four-language previews, device results and targeted retries.

## 2.1.0 - 2026-12-19

- Compare imported and live Mesh models, scene registers, automation and group membership.
- Add confirmed Garage group commands, six Home Assistant entities and reversible sensor publication and subscription changes.

## 2.0.2 - 2026-11-16

- Dispatch unacknowledged controls while a state GET is awaiting a reply, with independent read and write completions and bounded send spacing.
- Keep pre-write state replies from confirming a newer control intent; preserve read correlation, availability, transaction IDs and command continuations.
- Keep LC property payload storage separate from GET construction and retain Mesh radio traffic priority during paced writes.

## 2.0.1 — 2026-11-03

- Send On/Off, brightness, automatic-control and LC-property writes without waiting for acknowledgements, with one bounded repetition and separate state verification.
- Prioritize fresh commands, discard superseded repetitions and finish bounded repeats before slow readbacks while retaining background polling slots.
- Schedule output reads independently of discovery and stale optional values, with adaptive intervals, bounded read timeouts and per-output retry backoff.
- Recover output reads through same-element Lightness on confirmed dimmable devices, using present values rather than transition targets.
- Publish device-confirmed Output state in Home Assistant so pending commands cannot incorrectly satisfy or block automation conditions. Preserve entity identities and immediate pending settings in the web interface.
- Update selected-device states from diagnostic replies and unsolicited publications; accept late replies without completing unrelated requests and resume polling when authenticated state updates establish availability.
- Prioritize due output reads over diagnostic probes and keep diagnostic collection progressing when optional properties do not reply.
- Add a manually started, passive command trace for all devices, with a fixed gateway buffer, browser-side history, JSON download and missing-event indicators.
- Recognize L 840 SC (`0x1e7e`) and L 840 C (`0x1eba`) product identifiers while retaining imported device names.
- Allow release candidates to update to the matching stable release without offering an older stable version.
- Update documentation and add regression coverage for command ordering, missing replies, diagnostics, state expiry and Home Assistant automation conditions.

Remaining physical lamp activation delays are still under investigation; their cause has not been isolated. See the [release description](docs/releases/v2.0.1.md).

## 2.0.0 — 2026-10-05

- Document multi-device support and reorganize the repository.
- Import a bounded device catalog from Steinel Cloud or an optional app-exported JSON backup.
- Select devices through web checkboxes; change membership later without editing YAML or extracting keys.
- Register selected generic devices and entities at boot through the native ESPHome API.
- Keep selected HA devices and entities registered while Mesh is disabled or firmware-update mode is active, preserving area assignments.
- Omit empty device slots from native API responses so Home Assistant does not create a blank gateway device.
- Show one sensor-state tile in the optional NightmatIQ area view without disabling supporting entities; resolve the target by gateway identity and current entity IDs.
- Add generic SIG OnOff, Lightness, LC mode/properties and Sensor support with imported model bindings and authenticated replies; reject confirmed live Composition Data mismatches.
- Give each selected device its own web card and native HA sub-device.
- Detect individual functions from replies/descriptors and persist discovery before synchronizing HA entities through a controlled restart. Poll every Sensor element, including explicit illuminance fallback.
- Display device names, identifiers and firmware/hardware revisions.
- Separate confirmed Steinel devices from entries without a manufacturer identifier; exclude devices identified as another manufacturer from the web list and HA selection.
- Collapse cloud sign-in and backup import after setup, with cloud configuration before the optional local import.
- Use consistent expandable device details, controls and gateway diagnostics, orange checkboxes and lowercase hexadecimal identifiers. Show manufacturer names without UUID or Composition VID in regular web details.
- Keep NightmatIQ Plus controls specific to a twilight sensor; do not expose brightness, motion or motion run time from generic model declarations.
- Refresh and retain authenticated device firmware/hardware identity across restarts and availability changes.
- Improve Wi-Fi/Bluetooth radio coexistence and serialize browser status reads to prevent overlapping requests and misleading connection timeouts.
- Expose the gateway's current IP address as a Home Assistant diagnostic entity.
- Recognize L 820 SC and L 830 SC product identifiers; cover their four-element output, LC and dual-Sensor layout in import and polling regression tests.
- Correct Scene Server detection to SIG model `0x1203`; Time Server `0x1200` no longer grants scene capability. Add bound/unbound scene and Time-only parser regression checks.
- Add acknowledged operating-mode control with continuation/retry handling and device-confirmed state.
- Update requested settings immediately in the web interface and Home Assistant, confirm them in the background, and restore device readings on rejection or timeout. Prioritize targeted readback after writes; web reads are serialized and refresh every second while confirmation is pending.
- Verify physical output before LC mode and optional properties after control changes, including returning to Auto; retry missing or unsettled output readings without waiting for the normal polling cycle.
- Use a bounded/coalescing command queue, sequential acknowledged transactions, reply correlation and per-value expiry.
- Match property-specific Sensor replies to the requested property; unrelated or empty replies no longer complete the request.
- Keep refreshing expired functions and reserve background polling time; adapt freshness limits to the confirmed network workload.
- Select a usable AppKey/NetKey pair independently of backup node order.
- Expose On/Off controls as native selects with explicit unknown-state updates after expiry.
- Add bounded per-element raw Sensor diagnostics in the web panel and a disabled-by-default HA text entity.
- Add read-only device-report collection and JSON download, including imported devices not selected in HA, observation markers, captured model lists and explicit buffer limits. Exclude network secrets and private catalog identifiers. Preserve collected data for download if the gateway disconnects.
- Decode Composition VID firmware for additional Steinel products and recognize the L 42 SC Product ID.
- Keep cloud HTTPS separate from active Mesh; stream backups through a flash reader and erase scratch data after processing.
- Fail closed after an interrupted multi-key import rather than start with mixed configuration.
- Add English, Polish, German and French web UI and README documentation. English is the default; browser language selection is remembered.
- Provide one factory image and one OTA image with SHA-256 checksums; use the new repository address for firmware updates.
- Add sanitizer-backed protocol/parser, request construction, command queue and Sensor callback tests, plus browser DOM regression tests.

### Supported devices

- NightmatIQ Plus, IS 180 (Mesh variant)
- L 800 SC, L 810 SC / C, L 820 SC, L 830 SC / C, L 835 SC / C, L 840 SC / C
- L 40 SC / C, L 42 SC / C
- L 270 digi SC, L 271 digi SC / C
- RS 200 SC / C, GL 80 SC / C
- Spot One SC, Spot Duo SC, Spot Way SC, Spot Garden SC, XLED home 2 SC

The list applies to Steinel Connect Mesh variants. Available functions depend on device equipment and firmware. Groups, neighbouring groups and Master/Slave remain configured in Steinel Connect. Older Bluetooth firmware may require an irreversible Mesh conversion. Non-connected and Z-Wave/KNX/DALI-only variants are excluded.

See [compatibility details](docs/DEVICE_COMPATIBILITY.md) and the [release description](docs/releases/v2.0.0.md).

## 1.1.1 — 2026-08-27

- Wi-Fi credentials can now be changed from the local gateway administration page.
- The configured SSID is displayed without exposing the saved Wi-Fi password.
- The standard ESPHome captive portal starts after 60 seconds when the configured Wi-Fi network is unavailable.
- The fallback access point uses channel 6 for predictable discovery and connection.

## 1.1.0 — 2026-08-26

- One universal firmware image for every supported ESP32-C3 board.
- First-run Wi-Fi provisioning through a password-protected access point and captive portal.
- Unique device and access-point names derived from the ESP32-C3 MAC address.
- Persistent administrator password managed from the local page and shared with firmware updates.
- Build, validation and upload scripts no longer require `secrets.yaml`.
- Clean, pinned ESPHome 2026.7.3 build environment without modifications to the installed toolchain.
- Automatic update checks against the latest stable GitHub release when the gateway page opens.
- Dedicated Mesh-free HTTPS update mode with image-size and SHA-256 verification.
- Reproducible release packaging for factory, OTA and checksum files.
- Unified gateway administration panel for firmware updates, directly visible administrator access and factory reset.
- Confirmed factory reset that clears Wi-Fi, administrator and Bluetooth Mesh settings without changing firmware.
- Automatic Mesh address recovery now requires a NightmatIQ advertisement detected during the current boot, preventing address rotation and restart while the sensor is offline or out of range.
- Ready-made factory-image installation instructions and complete English, Polish and German documentation.

## 1.0.0 — 2026-08-24

- Initial stable standalone release for ESP32-C3 Super Mini.
- Local Steinel NightmatIQ Plus control through Bluetooth Mesh.
- Browser-assisted import of the Steinel network configuration.
- Automatic gateway Mesh address selection, recovery and confirmation.
- Local bilingual web interface with control, diagnostics and firmware updates.
- Native Home Assistant integration through ESPHome.
- Optional bilingual Home Assistant area tile and compact control dialog.
- USB, OTA, validation and secrets-configuration scripts.
- Password-protected fallback access point and captive portal.
