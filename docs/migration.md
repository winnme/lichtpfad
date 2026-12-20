# Umstieg auf Lichtpfad 2.9

Die Umstellung betrifft Repository, Firmware, lokale Downloads und das optionale Home-Assistant-Add-on. Sie ändert keine Mesh-Schlüssel. Aktualisiere zunächst ein Testgerät und behalte die bisherige Firmware sowie die ursprüngliche Netzwerksicherung.

## Repository

Der neue Projektort ist [winnme/lichtpfad](https://github.com/winnme/lichtpfad). GitHub leitet [Zugriffe auf den früheren Namen](https://docs.github.com/en/repositories/creating-and-managing-repositories/renaming-a-repository) weiter. Für eine vorhandene Arbeitskopie mit HTTPS genügen folgende Befehle.

```sh
git remote set-url origin https://github.com/winnme/lichtpfad.git
git fetch origin
```

## Bestehendes Gateway

| Eigenschaft | Bestehende Installation | Neue Installation |
|---|---|---|
| Hostname und Zugangspunkt | `nightmatiq-gateway-XXXXXX` | `lichtpfad-gateway-XXXXXX` |
| ESPHome-Projekt | `winnme.steinel_mesh_gateway` | `winnme.lichtpfad` |
| C3 | [Kompatibilitätsprofil](../esphome/steinel-c3.yaml) | [Lichtpfad C3](../esphome/lichtpfad-c3.yaml) |
| WROOM-32 | [Kompatibilitätsprofil](../esphome/steinel-wroom-32.yaml) | [Lichtpfad WROOM-32](../esphome/lichtpfad-wroom-32.yaml) |

1. Notiere Boardtyp, IP-Adresse und bisherige ESPHome-Zuordnung. Sichere die Originaldatei aus Steinel Connect und exportiere die lokale Konfiguration. Für einen vollständigen Hardwarewechsel gilt die [USB-Anleitung](esp32-2.9.0.md). Eine NVS-Sicherung erfordert beim Wiederherstellen exakt dasselbe Firmware-Abbild.
2. **Bisherigen Hostnamen behalten** — Kompiliere das passende Kompatibilitätsprofil. Auch `esphome/nightmatiq-c3.yaml` bleibt ein gültiger C3-Einstieg. Verwende bei jedem weiteren Update wieder das Kompatibilitätsprofil. Die regulären Release-Dateien wechseln zum neuen Namen.
3. **Auf Lichtpfad wechseln** — Verwende die passende neue Konfiguration oder das entsprechende Lichtpfad-Release. Alte Updateprüfungen erwarten den bisherigen Downloadpfad und Dateinamen. Installiere deshalb das erste Update manuell unter **System → Firmware-Update**. Prüfe vorher Board und SHA-256. Verwende im Browser ausschließlich die passende `-ota.bin`. Die `-factory.bin` dient der USB-Installation.
4. Öffne das Gateway nach dem Neustart über seine IP-Adresse. Prüfe Version, Mesh-Status und Geräteauswahl. Aktualisiere bei Bedarf die Hostadresse im vorhandenen ESPHome-Eintrag, in DNS und in Automationen. Prüfe die Zuordnung der Entitäten vor einer Änderung am Produktivsystem.

Bei einem Firmware-Update auf demselben Gateway bleiben die lokalen API-Pfade, persistenten Speicherschlüssel, Diagnoseschemata und vorhandenen Home-Assistant-IDs erhalten.

**Beim Hardwarewechsel** verwendet Home Assistant die MAC-Adresse des neuen ESP32 für die `unique_id` der ESPHome-Entitäten. Identische Objektnamen und Schlüssel garantieren daher keine automatische Übernahme. Sichere die bisherigen Zuordnungen und prüfe das Ersatzgerät [in einer isolierten Home-Assistant-Instanz](ha-live-check.md). Verwende pro Gateway eine eigene Vergleichsdatei. Prüfe vor dem Umschalten die Geräte- und Entitätsverweise in Automationen, Szenen und Dashboards.

Die Skripte für USB und OTA verwenden standardmäßig das neue C3-Profil. Als zweites Argument sind `c3`, `wroom-32`, `s3`, `c6`, `c5`, `c61` und `s31` möglich. Beachte die [Flash-Größen](guide.md#pick-a-board-and-an-image). OTA setzt denselben Chip und dasselbe Partitionslayout voraus. Die Skripte wählen das Board nicht automatisch.

## Lichtpfad Manager

Home Assistant verwendet den [Slug als ID der App](https://contributors.home-assistant.io/apps/reference/configuration/). Der Wechsel von `steinel_manager` zu `lichtpfad_manager` ist deshalb eine separate Installation. Ein Wechsel des Repository-Namens allein überträgt keine lokalen Daten.

1. Sichere die bisherige Installation in Home Assistant. Öffne im alten Manager jedes Gateway einzeln und exportiere unter **Sicherung und Diagnose** die Profile und Nachbargruppen. Ordne jede JSON-Datei eindeutig ihrem Gateway zu. Sichere die Optionen getrennt und geschützt.
2. Stoppe den bisherigen Manager. Behalte ihn für die Rückkehr zum alten Stand. Füge das [Lichtpfad-Repository](https://github.com/winnme/lichtpfad) im App-Store hinzu und installiere [Lichtpfad Manager](../lichtpfad_manager/README.md).
3. Übertrage Projekt, Netzwerk, private IPv4-Adresse und Zugangsdaten in die Optionen. Wähle jedes Gateway einzeln, importiere die passende Datei und bestätige erst nach der Zuordnung. Der Import ersetzt die lokale Konfiguration des gewählten Gateways.
4. Aktualisiere das Inventar. Vergleiche Profile, Nachbargruppen und Geräte. Der JSON-Export enthält weder die Transaktionshistorie noch Zugangsdaten, Mesh-Schlüssel oder den Produktcache. Archiviere die alte Sicherung weiterhin. Für einen Rückwechsel stoppe die neue App und starte die alte.

## Optionales Dashboard

Ersetze das bisherige Paket durch [lichtpfad-package.yaml](../home-assistant/lichtpfad-package.yaml) und die bisherige JavaScript-Ressource durch [lichtpfad-popup.js](../home-assistant/lichtpfad-popup.js). Lade jeweils nur eine Fassung. Der neue Ressourcenpfad lautet `/local/lichtpfad-popup.js?v=290`. Für eigene Zuordnungen hat `window.lichtpfadEntities` Vorrang. Die bisherige Einstellung `window.steinelNightmatiqEntities` wird weiterhin gelesen.
