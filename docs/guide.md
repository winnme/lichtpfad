# Lichtpfad Gateway operator guide

[Quick start](../README.md) · [Device support](DEVICE_COMPATIBILITY.md) · [Hardware checks](esp32-2.8.0.md) · [Lichtpfad Manager](../steinel_manager/README.md) · [Brand assets](brand.md)

## Pick a board and an image

Both targets need 4 MB flash. Use a USB cable that carries data. For an existing installation, keep the original network export and a copy of the running firmware before updating.

| Board | ESPHome configuration | USB connection | Release filename prefix |
|---|---|---|---|
| ESP32-C3 | [steinel-c3.yaml](../esphome/steinel-c3.yaml) | Native USB/JTAG on the Super Mini, often `303a:1001` | `steinel-mesh-esp32-c3-gateway-v` |
| ESP32-WROOM-32 | [steinel-wroom-32.yaml](../esphome/steinel-wroom-32.yaml) | USB-to-UART | `steinel-mesh-esp32-wroom-32-gateway-v` |

![ESP32-C3 Super Mini](images/esp32-c3-super-mini.jpg)

Select the [release](https://github.com/winnme/steinel-mesh-gateway/releases/latest) for your board. Check its SHA-256 digest against the corresponding entry in `SHA256SUMS`. Use a `-factory.bin` for USB installation or recovery and a `-ota.bin` for browser updates. If the matching image is missing, compile it locally.

## Build and validate

The following example uses Python 3.13, Node.js 24, npm, Git, Make and a C++ compiler. Run the commands in a POSIX shell. ESPHome downloads the ESP-IDF toolchain during the first build.

```sh
git clone https://github.com/winnme/steinel-mesh-gateway.git
cd steinel-mesh-gateway
python3.13 -m venv ~/.venvs/lichtpfad
. ~/.venvs/lichtpfad/bin/activate
python -m pip install esphome==2026.12.1
npm --prefix tests ci --ignore-scripts
make check
make build size-report
```

For a quick configuration check run `make lint`. Run `npm --prefix tests test` to exercise the web interface and the simulated installation. The local component lives in [esphome/components/steinel_mesh/](../esphome/components/steinel_mesh/). After editing its HTML or translations, regenerate the embedded page with `python3 scripts/generate_steinel_page.py` before validation.

To compile a single target, use the matching command below.

```sh
esphome compile esphome/steinel-c3.yaml
esphome compile esphome/steinel-wroom-32.yaml
```

For release packaging, `bash scripts/10_prepare_release.sh` cleans and rebuilds both targets and writes their images and checksums to the versioned output directory.

## Install and connect

1. Open [ESPHome Web](https://web.esphome.io/) in a browser with Web Serial support. Connect the board, choose its serial port and install the matching factory image. For a local C3 build on Linux, `bash scripts/09_upload_usb.sh /dev/ttyACM0` compiles and uploads over USB. Substitute your actual port, preferably a stable path under `/dev/serial/by-id/`.
2. Connect to `nightmatiq-gateway-XXXXXX` using `12345678`. The suffix identifies the board. Select your 2.4 GHz Wi-Fi network in the captive portal. If the configured network remains unavailable for 60 seconds, the setup access point returns.
3. Find the gateway IP in your router. Open it on a trusted LAN and sign in with `admin` and `12345678`. Change the password under **System → Administrator access**. Sign in again after restart. Each gateway should have its own password.
4. In **Mesh network**, choose **Local file** for a Steinel network JSON or **Steinel Cloud** to select an installation from your account. Leave the address and IV Index automatic unless your installation requires specific values.
5. Under **Devices → Select devices**, choose the nodes to expose and save. Allow the restart and wait for device replies. Mesh synchronization may take several polling cycles.

The ESPHome identifier `winnme.steinel_mesh_gateway`, hostnames, add-on slug and release filenames remain stable across the change to Lichtpfad.

## Operate and maintain

- **One light** — Open **Devices**, use the switch or move the brightness slider. A pending command still needs confirmation. Open the device name to check readings, controls and diagnostic information.
- **Several lights** — Open **Groups**, select a group and use **Edit membership** to review assignments before saving. Changing a sensor publication can affect other lights.
- **Evening lighting** — Set the lights under **Devices**. Open **Scenes**, scan the devices and choose **New scene**. Select the lamps and store the scene. In **Schedules**, create a schedule, select the scene, choose sunset and enter the location. Check the weekdays and enable the schedule. The gateway uses Europe/Berlin time.
- **Network changes** — Disable Mesh before reimporting a changed network. Disabling preserves its saved configuration. After importing, check the device selection and restart. A device with contradictory live model data can have its controls locked.
- **Firmware** — Open **System → Firmware update**. The updater checks release metadata and uses the board-specific OTA image. For manual upload, select the matching OTA file. Keep power connected until restart and verify the installed version.
- **Recovery** — The browser export covers local configuration. Keep a separate copy of the original Steinel export. For encrypted offline handover follow the [USB recovery procedure](esp32-2.8.0.md). A factory reset deletes Wi-Fi, administrator and Mesh settings.

## Home Assistant

Use Home Assistant 2025.7 or newer for separate devices. In **Settings → Devices & services** add **ESPHome** using the gateway IP. Assign the selected devices to areas. Check each device's **Available** entity in automations. Individual readings can expire while other values remain valid.

![Home Assistant device](images/home-assistant-device.png)

For the optional compact NightmatIQ dialog, copy the [package](../home-assistant/steinel-nightmatiq-package.yaml) into the Home Assistant packages directory. Copy the [JavaScript module](../home-assistant/steinel-nightmatiq-popup.js) into `/config/www/`. Register `/local/steinel-nightmatiq-popup.js?v=200` as a dashboard JavaScript module and reload the package and browser. For multiple devices, set both `target_entities` and `window.steinelNightmatiqEntities` to the intended entities.

![Optional Home Assistant control dialog](images/home-assistant-control.png)

## Diagnose a problem

| Symptom | First check |
|---|---|
| Home Assistant cannot find the gateway | Verify the IP, enter it manually in ESPHome and check that the device selection was saved. |
| A reading is missing | Check **Devices → Device details** for model support and data age. Allow time for polling, especially when another device is offline. |
| A command appears delayed | Open **Mesh network → Gateway diagnostics → Command trace**. Start a trace, reproduce the delay and stop the capture within three minutes. |
| A device has unexpected capabilities | Choose **Prepare device report** in its details. Enter the model from the label, keep the browser open and download the report. |
| An update failed | Verify board, filename, available space and password. If Wi-Fi remains unavailable, use USB recovery. |

HTTP Digest authenticates the web session but leaves its contents unencrypted. The default ESPHome API also uses an unencrypted connection. Keep the gateway on a trusted network and protect physical access to the board. Review reports before sharing. Never publish backups, credentials, Mesh keys or private network identifiers.
