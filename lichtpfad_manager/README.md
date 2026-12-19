# Lichtpfad Manager

Lichtpfad Manager is the optional Home Assistant add-on for [Lichtpfad Gateway](../README.md). Version 1.3.0-rc.1 targets the [Mesh API](../docs/mesh-api-v2.md) of firmware 2.7.0-rc.1. Use an isolated test network. Device installation, production changes and manufacturer firmware updates have no approval in this build. Do not rely on the add-on for recovery of Mesh keys.

For an existing installation, [export the previous manager configuration](../docs/migration.md) before changing the add-on ID.

## Home Assistant

The root repository.yaml advertises an add-on for amd64 and aarch64. The Dockerfile builds the Vue interface and runs FastAPI on the internal Ingress port. No host port is published. Only the Supervisor Ingress peer at 172.30.32.2 is accepted. Keep proxy header processing disabled. Anyone granted access to this panel can submit changes.

Configure one entry per gateway in the Supervisor options. Supply a project label, network label, private IPv4 address in host, and the gateway's web username and password. Use a unique combination of project, network and host. Changes to that combination create a separate local inventory. Keep the existing ESPHome integration for entities. The backend uses Digest authentication on port 80. The local HTTP link is unencrypted. Keep it on a trusted isolated network.

## Operator workflow

1. Open Overview. Check queue depth, heap and stack headroom. Open Devices and check identity, availability and live models. A missing model list can indicate an outstanding composition request.
2. Open Backup and diagnostics for individual reads. Enter the decimal **element** address. Select a standard LC property, a Steinel extension or the additional sensor request. Refresh to see the last job. Allow five seconds between reads. Vendor results are raw bytes.
3. Save local profiles and directed neighbor pairs. A reverse edge is separate. Only saved local profiles and edges are included in the JSON export. Import replaces these two collections for the selected gateway in one SQLite transaction. Invalid input rolls back. The export excludes credentials, keys, device configuration and history.
4. For test devices, select targets under Light profiles. Review the numeric address, property, current raw value and target. Confirm within 60 seconds. Check each outcome in History. An unconfirmed request can still have changed a lamp. Refresh observations before trying again. Restore previous value creates another preview. A process interruption can leave an applying transaction. It is never replayed automatically.
5. The Products refresh button optionally contacts connectapp.steinel.de via HTTPS. It sends no project or gateway data. The local cache contains names, identifiers and version strings only. Catalog matches require verified company, product and hardware version. Matching versions are candidates. Package eligibility and bootloader compatibility remain unverified.

## Commissioning limits

An empty test gateway can create a network locally and reboot. Opening Commissioning on a locally created network starts collecting PB-ADV advertisements. Refresh to see recent candidates. Confirm the full device UUID only after identifying the device independently. This path supports No OOB devices only. It cannot authenticate physical identity. Use an isolated lab with one test device. Imported networks reject commissioning.

The gateway reserves 256 unicast addresses before each attempt and accepts at most eight elements per supported node. It reads Composition Data, adds the AppKey to Steinel nodes, binds supported models sequentially and saves the catalog before restarting. A pending UUID can resume configuration if ESP-IDF retained the provisioned node. A failed link without a retained device remains blocked to prevent address reuse. No automatic deletion or reassignment takes place.

Encrypted network recovery, safe node removal and guided publication and subscription changes are pending. Keep existing Steinel exports. The ordinary export cannot recover an autonomous network if the ESP32 fails. Do not reset a gateway containing the only copy of a network.

## Development

Use Python 3.13 in a virtual environment and Node 24. From the repository root run

```sh
python3 -m pip install -r lichtpfad_manager/requirements.txt ruff==0.17.8 pytest==9.2.0 pip-audit
npm --prefix lichtpfad_manager ci
(cd lichtpfad_manager && npx playwright install chromium)
make manager-check manager-audit
```

The check runs Ruff, Prettier, Vue type checking, Vite, backend tests and Chromium under a simulated Ingress path. CI also builds the container. Firmware verification uses make check and make build size-report. The add-on version is maintained in config.yaml and mirrored in package.json. See the [API](../docs/mesh-api-v2.md) and [protocol matrix](../docs/mesh-matrix.md).
