# ADR-20261220-gateway-archive

## Kontext

Ein bereits eingerichtetes Gateway soll die portable Manager-Sicherung
speichern. Der Administratorzugang bleibt erhalten. Der Manager kennt
die Mesh-Konfiguration und das separat verwahrte Sicherungspasswort.

## Problemdefinition

Wie kann ein ESP ohne scrypt und ohne Verarbeitung des Herstellerarchivs
einen Import an ein bestimmtes Gerät und eine bestimmte Revision binden?

## Kriterienkatalog

Bewertung von 1 bis 5 nach Schutz vor Verwechslung und Wiederholung,
Speicherbedarf und Aufwand beim Gerätewechsel.

## Top 3 Varianten

### 1) Gerätespezifischer HMAC für die bestehende Installation (gewählt)

Manager und ESP leiten aus dem AppKey und einer Zweckkennung mit
Geräteadresse und Netz-UUID einen gemeinsamen Schlüssel ab. Der Manager
authentifiziert den verschlüsselten Dateiinhalt und die Freigabe getrennt.

### 2) Portables Sicherungspasswort auf dem ESP

scrypt benötigt mehr RAM als auf den unterstützten Boards verfügbar ist.

### 3) Nur HTTP Digest

Der Administratorzugang allein bindet den Inhalt nicht an das Mesh-Netz.

## Tabellarische Gegenüberstellung

| Kriterium | Gewicht | HMAC | Passwort | Digest |
| --- | ---: | ---: | ---: | ---: |
| Bindung | 50 % | 4 | 3 | 1 |
| Speicher | 30 % | 5 | 1 | 5 |
| Gerätewechsel | 20 % | 3 | 5 | 5 |

## Gewichtete Bewertung

Die gewichteten Summen betragen 4,1 / 2,8 / 3,0.

## Begründete Entscheidung

Der Manager kann das Archiv prüfen, ohne dass Passwort oder Klartext
an den ESP gehen. Der ESP prüft den Hash nach dem Schreiben aus dem NVS.

## Konsequenzen

Diese Kopplung gilt nur für ein bereits eingerichtetes Netz. Jeder Inhaber
desselben AppKey mit Administratorzugang kann den Geräteschlüssel ableiten.
Eine separat widerrufbare Erstkopplung für leere Gateways bleibt offen.
Ein vertrauenswürdiges lokales Netz bleibt erforderlich. Dieser Schritt
ändert weder die Senderidentität noch die aktiven Mesh-Zuordnungen.
