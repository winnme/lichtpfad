# Private gateway builds

For a new device, the generator creates an independent initial password and a 32-byte native API encryption key using the operating system random source. Use a distinct label per gateway. For example, with the ESPHome environment active, run

```sh
python3 scripts/private_profile.py wroom-32 garage
esphome compile output/private-gateway-garage/gateway.yaml
```

Record the two values from the private `secrets.yaml` in a password manager. The initial password covers the setup access point and initial administrator login. ESPHome OTA follows the administrator password. Change it in the gateway UI after setup. Use the separate API encryption key for Home Assistant. Existing saved administrator settings take precedence over initial defaults.

These files and the compiled images contain device credentials. Keep a protected backup. The generator creates an owner-only directory outside the release builds and refuses to replace an existing profile. Use the same private configuration for subsequent builds. A public release would remove the private API encryption configuration and restore public setup defaults. Avoid the public GitHub updater on private installations.

The native API encryption setting applies to ESPHome clients. The browser still uses HTTP Digest on a trusted LAN. ESPHome 2026.12.1 warns about the cost of password-based OTA when native API encryption is enabled. The existing gateway synchronizes the OTA password at runtime, so this profile preserves that behavior. No device is flashed by the generator.
