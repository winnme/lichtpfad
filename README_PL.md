![Lichtpfad](docs/images/lichtpfad.svg)

[English](README.md) · [Deutsch](README_DE.md) · [Français](README_FR.md) · **Polski**

# Lichtpfad

Steruj lampami i czujnikami Steinel Connect we własnej sieci. ESP32 łączy sieć Bluetooth Mesh z przeglądarką i opcjonalnie z Home Assistant. Po zaimportowaniu sieci codzienne sterowanie odbywa się lokalnie.

[Wypróbuj demo](demo/README.md) · [Sprawdź urządzenia](docs/DEVICE_COMPATIBILITY.md) · [Pobierz oprogramowanie](https://github.com/winnme/lichtpfad/releases/latest) · [Zgłoś problem](https://github.com/winnme/lichtpfad/issues)

![Lichtpfad Gateway z dziewięcioma symulowanymi urządzeniami, przełącznikami i suwakami jasności](docs/images/steinel-web-interface.png)

## Wypróbuj bez sprzętu

W katalogu projektu uruchom `node demo/serve.cjs` za pomocą Node.js 24. Otwórz [lokalne demo](http://127.0.0.1:8765/), przyciemnij lampę w grupie Garage i przywołaj scenę. Ponowne uruchomienie serwera przywraca dane początkowe.

## Skonfiguruj bramkę

Przygotuj **ESP32-C3, ESP32-WROOM-32 lub ESP32-S3 z co najmniej 4 MB pamięci flash albo ESP32-C5, C6, C61 lub S31 z co najmniej 8 MB**, kabel USB do transmisji danych, Wi-Fi 2,4 GHz i dostęp do swojej sieci Steinel Connect. Jedna bramka obsługuje jedną sieć i do 16 zaimportowanych urządzeń.

Masz już starszą wersję? Przed aktualizacją przeczytaj [instrukcję migracji](docs/migration.md).

W wersji 3.1.0 [sparuj pustą bramkę przed pierwszym uruchomieniem](lichtpfad_manager/README.md#pair-archive-storage-on-a-blank-usb-test-board). Otwórz kopię Steinel w Lichtpfad Manager i sprawdź konfigurację Mesh. Aktualizacja OTA zachowuje ustawienia. Wersje do rc.6 obsługują JSON w sekcji **Sieć Mesh**.

1. Z [najnowszego wydania](https://github.com/winnme/lichtpfad/releases/latest) pobierz plik `-factory.bin` dla swojej płytki. Zainstaluj go przez USB za pomocą [ESPHome Web](https://web.esphome.io/). Jeśli pliku brakuje, [skompiluj oprogramowanie ze źródeł](docs/guide.md).
2. Połącz się z punktem dostępowym bramki przy użyciu hasła `12345678` i wybierz swoją sieć Wi-Fi. Otwórz adres IP przydzielony przez router. Zaloguj się jako `admin` z hasłem `12345678`. Od razu zmień hasło w sekcji **System → Dostęp administratora**.
3. W sekcji **Urządzenia → Wybierz urządzenia** zaznacz urządzenia i potwierdź restart. Kliknij nazwę urządzenia, aby zobaczyć odczyty i ustawienia.

Korzystaj z zaufanej sieci lokalnej. HTTP pozostaje nieszyfrowane. Połącz Home Assistant w ciągu dziesięciu minut od uruchomienia, aby automatycznie włączyć szyfrowanie ESPHome. Kolejne aktualizacje wykonuj w sekcji **System → Aktualizacja firmware** za pomocą pliku `-ota.bin` dla swojej płytki.

## Sterowanie oświetleniem

| Cel | Gdzie zacząć |
| --- | --- |
| Włącz wszystkie lampy na podjeździe | Otwórz **Grupy** w Lichtpfad Gateway |
| Przywołaj wieczorne oświetlenie o zachodzie słońca | Zapisz scenę w sekcji **Sceny**, a następnie otwórz **Harmonogramy** |
| Dodaj urządzenia do automatyzacji Home Assistant | Skonfiguruj **ESPHome** z adresem IP bramki |
| Zarządzaj wieloma bramkami i sprawdzaj ich sieci | Zainstaluj opcjonalny dodatek [Lichtpfad Manager](lichtpfad_manager/README.md) |

## Stan projektu

Wersja **3.1.0** (wersja bazowa 2.12.1) jest [przygotowana lokalnie](docs/releases/v3.1.0.md) i czeka na publikację. Trwa [weryfikacja na sprzęcie](docs/esp32-2.9.0.md). Dodawanie nowych urządzeń testuj w osobnej sieci. Więcej informacji znajdziesz w [dokumentacji API Mesh](docs/mesh-api-v2.md), [zestawieniu funkcji](docs/mesh-matrix.md) i [historii zmian](CHANGELOG.md).

## Podziękowania i licencja

Lichtpfad powstał jako fork projektu [Steinel Mesh Gateway](https://github.com/supczinskib/steinel-mesh-gateway), którego autorem jest Bartosz Supcziński. Bartoszu, dziękujemy za udostępnienie swojej pracy i stworzenie podstaw Lichtpfad. Dziś rozwijamy i utrzymujemy projekt niezależnie.

Copyright (C) 2026 Bartosz Supcziński. Licencja [GPL-3.0-only](LICENSE).
