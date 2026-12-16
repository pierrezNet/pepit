# Cartes USB

| Carte | Nom USB | Entrées | Sorties |
|---|---|---|---|
| EFDE IO32 | `USB32I04AD` | ✅ 32 entrées, 4 axes | ✅ 32 sorties (testée sur une seule) |
| OpenCockpits MCP (pilote automatique 737) | `IOCard-MCP` | ✅ boutons, interrupteurs, 6 encodeurs | ✅ 6 afficheurs, 15 voyants, point décimal |
| OpenCockpits radio Airbus | `IOCard-RadioAirb` | ✅ 8 poussoirs, ON/OFF, double rotatif | ✅ 2 afficheurs de 6 chiffres, points décimaux, 8 voyants |
| OpenCockpits CDU 737 | `USBFMC V1.0` | ✅ 70 touches | ✅ 5 voyants (OFST, MSG, EXEC, DSPY, FAIL) |
| EFDE DME (réplique Collins IND-42) | `DME USB` | ✅ boutons SEL et PWR | ✅ distance, texte, 9 voyants, rétroéclairage |
| EFDE FDBUS (bus de jauges) | `FDBUS` | — | ✅ modules moteur X27 et analogique 12 V |
| Thrustmaster TCA Q-Eng 1&2 | `TCA Q-Eng 1&2` | ✅ 2 manettes (axes) | — |
| Tout autre joystick ou boîtier de boutons USB (Thrustmaster MFD Cougar…) | `JOYSTICK` + `usb: VID:PID` (reconnu tout seul) | ✅ boutons, axes | — |
| OpenCockpits USB Expansion + Master Card | `IOCardUSB` | ✅ 72 entrées | ⚠️ codage connu, non testé |
| Cartes wifi écrites pour SIOC | `IOCP` | ✅ encodeurs, poussoirs | ✅ voir [Cartes Arduino et ESP](cartes-wifi.md) |
| Arduino Nano ou Wemos D1 mini au programme générique Pepit | `PEPIT-GENERIQUE` (reconnu tout seul ; l'ancien nom `PEPIT-NANO` reste accepté) | ✅ 17 broches : interrupteurs, poussoirs, encodeurs | ✅ écran LCD 16 × 2 (module I2C, ou en direct), écran graphique 12864, LED (une par [mode](../configuration/types.md#modes-dune-carte-modes)) ; voir [Nano Pepit](cartes-wifi.md#arduino-nano-sans-programmer-le-programme-generique-pepit) |
| Arduino sans wifi (Nano, Uno, Mega), IOCP par le câble USB | `IOCP-USB` | ✅ encodeurs, poussoirs | ✅ voir [Cartes Arduino et ESP](cartes-wifi.md#une-carte-iocp-par-le-cable-usb) |

Une carte OpenCockpits ou EFDE dont le modèle est inconnu est quand même détectée. Elle est ouverte en **écoute seule** : rien ne lui est envoyé, et `pepit listen` montre ses trames.

## Particularités

**EFDE IO32.** Une entrée actionnée vaut 1 (sur la Master Card OpenCockpits, c'est l'inverse : 1 au repos). Les entrées sont numérotées comme sous SIOC (9 × groupe + bit).

**MCP OpenCockpits.** L'état complet des 64 entrées arrive toutes les 40 ms environ. Chaque encodeur occupe deux entrées, en code Gray. Les afficheurs s'éteignent si plus aucun programme ne lit la carte.

**CDU OpenCockpits.** La carte reste muette tant qu'on ne lui a rien écrit ; Pepit la réveille à l'ouverture. Chaque appui envoie le numéro de la touche (rien au relâchement). Son écran est un écran d'ordinateur séparé : voir [l'écran physique du CDU](../utilisation/cockpit.md#lecran-physique-du-cdu).

**Radio Airbus.** Même réveil et mêmes entrées que le MCP ; afficheurs et voyants dans deux sortes de trames.

**DME EFDE.** Émet sans initialisation, même éteint. Protocole communiqué par EFDE et vérifié.

**Bus de jauges FDBUS.** Une carte USB et des modules sur un bus RS485 (adresses 195 à 254) : moteur pas à pas X27 (IVSI…), module analogique 12 V (volets…).

- **Deux modules livrés à la même adresse** se répondent l'un sur l'autre : un seul apparaît, illisible. Renumérotez l'un d'eux au banc de test (strap de configuration en place), puis coupez l'alimentation du bus.
- **Sans le 5 V du bus**, le module X27 s'annonce avec un type 0.
- **L'étalonnage** se fait au [banc de test](../utilisation/banc.md#les-jauges-du-bus-fdbus) et reste sur le PC.

**Thrustmaster TCA Q-Eng 1&2.** Lu par l'interface joystick de Linux (evdev), sans règle udev, et jamais écrit. Manette gauche = axe 0, droite = axe 1 ; 0 = plein gaz (tout en avant), 1 = fond de la reverse ; le cran de reverse tombe vers 0,72. Levier des volets = axe 2, cinq crans à 0, 0,257, 0,493, 0,744 et 1 (type [`lever_axis`](../configuration/types.md#leviers-a-crans-lever_axis)). Voir le type [`throttle_axis`](../configuration/types.md#manettes-des-gaz-throttle_axis) pour répartir deux manettes sur quatre moteurs.

**Manette USB (`JOYSTICK`).** Tout joystick que Pepit ne connaît pas par son nom (une paire de MFD Thrustmaster, un boîtier de boutons, un palonnier) apparaît dans la page Cartes sous son vrai nom, suivi de « (manette USB) ». Ses boutons s'assignent comme les entrées de n'importe quelle carte (« Assigner une commande… ») ; ils sont numérotés à partir de 0, dans l'ordre où le noyau les déclare. Comme la TCA, elle est lue par evdev, sans règle udev, et jamais écrite. L'assistant l'ajoute au profil sous son nom, reconnue par sa puce USB et sa prise :

```yaml
cards:
  thrustmaster_f16_mfd_2:
    product: JOYSTICK
    usb: 044f:b352          # Thrustmaster F16 MFD 2
    usb_port: "1-3.2"
```

La puce USB (`usb:`) départage deux manettes différentes (les deux MFD n'ont pas la même) ; la prise (`usb_port:`), deux manettes identiques.

!!! warning "Une manette lue par Pepit et par X-Plane"
    Pepit ne retire pas la manette à X-Plane. Si X-Plane tourne **sur la même machine**, il voit aussi ses boutons : n'assignez chaque bouton qu'à un seul des deux (dans les réglages joystick d'X-Plane, laissez sans fonction ceux que Pepit gère), sinon un appui ferait deux choses. Si X-Plane tourne **sur une autre machine**, il ne voit pas la manette : c'est Pepit qui la relie, par le réseau.

## Alimentation USB

Certaines cartes tirent beaucoup de courant (le Saitek B.I.P. demande 450 mA). Derrière un hub qui ne fournit pas assez, la carte répond sur l'USB mais ses voyants ou moteurs restent éteints. En cas de doute, branchez-la directement sur le PC.

## Non pris en charge

**Saitek Pro Flight B.I.P.** (panneau de 24 voyants). La carte est reconnue et accepte les commandes de son pilote libre connu (vérifié sur le bus USB), mais ses voyants ne réagissent pas. La règle udev lui donne l'accès, pour une reprise éventuelle.
