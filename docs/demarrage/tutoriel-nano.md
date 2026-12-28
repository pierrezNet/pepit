# Tutoriel : une radio sur Arduino Nano

Ce tutoriel construit une radio COM1 pour X-Plane 12 : un écran LCD qui affiche les fréquences active et d'attente, deux encodeurs pour régler les MHz et les kHz, un bouton pour échanger les deux fréquences. Il ne demande d'écrire ni de compiler aucun code : Pepit téléverse lui-même son programme générique sur le Nano, et tout le reste se règle dans Pepit.

## Ce qu'il faut

- un **Arduino Nano** (un clone convient) et son câble USB. Une **Nano R4** convient aussi, mais Pepit ne sait pas encore la programmer : à l'étape 4, téléversez `arduino/pepit_nano/pepit_nano.ino` avec l'IDE Arduino ;
- un **écran LCD 16 × 2 avec son module I2C** au dos (4 broches : GND, VCC, SDA, SCL) ;
- deux ou trois **encodeurs rotatifs à poussoir**, de préférence en modules KY-040 (5 broches : GND, +, SW, DT, CLK) ;
- des fils Dupont ;
- Linux (Ubuntu ou Debian) et X-Plane 12.

## 1. Installer Pepit

Suivez la page [Installation](installation.md), sans oublier l'accès aux cartes (`pepit-installer` avec `sudo`) : il prépare le bouton « Autoriser », qui ouvre l'accès au Nano sans mot de passe.

## 2. Installer avrdude

C'est l'outil qui téléverse un programme sur un Nano ; Pepit s'en sert :

```sh
sudo apt install avrdude
```

## 3. Câbler

Chaque contact va **de la broche du Nano à la masse** (GND) : le Nano tire ses entrées vers le +5 V, il n'y a ni résistance ni autre composant à ajouter.

| Élément | Broche de l'élément | Broche du Nano |
|---|---|---|
| Écran LCD (module I2C) | GND · VCC · SDA · SCL | GND · 5V · **A4** · **A5** |
| Encodeur 1 (MHz) | GND · + · CLK · DT · SW | GND · 5V · **D2** · **D3** · **D4** |
| Encodeur 2 (kHz) | GND · + · CLK · DT · SW | GND · 5V · **D5** · **D6** · **D7** |
| Encodeur 3 (libre, facultatif) | GND · + · CLK · DT · SW | GND · 5V · **D8** · **D9** · **D10** |

