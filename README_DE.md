![Lichtpfad](docs/images/lichtpfad.svg)

[English](README.md) · **Deutsch** · [Français](README_FR.md) · [Polski](README_PL.md)

# Lichtpfad

Mit Lichtpfad steuerst du Leuchten und Sensoren aus Steinel Connect im eigenen Netz. Ein ESP32 verbindet dein Bluetooth Mesh mit dem Browser und auf Wunsch mit Home Assistant. Nach dem Import funktioniert die tägliche Steuerung lokal.

[Demo ausprobieren](demo/README.md) · [Geräte prüfen](docs/DEVICE_COMPATIBILITY.md) · [Firmware herunterladen](https://github.com/winnme/lichtpfad/releases/latest) · [Fehler melden](https://github.com/winnme/lichtpfad/issues)

![Lichtpfad Gateway mit neun simulierten Geräten, Schaltern und Dimmern](docs/images/steinel-web-interface.png)

## Ohne Hardware ausprobieren

Starte mit Node.js 24 im Projektverzeichnis `node demo/serve.cjs`. Öffne die [lokale Demo](http://127.0.0.1:8765/), dimme eine Leuchte in der Gruppe Garage und rufe eine Szene ab. Beim Neustart des Servers werden die Beispieldaten zurückgesetzt.

## Gateway einrichten

Du brauchst einen **ESP32-C3, ESP32-WROOM-32 oder ESP32-S3 mit mindestens 4 MB Flash oder einen ESP32-C5, C6, C61 oder S31 mit mindestens 8 MB**, ein USB-Datenkabel, 2,4-GHz-WLAN und Zugriff auf dein Steinel-Connect-Netz. Ein Gateway verwaltet ein Netz mit bis zu 16 importierten Geräten.

Du nutzt bereits eine ältere Version? Lies vor dem Update die [Anleitung zum Umstieg](docs/migration.md).

Ein leeres Gateway mit 3.1.0 [vor dem ersten Start koppeln](lichtpfad_manager/README.md#pair-archive-storage-on-a-blank-usb-test-board). Öffne die Steinel-Sicherung im Lichtpfad Manager und prüfe die Mesh-Einrichtung. Bei OTA bleiben bestehende Einstellungen erhalten. Versionen bis rc.6 akzeptieren JSON unter **Mesh-Netzwerk**.

1. Lade unter [Releases](https://github.com/winnme/lichtpfad/releases/latest) die passende `-factory.bin` für dein Board. Installiere sie per USB über [ESPHome Web](https://web.esphome.io/). Fehlt das passende Abbild, kannst du die [Firmware selbst bauen](docs/guide.md).
2. Verbinde dich mit dem Zugangspunkt des Gateways über das Passwort `12345678` und wähle dein WLAN. Öffne die vom Router vergebene IP-Adresse. Melde dich mit `admin` und `12345678` an. Ändere das Passwort sofort unter **System → Administratorzugang**.
3. Wähle unter **Geräte → Geräte auswählen** deine Geräte aus und bestätige den Neustart. Ein Klick auf den Gerätenamen öffnet Messwerte und Einstellungen.

Nutze dafür ein vertrauenswürdiges lokales Netz. HTTP bleibt unverschlüsselt. Kopple Home Assistant innerhalb von zehn Minuten nach dem Start für die automatische ESPHome-Verschlüsselung. Für spätere Updates im Browser verwendest du unter **System → Firmware-Update** die passende `-ota.bin`.

## Licht im Alltag steuern

| Was möchtest du tun? | Wo geht das? |
| --- | --- |
| Alle Leuchten der Einfahrt gemeinsam schalten | **Gruppen** im Lichtpfad Gateway |
| Abendlicht speichern und bei Sonnenuntergang abrufen | **Szenen**, danach **Zeitpläne** |
| Geräte in Home Assistant automatisieren | **ESPHome** mit der IP-Adresse des Gateways hinzufügen |
| Mehrere Gateways verwalten und ihre Netze prüfen | [Lichtpfad Manager](lichtpfad_manager/README.md), das optionale Home-Assistant-Add-on |

## Entwicklungsstand

Die Firmware **3.1.0** (Basis 2.12.1) ist [lokal vorbereitet](docs/releases/v3.1.0.md). Die Veröffentlichung steht aus. Beachte die [Hardwareprüfungen](docs/esp32-2.9.0.md). Teste die Aufnahme neuer Geräte in einem separaten Netz. Weitere Details findest du in der [Mesh-API](docs/mesh-api-v2.md), der [Funktionsübersicht](docs/mesh-matrix.md) und im [Änderungsprotokoll](CHANGELOG.md).

## Dank und Lizenz

Lichtpfad begann als Fork des Projekts [Steinel Mesh Gateway von Bartosz Supcziński](https://github.com/supczinskib/steinel-mesh-gateway). Herzlichen Dank, Bartosz, dass du deine Arbeit veröffentlicht und damit den Grundstein für Lichtpfad gelegt hast. Heute entwickeln und pflegen wir Lichtpfad eigenständig.

Copyright (C) 2026 Bartosz Supcziński. Lizenz [GPL-3.0-only](LICENSE).
