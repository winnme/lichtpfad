# Spot ONE SC – Firmware-Probelauf

Stand 20.12.2026 · Manager 1.4.0 · Gateway 2.10.0

**Freigegeben im Code sind die lokale Simulation und die Paketprüfung.** Kein Endpunkt schreibt eine Leuchte. Die beiden gemeldeten Geräte laufen bereits mit 1.9.0. Für den ersten echten Versionswechsel wird ein getrenntes Testgerät mit einer älteren, kompatiblen Originalversion benötigt. Kein Downgrade zur Vorbereitung eines Tests.

## Probelauf ohne Funk

Im Manager unter **Firmware → DFU-Probelauf** das [Originalpaket 1.9.0](https://firmware.steinel.de/connect/XLEDspot_series/Single/app_6999_XLED_Spot_Single_1.9.0.sfu) herunterladen, die lokale SFU-Datei wählen und **Probelauf starten**. Der Browser schickt die Datei an den eigenen Manager. Dieser prüft den hinterlegten Hash vor dem Öffnen des ZIP-Archivs und überträgt die zwei Nutzdatenströme an einen simulierten Empfänger im Arbeitsspeicher. Die Datei wird nicht gespeichert.

Für denselben Test mit zusätzlicher Prüfung des Gateway-Codes im Projektverzeichnis die [Manager-Testumgebung](../lichtpfad_manager/README.md#development) aktivieren. Benötigt werden außerdem ein C++17-Compiler und OpenSSL-Entwicklungsdateien für den Hosttest.

```sh
make dfu-test SFU=/pfad/zur/app_6999_XLED_Spot_Single_1.9.0.sfu
```

Der Test verwendet die lokale Datei. Die normale CI verwendet synthetische Daten. Herstellerdateien und App-Code gehören nicht in das Repository.

| Messwert mit Originaldatei | Ergebnis |
|---|---:|
| SFU | 251928 Byte |
| Initialisierungsdaten | 142 Byte |
| Anwendung | 251308 Byte |
| Simulierte Objekte | 1 Kommando und 62 Datenobjekte |
| Nutzdatenpakete mit maximal 20 Byte | 12586 |
| CRC32 der Anwendung | `ed5d1ac6` |

Die Simulation nimmt maximal 256 Byte pro Kommando und 4096 Byte pro Datenobjekt an. Die Größe wird über Select abgefragt. Für jedes Objekt folgen Create, Nutzdaten, kumulativer CRC32- und Offsetvergleich sowie Execute. Ein Fehler stoppt den Test. Ein neuer Versuch beginnt mit einem frischen virtuellen Empfänger. Ein Teilzustand am echten Gerät erfordert eine gesonderte Prüfung. Das Modell bildet weder Funkzeiten noch die Prüfung des Herstellerschlüssels im Bootloader ab.

### Lokaler Prüfnachweis

Mit der echten Datei 1.9.0 stimmten die empfangenen Bytes bei sechs simulierten Objektgrößen von 256 bis 8192 Byte überein. Das separate Paket 1.7.0 wurde abgewiesen. Ein Browserlauf mit deutschem Manager und lokalem FastAPI-Backend bei simuliertem Ingress ergab denselben CRC32-Wert wie die Container für amd64 und arm64. Die Fehlertests decken falsche Prüfsummen, Offsets und Antwortcodes, unvollständige Antworten, Verbindungsabbruch und einen bereits belegten Empfänger ab.

Der Hosttest kompiliert die C++-Routinen aus steinel_web.cpp mit HTTP-Testobjekten und OpenSSL anstelle des ESP-IDF-Hashmoduls. Er prüft mehrere Blockgrößen, eine geänderte Datei, Abbruch und erneuten Upload. Auf einem installierten Gateway ist die [Paketprüfung](mesh-api-v2.md#lamp-firmware-validation-in-2100) separat unter den Gerätedetails verfügbar.

## Befunde zur Steinel-App

Untersucht wurde Connect 4.2.3-101. Das Basis-APK hatte SHA-256 `cdfdcc23a8bed1f1e9b284fb7638c8d354bf9f929dfe224df52023c69cadf753`. Die folgenden Bezeichner gelten für diese Version. Für nicht vollständig dekompilierte Methoden wurden die DEX-Anweisungen mit JADX 1.5.3 im Fallback-Modus geprüft.

| Fundstelle | Beobachtung |
|---|---|
| `j53.b`, `loe`, `zg6` | Herstellerdaten 0x0563, zwei Formate für Anwendung und SfuTg, Little Endian |
| `k53.a`, `k53.d` | Ziel 0 für die Anwendung, Ziel 5 für die Bootloaderversion. SfuTg und ein produktabhängiger älterer DFU-Name werden berücksichtigt. |
| `fa3.d`, `i93`, `jb3.v` | Auswahl anhand der Versionen und Zielabhängigkeiten. Bei useDfu wird die lokale Datei an den Nordic-Zweig übergeben. |
| `ui.v`, Fall 4 | ZIP über Android FileProvider. KeepBond, ForceDfu und Paketquittungen deaktiviert. Der konfigurierte Quittungsabstand 12 aktiviert keine Quittungen. 400 ms Objektvorbereitung und 5000 ms Neustartzeit. Die App erlaubt auch den experimentellen Buttonless-Pfad. |
| `v3e.a`, `DfuDefaultDeviceSelector` | Ausgangsadresse und Variante mit erhöhtem letzten Oktett. Beide sind allein als Identitätsbeleg unzureichend. |
| `DfuServiceProvider` | Prüfreihenfolge mit und ohne Bond Sharing, Secure DFU, Legacy Buttonless, Legacy DFU, optional Experimental. Das Vorhandensein im APK belegt keine Unterstützung durch eine konkrete Lampe. |

### Bluetooth-Daten

Die Offsets beginnen direkt nach der Herstellerkennung. Hardware, Bootloader und Hash-ID mit Wert null gelten in der App als unbekannt. Die Hash-ID hat nur 16 Bit. Es erfolgt keine automatische Zuordnung zu einer Mesh-UUID.

| Feld | Anwendung | SfuTg |
|---|---|---|
| Produkt-ID | 0–1 | 0–1 |
| Firmware | 2–4 | fehlt |
| Bootloader | 5 | 2 |
| Hardware | 6 | 5, falls vorhanden |
| Hash-ID | 7–8 | 3–4 |

Das [Nordic-Protokoll](https://docs.nordicsemi.com/r/bundle/nrf5_sdk_v13.1.0/page/lib_dfu_transport_ble.html) und die eingebettete Bibliothek unterscheiden den Dienst FE59 und die Merkmale mit Suffix `-f315-4f60-9fb8-838830daea50`. Der Kontrollpunkt beginnt mit `8ec90001`, der Paketkanal mit `8ec90002`. Die Merkmale `8ec90003` und `8ec90004` kennzeichnen die Startvarianten ohne und mit Bond Sharing. Die Bibliothek erwartet bei diesen Varianten Indications und eine Bestätigung des Moduswechsels. Die Diagnose erkennt auch Legacy und Experimental. Sie löst keine dieser Varianten aus.

### Paket und Kompatibilität

Das [Nordic-Schema](https://github.com/NordicSemiconductor/pc-nrfutil/blob/master/nordicsemi/dfu/dfu-cc.proto) beschreibt die signierte Initialisierungsnachricht. Im Referenzpaket stehen die Anwendungskennung 10900, Nordic-Hardwarewert 52, SoftDevice-Anforderung 0xCB, Typ Application, kein Debug-Flag und eine 64-Byte-Signatur vom Typ ECDSA P-256/SHA-256. Der SHA-256 der BIN stimmt mit der umgekehrten Bytefolge im Init-Kommando überein. Das Vergleichspaket 1.7.0 enthält 10700, 52 und 0xCB. Die Paketkennung 52 ist kein Nachweis der Steinel-Hardwarevariante. Der Katalogwert 0 und die Bootloaderangabe 7 erlauben keine automatische Freigabe. Der öffentliche Herstellerschlüssel ist für eine unabhängige Signaturprüfung hier nicht belegt.

## Erster separater Hardwaretest

1. Eine einzelne Testleuchte im isolierten Netz mit dediziertem Bluetooth-Adapter verwenden. Ausgangszustand mit Hersteller-App, Gerätekennung, Firmware, Hardware, Bootloader, Mesh-Zugehörigkeit und Einstellungen dokumentieren.
2. Unter **Firmware → Bluetooth** die Einträge des lokalen BlueZ-Caches prüfen. Der Cache kann veraltet sein. Sichtbarkeit, RSSI, Adresssuffix und Hash-ID allein reichen zur Identifikation nicht aus.
3. Auf einem Linux-Laborrechner mit BlueZ und den Python-Abhängigkeiten des Managers kann das folgende Werkzeug ein bereits in BlueZ bekanntes Gerät prüfen. Den Platzhalter durch die vollständige Bluetooth-Adresse der Testleuchte ersetzen. Der erste Aufruf liest nur den Cache. Der zweite öffnet bei Bedarf eine temporäre Verbindung zur Diensterkennung. Er setzt einen exklusiven Laboradapter voraus, weil BlueZ bei einem Timeout eine angefangene Verbindung abbrechen muss. Bestehende Verbindungen lässt das Werkzeug bestehen.

```sh
python3 lichtpfad_manager/bluez_probe.py --adapter hci0 --address AA:BB:CC:DD:EE:FF
python3 lichtpfad_manager/bluez_probe.py --adapter hci0 --address AA:BB:CC:DD:EE:FF --connect-lab
```

4. Bei unbekannter Hardware, mehreren möglichen Geräten, unaufgelösten Diensten oder widersprüchlichen Kennungen anhalten. Die Kandidatenanzeige ist keine Freigabe. Das Werkzeug ruft keine GATT-Schreiboperation auf.
5. Vor einem eigenen Schreibtest den tatsächlichen Übergang und die Rückkehr über einen gesondert freigegebenen Hersteller-Test nachvollziehen. Wiedererkennung, Signaturannahme, Wiederanlauf nach Abbruch und Erhalt von Mesh und Einstellungen prüfen. Auch ein Reset-Hinweis im Katalog muss vorab ausgewertet werden.
6. Erst mit diesen Belegen und gesonderter Freigabe einen realen Transport anbinden. Vor dem Start genau eine Geräte- und Versionsbestätigung einholen. Die Freigabe nach Abbruch verwerfen. Erfolg erfordert die neu gelesene Zielversion derselben Leuchte sowie eine Kontrolle von Mesh und Einstellungen.
