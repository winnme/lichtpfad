# Local gateway API v2

The existing Digest authentication check precedes route dispatch. Send parameters as URL query fields on the indicated method. Addresses, property IDs and values are decimal. Property queries use hexadecimal model IDs. The model endpoint uses symbolic names. The gateway accepts no arbitrary Mesh opcode. The [configuration API](lpcfg.md) accepts binary backups and encrypted area mappings under separate authorization.

| Method and path | Meaning |
| --- | --- |
| GET /api/v2/config/status | Archive revision, transfer phase and supported area format |
| GET /api/v2/config/info | Status and a fresh challenge when idle |
| GET /api/v2/config/export | Download the encrypted archive |
| POST /api/v2/config/import | Upload the staged encrypted archive |
| POST /api/v2/config/validate | Check the stored bytes, network and revision |
| POST /api/v2/config/commit | Select the validated archive |
| POST /api/v2/config/discard | Cancel a staged import |
| POST /api/v2/config/restart | Request one restart after verified first Mesh setup on a paired blank gateway (rc.8) |
| GET /api/v2/config/changes | Report journal support and current archive revision |
| POST /api/v2/config/areas | Store authenticated read-only area mappings for next startup |
| GET /api/v2/capabilities | API version and local vendor readiness |
| GET /api/v2/devices | Node state, sensor instances and last validated Page 0 inventory |
| GET /api/v2/properties | Vendor catalog v1 and most recent successful value when still current |
| POST /api/v2/properties/read | Submit one allowlisted read with address, model and property |
| GET /api/v2/jobs | Current or last job with id, address, model, property, state and hex raw bytes |
| GET /api/v2/topology | Existing editor group, scene, member and link snapshots |
| POST /api/v2/lc/apply | Standard setup only. Requires address, model, property, confirm, before and value |
| GET /api/v2/commission | Empty, imported or local state and recent candidates |
| POST /api/v2/commission | Local create, provision, resume, abandon and removal |
| GET /api/v2/model | Current color, clock or scheduler job |
| POST /api/v2/model | Start a read or confirm one change |

The devices response identifies a SIG model with a null company. The element field in each model is the unicast address. A sensor uses the enclosing node address plus the sensor address and property ID. Its element field is an index. The imported_app_key field reports the chosen binding from the export or local configuration response. A null value means no stored evidence. Imported bindings have not been independently queried on air. Reimport a backup to populate binding evidence missing in older catalogs. The inventory stores validated pages up to 512 bytes per selected device.

For a vendor GET at element 257, POST to `/api/v2/properties/read?address=257&model=1001&property=7`. The documented Access bytes are `C4 63 05 07 00`. Status starts with `C7 63 05 07 00`. A status without a value returns empty. Model 1003 takes property 0 as an API selector and sends only `DC 63 05`. Its status is `DD 63 05`. Payloads over 32 bytes fail. No vendor SET is implemented.

For SIG Light LC Setup use model 1310 and properties 43 through 60. Status widths are checked. After a successful GET, confirm with the returned job ID and exact previous numeric value. A write requires the same element and property, stored key evidence, matching composition and an observation under 60 seconds old. Integer properties accept LE16 lightness, LE24 centilux or milliseconds and accuracy from 0 to 200 in half-percent units. The four regulator floats remain read-only. The response to a SET triggers verification by GET. Compare its result with the intended value. A prior write cannot be ruled out after a lost response.

HTTP 202 indicates queue admission. HTTP 400 rejects malformed requests, 403 protects imported networks, 409 indicates missing evidence or conflicting state and 429 indicates a busy job or rate limit. The queue holds one job. Reads have a five-second admission interval and a ten-second queue deadline. Regular control runs first. Poll the matching job ID. A new accepted request replaces the last result.

Local network creation requires action create and confirm CREATE_LOCAL_NETWORK. Provision and resume require the exact candidate or pending UUID as confirm. See [operating limits](../lichtpfad_manager/README.md).

## Local enrollment and removal

Change the factory administrator password before commissioning, applying LC values or writing a model. A factory login receives HTTP 403 for those operations. Use a trusted local network. Digest authentication leaves HTTP content visible to the network.

Poll GET on the commission endpoint to activate candidate tracking. Only PB-ADV candidates with zero OOB information seen within 30 seconds are listed. Identify the physical device independently in an isolated test network before sending its UUID. Provisioning without OOB does not authenticate a device's identity. A successful enrollment stores the capabilities derived from Page 0 and confirmed bindings in the catalog and restarts the gateway. A foreign company ID remains unselected.

