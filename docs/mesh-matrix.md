# Steinel Connect 4.2.3-101 and gateway 2.9.0

Evidence comes from the supplied STEINEL-MESH-PROTOKOLL.md, steinel-mesh-schema.json and steinel-mesh-vendor-properties.csv.
APK SHA-256 `cdfdcc23a8bed1f1e9b284fb7638c8d354bf9f929dfe224df52023c69cadf753`.
The SQL strings include migrations. Columns below identify representative fields from the first observed variant. SQL types describe local storage only. Backup names need confirmation against exports from each app release.

## Application data

| SQLite table | Source fields and types | Gateway mapping | Validation needed |
|---|---|---|---|
| AddressProfile | id TEXT, networkUuid TEXT, address INTEGER, profileId TEXT | unmapped | verify export mapping before use |
| AirQualitySensor | id TEXT, networkUuid TEXT, nodeAddress INTEGER, elementAddress INTEGER, propertyIds TEXT | unmapped | verify export mapping before use |
| Area | id TEXT, networkUuid TEXT, name TEXT, icon TEXT | unmapped | verify export mapping before use |
| BrightnessSettings | id TEXT, profileId TEXT, profileTemplateId TEXT, minAmbientLuxLevel INTEGER, constantLightingControl INTEGER | unmapped | verify export mapping before use |
| DaliChannels | id TEXT, networkUuid TEXT, nodeAddress INTEGER, name1 TEXT, name2 TEXT | outside Mesh scope | N/A |
| DaliChannelSettings | id TEXT, profileId TEXT, profileTemplateId TEXT, channel INTEGER, mainLightLevel INTEGER | outside Mesh scope | N/A |
| DaliDevice | id TEXT, networkUuid TEXT, nodeAddress INTEGER, deviceAddress INTEGER, name TEXT | outside Mesh scope | N/A |
| Dependency | work_spec_id TEXT, prerequisite_id TEXT | unmapped | verify export mapping before use |
| EmergencyLight | id TEXT, networkUuid TEXT, nodeAddress INTEGER, elementAddress INTEGER, used INTEGER | unmapped | verify export mapping before use |
| Firmware | id TEXT, causesReset INTEGER, securityUpdate INTEGER, forceUpdate INTEGER, changelog TEXT | live VID and sensor revision | compare export and device state |
| FoldingDoorArea | id TEXT, networkUuid TEXT, name TEXT, profileId TEXT, sensorEntityAddress INTEGER | unmapped | verify export mapping before use |
| FoldingDoorParticipant | id TEXT, areaId TEXT, networkUuid TEXT, address INTEGER, groupAddress INTEGER | unmapped | verify export mapping before use |
| GroupInfo | id TEXT, networkUuid TEXT, groupAddress INTEGER, defaultSceneNumber INTEGER | default scene reservation only | compare export and device state |
| groups | id INTEGER, name TEXT, group_address INTEGER, group_address_label TEXT, parent_address INTEGER | local editor and sensor publications | compare export and device state |
| HvacSettings | id TEXT, profileId TEXT, profileTemplateId TEXT, active INTEGER, time INTEGER | unmapped | verify export mapping before use |
| LightColor | id TEXT, networkUuid TEXT, name TEXT, lightLevel INTEGER, templateId TEXT | unmapped | verify export mapping before use |
| LightColorPalette | id TEXT, networkUuid TEXT, name TEXT, templateId TEXT | unmapped | verify export mapping before use |
| LightColorPaletteTemplate | id TEXT, name TEXT, image TEXT | unmapped | verify export mapping before use |
| LightColorTemplate | id TEXT, name TEXT, lightLevel INTEGER, paletteId TEXT, red INTEGER | unmapped | verify export mapping before use |
| LightingSettings | id TEXT, profileId TEXT, profileTemplateId TEXT, operatingMode TEXT, mainLightLevel INTEGER | unmapped | verify export mapping before use |
| LightTemperature | id TEXT, networkUuid TEXT, name TEXT, temperature INTEGER, templateId TEXT | unmapped | verify export mapping before use |
| LightTemperatureTemplate | id TEXT, name TEXT, temperature INTEGER | unmapped | verify export mapping before use |
| LoadConfig | id TEXT, networkUuid TEXT, nodeAddress INTEGER, type TEXT | unmapped | verify export mapping before use |
| MeshSettings | id TEXT, networkUuid TEXT, nodeAddress INTEGER, defaultTtl INTEGER, networkTransmitCount INTEGER | unmapped | verify export mapping before use |
| Neighbor | id TEXT, networkUuid TEXT, groupAddress INTEGER, neighborAddress INTEGER | unmapped | verify export mapping before use |
| NeighborSettings | id TEXT, profileId TEXT, profileTemplateId TEXT, neighborLevel INTEGER, neighborBacklight INTEGER | unmapped | verify export mapping before use |
| NetworkInfo | id TEXT, projectId TEXT, name TEXT, nodes INTEGER, lastUpdate TEXT | mesh UUID and name from backup | compare export and device state |
| NetworkRestore | networkUuid TEXT, provisionerAddress INTEGER, provisionerSequenceNumber INTEGER | unmapped | verify export mapping before use |
| NetworkStatus | networkUuid TEXT, projectId TEXT, status TEXT | unmapped | verify export mapping before use |
| NodeInfo | id TEXT, networkUuid TEXT, nodeAddress INTEGER, groupAddress INTEGER, productId TEXT | nodeAddress and defaultSceneNumber | compare export and device state |
| OccupancySensor | id TEXT, parentId TEXT, networkUuid TEXT, nodeAddress INTEGER, elementAddress INTEGER | Sensor Status | compare export and device state |
| OccupancySensorAddress | id TEXT, occupancySensorId TEXT, networkUuid TEXT, address INTEGER | unmapped | verify export mapping before use |
| OccupancySettings | id TEXT, profileId TEXT, profileTemplateId TEXT, ecoMode INTEGER, kindergartenEnabled INTEGER | unmapped | verify export mapping before use |
| PresentAmbientLightLevelSensor | id TEXT, networkUuid TEXT, nodeAddress INTEGER, elementAddress INTEGER, enabled INTEGER | Sensor Status | compare export and device state |
| Product | id TEXT, companyIdentifier INTEGER, productIdentifier INTEGER, name TEXT, type TEXT | compiled product names | compare export and device state |
| ProductFirmware | id TEXT, productId TEXT, firmwareId TEXT | unmapped | verify export mapping before use |
| Profile | id TEXT, networkUuid TEXT, sceneNumber INTEGER, sensorNightmaticSceneNumber INTEGER, parentId TEXT | scene reservation only | compare export and device state |
| ProfileTemplate | id TEXT, name TEXT, icon TEXT, description TEXT, image TEXT | unmapped | verify export mapping before use |
| Project | id TEXT, name TEXT, street TEXT, postalCode TEXT, city TEXT | unmapped | verify export mapping before use |
| ProjectMember | id TEXT, projectId TEXT, userId TEXT, role TEXT | unmapped | verify export mapping before use |
| Pushbutton | id TEXT, moduleId TEXT, instanceNumber INTEGER, name TEXT, functionSingle TEXT | unmapped | verify export mapping before use |
| PushbuttonModule | id TEXT, networkUuid TEXT, nodeAddress INTEGER, elementAddress INTEGER, buttonType TEXT | unmapped | verify export mapping before use |
| PushbuttonShareAddress | id TEXT, networkUuid TEXT, pushbuttonNodeAddress INTEGER, address INTEGER | unmapped | verify export mapping before use |
| QueuedMeshMessage | networkUuid TEXT, entityAddress INTEGER, address INTEGER, opCode INTEGER, responseOpCode INTEGER | independent volatile request queue | compare export and device state |
| ReservedSceneNumber | id TEXT, sceneId TEXT, networkUuid TEXT, sceneNumber INTEGER | scene reservation only | compare export and device state |
| scene | mesh_uuid TEXT, name TEXT, addresses TEXT, number INTEGER | local editor and live register | compare export and device state |
| ScheduledTemporaryScene | id TEXT, networkUuid TEXT, nodeAddress INTEGER, sceneId TEXT, profileId TEXT | unmapped | verify export mapping before use |
| SensorZone | id TEXT, sensorId TEXT, index INTEGER, type TEXT, name TEXT | unmapped | verify export mapping before use |
| SequencerEntry | id TEXT, networkUuid TEXT, address INTEGER, action TEXT, profileId TEXT | unmapped | verify export mapping before use |
| SubsceneConfiguration | id TEXT, networkUuid TEXT, address INTEGER, daliChannel INTEGER, lightness1 INTEGER | unmapped | verify export mapping before use |
| SystemIdInfo | work_spec_id TEXT, generation INTEGER, system_id INTEGER | unmapped | verify export mapping before use |
| TimeSettings | networkUuid TEXT, authorityNode INTEGER, upcomingTimeZoneChangeDate INTEGER, upcomingTimeZoneChangeOffset INTEGER, upcomingTaiUtcChangeDate INTEGER | gateway schedules | compare export and device state |
| Zone | id TEXT, areaId TEXT, networkUuid TEXT, groupAddress INTEGER, name TEXT | unmapped | verify export mapping before use |

