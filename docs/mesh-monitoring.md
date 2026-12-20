# Passive Mesh monitoring

Run the following commands in the ESPHome Python environment with Requests installed. The recorder prompts for the gateway administrator password. Use a trusted LAN. The gateway's HTTP transport does not encrypt the metrics.

```sh
mkdir -p output/validation
python3 scripts/mesh_soak.py output/validation/mesh.jsonl --gateway http://gateway.local --hours 72
python3 scripts/mesh_soak.py output/validation/mesh.jsonl
```

The first command samples status, health and selected devices every 60 seconds. Keep the process running. The second command reads an existing log, including a partial run. Files are created with owner-only permissions and existing logs are never overwritten. The log excludes credentials, SSIDs, UUIDs, names and network keys. A missing value stays unknown.

Check the duration, failed requests, firmware versions and restart count before interpreting heap changes. A single heap delta does not establish a leak. Offline samples can overlap with updates. The counters describe read responses, not physical lamp switching. The recorder sends no commands to lamps.

## Optional Home Assistant diagnostics

Copy [lichtpfad-health.yaml](../home-assistant/lichtpfad-health.yaml) into an enabled Home Assistant packages directory for a single gateway. Define `lichtpfad_health_url` as the complete local URL ending in `/api/health` and `lichtpfad_password` in the Home Assistant secrets file. Validate the configuration before reloading. The package uses the [REST integration](https://www.home-assistant.io/integrations/rest/) and does not change existing ESPHome entity IDs.

The resource warning flags any allocation failure since boot, less than 16 KiB free heap, less than 1 KiB HTTP or loop stack reserve, or a full queue. These thresholds are monitoring defaults. Inspect the history before deciding to restart a gateway.
