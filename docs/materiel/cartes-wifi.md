# Cartes Arduino et ESP (IOCP)

Pepit parle **IOCP**, le protocole réseau de SIOC. Les cartes Arduino, ESP8266 ou ESP32 en wifi écrites à l'origine pour SIOC se connectent donc à Pepit comme elles se connectaient à SIOC. Une carte **sans wifi** (Arduino Nano, Uno, Mega) parle le même protocole par son **câble USB** : voir [plus bas](#une-carte-iocp-par-le-cable-usb).

Pour un **nouveau montage sur Arduino Nano**, le plus simple est le [programme générique Pepit](#arduino-nano-sans-programmer-le-programme-generique-pepit) : on le téléverse une fois, et tout le reste se règle dans Pepit, sans écrire de code. Le [tutoriel](../demarrage/tutoriel-nano.md) le met en œuvre pas à pas.

## Le principe

1. La carte se connecte au PC sur le **port 8092** et annonce les variables qu'elle veut recevoir :
   `Arn.Inicio:201:202:203:`
2. Pepit lui envoie leurs valeurs (des entiers), à l'annonce puis à chaque changement :
   `Arn.Resp:201=3961:202=4129:203=998:`
3. Pepit envoie régulièrement `Arn.Vivo:` ; la carte répond `Arn.Vivo:`.

Plusieurs cartes partagent le même serveur : chacune ne reçoit que les variables qu'elle a demandées.

## Déclarer une carte

Dans `config/materiel.yaml` :

```yaml
cartes:
  arduino_carburant:
    produit: IOCP
    port: 8092
```

Puis, dans le profil d'avion, relier ses variables au simulateur. Pour des valeurs directes, avec [`iocp_sortie`](../configuration/types.md#cartes-iocp-iocp_sortie-iocp_page-iocp_entree) :

```yaml
instruments:
  carburant:
    libelle: Carburant (afficheur wifi)
    carte: arduino_carburant
    commandes:
      afficheur:
        type: iocp_sortie
        variables:
          201: carburant.aile_gauche
          202: carburant.aile_droite
          203: carburant.central
```

Une valeur peut dépendre de l'alimentation de l'avion : avec `alimentation: electricite.barre` (une tension, en volts) et `seuil: 18`, la carte reçoit 0 tant que la tension reste sous le seuil (lampe d'un avion hors tension).

Pour une page d'un livret choisie selon une valeur (une page par masse), avec `iocp_page` : voir la carte des vitesses du [BAe 146](../avions/bae146.md#carte-des-vitesses).

La carte ne fait qu'afficher. Les valeurs, les unités et les choix (quelle page, quel arrondi) restent dans le YAML : on corrige une donnée sans reprogrammer la carte.

## Les entrées : encodeurs et poussoirs

Une carte envoie ses entrées par la même ligne, dans l'autre sens : `Arn.Resp:11=2:` pour deux crans d'encodeur dans le sens horaire (`-2` dans l'autre), `Arn.Resp:13=1:` pour un appui (`13=0` au relâché). Le type [`iocp_entree`](../configuration/types.md#cartes-iocp-iocp_sortie-iocp_page-iocp_entree) dit ce que fait chacune dans le simulateur :

```yaml
      boutons:
        type: iocp_entree
        entrees:
          11: [sim/radios/stby_com1_coarse_up_833, sim/radios/stby_com1_coarse_down_833]
          12: [sim/radios/stby_com1_fine_up_833, sim/radios/stby_com1_fine_down_833]
          13: sim/radios/com1_standy_flip
```

Le programme de la carte ne connaît que des numéros : changer ce que fait un bouton, c'est changer une ligne du YAML.

## Les programmes des cartes

Ils sont dans le dossier `arduino/` du dépôt, un projet PlatformIO par carte :

| Dossier | Carte | Rôle |
|---|---|---|
| `arduino/carburant_bae146/` | ESP8266 + écran OLED 128 × 64 | quantités de carburant gauche, droite, centrale et total, en kg |
| `arduino/carte_vitesses_bae146/` | LilyGo T5 4,7" (ESP32, encre électronique) | carte des vitesses du BAe 146, à la verticale |
| `arduino/compas_bae146/` | ESP32 + écran rond DFRobot 2,2" (DFR0529, 128 × 128) | compas magnétique de secours du BAe 146 : tambour qui tourne, penche et plonge |
| `arduino/pepit_ecran/` | ESP32 + petit écran couleur | [carte écran](#un-petit-ecran-sans-programmer-la-carte-ecran-pepit) : montre n'importe quel cadran dessiné par Pepit |
| `arduino/radar_bae146/` | Arduino Mega 2560 + shield écran ST7796S 480 × 320, **par le câble USB** | radar météo du BAe 146 |
| `arduino/radio_nano_iocp/` | Arduino Nano + écran LCD 16 × 2 + trois encodeurs avec poussoir, **IOCP par le câble USB** | radio COM1 : fréquences active et attente, réglage et échange ; exemple pour tout avion |

Pour en programmer une (sauf `pepit_ecran`, que Pepit [programme lui-même](#un-petit-ecran-sans-programmer-la-carte-ecran-pepit)) :

1. copier `secrets.h.example` en `secrets.h` (copier, pas renommer) et y mettre le nom et le mot de passe du wifi ;
2. vérifier dans le programme l'adresse du PC qui fait tourner Pepit, et l'adresse fixe de la carte ;
3. compiler et téléverser, la première fois par le câble USB :

```sh
cd arduino/carte_vitesses_bae146
~/.platformio/penv/bin/pio run -e usb -t upload
```

Ensuite, le téléversement passe par le wifi (OTA) : `pio run -e ota -t upload`, avec l'adresse de la carte dans `platformio.ini`.

### Voir l'écran de la carte dans Pepit

Ces cartes dessinent elles-mêmes : Pepit ne leur envoie que des nombres. Pour qu'il montre quand même leur écran, il garde une copie de leur dessin, point pour point. Avec `programme:`, la carte dit quel programme elle fait tourner (le nom de son dossier dans `arduino/`) :

```yaml
cartes:
  arduino_carburant:
    produit: IOCP
    port: 8092
    programme: carburant_bae146
```

La vue de l'instrument, dans la page Simulateur, montre alors l'écran tel que la carte le dessine avec les valeurs envoyées, mire d'essai comprise, même sans la carte ni X-Plane. Copies disponibles : `carburant_bae146`, `carte_vitesses_bae146` et `compas_bae146`. Le compas fait glisser son tambour d'une valeur à la suivante ; l'aperçu montre l'image où il s'arrête.

Une copie suit son programme : si l'on change le dessin dans le `.ino`, il faut changer aussi la copie (`pepit/hw/miroirs/`). Les polices des cartes y sont reprises par `arduino/miroirs_polices.py`.

## Un petit écran sans programmer : la carte écran Pepit

Avec le programme `arduino/pepit_ecran/`, un ESP32 et un petit écran couleur montrent n'importe quel [cadran du catalogue](../configuration/cadrans.md). **Pepit dessine et envoie l'image ; la carte ne fait que l'afficher.** Changer d'instrument, c'est changer une ligne du profil : la carte n'est pas reprogrammée.

Écran pris en charge : le rond DFRobot 2,2" (DFR0529, contrôleur ST7687S, 128 × 128). Son câblage est en tête de `ecran_st7687s.h`. Pour un autre modèle, il faut écrire un pilote semblable (l'initialiser, lui envoyer des lignes) et ajouter un environnement dans `platformio.ini`.

**La mettre en service :**

1. Brancher l'ESP32 en USB. Page **Périphériques**, clic droit sur sa ligne → « Programmer en carte Pepit… » (si l'accès est refusé, « Autoriser » d'abord).
2. Choisir l'écran, saisir le nom et le mot de passe du wifi (un ESP32 ne voit que le **2,4 GHz**), puis « Programmer ». Pepit téléverse le programme, donne le wifi à la carte et dit si elle l'a rejoint. On peut alors la débrancher et l'alimenter n'importe où. Rien à installer ni à compiler.
3. La déclarer dans `materiel.yaml`, puis poser un cadran dessus, avec une [`planche`](../configuration/types.md#planche-de-bord-planche) à la taille du cadran :

    ```yaml
    cartes:
      ecran_rond:
        produit: PEPIT-ECRAN
        port: 8094                  # un port différent par carte écran
        ecran:                      # facultatif : la carte donne sa définition en se
          definition: [128, 128]    # connectant ; ceci sert à l'aperçu avant
          rond: true
    ```

**Un exemple complet** : `config/avions/exemple-ecran-esp32/`, un anémomètre sur l'écran rond. La page Simulateur montre les pixels envoyés à la carte, avec la mire d'essai, la rotation et les marges ; elle marche aussi sans la carte ni X-Plane.

**Aucune adresse IP à régler.** La box donne la sienne à la carte, et la carte cherche Pepit sur le réseau. Si le PC change d'adresse, elle le retrouve. Si votre réseau bloque cette recherche, donnez l'adresse du PC dans « Adresse du PC » ; elle doit alors rester la même.

**Changer de wifi, de nom ou de port** : rebranchez la carte en USB et rouvrez la même fenêtre, « Envoyer seulement les réglages ». La carte garde ses réglages quand on la reprogramme. Son mot de passe wifi reste dans sa mémoire ; Pepit ne l'enregistre pas et ne peut pas le relire.

Ce que dit l'écran de la carte :

| Message | Sens |
|---|---|
| `SANS WIFI` | pas encore réglée |
| `WIFI` et le nom de la carte | elle se connecte |
| `WIFI`, `RESEAU INTROUVABLE` ou `MOT DE PASSE REFUSE` | réglage du wifi à corriger |
| `ATTENTE`, le port, l'adresse de la carte | sur le wifi, elle cherche Pepit |

Si elle reste sur `ATTENTE` : vérifiez que Pepit tourne avec un profil qui la déclare, que le port est le même des deux côtés, et le pare-feu du PC (`sudo ufw allow 8094`). Pepit arrêté, elle revient à ce message au lieu de garder une image figée.

Le [protocole](../reference/protocoles.md#carte-ecran-pepit) est court : on peut le reprendre sur une autre carte.

## Arduino Nano sans programmer : le programme générique Pepit

Le programme `arduino/pepit_nano/` ne sait pas ce qui est branché sur le Nano. On le téléverse **une fois**, sans rien y changer ; le câblage se règle ensuite dans Pepit, comme pour une carte OpenCockpits ou EFDE.

- **Toutes les broches libres sont des entrées** : D2 à D12 et A0 à A5. Un interrupteur, un poussoir ou les deux contacts d'un encodeur vont **de la broche à la masse** (GND) ; rien d'autre à câbler, le Nano tire ses entrées vers le +5 V. Le numéro d'entrée est le numéro de broche : D2 = 2, A0 = 14, A5 = 19.
- **Un écran LCD 16 × 2 à module I2C** (4 fils : GND, VCC, SDA sur A4, SCL sur A5) est trouvé tout seul, à l'adresse 0x20 à 0x27 ou 0x38 à 0x3F (0x27 et 0x3F, les plus courantes, d'abord). A4 et A5 ne sont alors plus des entrées.
- D0 et D1 servent au câble USB, D13 à la LED de la carte ; A6 et A7 ne lisent que des tensions (pas utilisées).
- **Un écran sans module I2C** (LCD 16 × 2 branché en direct, ou écran graphique 12864 à contrôleur ST7920 branché en série, PSB à la masse) se règle dans la page Cartes, section « Écran » : on choisit son type et ses broches ; Pepit les envoie à la carte à chaque connexion. Le 12864 affiche 4 lignes de 16 caractères.
- **Des LED** (version 3 du programme, ou plus récente) : Pepit peut allumer et éteindre des broches, par exemple une LED par [mode](../configuration/types.md#modes-dune-carte-modes) du boîtier (radio, pilote).
- **Arduino Nano R4** (processeur Renesas) : Pepit la reconnaît, mais ne sait pas encore la programmer ; téléversez `arduino/pepit_nano/pepit_nano.ino` avec l'IDE Arduino.
- Le même programme tourne sur une **Wemos D1 mini** (ESP8266, wifi éteint) : entrée n = GPIO n, broches D3 à D7 libres, écran I2C sur D1 (SCL) et D2 (SDA) ; D3 et D4 ne doivent pas être à la masse au démarrage.

**Le mettre en service :**

1. Le programmer **depuis Pepit** : page Périphériques, clic droit sur la ligne du Nano → « Programmer en carte Pepit… » (il faut `avrdude` : `sudo apt install avrdude`). Chaque version de Pepit apporte le programme déjà compilé ; quand elle en apporte un plus récent, la page Cartes le signale avec un bouton « Programmer cette carte… ». Depuis un clone git, PlatformIO marche aussi, Pepit fermé (il occupe le port série) :

    ```sh
    cd arduino/pepit_nano
    pio run -t upload                 # Nano récent
    pio run -e nano_ancien -t upload  # clone : « not in sync »
    ```

2. Lancer Pepit. Quelques secondes après le branchement, la page **Cartes** montre « Arduino Nano » et ses broches, qui s'allument quand on actionne un bouton (une bulle l'annonce aussi). Si la page Périphériques marque le Nano inaccessible, le bouton « Autoriser » lui ouvre l'accès.
3. **« Assigner une commande… »** : on tourne l'encodeur, on appuie sur le bouton, on choisit ce qu'il fait dans X-Plane. Pour un encodeur, l'assistant propose 4 changements par cran (module KY-040) et, pour une commande `…_up`, trouve la commande `…_down`.
4. L'écran s'écrit dans le YAML, avec [`ecran_lcd`](../configuration/types.md#ecran-lcd-dun-nano-pepit-ecran_lcd) : des lignes modèles remplies avec des valeurs du simulateur.

**Un exemple complet** : la radio COM1 de `config/avions/exemple-nano/` (écran, deux encodeurs MHz et kHz, échange des fréquences), avec son propre `materiel.yaml`. L'écran est dans `radio.yaml` ; les encodeurs et le bouton sont dans `assignations.yaml`, le fichier de l'assistant, qui peut donc les réassigner pour un autre câblage. Pas à pas : le [tutoriel](../demarrage/tutoriel-nano.md).

```sh
pepit-simulateur config/avions/exemple-nano
```

**Comment Pepit le reconnaît.** Il essaie chaque port série d'une puce d'Arduino (CH340, CH9102, FTDI, Arduino d'origine) une fois par branchement : il l'ouvre et attend la présentation « PEPIT NANO ». Ouvrir le port redémarre l'Arduino : un autre montage branché en USB redémarre donc une fois au lancement de Pepit, sans autre effet. Un port déjà ouvert par Pepit (le radar, une carte IOCP par USB) n'est jamais essayé.

**Le protocole** (version 4), pour qui veut le reprendre sur une autre carte : lignes de texte à 115200 bauds.

| Sens | Ligne | Rôle |
|---|---|---|
| carte → Pepit | `PEPIT NANO 4 entrees=2-12,14-19 ecran=i2c:27 [carte=d1mini]` | présentation : version, broches lues, écran trouvé (`aucun`, `i2c:27`, `direct`, `st7920`), carte (Nano par défaut) |
| carte → Pepit | `E 0000C` | état des entrées, à chaque changement et chaque seconde : bit n = broche n à la masse |
| carte → Pepit | `ECRAN direct` | réponse à `L` ou `S` (`i2c` : module I2C présent, ignoré ; `erreur` : broche impossible) |
| Pepit → carte | `?` | se présenter |
| Pepit → carte | `T0 texte` … `T3 texte` | une ligne de l'écran (16 caractères ; 4 lignes sur le 12864) |
| Pepit → carte | `L 4 5 14 12 13 16` | écran LCD 16 × 2 branché en direct : broches RS, E, D4 à D7 |
| Pepit → carte | `S 0 4 5` | écran 12864 (ST7920) en série : broches RS, R/W, E |
| Pepit → carte | `O 11 1` | broche 11 en sortie, à 1 ou 0 (LED d'un mode) |

Les broches de `L`, `S` et `O` cessent d'être des entrées. Le tout est décrit en tête de `arduino/pepit_nano/pepit_nano.ino`.

## Une carte IOCP par le câble USB

Un Arduino sans wifi (Nano, Uno, Mega) parle IOCP sur son port série, avec les mêmes lignes qu'en wifi : il annonce ses variables (`Arn.Inicio:1:2:`), reçoit leurs valeurs, envoie ses entrées. Pepit le retrouve par la puce USB qui le relie au PC.

```yaml
cartes:
  boite_radio:
    produit: IOCP-USB
    usb: 1a86:7523      # VID:PID de sa puce USB (page Périphériques) : CH340 des clones ;
                        # 0403:6001 pour la puce FTDI d'un Nano d'origine
    port_usb: "1-14"    # sa prise : seulement si une autre carte a la même puce
    vitesse: 115200     # celle du programme de la carte
```

Ouvrir le port redémarre l'Arduino : Pepit n'envoie rien tant qu'il ne s'est pas annoncé, et l'annonce suffit pour tout lui renvoyer. La page Simulateur affiche « connectée (/dev/ttyUSB0, variables 1, 2) » une fois l'annonce reçue.

**Un exemple complet** : la radio COM1 sur Arduino Nano (`arduino/radio_nano_iocp/`) et son profil `config/avions/exemple-radio-usb/`. Le profil a son propre `materiel.yaml`, qui ne touche pas à celui du cockpit. En haut du programme, on choisit l'écran (module I2C au dos, ou branché en direct), l'adresse I2C et les broches des encodeurs :

```sh
cd arduino/radio_nano_iocp
~/.platformio/penv/bin/pio run -t upload            # Nano récent
~/.platformio/penv/bin/pio run -e nano_ancien -t upload   # clone avec l'ancien chargeur
pepit-simulateur config/avions/exemple-radio-usb
```

Le programme n'utilise aucune bibliothèque à installer (le pilote de l'écran est dans `lcd.h`). Si un encodeur tourne à l'envers, mettez `INVERSER_SENS` à `true` ; s'il faut deux clics pour un cran, `TRANSITIONS_PAR_CRAN` à 2 (4 au départ, la valeur des modules KY-040).

## Une carte série à protocole propre : le radar

Le radar du 146 (Arduino Mega) ne parle pas IOCP : il reçoit une image, trop lourde pour des lignes de texte. Il se déclare comme carte série : Pepit la retrouve par la puce USB qui la relie au PC, et elle doit se présenter par une ligne « PEPIT … » au démarrage. Les trames lui sont envoyées une à une, chacune attendant son accusé de réception.

```yaml
cartes:
  radar:
    produit: SERIE
    usb: 1a86:7523      # VID:PID de sa puce USB (page Périphériques)
    port_usb: "1-14"    # sa prise : indispensable si une autre carte a la même puce
    vitesse: 115200
```

Pour reprogrammer une carte par le câble USB (IOCP ou série), **quittez d'abord Pepit** (« Quitter Pepit ») : il occupe son port, et le téléversement échouerait.

## Pièges rencontrés en reprenant des cartes SIOC

- **Annoncer ses variables.** Une carte qui n'envoie pas `Arn.Inicio` ne reçoit rien.
- **Une adresse IP valide.** Un octet va de 0 à 255 : « 192.168.1.500 » n'existe pas, et l'ESP le ramène en silence à 192.168.1.244.
- **Le mot de passe wifi hors du programme.** Il va dans `secrets.h`, que git ignore : il n'est jamais publié.
- **Le droit sur le port série.** Le téléversement par câble demande le groupe `dialout`. Sans fermer sa session, `sg dialout -c "…"` lance une commande avec ce groupe.
- **LilyGo T5 4,7".** Sa bibliothèque (LilyGo-EPD47) ne compile pas sur ESP32 avec les dernières versions de la plateforme : `platformio.ini` impose `espressif32@6.12.0`. Si la compilation réclame le module Python `intelhex`, installez-le dans l'environnement de PlatformIO : `~/.platformio/penv/bin/python -m pip install intelhex`.
- **Encre électronique.**
    - Coupez toute son alimentation après chaque dessin (`epd_poweroff_all`), sinon une coupure de courant peut laisser des traînées.
    - Un programme qui réécrit sans cesse le même texte sans effacer l'écran laisse un fantôme durable. Plusieurs cycles d'effacement au démarrage l'usent.
    - Ne rafraîchissez l'écran que quand une valeur change.