## SIG server models

Page 0 evidence comes from cg1 and adapter registration. The payload examples follow the app encoders ku3.g, gu3.g and mv5.g. Each row needs confirmation on each hardware and firmware combination.

| ID | Model | Data | Gateway | Test |
|---|---|---|---|---|
|1000|OnOff|u8 + TID|read and control|output after LC disable|
|1002|Level|i16 LE + TID|unmapped|signed limits|
|1100|Sensor|MPID and raw bytes|per node, element and property|compare simultaneous elements|
|1101|Sensor Setup|property ID LE16|unmapped|settings list|
|1200/1201|Time and Setup|TAI seconds, zone and UTC delta|read and explicit sync|time source, delta and zone|
|1203/1204|Scene and Setup|LE16, TID on recall|register, recall, store, delete|verify register before and after|
|1206/1207|Scheduler and Setup|index and packed fields|register and slot reads, local writes|occupied and empty slots|
|1300|Lightness|LE16 + TID|read and control|verify actual brightness|
|1303/1306|CTL and Temperature|LE16, signed delta UV, TID|combined 1303 GET and SET with zero delta UV|temperature range|
|1307/130A/130B|HSL, Hue, Saturation|LE16 channels|combined 1307 GET and SET|channel mapping|
|130F|Light LC|mode u8|read and control|mode and output separately|
|1310|Light LC Setup|property LE16 and value|002B–003C reads, integer writes only|verify binding and readback|

