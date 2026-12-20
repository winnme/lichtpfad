# Lichtpfad Manager

Lichtpfad Manager is the optional Home Assistant add-on for [Lichtpfad Gateway](../README.md). Version 2.0.1-alpha.36 targets the [Mesh API](../docs/mesh-api-v2.md) of firmware 3.2.2. This restricted alpha covers existing networks. Direct commissioning, physical reset and lamp firmware installation are disabled in the add-on. Do not rely on the add-on for recovery of Mesh keys.

For an existing installation, [export the previous manager configuration](../docs/migration.md) before changing the add-on ID.

## Simulate manufacturer values

In the installed Manager, administrators and operators can open
**Simulate manufacturer values** with or without a configured gateway.
Choose one of 50 supported fields. For scalar values, enter two different
integers within the displayed range. For folding-door membership, enter
up to five distinct unicast addresses as comma-separated decimal numbers.
A blank input represents an empty list. Order matters. Properties 0x0007
and 0x0016 remain unavailable because their encoders and decoders disagree.
Review the current and proposed values
alongside the encoded SET and GET packets. These values belong to a
simulated lamp. This tool cannot address a gateway, a real lamp or the cloud.

Confirm within 90 seconds. Manager checks the baseline again, applies one
simulated SET and decodes a separate status reply to verify the result.
Try **Simulate a missing reply after writing** to see an unconfirmed change.
Select **Review restore** to read the simulated lamp again. The current value
must match the proposed change. Confirm the new preview to restore the
original value and check its readback.

Each exercise is private to the session and its Ingress identity when
available. Leaving the view loses the session handle. The in-memory record
expires within 15 minutes or on restart. The dedicated
`/api/simulation/vendor/` handlers accept no device address or raw packet.
The live manufacturer API remains read-only. See the [field evidence](../docs/mesh-matrix.md).

## Home Assistant

The root repository.yaml advertises an add-on for amd64 and aarch64. The Dockerfile builds the Vue interface and runs FastAPI on the internal Ingress port. No host port is published. Only the Supervisor Ingress peer at 172.30.32.2 is accepted. Keep proxy header processing disabled. With an empty roles list, everyone admitted to this panel has administrative access.

For [3.1.0](../docs/releases/v3.1.0.md), leave the gateway list empty. Pair ESPHome with Home Assistant on a trusted network. Every 45 seconds after a scan, Manager checks loaded ESPHome entries, device MAC connections and HA Zeroconf announcements. The gateway returns its current LAN address and a dedicated Digest credential over the paired native API. The credential stays in memory. Manager stores the MAC and inventory reference in SQLite. An address change preserves profiles, inventories and history. Offline gateways retain their slots. Revoke or rotate delegated access with the ESPHome action ending in `_lichtpfad_access`. Revocation leaves independently configured manual credentials valid.

Manager processes Zeroconf additions and removals through the matching
unsubscribe acknowledgement. If a previously bound gateway still belongs
to a loaded ESPHome entry but lacks a matching announcement, Manager checks
once more over a new connection. It checks ownership and addressing again.
Each gateway gets at most one authorization request per cycle. A denied or
empty response leaves the delegated gateway offline. A failed second lookup
preserves the first lookup's results for other gateways. Manager never
reuses a delegated credential from a previous cycle.

For manual setup or older firmware, configure one entry per gateway in the Supervisor options. Supply a project label, network label, private IPv4 address in host, and the gateway's web username and password. Use a unique combination of project, network and host. Changes to that combination create a separate local inventory. Keep the existing ESPHome integration for entities. The backend uses Digest authentication on port 80. The local HTTP link is unencrypted. Keep it on a trusted isolated network.

## Gateway administration

Set `roles` in the Supervisor options to a list of Home Assistant `user_id` and `role` pairs. Include an admin before restricting access. When configured, unmatched or missing Ingress user IDs have viewer rights. Operators can scan, read properties, sync the journal and submit reviewed profile or LC changes. Administrators can manage settings, access, snapshots and the Mesh editor. Keep the panel restricted to trusted users.

Open **Projects and networks → Manage gateway** to rename a gateway without changing its inventory key, configure journal sync and profile writes, or enter the USB pairing record as 84 hex digits. A blank field preserves the stored record. Manual Supervisor settings remain the fallback. HA / Noise indicates delegated credentials. HTTPS requires a TLS endpoint at the configured private IPv4 address with a trusted certificate matching that address. The ESPHome web server itself uses HTTP. When enabling HTTPS, Manager verifies the certificate and checks the gateway and network identity before saving. A failed check leaves the previous settings in place.

A daily backup is opt-in. The last seven successful snapshots contain the existing encrypted LPCFG, editor records and local profiles and neighbor edges. The local restore button replaces profiles and neighbors only after checking the device and network. Download the LPCFG for the portable backup workflow and editor JSON for the gateway editor. Treat downloaded JSON as sensitive. Keep protected HA backups including the add-on data and management.key. Losing that key makes local snapshots and saved pairing records unreadable. Keep the archive password separately. Sender identity recovery still requires the offline snapshot procedure.

