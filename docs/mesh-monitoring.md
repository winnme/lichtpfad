# Passive Mesh monitoring

Run the following commands in the ESPHome Python environment with Requests installed. The recorder prompts for the gateway administrator password. Use a trusted LAN. The gateway's HTTP transport does not encrypt the metrics.

```sh
mkdir -p output/validation
python3 scripts/mesh_soak.py output/validation/mesh.jsonl --gateway http://gateway.local --hours 0.25
python3 scripts/mesh_soak.py output/validation/mesh.jsonl
```

The first command samples status, health and selected devices every 60 seconds. Keep the process running. The second command reads an existing log, including a partial run. Files are created with owner-only permissions and existing logs are never overwritten. The log excludes credentials, SSIDs, UUIDs, names and network keys. A missing value stays unknown.

Check the duration, failed requests, firmware versions and restart count before interpreting heap changes. A single heap delta does not establish a leak. Offline samples can overlap with updates. The counters describe read responses, not physical lamp switching. The recorder sends no commands to lamps.

The summary shows the longest gap between valid samples in seconds and the number of samples awaiting boot confirmation. For traffic comparisons, use matching idle periods with the same device selection. `tx_per_minute` divides the change in gateway transmit attempts by elapsed uptime in minutes. The report excludes detected restarts, version changes, decreasing transmit counts and zero-length intervals. Per-device read totals start at the first shared observation of each address. If either counter decreases, the report skips that pair for that interval and increments the device's `excluded` count. Short gaps may hide a restart or counter change. A missing read category has no measured attempts.

`longest_tx_without_rx_ms` measures the longest consecutive period in
which transmit attempts increased at every sample while the receive
counter stayed unchanged. Idle intervals, failed samples, detected
restarts and version changes break the sequence. A gateway can report
`mesh_ready` throughout such a gap. Check individual read counters to
distinguish a missing lamp response from a gateway-wide receive gap.

## Optional Home Assistant diagnostics

Copy [lichtpfad-health.yaml](../home-assistant/lichtpfad-health.yaml) into an enabled Home Assistant packages directory for a single gateway. Define `lichtpfad_health_url` as the complete local URL ending in `/api/health` and `lichtpfad_password` in the Home Assistant secrets file. Validate the configuration before reloading. The package uses the [REST integration](https://www.home-assistant.io/integrations/rest/) and does not change existing ESPHome entity IDs.

The resource warning flags any allocation failure since boot, less than 16 KiB free heap, less than 1 KiB HTTP or loop stack reserve, or a full queue. These thresholds are monitoring defaults. Inspect the history before deciding to restart a gateway.