Generic OnOff, Lightness and Recall use one-byte TIDs. The app writes transition and delay together when present. The gateway uses short unacknowledged writes, repeats the same transaction and verifies by reading state. Its queue coalesces superseded output requests. A reply must match the source, request, status and property for completion. An SDK failure can lack a status. The app queue transaction ID is independent of the model TID. Exact app retries and deadlines are unknown. Retain the gateway watchdogs and adaptive timeouts in steinel_nodes.cpp. Run make check for transport, queue, lost reply, slow network, L 840 and recovery simulations.

Local schedules and editor backups have no proven one-to-one app equivalent. Validate them by export and restore in a separate network. Native ESPHome entities and authenticated HTTP diagnostics are gateway features. Test availability and identity after reboot.

## Vendor properties v1

The gateway exposes reads only. The Manager's offline simulator accepts
47 scalar subsets and three address lists for model `0563:1001`. Its
catalog covers all 52 fields.
The simulator does not use a gateway, a Connect account or a Mesh key.
A successful synthetic readback tests packet handling. It cannot establish
support, persistence or a safe operating range on a particular product.

### Access messages

| Message | Opcode and company | Parameters | Connect source |
|---|---|---|---|
| GET | `C4 63 05` | Property ID, little-endian uint16 | `ws5.<init>(xy,vs5)` |
| SET | `C5 63 05` | Same ID followed by the typed bytes | `ly3.i` at 0x500, `ws5.<init>(xy,vs5,se2)` |
| STATUS | `C7 63 05` | Same ID, optionally followed by the value | `xje.a`, `bt5.<init>`, `at5.o`, `iq3.o` |