In **Groups** or **Scenes and schedules**, scan members, wait until idle and reload. Select the slot, review changes and confirm within 60 seconds. Save roles first, then apply each publication or subscription independently. Review any existing publication before replacing it. Neighbor definitions are local until individual LC subscriptions are confirmed. Manager polls for results after submission. A missing or ambiguous readback remains unconfirmed. Reload before issuing another command. Enter schedule times in local gateway time and coordinates in degrees with up to three decimals. In **Firmware**, the gateway update preview uses the latest stable GitHub asset for this board and checks size, URL and SHA-256. Change the factory password first. Lamp firmware installation is disabled.

## Operator workflow

1. Open Overview. Check queue depth, heap and stack headroom. Open Devices and check identity, availability and live models. A missing model list can indicate an outstanding composition request.
2. Open Backup and diagnostics for individual reads. Enter the decimal **element** address. Select a standard LC property, a Steinel extension or the additional sensor request. Refresh to see the last job. Allow five seconds between reads. Vendor results are raw bytes.
3. Save local profiles and directed neighbor pairs. A reverse edge is separate. Only saved local profiles and edges are included in the JSON export. Import replaces these two collections for the selected gateway in one SQLite transaction. Invalid input rolls back. The export excludes credentials, keys, device configuration and history.
4. For test devices, select targets under Light profiles. Review the numeric address, property, current raw value and target. Confirm within 60 seconds. Check each outcome in History. An unconfirmed request can still have changed a lamp. Refresh observations before trying again. Restore previous value creates another preview. A process interruption can leave an applying transaction. It is never replayed automatically.
5. Open **Firmware** and choose **Check now** to refresh the selected gateway. Expand a lamp to compare its identity and revision with the catalog. Check the hardware, bootloader, reset, security and mandatory update indicators. **History** shows the last 20 checks per gateway.

## Firmware checks

With at least one gateway configured, the add-on requests a full catalog from connectapp.steinel.de via HTTPS at 03:00 local container time. Set the correct Home Assistant time zone. Startup catches up the most recent missed check. Failed catalog downloads retain the last valid data and retry after 15 minutes. The Products refresh button uses the same cache. No project, device or gateway data goes to Steinel. SQLite stores catalog revisions, check times and up to 90 device snapshots per gateway. Offline results use cached data.

The adapter selector reads local BlueZ adapters through the host system bus. The add-on remembers a manual selection by Bluetooth address across projects. Automatic selection prefers a unique **BT Rpi HWR** alias. Remote proxies cannot serve as local adapters. Catalog checks work without Bluetooth. The Bluetooth section shows cached Spot ONE SC observations for the selected adapter. A zero hardware byte is treated as unknown.

The add-on requests host D-Bus access and Home Assistant Core API access for persistent notifications. Only confirmed upgrade paths qualify. The same lamp and release generate one notification, which is dismissed once the update no longer applies. No hardware path has passed acceptance yet. The current gateway does not report a verified lamp bootloader. The Manager therefore shows candidates for review and keeps installation locked. The optional **DFU rehearsal** accepts the reference SFU in memory and sends the payload to a virtual receiver. No lamp receives data. See the [lab procedure](../docs/dfu-lab.md). See the [validation record](../docs/decisions/ADR-20261220-lamp-firmware.md).

## Commissioning limits

The following lab workflow requires a separate development server started with `LICHTPFAD_ISOLATED_LAB=1`. No Supervisor option enables it. Existing installations can still compare full exports and edit offline copies.

An empty test gateway can create a network locally and reboot. Opening Commissioning on a locally created network starts collecting PB-ADV advertisements. Refresh to see recent candidates. Confirm the full device UUID only after identifying the device independently. This path supports No OOB devices only. It cannot authenticate physical identity. Use an isolated lab with one test device. Imported networks reject commissioning.

The gateway reserves 256 unicast addresses before each attempt and accepts at most eight elements per supported node. It reads Composition Data, adds the AppKey to Steinel nodes, binds supported models sequentially and saves the catalog before restarting. A pending UUID can resume configuration if ESP-IDF retained the provisioned node. A failed link without a retained device remains blocked to prevent address reuse. No automatic deletion or reassignment takes place.

For locally created networks only, review the address and UUID before confirming removal. Wait for completion and refresh before provisioning a replacement with a new allocation. No roles or settings transfer automatically. Keep existing Steinel exports. The ordinary export cannot recover an autonomous network if the ESP32 fails. Do not reset a gateway containing the only copy of a network.

## Development

Use Python 3.13 in a virtual environment and Node 24. From the repository root run

```sh
python3 -m pip install -r lichtpfad_manager/requirements.txt ruff==0.17.8 pytest==9.2.0 pip-audit
npm --prefix lichtpfad_manager ci
(cd lichtpfad_manager && npx playwright install chromium)
make manager-check manager-audit
```

The check runs Ruff, Prettier, Vue type checking, Vite, backend tests and Chromium under a simulated Ingress path. CI also builds the container. Firmware verification uses make check and make build size-report. The add-on version is maintained in config.yaml and mirrored in package.json. See the [API](../docs/mesh-api-v2.md) and [protocol matrix](../docs/mesh-matrix.md).

