![Lichtpfad](docs/images/lichtpfad.svg)

**English** · [Deutsch](README_DE.md) · [Français](README_FR.md) · [Polski](README_PL.md)

# Lichtpfad

Control Steinel Connect lights and sensors from your own network. An ESP32 connects your Bluetooth Mesh installation to a browser and, optionally, Home Assistant. Once the network is imported, everyday control runs locally.

[Try the demo](demo/README.md) · [Check device support](docs/DEVICE_COMPATIBILITY.md) · [Download firmware](https://github.com/winnme/lichtpfad/releases/latest) · [Report an issue](https://github.com/winnme/lichtpfad/issues)

![Lichtpfad Gateway showing nine simulated devices, light switches and dimmers](docs/images/steinel-web-interface.png)

## Try it without hardware

Run `node demo/serve.cjs` with Node.js 24 from the repository root. Open [the local demo](http://127.0.0.1:8765/), dim a light in the Garage group and recall a scene. Changes stay in memory and disappear when the server restarts.

## Set up a gateway

You need an **ESP32-C3, ESP32-WROOM-32 or ESP32-S3 with at least 4 MB flash, or an ESP32-C5, C6, C61 or S31 with at least 8 MB**, a USB data cable, 2.4 GHz Wi-Fi and access to your existing Steinel Connect network. Each gateway handles one network with up to 16 imported devices.

Already running an earlier version? [Read the migration guide](docs/migration.md) before updating.

For a blank gateway on 3.1.0, [pair it before first boot](lichtpfad_manager/README.md#pair-archive-storage-on-a-blank-usb-test-board). Open the Steinel backup in Lichtpfad Manager and preview Mesh setup. Configured gateways retain their settings on OTA. Versions through rc.6 accept local JSON under **Mesh network**.

1. Choose the `-factory.bin` for your board in [Releases](https://github.com/winnme/lichtpfad/releases/latest). Install it over USB with [ESPHome Web](https://web.esphome.io/). If the release has no matching image, [build from source](docs/guide.md).
2. Join the gateway access point with `12345678` and select your Wi-Fi. Open the IP address assigned by your router. Sign in as `admin` with `12345678` and immediately change the password under **System → Administrator access**.
3. Open **Devices → Select devices**, choose the devices you want and confirm the restart. Open a device by name to see its readings and available controls.

Use a trusted LAN. HTTP is unencrypted. Pair Home Assistant within ten minutes of boot for automatic ESPHome encryption. For later browser updates use **System → Firmware update** and the matching `-ota.bin`.

## Choose how to control your lights

| Task | Where to go |
| --- | --- |
| Turn on the driveway lights together | **Groups** in Lichtpfad Gateway |
| Save lighting for the evening and recall it at sunset | **Scenes**, then **Schedules** |
| Use devices in Home Assistant automations | Add the **ESPHome** integration with the gateway IP |
| Manage several gateways and inspect their networks | [Lichtpfad Manager](lichtpfad_manager/README.md), the optional Home Assistant add-on |

## Development status

Firmware **3.1.0** (baseline 2.12.1) is [prepared locally](docs/releases/v3.1.0.md) and awaits publication. [Hardware acceptance and recovery](docs/esp32-2.9.0.md) remain part of the release process. Test commissioning on a separate network. See the [Mesh API](docs/mesh-api-v2.md), [implementation matrix](docs/mesh-matrix.md) and [changelog](CHANGELOG.md).

## Credits

Lichtpfad began as a fork of [Bartosz Supcziński’s Steinel Mesh Gateway](https://github.com/supczinskib/steinel-mesh-gateway). Thank you, Bartosz, for sharing your work and giving this project its starting point. Lichtpfad is now developed and maintained independently.

Copyright (C) 2026 Bartosz Supcziński. Licensed under [GPL-3.0-only](LICENSE).
