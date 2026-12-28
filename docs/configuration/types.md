# Types de commandes

Chaque commande d'un instrument a un `type`, qui dit comment lire les entrées de la carte et ce qu'elles produisent.

## Vue d'ensemble

| Type | Rôle | Paramètres principaux |
|---|---|---|
| `interrupteur` | interrupteur ou poussoir | `entree`, `inverse`, `commande_on`, `commande_off`, `bascule`, `etat`, `etat_on` |
| `selecteur` | sélecteur à positions (la première position active l'emporte) | `positions`, `defaut`, `dataref`, `valeurs` |
| `roue_codeuse` | chiffres codés en binaire sur 3 entrées (transpondeur) | `entrees`, `dataref` |
| `encodeur` | encodeur rotatif : une valeur, ou une commande par cran | `entrees`, `min`, `max`, `pas`, `boucle`, `inverse`, `depart`, `acceleration`, `dataref`, `transitions`, `commande_plus`, `commande_moins` |
| `encodeur_vitesse` | vitesse avec bascule IAS / Mach (bouton C/O) | `entree_bascule`, `niveau_bascule`, `ias`, `mach`, `altitude_de`, `mach_dataref`, `bascule` |
| `poussoir` | poussoirs → commandes du simulateur | `entrees` (`{entrée: commande}`, ou une liste de commandes), `niveau` |
| `voyant` | voyants qui suivent des valeurs du simulateur | `leds` (`{voyant: dataref}`) |
| `clavier` | clavier (CDU) : chaque touche déclenche une commande | `touches` |
| `ecran_cdu` | écran d'un CDU (16 × 24 caractères, couleurs) : le FMS standard d'X-Plane, ou l'UFMC de FJCC (FMC du BAe 146) | `source` (`xplane` d'office, ou `ufmc`), `cote` (1 commandant, 2 copilote ; FMS d'X-Plane seulement) |
| `panneau_radio` | boîtier radio (radio Airbus) : sources COM/NAV/ADF, bagues, transfert | `sources`, `molette_externe`, `molette_interne`, `echange`, `alimentation`, `alimentation_on`, `niveau` |
| `dme` | indicateur DME Collins IND-42C sur le DME EFDE | `canal`, `autotest`, `retroeclairage` |
| `jauge` | jauge du bus FDBUS | `jauge`, `dataref`, `echelle`, `repos`, `course`, `rotation` |
| `manette_gaz` | manette des gaz : un axe pilote la poussée d'un ou plusieurs moteurs | `axe`, `datarefs`, `ralenti`, `plein_gaz`, `coupure`, `valeur_coupure` |
| `levier` | levier à crans : un axe pose un levier de l'avion (volets…) sur un cran | `axe`, `dataref`, `crans` |
| `iocp_sortie` | valeurs du simulateur envoyées à une carte IOCP (wifi ou USB) | `variables`, `echelle`, `essai` |
| `iocp_page` | page d'un livret choisie selon une valeur du simulateur, envoyée à une carte IOCP | `source`, `choix`, `variables`, `pages` |
| `iocp_entree` | entrées d'une carte IOCP (encodeurs, poussoirs) → commandes du simulateur | `entrees` |
| `ecran_lcd` | lignes de texte sur l'écran LCD d'un Nano Pepit, remplies avec des valeurs du simulateur | `lignes`, `valeurs`, `echelles`, `largeur` |
| `pilote_auto_rj` | modes du pilote automatique de l'Avro RJ, simulés | `boutons`, `fd_gauche`, `fd_droit`, `at_arme`, `desengager` |
| `boitier` | boîtier à modes décrit mode par mode, encodeur par encodeur (à la Octavi) | `encodeurs`, `modes` (`tourner`, `pousser`), `ecran`, `leds`, `transitions` |
| `modes` | modes d'une carte (radio, pilote…) : un appui change de mode, les autres commandes déclarent leur `mode` | `modes`, `changer`, `leds` |

Partout où un dataref ou une commande est attendu, on peut écrire un nom du [dictionnaire des fonctions](dictionnaire.md), ou `fonction:` pour tout le branchement.

Un type ou un paramètre que Pepit ne connaît pas est refusé, avec sa ligne et le nom le plus proche. Les profils écrits avant ces noms sont [convertis tout seuls](migration.md).

## Options communes : afficheurs et voyants

Sur une carte à afficheurs (MCP), une commande peut piloter un afficheur (`afficheur: HDG`) ou un voyant (`voyant: A/T ARM`). Pour l'afficheur :

- `zeros_devant: true` : tous les chiffres remplis (cap « 045 ») ;
- `chiffres_min: 3` : au moins 3 chiffres (altitude 0 → « 000 ») ;
- `eteint_si: 0` : afficheur éteint pour cette valeur ;
- `allume_si: <dataref>` : afficheur éteint tant que ce dataref vaut 0, par exemple la fenêtre V/S du 737 tant que le mode V/S n'est pas engagé.

## Interrupteurs, sélecteurs, chiffres

```yaml
fd_gauche:
  type: interrupteur
  entree: 15
  commande_on: sim/autopilot/fdir_command_bars_on
  commande_off: sim/autopilot/fdir_command_bars_off
```

- `commande_on` / `commande_off` sont envoyées à chaque changement de position, et à la connexion du simulateur.
- **Plusieurs commandes pour une position** : une liste, envoyée dans l'ordre. Un seul interrupteur pour les deux phares, ou les deux essuie-glaces, du RJ :

    ```yaml
    phares:
      type: interrupteur
      entree: 7
      commande_on: [sim/lights/landing_01_light_on, sim/lights/landing_02_light_on]
      commande_off: [sim/lights/landing_01_light_off, sim/lights/landing_02_light_off]
    ```

    De même pour un `poussoir` : `entrees: {4: [commande_1, commande_2]}`, et pour un encodeur en mode commande (`commande_plus`, `commande_moins`). Les noms du [dictionnaire](dictionnaire.md) sont acceptés dans la liste. L'assistant de la page Cartes l'écrit aussi : « Ajouter une autre commande » à son étape 2. Avec `etat`, l'état de l'avion n'est suivi que par ce seul dataref : réservez la liste aux commandes qui vont ensemble.
- `bascule` + `etat` + `etat_on` : pour un interrupteur que le simulateur ne connaît qu'en bascule ; la commande est répétée tant que l'avion n'est pas dans la position du matériel.
- `commande_on` / `commande_off` + `etat` : interrupteur à commandes haut / bas (FD BARS du BAe 146) ; la commande n'est envoyée que si l'avion n'est pas déjà dans la bonne position, au plus trois fois.
- `inverse: true` : la position « on » est l'entrée au repos (barre DISENGAGE baissée).

Les **sélecteurs** et les **chiffres codés** (`roue_codeuse`, transpondeur) sont filtrés en **groupe** : sinon, les bits qui basculent à quelques millisecondes d'écart feraient apparaître des valeurs intermédiaires fausses. Leur position est poussée vers le simulateur à chaque changement et à la connexion.

## Encodeurs

```yaml
cap:
  type: encodeur
  entrees: [6, 7]
  min: 0
  max: 359
  boucle: true            # 359 → 0
  afficheur: HDG
  zeros_devant: true
  fonction: pa.cap
```

Un changement d'état est un cran, comme sur le MCP OpenCockpits. Un module KY-040 (montages Arduino) fait un cycle complet de quatre changements par cran : `transitions: 4` (ou 2 pour certains encodeurs). Les encodeurs accélèrent quand les crans s'enchaînent vite (par défaut ×3 sous 0,15 s et ×10 sous 0,06 s ; réglable avec `acceleration`). Un encodeur à commandes (`commande_plus`, `commande_moins`) n'accélère que si on le demande (`acceleration: true` : la commande part 3 ou 10 fois par cran) : une fréquence avance ainsi d'un pas par cran. Avec un `dataref`, la valeur est écrite quand on tourne et suit le simulateur quand elle y change.

Avec `commande_plus` et `commande_moins`, chaque cran envoie une commande du simulateur au lieu de changer une valeur : c'est ce qu'il faut pour les fréquences radio, dont le pas n'est pas régulier (8,33 kHz).

```yaml
khz:
  type: encodeur
  entrees: [5, 6]
  transitions: 4
  commande_plus: sim/radios/stby_com1_fine_up_833
  commande_moins: sim/radios/stby_com1_fine_down_833
```

L'**`encodeur_vitesse`** ajoute la bascule IAS / Mach : avec `altitude_de`, le bouton C/O convertit la vitesse à l'altitude affichée (atmosphère standard, QNH 1013, vent nul). Le Mach s'affiche `.78` sur le MCP.

## Jauges FDBUS : `jauge`

```yaml
vitesse_verticale:
  type: jauge
  jauge: Vitesse verticale      # nom donné au banc de test
  fonction: vitesse_verticale
```

Le nom renvoie, dans `config/fdbus.yaml`, au module, à la sortie et à l'étalonnage réglés au [banc de test](../utilisation/banc.md). Le profil dit seulement quelle valeur la jauge indique (`dataref`, multipliée par `echelle` si besoin). Sans simulateur, l'aiguille revient au repos (`repos`, 0 par défaut). Un module absent, ou d'un autre type que celui étalonné, est signalé et ne reçoit rien.

La page Simulateur dessine le cadran de chaque jauge, repères d'étalonnage et aiguille compris. Deux réglages, facultatifs, l'accordent au vrai cadran ; ils ne changent rien à ce que reçoit le module :

| Paramètre | Rôle | Par défaut |
|---|---|---|
| `course` | angle parcouru par l'aiguille d'un bout à l'autre de l'étalonnage, en degrés (1 à 360) | 270 |
| `rotation` | rotation du cadran, en degrés, dans le sens horaire (`-90` : un quart de tour vers la gauche) | 0 |

```yaml
vitesse_verticale:
  type: jauge
  jauge: Vitesse verticale
  fonction: vitesse_verticale
  rotation: -90           # le zéro à 9 heures, comme le variomètre du 146
```

La case « Balayer les repères d'étalonnage » de la vue fait passer l'aiguille d'un repère à l'autre, même sans X-Plane (voir [les mires d'essai](../utilisation/cockpit.md#les-mires-dessai)).

## Manettes des gaz : `manette_gaz`

```yaml
gauche:
  type: manette_gaz
  axe: 0
  datarefs: [moteur1.manette, moteur2.manette]   # une manette pour deux moteurs
  ralenti: 0.70
  plein_gaz: 0.03
  coupure: 0.80          # au-delà : position OFF
  valeur_coupure: -0.1
```

La position de l'axe (0 à 1) devient une poussée entre `ralenti` (0) et `plein_gaz` (1), dans un sens ou dans l'autre. Au-delà du ralenti, la poussée reste nulle. Avec `coupure`, une position encore plus loin donne `valeur_coupure` : la position OFF (carburant coupé) des avions sans inverseur ; on en ressort en revenant un peu vers le cran, pour qu'une vibration ne coupe pas le moteur.

!!! warning "Désaffecter les axes dans X-Plane"
    Les axes utilisés par Pepit doivent être sur « None » dans les réglages joystick d'X-Plane, sinon les deux écrivent la poussée.

## Leviers à crans : `levier`

```yaml
volets:
  type: levier
  axe: 2
  dataref: volets.levier
  crans:                  # nom: [position de l'axe, valeur écrite]
    "0°": [0.00, 0]
    "18°": [0.257, 0.25]
    "24°": [0.493, 0.5]
    "30°": [0.744, 0.75]
    "33°": [1.00, 1]
```

L'axe choisit le cran le plus proche, et Pepit écrit sa valeur. Près de la limite entre deux crans, le levier reste sur son cran : une vibration ne fait pas osciller les volets. Pour relever la position de chaque cran, ouvrez la carte dans la page Cartes et passez les crans un à un.

Le levier physique fait foi. Pepit écrit son cran à la connexion d'X-Plane, à chaque changement et au bouton « Réaligner le cockpit » de la page Simulateur. Si X-Plane affiche un autre cran (avion rechargé, levier bougé à la souris), Pepit le réécrit jusqu'à trois fois. Ensuite il laisse faire, et le panneau montre l'écart.

!!! warning "Désaffecter l'axe dans X-Plane"
    Comme pour les manettes des gaz, l'axe doit être sur « None » dans les réglages joystick d'X-Plane.

## Cartes IOCP : `iocp_sortie`, `iocp_page`, `iocp_entree`

```yaml
afficheur:
  type: iocp_sortie
  variables:
    201: carburant.aile_gauche
    202: carburant.aile_droite
```

```yaml
livret:
  type: iocp_page
  source: masse.totale
  choix: superieur              # page de la masse immédiatement supérieure (ou « proche »)
  variables: {page: 210, vr_18: 211, v2_18: 212}
  pages:
    38000: {vr_18: 128, v2_18: 134}
```

```yaml
boutons:
  type: iocp_entree
  entrees:
    11: [sim/radios/stby_com1_coarse_up_833, sim/radios/stby_com1_coarse_down_833]   # encodeur
    13: sim/radios/com1_standy_flip                                                  # poussoir
```

Pour essayer la carte sans X-Plane, `essai:` donne une valeur à envoyer par variable (dans l'unité du simulateur, avant `echelle`) ; la case « Envoyer les valeurs d'essai du profil » de la page Simulateur les envoie (voir [les mires d'essai](../utilisation/cockpit.md#les-mires-dessai)) :

```yaml
afficheur:
  type: iocp_sortie
  variables:
    201: carburant.aile_gauche
    202: carburant.aile_droite
  essai: {201: 4200, 202: 4150}     # kg
```

Seules des variables de `variables` peuvent y figurer. Sans `essai:`, la case est grisée. Décochée, la carte retrouve les valeurs d'X-Plane. `iocp_page` n'a rien à déclarer : sa case envoie la première page du livret.

Une liste de deux commandes est un encodeur : la carte envoie le nombre de crans, positif dans le sens horaire (première commande), négatif dans l'autre. Une seule commande est un poussoir : elle part à chaque valeur non nulle reçue (l'appui), le 0 du relâché ne fait rien.

Ces trois types demandent une carte IOCP : `produit: IOCP` (wifi) ou `produit: IOCP-USB` (câble). Voir [Cartes Arduino et ESP (IOCP)](../materiel/cartes-wifi.md).

## Écran LCD d'un Nano Pepit : `ecran_lcd`

```yaml
ecran:
  type: ecran_lcd
  lignes:
    - "Active   Standby"
    - "{actif:7.3f}↔ {attente:7.3f}"
  valeurs:
    actif: sim/cockpit2/radios/actuators/com1_frequency_hz_833
    attente: sim/cockpit2/radios/actuators/com1_standby_frequency_hz_833
  echelles: {actif: 0.001, attente: 0.001}     # kHz → MHz
```

Chaque ligne est un modèle : les noms entre accolades prennent la valeur de `valeurs` (dataref ou nom du dictionnaire), multipliée par `echelles`, avec le format de Python (`{nom:7.3f}`, `{nom:05.0f}`, `{nom}`). Tant qu'une valeur n'est pas connue (X-Plane absent), elle s'affiche en tirets. Les lignes sont coupées ou complétées à `largeur` (16 par défaut). L'écran connaît `→`, `←`, `°` et `↔` ; les autres caractères hors ASCII deviennent « ? ». Seules les lignes qui changent partent vers la carte. Voir [le Nano Pepit](../materiel/cartes-wifi.md#arduino-nano-sans-programmer-le-programme-generique-pepit).

Avec des [modes](#modes-dune-carte-modes) sur la carte, les lignes peuvent dépendre du mode : l'écran montre alors ce que règlent les encodeurs.

```yaml
  lignes:
    radio: ["COM1  Act  Stby", "{actif:7.3f}↔{attente:7.3f}"]
    pilote: ["VIT  CAP   ALT", "{vit:3.0f}  {cap:03.0f} {alt:5.0f}"]
```

Un mode qui a moins de lignes efface les autres en y passant.

## Boîtier à modes : `boitier`

Un **raccourci d'écriture** pour un boîtier à plusieurs modes (radio, pilote…), à la manière d'une Octavi : mode par mode, encodeur par encodeur. Pas à pas : le [tutoriel du boîtier à modes](../demarrage/tutoriel-boitier.md).

À la lecture du profil, Pepit le traduit en commandes ordinaires de la forme détaillée : une commande [`modes`](#modes-dune-carte-modes), des [encodeurs](#encodeurs) et des poussoirs (`poussoir`) qui portent leur `mode:`, un [écran](#ecran-lcd-dun-nano-pepit-ecran_lcd). La forme détaillée reste la référence : tout ce que fait un boîtier s'y écrit aussi, et c'est elle qu'écrit l'assistant « Assigner une commande… ». Un test vérifie que les deux écritures donnent le même cockpit.

```yaml
boitier:
  type: boitier
  encodeurs:                    # deux contacts, puis le poussoir
    enc1: [2, 3, 4]
    enc2: [5, 6, 7]
    enc3: [8, 9, 10]
  modes:                        # le premier : le mode au démarrage
    radio:
      enc2: {tourner: radio.com1.mhz, pousser: {mode: pilote}}
      enc3: {tourner: radio.com1.khz, pousser: radio.com1.echange}
    pilote:
      enc1: {tourner: pa.vitesse.molette}
      enc2: {tourner: pa.cap.molette}
      enc3: {tourner: pa.altitude.molette, pousser: {mode: radio}}
  ecran:                        # facultatif : les lignes, par mode
    radio: ["COM1  Act  Stby", "{act:7.3f}↔{stby:7.3f}"]
    pilote: ["VIT  CAP   ALT", "{vit:3.0f}  {cap:03.0f} {alt:5.0f}"]
  valeurs: {act: radio.com1.active, stby: radio.com1.attente,
            vit: pa.vitesse, cap: pa.cap, alt: pa.altitude}
  leds: {radio: A1, pilote: A2} # facultatif : une LED par mode
  transitions: 4                # changements par cran (4 : module KY-040, d'office)
```

- **`tourner`** : une molette du [dictionnaire](dictionnaire.md) (`commande_plus` / `commande_moins`), ou deux commandes d'X-Plane `[sens horaire, sens inverse]`.
- **`pousser`** (appuyer sur l'encodeur) : une commande du dictionnaire ou d'X-Plane, une liste de commandes envoyées dans l'ordre, **`{mode: pilote}`** pour passer à ce mode, ou **`suivant`** pour le mode suivant.
- **`ecran`** et **`valeurs`** : comme pour [`ecran_lcd`](#ecran-lcd-dun-nano-pepit-ecran_lcd), avec des lignes par mode. L'échelle (kHz → MHz) vient du dictionnaire.
- **Tourner vite accélère** les molettes que le dictionnaire marque `acceleration: true` (cap, altitude, vitesse, course, calage), pas les fréquences. `acceleration: false` (ou `true`) à côté de `tourner` change cela pour un encodeur.

Deux profils d'exemple, sous « Exemples » dans la page Simulateur : `exemple-nano-modes` (radio, pilote, NAV1) et `exemple-boitier-ifr` (COM1, COM2, ILS, pilote automatique, à la manière d'une Octavi IFR-1, avec deux boutons propres au mode pilote).

Les fonctions du dictionnaire d'X-Plane prévues pour un boîtier :

| Molette (`tourner`) | Commandes (sens horaire, sens inverse) |
|---|---|
| `pa.vitesse.molette` | `sim/autopilot/airspeed_up`, `sim/autopilot/airspeed_down` (accélère) |
| `pa.cap.molette` | `sim/autopilot/heading_up`, `sim/autopilot/heading_down` (accélère) |
| `pa.altitude.molette` | `sim/autopilot/altitude_up`, `sim/autopilot/altitude_down` (accélère) |
| `pa.vitesse_verticale.molette` | `sim/autopilot/vertical_speed_up`, `sim/autopilot/vertical_speed_down` (accélère) |
| `radio.com1.mhz` | `sim/radios/stby_com1_coarse_up_833`, `sim/radios/stby_com1_coarse_down_833` |
| `radio.com1.khz` | `sim/radios/stby_com1_fine_up_833`, `sim/radios/stby_com1_fine_down_833` |
| `radio.com2.mhz` | `sim/radios/stby_com2_coarse_up_833`, `sim/radios/stby_com2_coarse_down_833` |
| `radio.com2.khz` | `sim/radios/stby_com2_fine_up_833`, `sim/radios/stby_com2_fine_down_833` |
| `radio.nav1.mhz` | `sim/radios/stby_nav1_coarse_up`, `sim/radios/stby_nav1_coarse_down` |
| `radio.nav1.khz` | `sim/radios/stby_nav1_fine_up`, `sim/radios/stby_nav1_fine_down` |
| `nav1.course.molette` | `sim/radios/obs1_up`, `sim/radios/obs1_down` (accélère) |
| `calage.molette` | `sim/instruments/barometer_up`, `sim/instruments/barometer_down` (accélère) |

| Bouton (`pousser`) | Commande |
|---|---|
| `pa.altitude_arm` | `sim/autopilot/altitude_arm` |
| `pa.deconnexion` | `sim/autopilot/servos_off_any` |
| `pa.cap.synchro` | `sim/autopilot/heading_sync` |
| `pa.engager` | `sim/autopilot/servos_toggle` |
| `radio.com1.echange` | `sim/radios/com1_standy_flip` |
| `radio.com2.echange` | `sim/radios/com2_standy_flip` |
| `radio.nav1.echange` | `sim/radios/nav1_standy_flip` |
| `calage.standard` | `sim/instruments/barometer_2992` |

| Valeur (`valeurs`) | Dataref |
|---|---|
| `pa.cap` | `sim/cockpit2/autopilot/heading_dial_deg_mag_pilot` |
| `pa.altitude` | `sim/cockpit2/autopilot/altitude_dial_ft` |
| `pa.vitesse` | `sim/cockpit2/autopilot/airspeed_dial_kts_mach` |
| `pa.vitesse_verticale` | `sim/cockpit2/autopilot/vvi_dial_fpm` |
| `radio.com1.active` | `sim/cockpit2/radios/actuators/com1_frequency_hz_833` × 0.001 |
| `radio.com1.attente` | `sim/cockpit2/radios/actuators/com1_standby_frequency_hz_833` × 0.001 |
| `radio.com2.active` | `sim/cockpit2/radios/actuators/com2_frequency_hz_833` × 0.001 |
| `radio.com2.attente` | `sim/cockpit2/radios/actuators/com2_standby_frequency_hz_833` × 0.001 |
| `radio.nav1.active` | `sim/cockpit2/radios/actuators/nav1_frequency_hz` × 0.01 |
| `radio.nav1.attente` | `sim/cockpit2/radios/actuators/nav1_standby_frequency_hz` × 0.01 |
| `calage` | `sim/cockpit2/gauges/actuators/barometer_setting_in_hg_pilot` |
| `nav1.course` | `sim/cockpit2/radios/actuators/nav1_obs_deg_mag_pilot` |

D'autres fonctions s'ajoutent au dictionnaire, ou dans la section `fonctions:` d'un profil : un boîtier pour un avion particulier s'écrit avec les commandes de cet avion.

**Un boîtier écrit pour la version 0.3** utilisait des noms courts, qui ne sont plus acceptés. Leur remplaçant :

| 0.3 | Dictionnaire |
|---|---|
| `com1_mhz`, `com1_khz`, `com1_swap` | `radio.com1.mhz`, `radio.com1.khz`, `radio.com1.echange` |
| `com2_mhz`, `com2_khz`, `com2_swap` | `radio.com2.mhz`, `radio.com2.khz`, `radio.com2.echange` |
| `nav1_mhz`, `nav1_khz`, `nav1_swap`, `nav1_obs` | `radio.nav1.mhz`, `radio.nav1.khz`, `radio.nav1.echange`, `nav1.course.molette` |
| `ap_speed`, `ap_heading`, `ap_altitude`, `ap_vs` | `pa.vitesse.molette`, `pa.cap.molette`, `pa.altitude.molette`, `pa.vitesse_verticale.molette` |
| `ap_toggle`, `ap_heading_sync` | `pa.engager`, `pa.cap.synchro` |
| `baro`, `baro_std` | `calage.molette`, `calage.standard` |
| `{com1}`, `{com1_stby}`, `{ap_heading}`… dans l'écran | un nom de votre choix, relié sous `valeurs` : `act: radio.com1.active`, `cap: pa.cap`… |

## Modes d'une carte : `modes`

La forme détaillée, sous le [boîtier à modes](#boitier-a-modes-boitier) : chaque commande écrite une à une. Utile pour mêler aux encodeurs des interrupteurs, des sélecteurs ou des commandes propres à un avion. Un même boîtier peut servir à plusieurs choses, comme une Octavi : trois encodeurs règlent les fréquences en mode radio, puis la vitesse, le cap et l'altitude du pilote automatique en mode pilote. Un appui sur un bouton change de mode ; l'écran montre ce que règlent les encodeurs ; une LED par mode le confirme.

```yaml
mode:
  type: modes
  modes: [radio, pilote, nav1]       # le premier : le mode au démarrage
  changer:                           # dans chaque mode : entrée → mode où aller
    radio: {7: pilote, 4: nav1}
    pilote: {10: radio, 4: nav1}
    nav1: {4: radio}
  leds: {radio: A1, pilote: A2, nav1: A3}   # facultatif (programme générique Pepit, version 3)
```

- **Les autres commandes de la carte disent dans quel mode elles servent** : `mode: pilote`, ou une liste `mode: [pilote, nav1]`. Sans `mode`, une commande sert dans tous les modes. Une même entrée peut servir à des commandes différentes dans des modes différents (l'encodeur 2 règle les MHz en mode radio et le cap en mode pilote) ; Pepit refuse deux commandes sur la même entrée dans le même mode.
- **Hors de son mode, une commande dort** : elle ne reçoit rien. Elle se réveille sans à-coup : un encodeur tourné dans un autre mode ne fait pas de saut au retour. L'appui qui change de mode n'agit pas, en plus, dans le nouveau mode.
- **`changer: {4: suivant}`** (sans mode autour) : l'entrée 4 passe au mode suivant, dans tous les modes.
- **Les LED** sont des broches de la carte au programme générique (D11, A1, GPIO12…), chacune avec sa résistance de 220 à 330 Ω vers la LED. Elles cessent d'être des entrées.
- Le mode est un état de Pepit : rien n'est envoyé à X-Plane pour en changer. La page Simulateur montre le mode en cours, avec un bouton par mode (commandes virtuelles).
- L'[assistant de la page Cartes](../utilisation/banc.md#assigner-une-commande-sans-yaml) demande le mode à son étape 2 : mettez le boîtier dans le mode voulu, puis assignez.

Un exemple complet, radio / pilote / NAV1 sur trois encodeurs et un écran : le profil `config/avions/exemple-nano-modes`.

## Panneau d'annonces : `panneau_annonces`

Des voyants d'alarme dessinés sur un écran du PC (carte `produit: ECRAN`) ou sur une tablette en wifi (carte `produit: WEB`, `port: 8093` : Pepit sert une page que la tablette affiche), chacun allumé selon un élément d'un tableau de datarefs (sa luminosité, de 0 à 1). Le panneau se décrit rangée par rangée, de gauche à droite ; `~` laisse une case vide.

```yaml
annonces:
  type: panneau_annonces
  dataref: thranda/TCAS/AnnLtA     # un élément par voyant
  premier: 1                       # indice du premier voyant dans le tableau
  colonnes: 4
  pas: [27.5, 11]                  # mm d'un voyant au suivant
  voyants:
    - {texte: "ENG 1 FIRE|HANDLE"}                        # blanc par défaut ; | : à la ligne
    - {texte: "ENG 1|FIRE", couleur: rouge, barres: 2}    # repères de part et d'autre
    - {texte: "ELECT", couleur: ambre, barres: 1, fleche: true}
    - ~
```

Couleurs : `rouge`, `ambre`, `vert`, `blanc`, `bleu`. La sortie vidéo (écran du PC), la rotation et le cadrage se règlent dans la vue de l'instrument (page Simulateur) et restent dans `config/ecrans.yaml`. Exemple complet : le [BAe 146](../avions/bae146.md#panneau-dannonces).

## Radar météo : `radar_meteo`

Pepit demande à X-Plane les précipitations autour de l'avion (paquet UDP `RADR`, lecture seule), en tire l'image d'un secteur de ±60° devant l'avion et l'envoie, ligne par ligne, à un écran relié par le câble USB (carte `SERIE`, voir le [BAe 146](../avions/bae146.md#radar-meteo)).

```yaml
image:
  type: radar_meteo
  niveaux: [0.25, 0.8, 0.95, 0.995]   # précipitations (0 à 1) : vert, jaune, rouge, magenta
  bouton_mode: radar.mode             # facultatif : boutons du radar de l'avion
  modes: {0: arret, 1: veille, 2: wx, 3: cyc, 4: carte}
  bouton_portee: radar.portee
  portees: [10, 25, 50, 100, 200, 300]   # NM, selon la position du bouton
  bouton_tilt: radar.tilt
  tilt: {0: -15, 56: 15}              # position du bouton → degrés
  portee: 50                          # NM, sans bouton de portée
```

Le tilt (inclinaison de l'antenne) est simulé : une pluie n'est vue que si le faisceau traverse sa colonne, du sol au sommet des nuages, et le sol renvoie un écho quand l'axe du faisceau le touche.

## Page du GNS 430 : `gns430`

Le même écran 480 × 320 que le radar (carte `SERIE`, programme `arduino/radar_bae146`) peut afficher la page NAV du GNS 430 d'X-Plane, redessinée par Pepit : COM et VLOC (active et attente, l'attente en surbrillance quand le bouton du 430 la règle), le mode du CDI (ENR, TERM, APR…), la barre du CDI et TO/FROM, DIS, DTK, BRG, GS, TRK, ETE, et la source du CDI (GPS ou VLOC). Avionique coupée, l'écran est noir.

<figure markdown>
![L'écran du radar en mode GNS 430 : COM 2 et VLOC 2, barre du CDI, DIS, DTK, BRG, GS, TRK, ETE, et dessous COM 1, NAV 1 et le transpondeur](../assets/images/ecran-radar-gns430.jpg)
<figcaption>L'écran du radar du BAe 146, dans le profil C172 : la page NAV du GNS 430 n° 2. Au sol, X-Plane connecté, sans point actif : DIS, DTK, BRG et ETE en tirets.</figcaption>
</figure>

```yaml
page:
  type: gns430
  gps: 2              # le second 430 (COM 2, VLOC 2, GPS 2) ; 1 pour le premier
  bandeau: true       # sous la page : COM et NAV de l'autre radio, transpondeur
```

Ce n'est pas une copie de l'image : par le câble USB, une image complète demanderait près de 30 secondes. Pepit envoie des textes et des rectangles, et seulement ceux qui changent (environ 1 Ko pour la page entière, 200 octets pour une mise à jour en vol). La carte mobile, le plan de vol et le nom du point ne sont pas montrés : X-Plane ne les donne pas en valeurs.

La carte passe d'elle-même du radar à la page selon ce que Pepit lui envoie : un seul écran sert au radar du BAe 146 et au 430 du C172, suivant le profil chargé.

## Planche de bord : `planche`

Des cadrans du [catalogue des cadrans](cadrans.md) posés sur un écran du PC (carte `ECRAN`), une tablette (carte `WEB`) ou un petit écran relié à un ESP32 ([carte `PEPIT-ECRAN`](../materiel/cartes-wifi.md#un-petit-ecran-sans-programmer-la-carte-ecran-pepit)) : Pepit les dessine et les anime avec les valeurs d'X-Plane, sans vue d'X-Plane.

```yaml
planche:
  type: planche
  taille: [270, 322]                # mm
  cadrans:
    horizon: {cadran: bae146.horizon, position: [86.5, 56]}     # coin haut gauche, mm
    frein_haut:
      cadran: bae146.frein
      position: [216.5, 192]
      entrees: {gauche: freins.pression.gauche.1, droite: freins.pression.gauche.2}
```

Description des cadrans, des modèles de dessin (dont le SVG) et de la planche : [Cadrans et planches de bord](cadrans.md).

## DME : `dme`

À la mise sous tension, test des segments puis distance (NM) et identifiant de la station. SEL fait défiler ID → KT (vitesse sol) → MIN (temps jusqu'à la station) ; PWR allume et éteint ; sans signal, des tirets. Le canal (voyant 1, 2 ou 3) est fixe, comme sur l'IND-42C. Le HLD (appui long sur SEL) n'est pas repris : le bouton du DME EFDE ne transmet pas la durée d'appui.

## Pilote automatique simulé : `pilote_auto_rj`

Logique de l'Avro RJ, en attendant un avion qui la fournisse. Les modes latéraux (HDG, NAV, LNAV) sont exclusifs entre eux, de même que les modes verticaux (ALT, VS, LVL CHG, VNAV). APP engage les deux axes ; un nouvel appui désengage. CMD A et CMD B choisissent NAV1 ou NAV2 ; N1 et SPEED basculent THRUST ; la barre DISENGAGE baissée coupe tout. Un appui sans effet affiche une alerte.