## Portable backups (alpha)

Open **Backup and diagnostics → Steinel Connect · LPCFG** over trusted HTTPS
Ingress. Select a full Steinel JSON file or an encrypted LPCFG file. Preview
the network, then encrypt with a unique, high-entropy passphrase of at least
12 UTF-8 bytes. Keep it separately. The original download contains plain Mesh
keys. Diagnostics only exports counts. The converter works without a gateway
and does not change devices. Firmware 2.12.1 cannot load this format.

For read-only Cloud import, sign in with a separate vault passphrase.
The add-on stores the account encrypted in /data/cloud.enc. After reopening
the panel, enter the vault passphrase and load networks. Select one to use
its backup as input. Use Forget account to delete the local credential file.
Older Supervisor snapshots may retain encrypted copies. Before staging, the manager does
not keep the selected backup after leaving this panel. Download it before
navigating away. Use the [format notes](../docs/lpcfg.md) for test instructions.

For **Updated JSON**, enter the transaction ID shown in Light profiles →
History for the selected gateway. One finished transaction can update confirmed
threshold and run-time values on individually assigned default profiles.
The product UUID, address and prior value must match. Conflicts, ambiguous
profiles and fractional lux or seconds block export. Other transaction states
are skipped. The download contains plain Mesh keys. Compatibility with the
original app still needs an import test. This operation never uploads a file.

## Gateway backup with firmware 3.0.0-rc.1

Select a configured gateway and open **Backup and diagnostics**. Choose a
full JSON or portable backup of the same network and enter the recovery
passphrase. Select **Stage backup** to transfer the encrypted archive.
Review the preview, then select **Save backup** or **Discard** within four
minutes. Saving downloads and compares the complete encrypted file before
reporting success. Download from gateway checks the passphrase and archive
before returning a portable file. Keep the passphrase separately.

The Manager retains encrypted copies in /data/archives, including the prior
archive when replacing one. These files count toward add-on backup size.
This operation preserves active Mesh identities and lamp settings. Use
the gateway's existing provisioning flow for an empty 2.x device.

## Local three-way comparison

Use the stored gateway archive as the shared baseline. Select the most recent
original JSON from the read-only cloud download or from disk. Enter the
gateway archive passphrase. Choose **Compare with gateway** to compare
individual product thresholds and run times against the live inventory.
A missing, stale or pending device value prevents a merge.

For a proposed local merge, enter a finished History ID before comparing.
The Manager checks product identity, default profile ownership, the prior
value and the current confirmed reading. A conflict blocks the complete
download. If eligible, **Merged JSON** repeats the checks and returns an
updated copy of the selected file. Independent incoming changes are preserved.
The output contains unencrypted Mesh keys. The Manager does not upload it.

### Local copies including drafts

Open the local copies list in the LPCFG tab and request its status. Enter
the backup passphrase and select a copy by local storage date, size and
SHA-256 prefix. The Manager checks the full digest and authenticates the
encrypted file before selecting it for preview or original export. This
works without the gateway or cloud. Copies include previous gateway exports
and staged files, even after discard. Only gateway readback establishes
which copy is active. Selecting a file does not start a transfer.

### Brightness sensor simulation

Select the alternative radio button in the file preview to simulate a single
group change. The Manager checks group membership, existing references,
Sensor Server bindings, publication destination and light control subscription.
It rejects shared motion elements and occupied targets. It verifies the
resulting projection against the original and returns only a preview.
Return to the original with the preview button before another simulation.
No file, export, Mesh publication or cloud setting is modified.

### Area sensors in Home Assistant

Requires firmware 3.0.0-rc.2 or newer with area support and a verified
gateway archive. Open **Steinel Connect · LPCFG**, enter the passphrase
of that archive and use **Check status** under **Gateway backup**.
Select **Preview area sensors from gateway backup**, check the members and
leader, then select **Save area sensors**. This uses the active archive,
independently of any file selected in the browser or sensor simulation.
The manager does not restart the gateway.

On the next restart each accepted area gets a reachability sensor. Motion
and illuminance are added only where configured. A stale or missing leader
makes illuminance unknown. Motion stays on if any fresh member reports
motion. An off reading requires fresh negative readings from all assigned
motion detectors. These entities are read-only.

