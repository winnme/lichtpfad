![Lichtpfad](docs/images/lichtpfad.svg)

[English](README.md) · [Deutsch](README_DE.md) · **Français** · [Polski](README_PL.md)

# Lichtpfad

Pilotez les luminaires et capteurs Steinel Connect depuis votre réseau local. Un ESP32 relie votre réseau Bluetooth Mesh à un navigateur et, si vous le souhaitez, à Home Assistant. Après l’importation, les commandes courantes fonctionnent en local.

[Essayer la démo](demo/README.md) · [Appareils compatibles](docs/DEVICE_COMPATIBILITY.md) · [Télécharger le micrologiciel](https://github.com/winnme/lichtpfad/releases/latest) · [Signaler un problème](https://github.com/winnme/lichtpfad/issues)

![Lichtpfad Gateway avec neuf appareils simulés, des interrupteurs et des variateurs](docs/images/steinel-web-interface.png)

## Essayer sans matériel

Avec Node.js 24, exécutez `node demo/serve.cjs` à la racine du dépôt. Ouvrez la [démo locale](http://127.0.0.1:8765/), réglez la luminosité d’une lampe du groupe Garage et rappelez une scène. Le redémarrage du serveur rétablit les valeurs initiales.

## Installer la passerelle

Prévoyez un **ESP32-C3, ESP32-WROOM-32 ou ESP32-S3 avec au moins 4 Mo de mémoire flash ou un ESP32-C5, C6, C61 ou S31 avec au moins 8 Mo**, un câble USB de données, un réseau Wi-Fi 2,4 GHz et un accès à votre réseau Steinel Connect. Chaque passerelle gère un réseau de 16 appareils importés au maximum.

Vous utilisez une version antérieure ? Consultez le [guide de migration](docs/migration.md) avant la mise à jour.

Pour 3.1.0, [associez la passerelle vierge avant le premier démarrage](lichtpfad_manager/README.md#pair-archive-storage-on-a-blank-usb-test-board). Ouvrez la sauvegarde Steinel dans Lichtpfad Manager et vérifiez la configuration Mesh. La mise à jour OTA conserve les paramètres. Les versions jusqu’à rc.6 acceptent le JSON sous **Réseau Mesh**.

1. Téléchargez le fichier `-factory.bin` de votre carte dans les [versions publiées](https://github.com/winnme/lichtpfad/releases/latest). Installez-le par USB avec [ESPHome Web](https://web.esphome.io/). Si le fichier manque, [compilez le micrologiciel](docs/guide.md).
2. Connectez-vous au point d’accès de la passerelle avec `12345678`, puis sélectionnez votre Wi-Fi. Ouvrez l’adresse IP attribuée par le routeur. Identifiez-vous avec `admin` et `12345678`. Changez immédiatement le mot de passe dans **Système → Accès administrateur**.
3. Dans **Appareils → Sélectionner**, choisissez les appareils et confirmez le redémarrage. Ouvrez un appareil par son nom pour consulter les mesures et les réglages.

Utilisez un réseau local de confiance. HTTP reste en clair. Associez Home Assistant dans les dix minutes après le démarrage pour activer le chiffrement automatique ESPHome. Pour les mises à jour suivantes, utilisez le fichier `-ota.bin` de votre carte dans **Système → Mise à jour du micrologiciel**.

## Piloter l’éclairage

| Objectif | Marche à suivre |
| --- | --- |
| Allumer ensemble les lampes de l’allée | Ouvrez **Groupes** dans Lichtpfad Gateway |
| Rappeler l’éclairage du soir au coucher du soleil | Créez une scène dans **Scènes**, puis ouvrez **Programmes** |
| Automatiser les appareils dans Home Assistant | Ajoutez **ESPHome** avec l’adresse IP de la passerelle |
| Gérer plusieurs passerelles et examiner leurs réseaux | Installez [Lichtpfad Manager](lichtpfad_manager/README.md), le module complémentaire facultatif |

## État du projet

Le micrologiciel **3.1.0** (base 2.12.1) est [préparé localement](docs/releases/v3.1.0.md) en attente de publication. La [validation sur le matériel](docs/esp32-2.9.0.md) reste à terminer. Testez l’ajout de nouveaux appareils sur un réseau distinct. Consultez [l’API Mesh](docs/mesh-api-v2.md), [les fonctions implémentées](docs/mesh-matrix.md) et [le journal des modifications](CHANGELOG.md).

## Remerciements et licence

Lichtpfad a débuté comme un fork de [Steinel Mesh Gateway](https://github.com/supczinskib/steinel-mesh-gateway), créé par Bartosz Supcziński. Merci, Bartosz, d’avoir partagé votre travail et posé les bases de Lichtpfad. Le projet est aujourd’hui développé et maintenu de manière indépendante.

Copyright (C) 2026 Bartosz Supcziński. Licence [GPL-3.0-only](LICENSE).
