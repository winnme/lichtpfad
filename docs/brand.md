![Lichtpfad](images/lichtpfad.svg)

# Lichtpfad

**Lichtpfad** ist der Projektname. **Lichtpfad Gateway** bezeichnet die ESP32-Firmware und ihre Weboberfläche. **Lichtpfad Manager** ist das optionale Home-Assistant-Add-on für die Verwaltung mehrerer Gateways.

Das Signet zeigt einen Weg, der an einem leuchtenden Punkt endet. Die Form bleibt auch in der schmalen Navigation des Gateways lesbar. Das Banner greift den Verlauf als beleuchteten Weg vor einer abendlichen Berglandschaft auf.

| Element | Verwendung |
|---|---|
| [Signet als SVG](../lichtpfad_manager/src/lichtpfad.svg) | App-Symbol und Navigation, quadratisch |
| [Add-on-Symbol als PNG](../lichtpfad_manager/icon.png) | Home Assistant, 128 × 128 Pixel mit transparenten Ecken |
| [Banner als SVG](images/lichtpfad.svg) | Titelbild der vier Sprachfassungen |
| Tiefes Petrol `#103B40` | Dunkle Flächen |
| Tannengrün `#087566` | Signet und primäre Aktionen |
| Warmes Licht `#FFCC72` | Lichtpunkt und Strahlen |
| Weiß `#FFFFFF` | Weg und Schrift auf dunklem Hintergrund |

Der Manager lädt das Signet aus seinem eigenen Build-Kontext. Für den ESP32 ist es direkt in der HTML-Datei eingebettet. Bei Änderungen am Signet das Add-on-Symbol neu exportieren und die Geometrie in Banner und Gateway mitführen, dann `python3 scripts/generate_steinel_page.py` und `make lint` ausführen. Die Dokumentationstests vergleichen alle drei Fassungen.