This version accepts a single zone per area. Each area member must match a
selected catalog device. Save the mapping again after replacing the archive.
See the [protocol and limits](../docs/lpcfg.md#read-only-area-transfer-lpa1).

For the optional host PSA interoperability test on Debian, install
`libmbedtls-dev` and run `LICHTPFAD_PSA_ROOT=/usr make manager-check`.
CI enables this test. The add-on itself needs no extra runtime library.

## Docker demo without Home Assistant

Docker Compose v2 or newer and a free port 18099 are required. From the
repository root, build the local image and start the demo.

```sh
make manager-image manager-demo
```

Open [the local demo](http://127.0.0.1:18099/). Docker Desktop users
running from WSL without Docker integration can append `DOCKER=docker.exe`
to each make command. The manager runs with an isolated Docker network
and a temporary data directory. An Nginx container supplies the expected
Ingress address and synthetic responses for two lamps. The demo needs
the unused Docker subnet 172.30.32.0/28. Only the proxy listens on host
loopback. There is no login, so use a trusted computer and sample data.

The demo supports navigation, local profile editing and offline backup
conversion. Live device and cloud actions are blocked. The containers
stop after 29 minutes. Local changes disappear when the manager stops.
With the Manager Playwright dependencies installed, verify all tabs
and local profile persistence. Remove the demo containers and networks
when finished.

```sh
make manager-demo-check
make manager-demo-stop
```

## Local live view outside Home Assistant

Run this profile only on a trusted host. Anyone with local access can view
live device names and diagnostics without a separate browser login.
The test targets the gateway at `192.168.1.6`. The two containers use
`172.30.32.16/28` and stop automatically after 29 minutes.

From the repository root, build the image and start the live view.

```sh
make manager-image manager-live DOCKER=docker.exe
```

On Linux with native Docker omit `DOCKER=docker.exe`. The launcher prompts
for the ESP administrator credentials. Append `FACTORY=1` to use the factory
settings from the firmware configuration on a gateway that still uses them.
Credentials are sent over stdin into a temporary file in a memory-backed
volume. They are absent from the Compose file and command line.

Open [the live view](http://127.0.0.1:18100/) on the Docker host. Overview,
Devices, Sensors, Groups and Lighting profiles refresh every 30 seconds
while their view is visible.
Use **Refresh** to request current gateway data on demand. A refresh reads
the gateway cache and does not request new measurements from lamps. The
local database disappears when the container stops.

### Link live readings to saved areas

To include area assignments, start the live instance with a protected
gateway backup from the same installation. For example, on WSL with the
factory credentials and a previously built image, run

```sh
LIVE_ARCHIVE=/path/verified.lpcfg LIVE_KEY_FILE=/path/private.key \
  make manager-live DOCKER=docker.exe FACTORY=1
```

Omit `LIVE_KEY_FILE` for an interactive backup password prompt. The launcher
sends the archive and password to a temporary process over stdin. Only
the derived assignments, profiles and matching metadata remain in the
memory-backed volume. The gateway configuration stays untouched.

Each refresh checks the network identifier, archive revision and byte count,
then verifies the address, UUID and selection of every assigned device.
A mismatch hides the assignments. This check compares metadata and cannot
detect every content change. Use a fresh backup after configuration changes.

Groups shows the assigned light sensor and motion sources. A missing light
reference stays unavailable even if another sensor reports brightness.
One fresh positive motion reading indicates motion. A negative result
requires fresh negative readings from all assigned sources.

Lighting profiles separates group and product targets even when scene
names match. Only a unique default profile for a product can be compared
with fresh, verified device readings for the light threshold and run time.
The saved scene does not establish which scene is currently active.

### Reading the device cards

The overview counts selected, reachable and verified products. Other
devices remain available under Devices. Sensor addresses identify individual
elements. A reading on a secondary element does not establish that it is
the group reference. See Details for the underlying gateway response.

Each reading ages independently. The display caps freshness at three
minutes or the shorter device lifetime. Stale values show the previous
reading and its age. Pending settings, unverified identities, unknown
values and malformed sensor records do not produce a current value.
The signal indicator uses the last available RSSI sample. Timeouts are
cumulative since gateway startup. A failed refresh clears the old display
and the live view retries on the next interval.

The dedicated Manager profile disables the scheduler and rejects non-GET
requests. The Manager has no default route. A separate proxy exposes
only the local UI and permits selected read endpoints on the specified ESP.
No Home Assistant token, cloud account or Bluetooth adapter is mounted.
Regular Home Assistant deployments keep their original Ingress address.

With Playwright installed, run the browser checks against the running
live instance. The stop target also removes its private Docker networks.

```sh
make manager-live-check
make manager-live-stop DOCKER=docker.exe
```

## Configuration editor

In a linked live view open **Light profiles → Simulate configuration**.
Use the editor to review area, device and scene names, profile targets,
levels, timers, mode, light threshold, constant lighting and sensor roles.
Each profile lists its assigned products. A group edit changes only the
group profile. Individual overrides remain separate. The side-by-side
live readings are limited to verified default product settings.

Changes and undo history stay in the current view. Before navigating away,
choose **Download draft**. Keep this JSON private. It contains previous
and proposed values in plain text and a fingerprint of the original file.
It contains no Mesh credentials. Live mode sends no edits to the server.

For an offline revision, open **Backup and diagnostics**, select the
same protected backup, enter the recovery passphrase and select **Preview**.
Under **Simulate configuration**, load the draft or edit directly.
Check all differences, then select **Create encrypted copy**. This performs
server-side validation including the sensor publication and binding checks.
The Manager rejects conflicting source fingerprints, revisions, field
values and duplicate edits. The download becomes the selected file. Use
**Preview** again to inspect the new revision. Protected profiles and
unknown modes stay unchanged. Product-specific hardware limits still need
verification before deployment.

The Manager retains the encrypted source and revised copy in its local
history. The offline Docker demo uses temporary storage. Keep downloads
and the passphrase separately before it stops. Creating a revision leaves
the gateway, lamps and cloud unchanged. A draft represents desired values,
not a device confirmation.

## Gateway change journal

Firmware 3.0.0-rc.3 adds a rolling window of 16 confirmed product
threshold and run time changes. In **Backup and diagnostics**, use
**Load confirmed gateway changes** to import these observations. Select
an entry for comparison, then follow the three-way comparison steps.
An unknown prior value prevents selection. The list shows up to 50 local
entries for this device and network. Missing entries remain visible as
a count. Check the original backup and current inventory if a gap appears.

Set the optional per-gateway add-on option `journal: true` to poll on each
scheduler pass (normally once a minute). Older firmware reports an
unavailable journal. Automatic polling is off by default. Standalone
live mode keeps all background jobs disabled. The journal sends no
commands to lamps or to the cloud.

### Advanced profile settings

Enable **Advanced settings** to edit the existing operating and saving
windows, fade settings, dimming limits and neighbor responses. Times use
the local wall clock from the backup. A window may cross midnight. An
enabled window must have distinct start and end times. Minimum brightness
must stay within its maximum. The editor preserves unknown fields.

### Recover the original after editing

Starting with 2.0.0-alpha.9 a new edited LPCFG includes the first input
file as an encrypted, compressed original. Further edits retain that
original. **Download original** returns those exact bytes. Under
**Differences from original**, the Manager shows the number of structural
changes and the previous and current editable values. Changing one sensor
can update several references and publication fields. Use **Download
current draft as JSON** to retrieve the revised version. Both JSON downloads
contain Mesh credentials. Keep them private.

For drafts created before this extension, the oldest file available
inside the archive is its current JSON. Recover an earlier source from
the local copies list if available.

## Verify recovery in an empty Manager

After building the image, set `LIVE_ARCHIVE` to an exported LPCFG and
`LICHTPFAD_REFERENCE` to the exact original JSON. Set `LIVE_KEY_FILE`
to a private passphrase file or enter the passphrase at the prompt.

```sh
make manager-recovery-check DOCKER=docker.exe
```

The check starts a fresh, read-only container without network, mounts or
Docker logging. It exercises the Ingress application in process, passes the
backup and password over stdin, and compares the returned bytes on the
host. Only byte counts reach the console. It does not activate a gateway.

### Practice without a private installation

Run `make manager-example` with Node 24. It generates
`output/manager-example.json` with two fictitious products, distinct light
and motion elements, three profiles and random test keys. It leaves an
existing example in place. In the [offline demo](http://127.0.0.1:18099/)
open **Backup and diagnostics**, select that file, supply a new test
passphrase and select **Preview**. Only use this example in simulation.

The Docker demo browser test always covers this sample. With
`LICHTPFAD_REFERENCE` set it also checks the private reference installation.

### Rehearse a saved revision in the simulated ESP

The demo build needs a Linux C++17 compiler and static C++ libraries for
the Docker engine's CPU architecture. The simulation binary runs only
inside the separate demo image. The live proxy blocks this operation.

1. Open a sample in the offline editor. Change the run time on the
   individual product at 0002 from 120 to 180 seconds.
2. Select **Create encrypted copy**, then **Preview** again.
3. Choose **Test saved draft** under **ESP simulation**. Only the saved
   file participates. Edits still open in the form are excluded.

The Manager authenticates the draft and reconstructs its original.
The C++ runner exercises the firmware storage code with in-memory NVS.
It checks incomplete and damaged writes, interruption before the selector
change, restart with a lost confirmation and restoration as a new revision.
Each invocation starts with empty simulated flash. The simulated lamp
checks use the firmware pending-control and journal code for twilight
threshold and run time. Other settings describe configuration only.

The model chooses a product profile for its default scene before falling
back to the group profile of that scene. It rejects ambiguous ownership,
unsupported values and changes to identities or Mesh keys. The results
describe the model only. Radio delivery, actual device acceptance and
physical flash durability require separate verification.

### Compare area profiles on the gateway

On a configured test gateway with firmware 3.0.0-rc.4 or later, select
the JSON or LPCFG file and enter the backup passphrase. Choose **Check
status**. Gateways advertising profile format 1 offer **Stage backup with
area profiles**. Check the source address, twilight threshold and run time
for each product. Choose **Discard** or **Save backup and targets**.
The Manager checks the saved archive by downloading it again. Restart the
gateway manually to load the mappings. Saving only the area sensors later
replaces these profile assignments.

The **Threshold and run time** entity reports **Matched** when all products
have fresh matching readings. A confirmed mismatch yields **Different**.
Otherwise the result is **Unconfirmed**, including when observations expire
after at most three minutes. This comparison leaves lamp settings unchanged.
Use the offline demo to rehearse changes to sensor roles that the installed
devices do not yet publish.

### Review the saved defaults with each lamp

In **Light profiles**, open **Targets from gateway backup**. Enter the
passphrase and choose **Compare with lamps**. The Manager decrypts the
archive held by this gateway, checks product UUIDs and compares the default
scene with fresh threshold and run time readings. A product override takes
precedence over a group setting. A missing, pending or stale reading cannot
authorize an update.

For an isolated test installation the optional per-gateway boolean
`profile_writes` enables individual approvals. It defaults to false. The
setting applies only to this archive workflow. Existing manual controls
are separate. The read-only Docker proxy rejects both review and approval
requests. The linked live view continues to use its local reference.

Each approval covers one displayed change for 60 seconds. Confirming
invalidates all sibling actions. The Manager checks the gateway, archive
digest, previous observation and identity again. Only a newer matching
readback confirms the change. Inspect history and compare again after any
interruption. There is no automatic retry or rollback of a lamp command.

### Pair archive storage on a blank USB test board

This workflow requires a blank board with the matching rc.7 firmware
already flashed. Keep the board in the bootloader before its first app
boot. Starting the app can populate NVS. Never use the pairing image to
replace an existing installation. No erasure is part of this procedure.

1. Run `make build` on the same host. Use the Manager Python environment
   and an authenticated LPCFG for the intended network. Supply the actual
   Wi-Fi station MAC as 12 hex digits. The example uses a fictitious MAC.
2. Run the following from the repository root with a new private directory
   outside the checkout. The command prompts for the recovery passphrase.
   For automation, `PAIR_KEY_FILE` accepts its file path.

   ```sh
   PAIR_BOARD=c3 PAIR_MAC=020000000001 \
     PAIR_ARCHIVE="$HOME/private/network.lpcfg" \
     PAIR_OUTPUT="$HOME/private/new-board" make manager-pair
   ```

3. Store the generated `archive_pairing.txt` value in the gateway option
   `archive_pairing`. Keep a secure copy separate from `pair.lppnvs`.
   Use the [isolated USB environment](../docs/esp32-2.9.0.md#offline-network-handover)
   for the next command. It accepts the pairing value at a hidden prompt.

   ```sh
   python scripts/network_snapshot.py pair /dev/ttyUSB0 "$HOME/private/new-board/pair.lppnvs"
   ```

4. Verify the station MAC before confirming. The tool requires the exact
   firmware digest, partition layout, target MAC and completely empty NVS.
   It verifies every byte after writing. Keep the board offline on error.
5. After setting up networking, open **Backup and diagnostics** and choose
   **Check status**. Initially only archive storage is available. Test with
   **Stage backup**, **Save backup** and **Download from gateway**.

6. From rc.7 onward, reserve a new unicast address exclusively for this sender in the
   first provisioner's allocation. Check every other controller, including
   offline devices. Never reuse a former sender address. Enter four hex digits
   under **New exclusively reserved sender address**. Use **Preview Mesh
   setup** and check the address before confirming. The Manager
   records the reservation locally before commit. An uncertain result requires
   inspection before retrying. Keep the Manager data directory with its
   reservations when migrating.
7. On rc.8, **Save and restart** requests a restart after verified readback.
   On rc.7, **Save setup** requires a manual restart. If the restart request
   is unconfirmed, check gateway status before restarting manually. Do not
   repeat the import. The ESP loads its catalog with Mesh off.
   Select devices manually to enable communication. An existing installation
   continues to use its original credentials after an OTA upgrade. A portable
   archive cannot clone the old sender's sequence or replay state.

A failed or missing first-boot pairing cannot be repaired through this HTTP
workflow. See the [format](../docs/lpcfg.md#usb-archive-pairing-in-300-rc5).

### Compare a local copy

Open a JSON or LPCFG file, enter the backup password and expand **Local
copies including drafts**. Refresh the list and choose **Compare with open
file**. Both encrypted files must use the same password. The comparison
checks the network identity and compares the embedded Steinel files byte
for byte. The result shows revision numbers and counts of differences
without returning key material. JSON formatting alone can change the bytes
while leaving the field count at zero. Neither file is replaced.

### Lamp audit and directed links (alpha.19)

Under Light profiles, compare the 18 standard LC properties of a selected lamp. Each successful read replaces the previous sample for that UUID, element and property. Missing samples stay unknown. Four regulator coefficients are read-only. For the other 14 fields review the raw value and confirm the individual write. A fresh observation and the existing LC proof are required.

For a saved directed neighbor edge, scan in Groups, reload, then check neighbors. The source must have a verified sensor publishing to its group. Review the LC role for each receiving light, reload and review the subscription separately. Rescan to verify membership. This routes standard LC events and may activate lights. It does not configure proprietary neighbor brightness or automatically remove existing subscriptions.

### Portable recovery (alpha.20)

In Projects and networks, open Manage gateway and Portable recovery. Enter the LPCFG password and download an LPR file from a successful snapshot. Keep it off the HA host. Open it again with the same password to check the archive, revision, network and editor checksums. Extract the encrypted LPCFG or editor JSON separately. Keep the JSON private.

For a new controller, USB-pair the blank device to this network, configure its pairing in Manager, and choose that gateway. Inspect the LPR, reserve a new sender address outside all existing allocations to devices and other senders within the provisioner range, then stage the migration. Confirm the sender before activation. After reboot, verify the nodes and select them individually. Restore local profiles and links only after the stored network export matches. Check device identity before restoring any editor records. This workflow requires an existing LPCFG. For autonomous networks and exact offline controller recovery see [network_snapshot.py](../scripts/network_snapshot.py). Neither passwords nor hardware pairing credentials are included in LPR.

### Imported device changes (alpha.21)

In Commissioning, compare a fresh complete Steinel export with the gateway archive. Perform physical additions and removals through the owning provisioner first. The comparison rejects network or key changes, collision with a former element range, reused device keys, and changes of identity at a retained address. It reports added, removed and retained nodes.

Select one removed device and one addition to copy compatible single-device profile settings by scene. The zone, group and model layout must agree. Group membership must already be assigned in the new export. Shared profiles, keys, bindings and unknown fields stay with the incoming export. Review changes, then download the encrypted LPCFG. A change to either input invalidates the review. The download does not alter a running controller. Use the paired blank-controller setup workflow to activate an updated inventory. The current firmware cannot re-provision an imported network in place.

### Interrupted DFU rehearsal (alpha.22)

Select the pinned Spot ONE SC 1.9.0 SFU in Firmware and choose the stepwise simulation. Each step transfers up to eight application objects. Simulate a disconnect to drop an uncommitted packet, then continue. Resume checks the committed bytes, object boundary, offset and CRC. The final report compares the received init and image bytes to the package. A step token expires after two minutes and is bound to the gateway and Ingress user. Cancel or start again to discard the current rehearsal. Sessions are held in memory. A virtual receiver cannot demonstrate hardware signature acceptance, BLE recovery or a lamp's firmware revision.


### Administration and security (alpha.23)

The project panel reports the active HTTP or HTTPS connection separately from HA pairing, unrestricted panel roles and factory password status. A pending HTTPS selection does not change the displayed connection until verified. Check the security notices before enabling writes. Change the factory password directly on the gateway in a trusted network.

Light and profile approvals follow the Ingress user and gateway inventory. Previous approval tokens expire on upgrade. When no user header is supplied, Manager cannot distinguish users in unrestricted mode. Configure role assignments to limit unknown identities to viewing. Invalid request bodies are rejected without echoing submitted data.

The editor shows named slots and targets. Review each change in German, English, French or Polish. Confirmation sends one command and checks results with up to 20 reads. A confirmed schedule means that the gateway has stored the selected settings. Execution at the scheduled time still depends on clock sync and reachable devices.

## Private HTTPS on a paired WROOM

Reserve the device IPv4 address. Run `make private-https IP=192.168.10.3`
from the repository root, substituting the reserved IP. Keep the entire
generated directory private, including firmware, key, build logs and
the unique initial password in secrets.yaml. The public gateway.pem is
the only file to paste into the Manager HTTPS field. Install via USB
with a verified recovery copy. This experimental profile omits the
captive portal and generic ESPHome web UI. Keep physical access and
change the initial password over verified TLS. Rebuild before certificate
expiry (365 days) or a change of IP. Never install a public firmware
update over a private profile. Hardware TLS headroom remains unverified.

Admins can inspect the most recent 500 write attempts and snapshot reads
under Project. Times are UTC. Entries use a truncated user hash, role,
route template and status. Rejected requests may lack a matched route.

## Lamp comparison

Save a confirmed reading as a target for its network, UUID, model,
element and property. Subsequent scans compare against this target even
if the previous reading changed. Optional recheck runs once, five minutes
after a scan, while the view stays open. Use Preview and confirm each LC
restore separately. Unsupported properties, missing model bindings and
ambiguous elements cannot be restored. The 52 Steinel diagnostics
include neighbour brightness in raw hex. Its wire width is unresolved.

## Recovery checks

The admin panel checks the authenticated local snapshot envelope, archive
signature bytes and presence of editor records. Verify the archive password
and network separately with Portable recovery. Every five minutes, the
scheduler samples uptime, minimum heap, HTTP stack and allocation failures
for up to 288 samples per gateway. Offline samples include malformed replies.
A decrease in uptime can indicate a restart. Short outages can be missed.

To identify a USB copy without opening a serial port, run
`python3 scripts/network_snapshot.py inspect FILE` with the snapshot
dependencies. A pairing copy cannot restore the network. A full NVS copy
includes sender state. Never start both copies or restore an old sender
counter after the source has run again. Prefer portable recovery to a
separately paired controller with a fresh sender.

### Directed neighbour groups

The backup editor treats each direction separately. Group records must
belong to the same exported network. Above 32 groups, only existing links
are shown to limit the number of fields. Existing profiles expose the
neighbour light level and backlight under advanced settings. A revised
LPCFG changes the offline configuration only. Keep the original export.

### Restoring saved LC targets

An administrator can review the pinned differences of one lamp as one
plan. After confirmation each property is read again and restored only
if identity, binding, uptime, baseline and the observed value still agree.
Each step consumes a one-time approval. A lost response or interruption
stops subsequent writes. Read the lamp again before deciding how to proceed.

### Rotate the private profile password

After a verified USB install, use the Manager Python environment on the
computer holding the original private directory. Run
`make private-rotate IP=192.168.10.3` with the reserved address. Enter the
current administrator password at the prompt. The command authenticates
over TLS with the generated certificate and IP, reserves a random password
in a new mode-0600 `rotation.json`, submits it in a form body, then checks
the administrator login and factory lock after reboot. The gateway reboots
on success. Keep the directory local, owner-only and outside sync folders.

After an interrupted rotation, keep the old credential and the reserved
file. Use `make private-verify IP=192.168.10.3` to check the new credential
without sending another change. A failure is inconclusive while the device
is offline. Only after verifying access should you move the reserved file
to a secure credential store. Rotation never overwrites an existing file.

### Offline replacement rehearsal

In Projects, open Portable recovery and migration. Export an LPR from a
complete snapshot and inspect it with its archive password. Enter a fresh,
exclusively reserved four-digit hexadecimal sender. Run the offline
rehearsal before staging. The Manager authenticates the LPR, the embedded
LPCFG and editor checksums, validates local settings, builds the LPM1
projection in memory, and checks prior local reservations. The report
contains counts and projected size. It sends no radio commands and never
reserves the sender. Staging repeats these checks.

The rehearsal cannot establish that an address is unused on other
controllers. It also cannot prove available flash, pairing or recovery on
a replacement. Keep those checks separate. Preserve the HA add-on backup
for Manager-only data such as audit history, roles and reservations.

### Replacement and interrupted transfer checks

The device comparison highlights changes in model AppKey indexes on
retained nodes. Copying an individual lighting profile requires matching
Steinel product IDs, zone, group, models and binding lists, with a known
AppKey shared by the LC Server and Setup Server on one element. The
Manager checks eligibility during review and export. An incompatible
replacement can still be imported as a fresh export without copying
the previous settings.

In Firmware, select the supported reference package and choose the
disconnect-per-object rehearsal. It disconnects after the first packet
of each data object, discards uncommitted bytes in the virtual receiver,
and resumes from the verified offset and checksum. Only a byte-for-byte
match finishes successfully. The physical installation path stays
disabled. A real device must separately prove bootloader identity,
compatibility, behavior after interrupted writes, and the post-update
application version.

### Retry missing scan replies (alpha.34)

After **Scan members** or **Scan model bindings**, reload the gateway
status. Within five minutes of finishing the original scan, an administrator
or operator can choose **Retry missing replies** in gateway management
or the LC comparison. The gateway skips scan steps with known replies,
including confirmed binding denials. A retry leaves the original deadline
unchanged. Check the refreshed device list and bindings after completion.
Start a new scan if the deadline has expired.

A single `POST /api/{index}/scan/retry` takes only the current positive
32-bit integer `revision` in JSON. The Manager rereads the gateway state
before submitting the fixed retry action. The gateway checks mesh readiness,
restart state, scan freshness, availability and revision under its lock.
A submission acknowledgement confirms only that the request was accepted.
There is no automatic resubmission. A timeout may leave the scan running.

### Compare manufacturer profiles in two Connect exports

In **Steinel Connect · LPCFG**, use the existing Cloud login and select a
network, or select a current local JSON export. Open **Compare manufacturer
profiles** and choose an earlier full JSON export for the same network.
The reference stays in this browser. The comparison never submits credentials,
saves either file or contacts a lamp. The existing Cloud login still uses
the encrypted vault described above. Selecting another current file or
closing the comparison clears the result.

Both files must have unique, matching address and scene assignments with the
same profile IDs. Lamps are matched by address, UUID and product, groups by
address, group record ID and member identities. Partial or ambiguous inputs
are rejected. Addresses appear in hexadecimal. The table shows exported
profile values, which can differ from live device settings. Zero and false
are values. A missing or null field counts as added or missing if only one
side has a value. Fields absent on both sides do not count as matches.
Select **Show unchanged fields** to inspect equal values.

The **Fields checked** panel lists the same 28 numeric and boolean fields
per assignment as the comparison code.

| Connect section | Export fields |
| --- | --- |
| neighborSettings | neighborLevel, neighborBacklight |
| lightingSettings | mainLightLevel, mainLightTime, mainLightImpulse, mainLightBacklight, dimModeDynamic, baseLightLevel, baseLightTime, softStart, softEnd |
| occupancySettings | ecoMode, kindergartenEnabled, kindergartenTime |
| brightnessSettings | minAmbientLuxLevel, dimThresholdMaxLuxLevel, dimMinLightLevel, dimMaxLightLevel, constantLightingControl, regulatorKiu, regulatorKid, regulatorKpu, regulatorKpd, regulatorAccuracy, constantLightingControlHysteresis, minLightLevel, maxLightLevel, disableOnLightLevel |