These are Access payloads before transport processing. Reject any other
opcode, company or property in a response. An ID alone means no value.
For example, Eco Mode uses `C4 63 05 05 00` to read, `C5 63 05 05 00 01` to
simulate enabling it and `C7 63 05 05 00 01` to report enabled. A client
still has to check source, binding and freshness outside the byte codec.

The separate sensor model `0563:1003` uses `DC 63 05` without parameters
and `DD 63 05` for status. Only status registrations are known here for
1005, 1009, 100D and 100E.

### Per-property evidence

The SET column identifies the adapter's `.i` method and the hexadecimal
offset of its `at5` constructor call in `pz6.g`, in DEX code units.
The decoder column follows the separate `iq3.o` registration.
Use the property ID assigned by `vs5.<clinit>` on the wire. The enum
ordinal is only an index into the app's dispatch table.

| ID | App enum | Decoder | SET adapter @ offset | Simulator input | Wire value |
|---|---|---|---|---|---|
|0x0001|CONDITIONAL_LUX_MEASUREMENT|iq3.f|`qq5` @ 8e9|0–1|u8|
|0x0002|CL_DEACTIVATE|iq3.f|`mq5` @ 8f4|0–1|u8|
|0x0003|PRESENTATION_OFF_ENABLE|iq3.f|`rs5` @ 901|0–1|u8|
|0x0004|PRESENTATION_ON_ENABLE|iq3.f|`ts5` @ 90c|0–1|u8|
|0x0005|ECO_MODE_ENABLE|iq3.f|`xq5` @ 917|0–1|u8|
|0x0006|NEIGHBOURGROUPS_ENABLE|iq3.f|`es5` @ 922|0–1|u8|
|0x0007|NEIGHBOURGROUP_ON_LIGHTNESS|iq3.f|`cs5` @ 92d|blocked|hd8 SET, Boolean STATUS|
|0x0008|KINDERGARTEN_FUNKTION_TIME|pgc|`rr5` @ 938|0–16777 whole seconds|u24 LE ×1000|
|0x0009|BACKLIGHT_RUN_ON|hd8|`cq5` @ 943|raw 0–65535|u16 LE|
|0x000A|BACKLIGHT_BASELIGHT|hd8|`yp5` @ 94e|raw 0–65535|u16 LE|
|0x000B|BACKLIGHT_NEIGHBOURGROUP_ON|hd8|`aq5` @ 959|raw 0–65535|u16 LE|
|0x000C|BASELIGHT_SETTING|p23|`gq5` @ 8dc|enum 0–2|u8|
|0x000D|IMPULE_MODE_ENABLE|iq3.f|`pr5` @ 8d1|0–1|u8|
|0x000E|TAGBETRIEB|iq3.f|`pt5` @ 8c4|0–1|u8|
|0x000F|LUX_TEACH_SCENE_NUMBER|v51|`gr5` @ 8b9|scene 1–65534|u16 LE|
|0x0010|TEST_MODE_SCENE_NUMBER|v51|`gr5` @ 8a9|scene 1–65534|u16 LE|
|0x0011|BRIGHTNESS_SWITCH_OFF|p23|`kq5` @ 898|enum 0–2|u8|
|0x0012|HLK_OUTPUT_ACTIVE|p23|`lr5` @ 88d|enum 0–2|u8|
|0x0013|HLK_DELAY_TIME|pgc|`jr5` @ 882|0–16777 whole seconds|u24 LE ×1000|
|0x0014|HLK_SWITCH_ON_DELAY|pgc|`nr5` @ 878|0–16777 whole seconds|u24 LE ×1000|
|0x0015|ACTIVE_SCENE_NUMBER|v51|`yc5` @ 969|scene 1–65534|u16 LE|
|0x0016|NIGHTMATIC_MODE|iq3.f|`gs5` @ 974|blocked|mu6 SET, Boolean STATUS|
|0x0017|CONSTANT_LIGHT_HYSTERESIS|ip4|`sq5` @ 981|0–167772 whole lux|u24 LE ×100|
|0x0018|DC_MODE_LIGHTNESS|hd8|`uq5` @ 98e|raw 0–65535|u16 LE|
|0x0019|OWN_GROUP_ADDRESS|v51|`gr5` @ 99d|group C000–FEFF hex|u16 LE|
|0x001A|SUB_SCENE_1_LIGHTNESS|hd8|`ft5` @ 9a8|raw 0–65535|u16 LE|
|0x001B|SUB_SCENE_2_LIGHTNESS|hd8|`ht5` @ 9b5|raw 0–65535|u16 LE|
|0x001C|SUB_SCENE_3_LIGHTNESS|hd8|`jt5` @ 9c2|raw 0–65535|u16 LE|
|0x001D|SUB_SCENE_4_LIGHTNESS|hd8|`lt5` @ 9cf|raw 0–65535|u16 LE|
|0x001E|SUB_SCENE_5_LIGHTNESS|hd8|`nt5` @ 9dc|raw 0–65535|u16 LE|
|0x001F|DEFAULT_SCENE_NUMBER|v51|`yc5` @ 9ee|scene 1–65534|u16 LE|
|0x0020|CL_DIM_MODE|p23|`oq5` @ 9f9|enum 0–1|u8|
|0x0021|NM_DIM_MINIMUM_LIGHTNESS|hd8|`ms5` @ a04|raw 0–65535|u16 LE|
|0x0022|NM_DIM_LUX_THRESHOLD_MIN|ip4|`ks5` @ a0f|0–167772 whole lux|u24 LE ×100|
|0x0023|NM_DIM_LUX_THRESHOLD_MAX|ip4|`is5` @ a1a|0–167772 whole lux|u24 LE ×100|
|0x0027|FOLDING_DOOR1_SCENE_NUMBER|v51|`yc5` @ a2a|scene 1–65534|u16 LE|
|0x0028|FOLDING_DOOR1_LIGHT_SENSOR_ADDRESS|v51|`yc5` @ a3a|unicast 0001–7FFF hex|u16 LE|
|0x0029|FOLDING_DOOR1_MEMBER_ADDRESSES|sg0|`yc5` @ a4a|0–5 unique unicast addresses|5 × u16 LE, zero padded|
|0x002A|FOLDING_DOOR2_SCENE_NUMBER|v51|`yc5` @ a5a|scene 1–65534|u16 LE|
|0x002B|FOLDING_DOOR2_LIGHT_SENSOR_ADDRESS|v51|`yc5` @ a6a|unicast 0001–7FFF hex|u16 LE|
|0x002C|FOLDING_DOOR2_MEMBER_ADDRESSES|sg0|`yc5` @ a7a|0–5 unique unicast addresses|5 × u16 LE, zero padded|
|0x002D|FOLDING_DOOR3_SCENE_NUMBER|v51|`gr5` @ a89|scene 1–65534|u16 LE|
|0x002E|FOLDING_DOOR3_LIGHT_SENSOR_ADDRESS|v51|`yc5` @ a99|unicast 0001–7FFF hex|u16 LE|
|0x002F|FOLDING_DOOR3_MEMBER_ADDRESSES|sg0|`gr5` @ aa8|0–5 unique unicast addresses|5 × u16 LE, zero padded|
|0x0030|LABORATORY_FUNCTION|iq3.f|`tr5` @ ab3|0–1|u8|
|0x0031|SMOOTH_SCENE_TRANSITION|p23|`ct5` @ abe|enum 0–1|u8|
|0x0032|MANUAL_OVERWRITE_PROTECT_ENABLE|iq3.f|`wr5` @ ac9|0–1|u8|
|0x0033|MAX_LIGHTNESS|hd8|`yr5` @ ad3|raw 0–65535|u16 LE|
|0x0034|MIN_LIGHTNESS|hd8|`as5` @ adf|raw 0–65535|u16 LE|
|0x0035|PB_IGNORE_MIN_MAX_LIGHTNESS_ENABLE|iq3.f|`ps5` @ aea|0–1|u8|
|0x0036|BRIGHTNESS_INDEPENDENT_NEIGHBOR_GROUP_FUNCTION_ENABLE|iq3.f|`iq5` @ af5|0–1|u8|
|0x0037|BASELIGHT_AFTER_SUBSCENE_END_ENABLE|iq3.f|`eq5` @ b00|0–1|u8|

