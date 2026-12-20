# Lichtpfad Gateway operator guide

[Quick start](../README.md) · [Device support](DEVICE_COMPATIBILITY.md) · [Hardware checks](esp32-2.12.md) · [Recovery](esp32-2.9.0.md) · [Lichtpfad Manager](../lichtpfad_manager/README.md) · [Brand assets](brand.md)

## Pick a board and an image

Check the chip marking and installed flash capacity before choosing a profile. Larger flash chips keep the profile’s partition sizes. The five new targets have build and simulation coverage. Radio performance, USB wiring, reboot and rollback still need verification on physical boards. Use a USB cable that carries data. For an existing installation, keep the original network export and a copy of the running firmware before updating.

| Board and minimum flash | ESPHome configuration | USB connection | Release filename prefix |
| --- | --- | --- | --- |
| ESP32-C3, 4 MB | [lichtpfad-c3.yaml](../esphome/lichtpfad-c3.yaml) | Native USB/JTAG on the Super Mini, often `303a:1001` | `lichtpfad-esp32-c3-gateway-v` |
| ESP32-WROOM-32, 4 MB | [lichtpfad-wroom-32.yaml](../esphome/lichtpfad-wroom-32.yaml) | USB-to-UART | `lichtpfad-esp32-wroom-32-gateway-v` |
| ESP32-S3, 4 MB | [lichtpfad-s3.yaml](../esphome/lichtpfad-s3.yaml) | Board-specific serial port | `lichtpfad-esp32-s3-gateway-v` |
| ESP32-C6, 8 MB | [lichtpfad-c6.yaml](../esphome/lichtpfad-c6.yaml) | Board-specific serial port | `lichtpfad-esp32-c6-gateway-v` |
| ESP32-C5, 8 MB | [lichtpfad-c5.yaml](../esphome/lichtpfad-c5.yaml) | Board-specific serial port | `lichtpfad-esp32-c5-gateway-v` |
| ESP32-C61, 8 MB | [lichtpfad-c61.yaml](../esphome/lichtpfad-c61.yaml) | Board-specific serial port | `lichtpfad-esp32-c61-gateway-v` |
| ESP32-S31, 8 MB | [lichtpfad-s31.yaml](../esphome/lichtpfad-s31.yaml) | Board-specific serial port | `lichtpfad-esp32-s31-gateway-v` |

![ESP32-C3 Super Mini](images/esp32-c3-super-mini.jpg)

