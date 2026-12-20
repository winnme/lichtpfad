# ADR-20261220-lamp-firmware

## Kontext

Manager 1.4.0 prüft verfügbare Leuchtenversionen. Gateway 2.10.0 prüft eine lokale Referenzdatei. Die Freigabe zur Übertragung fehlt.

## Problemdefinition

Der Herstellerkatalog liefert Kandidaten. Ein Produktname genügt nicht zur eindeutigen Zuordnung eines Bootloaders. Auch ein identisches Paket belegt keine Kompatibilität zum angeschlossenen Gerät.

## Kriterienkatalog

Betriebssicherheit, überprüfbare Zuordnung und Speicherbedarf bestimmen die Entscheidung. Bewertet wird von 1 bis 5, höhere Werte sind besser.

## Top 3 Varianten

### 1) Getrennte Prüfung und Freigabe (gewählt)

SQLite hält Katalog und Prüfhistorie. Der Manager ermittelt lokale Adapter über dbus-fast und BlueZ ohne zusätzliche Hostprogramme. Der ESP32 prüft einen festen SHA-256-Wert im Datenstrom.

### 2) Vollständiger Paketcache auf dem Gateway

Belegt Flash und konkurriert mit der Gateway-OTA. Die Kompatibilitätsprüfung bleibt erforderlich.

### 3) Nur Versionsnummern vergleichen

Erkennt keine inkompatiblen Hardwarestände und Zielabhängigkeiten.

## Tabellarische Gegenüberstellung

| Kriterium | Gewicht | Getrennt | ESP-Cache | Versionsvergleich |
|---|---:|---:|---:|---:|
| Sicherheit | 50 % | 5 | 3 | 1 |
| Zuordnung | 30 % | 4 | 4 | 1 |
| Speicher | 20 % | 5 | 1 | 5 |

## Gewichtete Bewertung

Die gewichteten Summen betragen 4,7, 2,9 und 1,8 Punkte.

## Begründete Entscheidung

Der [Katalog](https://connectapp.steinel.de/api/changes?force_full_personal_sync=false&force_full_translation_sync=false) nennt für 1379/6999 die Versionen 1.7.0 und 1.9.0. Ziel 0, Hardware 0 und Bootloader 7 sind Katalogangaben für 1.9.0. Eine fehlende Hardwareangabe bleibt unbekannt. Die beiden gemeldeten Leuchten mit 1.9.0 benötigen derzeit kein neueres Paket.

Die lokale STEINEL-ANALYSE.md zu Connect 4.2.3-101 beschreibt die Auswahl in `fa3.d`, den Zweig `jb3.v` und die Übergabe an Nordic `DfuServiceInitiator.setZip` in `ui.v`. Der aktuelle Katalog enthält teilweise `minVersions`. Unbekannte Zielabhängigkeiten verhindern die Freigabe. Die [Referenzdatei](https://firmware.steinel.de/connect/XLEDspot_series/Single/app_6999_XLED_Spot_Single_1.9.0.sfu) hat 251928 Byte und SHA-256 `85ac24fb2e2cde0fdec3b3220e2ddae3cba1ffb9b49c384305691cab966a9093`. Das Manifest verweist auf XLED_Spot.bin und XLED_Spot.dat. Die Hashprüfung bestätigt ausschließlich die Dateiidentität.

## Konsequenzen

Die Liste bestätigter Übergänge bleibt leer. Die [Core-API](https://contributors.home-assistant.io/apps/communication/) dient der deduplizierten Benachrichtigung. Der [Systembus](https://contributors.home-assistant.io/apps/reference/configuration/) liefert im Manager die lokalen Adapter und zwischengespeicherten Beobachtungen. Ein separates [Laborwerkzeug](../dfu-lab.md) kann auf ausdrücklichen Aufruf die GATT-Dienste einer einzelnen Testleuchte prüfen. Der Probelauf verwendet einen virtuellen Empfänger, damit sich Originalpakete und Abbrüche ohne Eingriff in ein Mesh untersuchen lassen.

Vor einer Freigabe an einer separaten Testleuchte müssen Moduswechsel, eindeutige Bootloader-Identität, GATT-Dienste, Übertragungsparameter, Signaturprüfung und Wiederanlauf nach Abbruch belegt sein. Anschließend Versionsrücklesung, Mesh-Zugehörigkeit und Einstellungen prüfen. Erst dann Übertragung mit Einzelbestätigung je Gerät und Version, gegenseitiger Sperre, Fortschritt, Fehlerprotokoll und Abschlussprüfung implementieren und abnehmen. Auf beiden Boards Funkbetrieb, Heap und mindestens 1024 Byte HTTP-Stackreserve unter Last messen.