### Codec limits and source checks

The comparison uses the `classes.dex` member of `de.steinel.connect.apk`,
SHA-256 `22e4234ee38d3c206150a9be17897f23b0ab059e4192ad63dc98b8d74182da79`
for the DEX. Start at `dee.d` and the model registrations in `pz6.g`.
Follow the adapter passed into `at5` through `bd0.n`, `ly3.i` and
`se2.a`. Compare its serializer with the decoder selected by `iq3.o`.
The little-endian order is visible in `ou0.X`, `sne.a` and `v75.j`.

- `zj0(boolean)` uses `b1.i` at 0x50c. `iq3.f` tests the first byte
  for equality with 1. Accept exactly one byte containing 0 or 1.
- `hd8(int)` uses `b1.i` at 0x035 and `ax7.o` at 0x3c0. Values are
  unsigned raw levels. A range of 0–65535 describes the representation
  only. A given profile may use just the endpoints or adjust a percentage.
- `p23(Enum)` uses `ue2.i` at 0x14e and `aq1.o` at 0x0c5. Both use
  `nu0.getId()`. The three-value enums are `ud0` (0x0C), `so0` (0x11)
  and `ag4` (0x12). The two-value enums are `v21` (0x20) and `rfb` (0x31).
  IDs start at zero. `mu6` for 0x16 includes PWM and voltage modes 2
  and 3. A Boolean response cannot recover these IDs.
