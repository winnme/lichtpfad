# ADR-20261220-lichtpfad

## Kontext

Die Projektadresse, die Firmware und der Manager sollen gemeinsam unter Lichtpfad erscheinen. Installierte Gateways, gespeicherte Netzwerke und Home-Assistant-Zuordnungen existieren bereits.

## Problemdefinition

Ein Namenswechsel kann die lokale Erreichbarkeit, die Auswahl von Updates und den Zugriff auf gespeicherte App-Daten beeinflussen. Die Umstellung muss für jedes Board überprüfbar sein.

## Kriterienkatalog

Kontinuität bestehender Installationen und eindeutige Boardzuordnung haben Vorrang. Zusätzlich zählen einheitliche Namen und geringer Wartungsaufwand.

## Top 3 Varianten

### 1) Neue Standardprofile und kompatible Einstiegspunkte

Die alten YAML-Dateien binden die neuen Profile ein und behalten Host- und Projektnamen. Die erste Umstellung erfolgt mit einem manuell gewählten OTA-Image. Für den neuen App-Slug werden Profile und Nachbargruppen kontrolliert übertragen.

### 2) Nur sichtbare Texte ändern

Die alten IDs und Downloadpfade bleiben in jeder Installation bestehen. Die neue Projektadresse passt dann nicht mehr zur fest hinterlegten Updatequelle älterer Firmware.

### 3) Sämtliche Kennungen direkt ersetzen

Alle Nutzer müssen gleichzeitig auf die neuen Namen umstellen. Vorhandene Konfigurationen und Sicherungen könnten unbrauchbar werden.

## Tabellarische Gegenüberstellung

Bewertung von 1 bis 5, höhere Werte sind besser.

| Kriterium | Gewicht | Variante 1 | Variante 2 | Variante 3 |
|---|---:|---:|---:|---:|
| Kontinuität | 40 % | 4 | 4 | 1 |
| Boardzuordnung | 30 % | 5 | 4 | 5 |
| Einheitliche Namen | 20 % | 4 | 2 | 5 |
| Wartungsaufwand | 10 % | 3 | 5 | 4 |

## Gewichtete Bewertung

Die Summe der mit den Gewichten multiplizierten Einzelwerte ergibt 4,2 für Variante 1, 3,7 für Variante 2 und 3,3 für Variante 3.

## Begründete Entscheidung

Variante 1 erlaubt einen schrittweisen Umstieg. Pro Board gibt es eine gemeinsame Konfigurationsquelle. Die Prüfung des exakten Firmware-Abbilds bei der Offline-Wiederherstellung bleibt aktiv. Bestehende Profil- und Diagnoseformate bleiben lesbar.

## Konsequenzen

Die [Migrationsanleitung](../migration.md) beschreibt die manuellen Schritte. Das Add-on übernimmt keine Transaktionshistorie über den JSON-Import. Die CI prüft die alten YAML-Einstiege und simuliert die Boardwahl für USB und OTA. Tests mit physischen Geräten stehen aus.
