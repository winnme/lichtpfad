# ADR-20261220-ha-access

## Kontext

Home Assistant kann beim ersten Verbindungsaufbau einen individuellen
Noise-Schlüssel in ESPHome hinterlegen. Bestehende Geräte und Zuordnungen
sollen erhalten bleiben. Der Manager benötigt einen eigenen Zugang.

## Problemdefinition

Wie findet und verwaltet das Add-on bereits eingebundene Gateways ohne
Zugriff auf das Webpasswort oder den nativen Schlüssel?

## Kriterienkatalog

Bewertung von 1 bis 5 nach Trennung der Berechtigungen, automatischer
Einrichtung und Kompatibilität mit bestehenden Installationen.

## Top 3 Varianten

### 1) Delegierter Zugang über Home Assistant (gewählt)

Der Manager nutzt die Supervisor-Verbindung mit der Python-Bibliothek
`websockets`. Über diese Schnittstelle liefert HA Geräteregistrierung,
Konfigurationseinträge, Zeroconf-Ereignisse und ESPHome-Aktionsantworten.
Damit braucht das Add-on weder Host-Netzwerk noch direkten Zugriff auf
den HA-Konfigurationsordner. Der ESP prüft MAC und aktiven Noise-Schlüssel.
Die Antwort liefert eine eigene Digest-Berechtigung und die aktuelle IP.
Der Manager akzeptiert ausschließlich übereinstimmende private IPv4-Adressen.

### 2) Manuelle Zugangsdaten

Bestehende Einträge bleiben verwendbar. Die Weitergabe des Webpassworts
verknüpft den Zugang des Managers mit dem des Administrators.

### 3) Nativen Schlüssel aus HA übernehmen

Damit könnte der Manager direkt als ESPHome-Client auftreten. Die
Berechtigung ließe sich nicht unabhängig vom HA-Zugang zurückziehen.

## Tabellarische Gegenüberstellung

| Kriterium | Gewicht | Delegation | Manuell | Nativer Schlüssel |
| --- | ---: | ---: | ---: | ---: |
| Getrennte Berechtigungen | 5 | 5 | 2 | 1 |
| Automatische Einrichtung | 3 | 5 | 1 | 4 |
| Kompatibilität | 2 | 4 | 5 | 2 |

## Gewichtete Bewertung

Die Summe aus Gewicht mal Bewertung ergibt 48, 23 und 21 von 50 Punkten.

## Begründete Entscheidung

Der Manager speichert nur die Bindung der MAC an die bisherige
Inventarkennung. Dadurch behalten Profile und Verläufe bei einem
Adresswechsel ihre Zuordnung. Der im RAM gehaltene Zugang lässt sich nach
einem Neustart erneut anfordern. Die Sperre auf dem Gateway übersteht
Neustarts und verhindert eine unbeabsichtigte erneute Freigabe.

## Konsequenzen

Der erste Controller kann Firmware installieren. Das Einrichtungsfenster
ist deshalb auf zehn Minuten begrenzt. Ohne HA bleibt die Weboberfläche im
konfigurierten LAN erreichbar. Die Webkommunikation mit Digest benötigt
weiterhin ein vertrauenswürdiges Netz. Wer HA-Aktionen ausführen darf,
kann einen Zugang anfordern oder erneuern. Der Zugriff auf solche
Aktionen und ihre Antworten muss eingeschränkt werden.