For an interrupted link, use POST with `action=resume&confirm=<pending UUID>` if the SDK knows the node. If the device is absent and the link has ended, `action=abandon&confirm=<pending UUID>` retires the reserved address block. Inspect or reset that device locally before attempting enrollment again.

To remove a local node, POST `action=remove-preview&address=256`. Compare the UUID and primary address with the intended device. Within 60 seconds POST `action=remove&id=<preview id>&confirm=<uuid>`. Remove dependent group and schedule entries beforehand. The firmware checks the SDK device key and identity, sends one Node Reset, checks the response and journals the acknowledgment before deleting SDK and catalog records. GET reports steps 0 idle, 1 link, 2 composition, 3 AppKey, 4 binding, 5 save, 6 error, 7 reset, 8 journal, 9 SDK deletion, 10 wait for deletion and 11 catalog removal. After restart verify the inventory. If `removing` contains a UUID, preview and confirm that device again to finish local cleanup. A missing reset acknowledgment leaves the catalog intact. Check the physical device before retrying. Re-enrollment after a reset assigns a new address. Review and reapply group memberships, scenes and schedules.

## Color, time and device schedules

POST `/api/v2/model?action=read&model=ctl&address=256`, then poll GET on the same path until the matching id is ready. Save the before array. Present the proposed values to the operator. Within 60 seconds POST `/api/v2/model?action=apply&model=ctl&address=256&confirm=<id>&v0=32768&v1=3000`. Use the same address, model and slot for both requests. Only one job runs at a time. New reads can replace completed jobs after 1.5 seconds. The selected element needs fresh matching composition and stored binding evidence.

| Model | Values in order from v0 | Write conditions |
| --- | --- | --- |
| ctl | Lightness 0–65535, temperature 800–20000 K | Combined CTL Server. Delta UV is set to zero and absent from CTL Status |
| hsl | Lightness, hue, saturation, each 0–65535 | Combined HSL Server |
| time | TAI seconds since the Mesh epoch, encoded zone, encoded TAI-UTC delta | Time Server and Setup. Supply trusted current values including the SIG offsets. The gateway adds queue delay. No automatic clock authority |
| register | 16-bit occupied slot mask | Read only |
| slot | Index, year, month mask, day, hour, minute, second, weekday mask, action, transition byte, scene | Include slot=0 through 15 on both calls. Writes require local Scheduler and Setup. Use 0 for Off, 1 for On, 2 for an unprotected scene or 15 to disable. Use scene 0 unless recalling a scene |

Use SIG field encodings for recurring and randomized times. The clock accepts TAI seconds from 1 through 4294967235, zone 0–127 and delta 0–32767. Readback uses a separate TAI UTC Delta Get because ESP-IDF 6.1.1 decodes the combined status incorrectly. Clock verification allows one second of tolerance. A Set response starts verification. Only a separate read can yield confirmed. On mismatch or failure inspect the device again before retrying. Restore prior values with a fresh read and confirmation. For time use a current trusted clock. CTL cannot recover an earlier nonzero delta UV through this endpoint.

## Lamp firmware validation in 2.10.0

Open **Devices → Device details → Lamp firmware** and select a local SFU file. The browser checks the extension, size, ZIP prefix and expected entry names. **Check package** sends the file to the gateway. **Cancel** interrupts the request. The gateway never downloads a lamp package or stores it in the OTA partition.

Authenticated GET `/api/v2/firmware` reports `validation_only`. POST `/api/v2/firmware?address=12` takes the raw file as `application/octet-stream` with a decimal primary address. Change the factory password first. Only the exact [Spot ONE SC 1.9.0 reference package](https://firmware.steinel.de/connect/XLEDspot_series/Single/app_6999_XLED_Spot_Single_1.9.0.sfu) is recognized. The HTTP task hashes chunks in order and releases the hash context when the request ends. A disconnect discards progress. Restart the check from byte zero.

| Response | Meaning |
| --- | --- |
| 400 | Unknown digest, incomplete upload, unsupported size or invalid address |
| 403 | Factory password still active |
| 409 | No verified composition for company 1379 and product 6999 at this address |
| 200 with `upgrade_unproven` | Installed version unknown, equal or newer |
| 200 with `compatibility_unknown` | Higher version recognized, hardware and DFU still unverified |

All successful replies contain `install: false`. There is no Bluetooth transfer, Mesh interruption or flash operation. The existing gateway update channel is independent.
