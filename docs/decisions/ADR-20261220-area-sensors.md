# ADR-20261220-area-sensors

## Kontext

Das Gateway besitzt bereits einen Gerätekatalog und empfängt Messwerte.
Der Manager kann das geschützte Originalarchiv öffnen und die getrennten
Sensoradressen auflösen.

## Problemdefinition

Wie erhält Home Assistant Messwerte für einen Bereich, ohne beim Import
die Senderidentität, Geräteschlüssel oder Funkzuordnungen zu ändern?

## Kriterienkatalog

Bewertet werden der Schutz des Bestands, die Nutzung ohne Manager und
der Speicherbedarf auf einer Skala von 1 bis 5. Höhere Werte sind besser.

## Top 3 Varianten

### 1) Verschlüsselte Bereichsdaten mit Bindung an das Archiv (gewählt)

Der Manager überträgt nach Bestätigung nur die aufgelösten Zuordnungen.
Der ESP prüft diese vor der Speicherung und beim Start.

### 2) Vollständiges Entschlüsseln des Archivs auf dem ESP

Diese Variante benötigt das Sicherungspasswort und Speicher für scrypt.

### 3) Messwerte im Manager zusammenführen

Diese Variante erfordert für jede Aktualisierung einen laufenden Manager.

## Tabellarische Gegenüberstellung

| Kriterium | Gewicht | Bereichsdaten | Vollarchiv | Manager |
| --- | ---: | ---: | ---: | ---: |
| Bestandsschutz | 50 % | 5 | 2 | 5 |
| Autonomie | 30 % | 5 | 5 | 1 |
| Speicherbedarf | 20 % | 4 | 1 | 5 |

## Gewichtete Bewertung

Die gewichteten Summen betragen 4,8 für Bereichsdaten, 2,7 für das
Vollarchiv und 3,8 für die Zusammenführung im Manager.

## Begründete Entscheidung

Der ESP prüft die Bindung an das Gerät, das Netz und den Archivinhalt mit
AES-GCM. Er registriert die Entitäten erst beim Start, weil ESPHome seine
Geräteliste vor der ersten Verbindung mit Home Assistant aufbaut.

## Konsequenzen

Die vorhandene Kopplung über den AppKey setzt ein vertrauenswürdiges
lokales Netz voraus. Jeder Archivwechsel erfordert eine neue Zuordnung.
Die erste Version unterstützt eine Zone je Bereich und höchstens 16
Produkte. Ein fehlender Referenzsensor löst keinen Sensorwechsel aus.
Die Erfassung ändert weder den Funkverkehr noch den Schaltzustand.