Ce câblage est celui de l'exemple fourni : avec lui, il n'y a rien à assigner. N'importe quelle broche libre convient aussi (D2 à D12, A0 à A3) : il faudra alors dire à Pepit ce que fait chaque encodeur, à l'[étape 7](#7-un-autre-cablage).

Un encodeur nu (sans module) a trois pattes d'un côté : celle du milieu va à la masse, les deux autres à deux broches du Nano ; les deux pattes du poussoir, de l'autre côté, vont à une broche et à la masse.

## 4. Programmer le Nano

Branchez le Nano et ouvrez la page Périphériques :

```sh
pepit-peripheriques
```

Le Nano y apparaît sous le nom de sa puce USB (souvent « USB2.0-Ser! », CH340). Si la colonne Accès dit « refusé », cliquez d'abord « Autoriser ». Puis **clic droit sur sa ligne → « Programmer en carte Pepit… »**, choisissez « Arduino Nano » et cliquez **Programmer**.

La fenêtre dit d'abord ce que contient la carte. Une carte neuve ne répond rien : c'est normal. Si un **autre programme** répond (un radar, un afficheur…), c'est sans doute une autre carte que celle que vous croyez : Pepit ne l'effacera que si vous cochez « Je veux effacer ce programme ».

Le téléversement prend une quinzaine de secondes. S'il échoue avec « not in sync », Pepit réessaie tout seul avec l'ancien chargeur des clones. À la fin, l'écran affiche « Pepit Nano v4 » (la version du programme de la carte) puis « en attente... » : le programme est en place pour de bon. Quand une nouvelle version de Pepit apportera un programme plus récent, la page Cartes le dira, avec son bouton « Programmer cette carte… ».

Pour qui préfère PlatformIO (clone git) : `cd arduino/pepit_nano && pio run -t upload`, Pepit fermé (il occupe le port).

## 5. Voir le Nano dans Pepit

```sh
pepit-cartes
```

Quelques secondes après le lancement, une bulle annonce « Carte Arduino reconnue (programme générique Pepit) » et la page Cartes le montre avec ses broches. Tournez un encodeur, appuyez sur son bouton : les cases des broches s'allument (D2 et D3, puis D4).

## 6. Relier à X-Plane

Faites de l'exemple votre profil (vos réglages restent à vous, même quand Pepit est mis à jour) :

```sh
cd ~/Pepit
cp -r config/avions/exemple-nano config/avions/ma-radio
pepit-simulateur config/avions/ma-radio
```

Dans le menu du profil (en haut de la fenêtre), **décochez « Suivre l'avion d'X-Plane »** : sinon, Pepit changerait de profil en chargeant un avion qui a le sien (le 737 de Laminar, par exemple).

Lancez X-Plane avec un avion à la radio COM1 standard (le Cessna 172, par exemple). L'écran du Nano affiche les deux fréquences ; l'encodeur 1 règle les MHz de la fréquence d'attente, l'encodeur 2 les kHz, et un appui sur l'un des deux boutons échange active et attente.

## 7. Un autre câblage

Si vos encodeurs sont sur d'autres broches, ou pour donner un rôle à l'encodeur 3, laissez le profil `ma-radio` chargé dans la page Simulateur, puis, dans la page Cartes, cliquez **« Assigner une commande… »** :

1. **Tournez l'encodeur** de quelques crans **dans le sens horaire**. Pepit écrit « encodeur sur les entrées 2 et 3 ». Suivant.
2. **Tapez `com1 fin`**, choisissez `sim/radios/stby_com1_fine_up_833`. L'assistant remplit la commande de l'autre sens (`…_down_833`) et « 4 (module KY-040) » changements par cran. Suivant.
3. **Enregistrez.** La commande marche aussitôt. « Assigner une autre commande » pour la suivante.

Pour le bouton : appuyez, choisissez `sim/radios/com1_standy_flip` (sic : « standy » dans X-Plane), enregistrez.

L'assistant écrit dans `~/Pepit/config/avions/ma-radio/assignations.yaml`, un fichier ordinaire qu'on peut relire. Une entrée déjà assignée l'est de nouveau : la nouvelle commande remplace l'ancienne. Pour trouver une autre commande d'X-Plane, l'assistant cherche par mots-clés en anglais (« heading », « altitude », « nav1 »…) ; voir [la page Cartes](../utilisation/banc.md#assigner-une-commande-sans-yaml).

## 8. Changer ce qu'affiche l'écran

L'écran se décrit dans `~/Pepit/config/avions/ma-radio/radio.yaml` :

```yaml
        lignes:
          - "Active   Standby"
          - "{actif:7.3f}↔ {attente:7.3f}"
```

Chaque ligne est un modèle : `{actif:7.3f}` affiche la valeur `actif` sur 7 caractères avec 3 décimales. Les valeurs viennent de datarefs d'X-Plane, sous `valeurs`. Après une modification, Pepit relit le fichier tout seul. Toutes les possibilités : [`ecran_lcd`](../configuration/types.md#ecran-lcd-dun-nano-pepit-ecran_lcd).

## Si ça ne marche pas

- **Le Nano n'apparaît pas du tout** (`ls /dev/ttyUSB*` ne montre rien) : sur Ubuntu, le paquet `brltty` (afficheurs braille) capture souvent la puce CH340 des clones. Si vous n'utilisez pas d'afficheur braille : `sudo apt remove brltty`, puis rebranchez le Nano.
- **Le Nano est branché mais la page Cartes ne le montre pas** : vérifiez qu'il est accessible (page Périphériques, bouton « Autoriser »), puis débranchez et rebranchez-le : Pepit essaie chaque port une fois par branchement. L'écran doit afficher « Pepit Nano v4 » (ou un numéro plus ancien : la carte est alors à mettre à jour) ; sinon, programmez-le de nouveau (étape 4).
- **L'écran reste vide, ou n'affiche que des pavés** : tournez la petite vis bleue du module I2C (le contraste). Le programme le cherche aux adresses 0x20 à 0x27 et 0x38 à 0x3F : la présentation de la carte dit où il l'a trouvé (`ecran=i2c:27`), ou `ecran=aucun`.
- **Un cran compte double, ou il faut deux crans pour un pas** : refaites l'assignation en changeant « Changements par cran » (2 ou 4).
- **Un encodeur tourne à l'envers** : refaites l'assignation en tournant bien dans le sens horaire, ou inversez ses fils CLK et DT.
- **Un ancien plugin** (XPPython3…) pilote encore la même radio : retirez-le du dossier des plugins d'X-Plane pendant l'essai.

**Un boîtier à plusieurs modes**, comme une Octavi : avec trois encodeurs, un appui fait passer du mode radio au mode pilote automatique (vitesse, cap, altitude), l'écran suit, et une LED par mode le confirme. Suite de ce tutoriel : [le boîtier à modes](tutoriel-boitier.md).

Pour aller plus loin : [le Nano Pepit en détail](../materiel/cartes-wifi.md#arduino-nano-sans-programmer-le-programme-generique-pepit), et le [forum de Pepit](https://avrobb.org/forum/15-pepit) pour vos questions et vos montages.
