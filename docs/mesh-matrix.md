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

Evidence for 0563:1001 comes from vs5, iq3.o, ws5 and bt5. GET uses C4 63 05 and the little-endian property ID. C7 63 05 with only the ID has no value. Model 0563:1003 uses DC 63 05 without parameters and DD 63 05 for status. Only status registrations are known for 1005, 1009, 100D and 100E.

| ID | App enum | Decoder | Format | Gateway | Validation |
|---|---|---|---|---|---|
|0x0001|CONDITIONAL_LUX_MEASUREMENT|iq3.f|first byte equals 1|diagnostic only|verify length, scaling and support|
|0x0002|CL_DEACTIVATE|iq3.f|first byte equals 1|diagnostic only|verify length, scaling and support|
|0x0003|PRESENTATION_OFF_ENABLE|iq3.f|first byte equals 1|diagnostic only|verify length, scaling and support|
|0x0004|PRESENTATION_ON_ENABLE|iq3.f|first byte equals 1|diagnostic only|verify length, scaling and support|
|0x0005|ECO_MODE_ENABLE|iq3.f|first byte equals 1|diagnostic only|verify length, scaling and support|
|0x0006|NEIGHBOURGROUPS_ENABLE|iq3.f|first byte equals 1|diagnostic only|verify length, scaling and support|
|0x0007|NEIGHBOURGROUP_ON_LIGHTNESS|iq3.f|first byte equals 1|diagnostic only|verify length, scaling and support|
|0x0008|KINDERGARTEN_FUNKTION_TIME|pgc|3-byte scaled|diagnostic only|verify length, scaling and support|
|0x0009|BACKLIGHT_RUN_ON|hd8|2-byte integer|diagnostic only|verify length, scaling and support|
|0x000A|BACKLIGHT_BASELIGHT|hd8|2-byte integer|diagnostic only|verify length, scaling and support|
|0x000B|BACKLIGHT_NEIGHBOURGROUP_ON|hd8|2-byte integer|diagnostic only|verify length, scaling and support|
|0x000C|BASELIGHT_SETTING|p23|enum u8|diagnostic only|verify length, scaling and support|
|0x000D|IMPULE_MODE_ENABLE|iq3.f|first byte equals 1|diagnostic only|verify length, scaling and support|
|0x000E|TAGBETRIEB|iq3.f|first byte equals 1|diagnostic only|verify length, scaling and support|
|0x000F|LUX_TEACH_SCENE_NUMBER|v51|variable integer|diagnostic only|verify length, scaling and support|
|0x0010|TEST_MODE_SCENE_NUMBER|v51|variable integer|diagnostic only|verify length, scaling and support|
|0x0011|BRIGHTNESS_SWITCH_OFF|p23|enum u8|diagnostic only|verify length, scaling and support|
|0x0012|HLK_OUTPUT_ACTIVE|p23|enum u8|diagnostic only|verify length, scaling and support|
|0x0013|HLK_DELAY_TIME|pgc|3-byte scaled|diagnostic only|verify length, scaling and support|
|0x0014|HLK_SWITCH_ON_DELAY|pgc|3-byte scaled|diagnostic only|verify length, scaling and support|
|0x0015|ACTIVE_SCENE_NUMBER|v51|variable integer|diagnostic only|verify length, scaling and support|
|0x0016|NIGHTMATIC_MODE|iq3.f|first byte equals 1|diagnostic only|verify length, scaling and support|
|0x0017|CONSTANT_LIGHT_HYSTERESIS|ip4|3-byte scaled|diagnostic only|verify length, scaling and support|
|0x0018|DC_MODE_LIGHTNESS|hd8|2-byte integer|diagnostic only|verify length, scaling and support|
|0x0019|OWN_GROUP_ADDRESS|v51|variable integer|diagnostic only|verify length, scaling and support|
|0x001A|SUB_SCENE_1_LIGHTNESS|hd8|2-byte integer|diagnostic only|verify length, scaling and support|
|0x001B|SUB_SCENE_2_LIGHTNESS|hd8|2-byte integer|diagnostic only|verify length, scaling and support|
|0x001C|SUB_SCENE_3_LIGHTNESS|hd8|2-byte integer|diagnostic only|verify length, scaling and support|
|0x001D|SUB_SCENE_4_LIGHTNESS|hd8|2-byte integer|diagnostic only|verify length, scaling and support|
|0x001E|SUB_SCENE_5_LIGHTNESS|hd8|2-byte integer|diagnostic only|verify length, scaling and support|
|0x001F|DEFAULT_SCENE_NUMBER|v51|variable integer|diagnostic only|verify length, scaling and support|
|0x0020|CL_DIM_MODE|p23|enum u8|diagnostic only|verify length, scaling and support|
|0x0021|NM_DIM_MINIMUM_LIGHTNESS|hd8|2-byte integer|diagnostic only|verify length, scaling and support|
|0x0022|NM_DIM_LUX_THRESHOLD_MIN|ip4|3-byte scaled|diagnostic only|verify length, scaling and support|
|0x0023|NM_DIM_LUX_THRESHOLD_MAX|ip4|3-byte scaled|diagnostic only|verify length, scaling and support|
|0x0027|FOLDING_DOOR1_SCENE_NUMBER|v51|variable integer|diagnostic only|verify length, scaling and support|
|0x0028|FOLDING_DOOR1_LIGHT_SENSOR_ADDRESS|v51|variable integer|diagnostic only|verify length, scaling and support|
|0x0029|FOLDING_DOOR1_MEMBER_ADDRESSES|sg0|address list|diagnostic only|verify length, scaling and support|
|0x002A|FOLDING_DOOR2_SCENE_NUMBER|v51|variable integer|diagnostic only|verify length, scaling and support|
|0x002B|FOLDING_DOOR2_LIGHT_SENSOR_ADDRESS|v51|variable integer|diagnostic only|verify length, scaling and support|
|0x002C|FOLDING_DOOR2_MEMBER_ADDRESSES|sg0|address list|diagnostic only|verify length, scaling and support|
|0x002D|FOLDING_DOOR3_SCENE_NUMBER|v51|variable integer|diagnostic only|verify length, scaling and support|
|0x002E|FOLDING_DOOR3_LIGHT_SENSOR_ADDRESS|v51|variable integer|diagnostic only|verify length, scaling and support|
|0x002F|FOLDING_DOOR3_MEMBER_ADDRESSES|sg0|address list|diagnostic only|verify length, scaling and support|
|0x0030|LABORATORY_FUNCTION|iq3.f|first byte equals 1|diagnostic only|verify length, scaling and support|
|0x0031|SMOOTH_SCENE_TRANSITION|p23|enum u8|diagnostic only|verify length, scaling and support|
|0x0032|MANUAL_OVERWRITE_PROTECT_ENABLE|iq3.f|first byte equals 1|diagnostic only|verify length, scaling and support|
|0x0033|MAX_LIGHTNESS|hd8|2-byte integer|diagnostic only|verify length, scaling and support|
|0x0034|MIN_LIGHTNESS|hd8|2-byte integer|diagnostic only|verify length, scaling and support|
|0x0035|PB_IGNORE_MIN_MAX_LIGHTNESS_ENABLE|iq3.f|first byte equals 1|diagnostic only|verify length, scaling and support|
|0x0036|BRIGHTNESS_INDEPENDENT_NEIGHBOR_GROUP_FUNCTION_ENABLE|iq3.f|first byte equals 1|diagnostic only|verify length, scaling and support|
|0x0037|BASELIGHT_AFTER_SUBSCENE_END_ENABLE|iq3.f|first byte equals 1|diagnostic only|verify length, scaling and support|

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