- `pgc` pairs `xqb.i` at 0x054 with `ax7.o` at 0x100. `ip4` pairs
  `b1.i` at 0x351 with `hb.o` at 0x080. The integer subset multiplies
  by 1000 or 100 exactly. Reject fractions, remainders and the all-ones
  sentinel. No rounding is applied.
- `gr5.i` and `yc5.i` are shared dispatchers. `v51(Integer)` chooses a
  two-byte SET in `hb.o` at 0x394. The width-dependent `ib.g` branch at
  0x229 also handles longer replies. Accept only the matching two-byte
  form. Exclude zero, 65535 and addresses outside the indicated Mesh
  domain. The simulator does not resolve scene or group membership.
- `mm3.x` selects `et5.L`, `et5.O` or `et5.R` for the folding door.
  `sg0(List)` limits the list to five entries and allocates ten bytes.
  `hb.o` at 0x4e5 writes little-endian pairs in order and pads with
  zero pairs. `ib.g` at 0x29a reads pairs through `loe.f`, skipping
  zeros. The simulator accepts only unique unicast addresses 1–32767
  and trailing padding. Ten zeros represent an empty list. A missing
  payload still represents no value. The simulator does not validate
  actual group membership or authorize replacing a list on a device.

The independent fixtures in `lichtpfad_manager/tests/test_vendor_codec.py`
specify complete C5 payloads for all 50 supported fields. They are
synthetic examples derived from the app paths above. They do not
represent recorded radio exchanges.

## Reproducing the Connect 4.2.3-101 comparison

Run `LICHTPFAD_SOURCES=/private/connect make manager-check` with the original
XAPK, schema JSON and property CSV in that directory. The XAPK SHA-256 is
`a93a6349cbc1e3257a7b6efc74e210fad4ec390ee16cb1eea7cde05ec01ba778`.
The test checks the embedded APK against the schema digest, five German UI
terms, 52 property IDs with names and decoders, and the documented fields
for 36 of the 38 Steinel sections. Location and version have no table
comparison. The public test compares all 52 rows here with the C++ catalog.

### Neighbour group example

For property 0x0007, the Access GET is `C4 63 05 07 00`. A status of
`C7 63 05 07 00` alone means no value. Preserve that distinction from zero.
The app's profile path adjusts brightness for the product before rounding
a percentage onto 0–65535. Its separate backlight path uses 0 or 65535
for 0x000B. The registered 0x0007 status decoder tests a single byte.
These observations do not establish a reversible encoding. Keep writes
disabled until readback is verified per element, product and firmware.

### Product firmware

Join product records through product-firmware associations to candidate
firmware records. Check target dependencies in `minVersions` before selecting
a candidate. The observed comparison logic is incomplete. A higher version
or reachable download alone cannot establish compatibility. Keep Nordic
BLE DFU separate from Mesh configuration and gateway OTA.
