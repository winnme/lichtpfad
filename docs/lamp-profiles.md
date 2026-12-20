# Lamp profiles and comparison

Use the ESPHome Python environment for these local commands. The inventory reads selected nodes, function flags, model identifiers and the firmware and hardware fields. A null setting means unavailable, unsupported or stale. No cloud login is needed.

```sh
python3 scripts/lamp_profiles.py http://gateway.local
python3 scripts/lamp_profiles.py http://gateway.local --address 2 --export output/reference.json
python3 scripts/lamp_profiles.py http://gateway.local --address 6 --compare output/reference.json
```

The comparison lists the current and proposed raw values. Threshold is in hundredths of a lux and run time in milliseconds. Use a protected network. The browser and this CLI use HTTP Digest. Export requires a live composition match, confirmed values and a reported firmware version. Hardware revisions are compared as reported. Two empty hardware fields cannot prove matching hardware.

For a deliberate settings transfer, append `--apply --save-before output/previous.json` to the comparison command. Save paths must be new. Applying a profile rechecks device identity, supported fields and the previous value before each write. It waits for a new timestamp and matching device response. A timeout stops remaining writes. Earlier writes may already be active. Compare against the saved profile to review the previous settings.

Only threshold and run time are portable here. Power, brightness, automation, group subscriptions, scenes, credentials and lamp firmware stay out of these profiles.