Select the [release](https://github.com/winnme/lichtpfad/releases/latest) for your board. Check its SHA-256 digest against the corresponding entry in `SHA256SUMS`. Use a `-factory.bin` for USB installation or recovery and a `-ota.bin` for browser updates. If the matching image is missing, compile it locally.

## Build and validate

The following example uses Python 3.13, Node.js 24, npm, Git, Make and a C++ compiler. Run the commands in a POSIX shell. ESPHome downloads the ESP-IDF toolchain during the first build.

```sh
git clone https://github.com/winnme/lichtpfad.git
cd lichtpfad
python3.13 -m venv ~/.venvs/lichtpfad
. ~/.venvs/lichtpfad/bin/activate
python -m pip install esphome==2026.12.1
npm --prefix tests ci --ignore-scripts
make check
make build size-report
```

For a quick configuration check run `make lint`. Run `npm --prefix tests test` to exercise the web interface and the simulated installation. The local component lives in [esphome/components/steinel_mesh/](../esphome/components/steinel_mesh/). After editing its HTML or translations, regenerate the embedded page with `python3 scripts/generate_steinel_page.py` before validation.

ESPHome 2026.12.1 skips the C5 RAM summary because ESP-IDF labels its memory region `HP SRAM`. Use `make size-report` to see the C5 RAM count alongside the other targets.

To compile a single target, use the matching command below.

```sh
esphome compile esphome/lichtpfad-c3.yaml
esphome compile esphome/lichtpfad-wroom-32.yaml
esphome compile esphome/lichtpfad-s3.yaml
esphome compile esphome/lichtpfad-c6.yaml
esphome compile esphome/lichtpfad-c5.yaml
esphome compile esphome/lichtpfad-c61.yaml
esphome compile esphome/lichtpfad-s31.yaml
```

Run `make release` to compile all seven profiles incrementally and prepare 14 images plus `SHA256SUMS` under `output/v<version>/`. Run `bash scripts/10_prepare_release.sh` for clean builds. Neither command publishes files. The [board list](../scripts/boards.txt) records the script argument, IDF target, decimal chip ID, build directory and flash size in MiB.

Pass the board name as the second argument to both upload scripts. For example, use `bash scripts/09_upload_usb.sh /dev/ttyACM0 c6` for installation and `bash scripts/05_upload_ota.sh gateway.local c6` for a later update. Both scripts default to `c3`. OTA checks the gateway’s release channel before transferring the image. Keep the same chip and partition layout across updates. A factory installation can erase settings.

The gateway requires Wi-Fi and ESP-BLE-MESH with Bluedroid on the same chip. ESP-IDF 6.1.1 disables BLE Mesh on C2. S2 lacks Bluetooth, H-series chips lack Wi-Fi and P4 needs external radios. See the [profile decision](decisions/ADR-20261220-esp32-targets.md).

## Install and connect

For new installations, [private gateway builds](private-gateways.md) offer individual initial credentials and native API encryption.
For a blank rc.9 gateway follow the USB pairing instructions below before the first application boot.

1. Open [ESPHome Web](https://web.esphome.io/) in a browser with Web Serial support. Connect the board, choose its serial port and install the matching factory image. For a local C3 build on Linux, `bash scripts/09_upload_usb.sh /dev/ttyACM0` compiles and uploads over USB. Substitute your actual port, preferably a stable path under `/dev/serial/by-id/`.
2. Connect to `lichtpfad-gateway-XXXXXX` using `12345678`. The suffix identifies the board. Select your 2.4 GHz Wi-Fi network in the captive portal. If the configured network remains unavailable for 60 seconds, the setup access point returns.
3. Find the gateway IP in your router. Open it on a trusted LAN and sign in with `admin` and `12345678`. Change the password under **System → Administrator access**. Sign in again after restart. Each gateway should have its own password.
4. On 3.0.0 use Lichtpfad Manager to import the original JSON or encrypted LPCFG. A blank board requires [USB pairing before first boot](../lichtpfad_manager/README.md#pair-archive-storage-on-a-blank-usb-test-board). For firmware up to rc.6, local JSON import is under **Mesh network**.
5. Under **Devices → Select devices**, choose the nodes to expose and save. Allow the restart and wait for device replies. Mesh synchronization may take several polling cycles.

New installations use `winnme.lichtpfad`. For an existing installation, read the [migration guide](migration.md) before updating the device or changing the manager slug.

## Operate and maintain

[Compare confirmed lamp settings](lamp-profiles.md) or save a reusable lighting profile.

See [signed releases and encrypted editor backups](guarded-updates.md) for the optional command-line workflow.

- **One light** — Open **Devices**, use the switch or move the brightness slider. A pending command still needs confirmation. Open the device name to check readings, controls and diagnostic information.
- **Several lights** — Open **Groups**, select a group and use **Edit membership** to review assignments before saving. Changing a sensor publication can affect other lights.
- **Evening lighting** — Set the lights under **Devices**. Open **Scenes**, scan the devices and choose **New scene**. Select the lamps and store the scene. In **Schedules**, create a schedule, select the scene, choose sunset and enter the location. Check the weekdays and enable the schedule. The gateway uses Europe/Berlin time.
- **Network changes** — Disable Mesh before reimporting a changed network. Disabling preserves its saved configuration. After importing, check the device selection and restart. A device with contradictory live model data can have its controls locked.
- **Firmware** — Open **System → Firmware update**. The updater checks release metadata and uses the board-specific OTA image. For manual upload, select the matching OTA file. Keep power connected until restart and verify the installed version.
- **Recovery** — The browser export covers local configuration. Keep a separate copy of the original Steinel export. For encrypted offline handover follow the [USB recovery procedure](esp32-2.9.0.md). A factory reset deletes Wi-Fi, administrator and Mesh settings.

## Mesh diagnostics

See [passive recording and Home Assistant metrics](mesh-monitoring.md).

Open the dashboard and refresh it to see the last eight RSSI readings per selected device. A relayed packet can reflect the last hop. The response time summary uses the last 16 successful ordinary reads, including discovery, measured from dispatch to completion in the main loop. With 16 samples the nearest-rank P95 is the maximum. These times differ from physical switching latency.

`/api/nodes` returns `read_health` for selected devices. Each pair in `counts` holds successful and unsuccessful reads. The order is composition, OnOff, Lightness, LC mode, LC threshold, LC run time, sensor and metadata. Failures include invalid replies and local failures. The pairs halve on saturation and reset on reboot. Writes and diagnostic probes are excluded. The separate gateway timeout count includes more operations and cannot measure packet loss.

## Home Assistant

For sunrise and sunset scheduling, use the optional [solar scenes blueprint](../home-assistant/lichtpfad-solar-scenes.yaml). Copy it to `config/blueprints/automation/lichtpfad/`, reload automations and create an automation from the blueprint. Pick two Home Assistant scenes and optional offsets. A negative offset runs before the event. [Sun triggers](https://www.home-assistant.io/docs/automation/trigger/#sun-trigger) use the location configured in Home Assistant. These schedules require Home Assistant to be running. Avoid overlapping schedules in the gateway.

Use Home Assistant 2025.7 or newer for separate devices. In **Settings → Devices & services** add **ESPHome** using the gateway IP. Assign the selected devices to areas. Check each device's **Available** entity in automations. Individual readings can expire while other values remain valid.

![Home Assistant device](images/home-assistant-device.png)

For the optional compact NightmatIQ dialog, copy the [package](../home-assistant/lichtpfad-package.yaml) into the Home Assistant packages directory. Copy the [JavaScript module](../home-assistant/lichtpfad-popup.js) into `/config/www/`. Register `/local/lichtpfad-popup.js?v=290` as a dashboard JavaScript module and reload the package and browser. For multiple devices, set both `target_entities` and `window.lichtpfadEntities` to the intended entities.

![Optional Home Assistant control dialog](images/home-assistant-control.png)

## Diagnose a problem

| Symptom | First check |
| --- | --- |
| Home Assistant cannot find the gateway | Verify the IP, enter it manually in ESPHome and check that the device selection was saved. |
| A reading is missing | Check **Devices → Device details** for model support and data age. Allow time for polling, especially when another device is offline. |
| A command appears delayed | Open **Mesh network → Gateway diagnostics → Command trace**. Start a trace, reproduce the delay and stop the capture within three minutes. |
| A device has unexpected capabilities | Choose **Prepare device report** in its details. Enter the model from the label, keep the browser open and download the report. |
| An update failed | Verify board, filename, available space and password. If Wi-Fi remains unavailable, use USB recovery. |

HTTP Digest authenticates the web session but leaves its contents unencrypted. Pair Home Assistant within ten minutes of boot for [automatic ESPHome encryption and Manager access](releases/v3.1.0.md). Keep the gateway on a trusted network and protect physical access to the board. Review reports before sharing. Never publish backups, credentials, Mesh keys or private network identifiers.
