# Control types { #types-de-commandes }

Each control of an instrument has a `type`, which says how to read the card's inputs and what they produce.

## Overview { #vue-densemble }

| Type | Role | Main parameters |
|---|---|---|
| `interrupteur` | switch or push button | `entree`, `inverse`, `commande_on`, `commande_off`, `bascule`, `etat`, `etat_on` |
| `selecteur` | selector with positions (the first active position wins) | `positions`, `defaut`, `dataref`, `valeurs` |
| `roue_codeuse` | digits binary-coded on 3 inputs (transponder) | `entrees`, `dataref` |
| `encodeur` | rotary encoder: a value, or one command per detent | `entrees`, `min`, `max`, `pas`, `boucle`, `inverse`, `depart`, `acceleration`, `dataref`, `transitions`, `commande_plus`, `commande_moins` |
| `encodeur_vitesse` | speed with IAS / Mach changeover (C/O button) | `entree_bascule`, `niveau_bascule`, `ias`, `mach`, `altitude_de`, `mach_dataref`, `bascule` |
| `poussoir` | push buttons → simulator commands | `entrees` (`{entree: command}`, or a list of commands), `niveau` |
| `voyant` | lights that follow simulator values | `leds` (`{light: dataref}`) |
| `clavier` | keypad (CDU): each key triggers a command | `touches` |
| `ecran_cdu` | screen of a CDU (16 × 24 characters, colors): X-Plane's standard FMS, or the FJCC UFMC (the BAe 146 FMC) | `source` (`xplane` by default, or `ufmc`), `cote` (side: 1 captain, 2 first officer; X-Plane FMS only) |
| `panneau_radio` | radio panel (Airbus radio): COM/NAV/ADF sources, knobs, transfer | `sources`, `molette_externe`, `molette_interne`, `echange`, `alimentation`, `alimentation_on`, `niveau` |
| `dme` | Collins IND-42C DME indicator on the EFDE DME | `canal`, `autotest`, `retroeclairage` |
| `jauge` | FDBUS gauge | `jauge`, `dataref`, `echelle`, `repos`, `course`, `rotation` |
| `manette_gaz` | throttle: one axis drives the thrust of one or more engines | `axe`, `datarefs`, `ralenti`, `plein_gaz`, `coupure`, `valeur_coupure` |
| `levier` | detent lever: one axis puts an aircraft lever (flaps…) on a detent | `axe`, `dataref`, `crans` |
| `iocp_sortie` | simulator values sent to an IOCP card (Wi-Fi or USB) | `variables`, `echelle`, `essai` |
| `iocp_page` | page of a booklet chosen from a simulator value, sent to an IOCP card | `source`, `choix`, `variables`, `pages` |
| `iocp_entree` | inputs of an IOCP card (encoders, push buttons) → simulator commands | `entrees` |
| `ecran_lcd` | lines of text on the LCD screen of a Pepit Nano, filled with simulator values | `lignes`, `valeurs`, `echelles`, `largeur` |
| `pilote_auto_rj` | Avro RJ autopilot modes, simulated | `boutons`, `fd_gauche`, `fd_droit`, `at_arme`, `desengager` |
| `boitier` | mode box described mode by mode, encoder by encoder (Octavi style) | `encodeurs`, `modes` (`tourner`, `pousser`), `ecran`, `leds`, `transitions` |
| `modes` | modes of a card (radio, autopilot…): a press changes mode, the other controls declare their `mode` | `modes`, `changer`, `leds` |

Wherever a dataref or a command is expected, you can write a name from the [function dictionary](dictionnaire.md), or `fonction:` for the whole connection.

A type or a parameter that Pepit does not know is refused, with its line and the closest name. The names are in French: the [lexicon](lexique.md) gives them all in English. Profiles written before these names are [converted automatically](migration.md).

## Common options: displays and lights { #options-communes-afficheurs-et-voyants }

On a card with displays (MCP), a control can drive a display (`afficheur: HDG`) or a light (`voyant: A/T ARM`). For the display:

- `zeros_devant: true`: all digits filled (heading "045");
- `chiffres_min: 3`: at least 3 digits (altitude 0 → "000");
- `eteint_si: 0`: display off for this value;
- `allume_si: <dataref>`: display off as long as this dataref is 0, for example the 737's V/S window as long as V/S mode is not engaged.

## Switches, selectors, digits { #interrupteurs-selecteurs-chiffres }

```yaml
fd_gauche:
  type: interrupteur
  entree: 15
  commande_on: sim/autopilot/fdir_command_bars_on
  commande_off: sim/autopilot/fdir_command_bars_off
```

- `commande_on` / `commande_off` are sent on every change of position, and when the simulator connects.
- **Several commands for one position**: a list, sent in order. A single switch for both landing lights, or both wipers, of the RJ:

    ```yaml
    phares:
      type: interrupteur
      entree: 7
      commande_on: [sim/lights/landing_01_light_on, sim/lights/landing_02_light_on]
      commande_off: [sim/lights/landing_01_light_off, sim/lights/landing_02_light_off]
    ```

    The same goes for a push button (`poussoir`): `entrees: {4: [commande_1, commande_2]}`, and for an encoder in command mode (`commande_plus`, `commande_moins`). Names from the [dictionary](dictionnaire.md) are accepted in the list. The Cards page wizard writes it too: "Add another command" in its step 2. With `etat`, the aircraft's state is tracked by that one dataref only: keep lists for commands that belong together.
- `bascule` + `etat` + `etat_on`: for a switch the simulator only knows as a toggle; the command is repeated until the aircraft is in the hardware's position.
- `commande_on` / `commande_off` + `etat`: switch with up / down commands (FD BARS on the BAe 146); the command is only sent if the aircraft is not already in the right position, three times at most.
- `inverse: true`: the "on" position is the input at rest (DISENGAGE bar down).

**Selectors** and **coded digits** (`roue_codeuse`, transponder) are debounced as a **group**: otherwise, bits that flip a few milliseconds apart would produce wrong intermediate values. Their position is pushed to the simulator on every change and when it connects.

## Encoders { #encodeurs }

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

One change of state is one detent, as on the OpenCockpits MCP. A KY-040 module (Arduino builds) goes through a full cycle of four changes per detent: `transitions: 4` (or 2 for some encoders). Encoders speed up when detents come in quick succession (by default ×3 under 0.15 s and ×10 under 0.06 s; adjustable with `acceleration`). An encoder with commands (`commande_plus`, `commande_moins`) only speeds up if you ask for it (`acceleration: true`: the command is sent 3 or 10 times per detent): that way a frequency moves one step per detent. With a `dataref`, the value is written when you turn and follows the simulator when it changes there.

With `commande_plus` and `commande_moins`, each detent sends a simulator command instead of changing a value: that is what you need for radio frequencies, whose step is not regular (8.33 kHz).

```yaml
khz:
  type: encodeur
  entrees: [5, 6]
  transitions: 4
  commande_plus: sim/radios/stby_com1_fine_up_833
  commande_moins: sim/radios/stby_com1_fine_down_833
```

The **`encodeur_vitesse`** adds the IAS / Mach changeover: with `altitude_de`, the C/O button converts the speed at the displayed altitude (standard atmosphere, QNH 1013, no wind). Mach shows as `.78` on the MCP.

## FDBUS gauges: `jauge` { #jauges-fdbus-jauge }

```yaml
vitesse_verticale:
  type: jauge
  jauge: Vitesse verticale      # name given on the test bench
  fonction: vitesse_verticale
```

The name points, in `config/fdbus.yaml`, to the module, the output and the calibration set on the [test bench](../utilisation/banc.md). The profile only says which value the gauge shows (`dataref`, multiplied by `echelle` if needed). Without a simulator, the needle goes back to rest (`repos`, 0 by default). A missing module, or one of a different type from the one calibrated, is reported and receives nothing.

The Simulator page draws the dial of each gauge, calibration marks and needle included. Two optional settings match it to the real dial; they change nothing in what the module receives:

| Parameter | Role | Default |
|---|---|---|
| `course` | angle the needle travels from one end of the calibration to the other, in degrees (1 to 360) | 270 |
| `rotation` | rotation of the dial, in degrees, clockwise (`-90`: a quarter turn to the left) | 0 |

```yaml
vitesse_verticale:
  type: jauge
  jauge: Vitesse verticale
  fonction: vitesse_verticale
  rotation: -90           # zero at 9 o'clock, like the 146's vertical speed indicator
```

The view's "Sweep the calibration marks" checkbox moves the needle from one mark to the next, even without X-Plane (see [test patterns](../utilisation/cockpit.md#les-mires-dessai)).

## Throttles: `manette_gaz` { #manettes-des-gaz-manette_gaz }

```yaml
gauche:
  type: manette_gaz
  axe: 0
  datarefs: [moteur1.manette, moteur2.manette]   # one throttle for two engines
  ralenti: 0.70
  plein_gaz: 0.03
  coupure: 0.80          # beyond this: OFF position
  valeur_coupure: -0.1
```

The axis position (0 to 1) becomes a thrust between `ralenti` (idle, 0) and `plein_gaz` (full throttle, 1), in either direction. Past idle, the thrust stays at zero. With `coupure` (cutoff), a position even further gives `valeur_coupure`: the OFF position (fuel cut off) of aircraft without reversers; you leave it by moving back a little towards the detent, so that a vibration does not shut down the engine.

!!! warning "Unassign the axes in X-Plane"
    The axes used by Pepit must be set to "None" in X-Plane's joystick settings, otherwise both write the thrust.

## Detent levers: `levier` { #leviers-a-crans-levier }

```yaml
volets:
  type: levier
  axe: 2
  dataref: volets.levier
  crans:                  # name: [axis position, value written]
    "0°": [0.00, 0]
    "18°": [0.257, 0.25]
    "24°": [0.493, 0.5]
    "30°": [0.744, 0.75]
    "33°": [1.00, 1]
```

The axis picks the nearest detent (`crans`), and Pepit writes its value. Near the boundary between two detents, the lever stays on its detent: a vibration does not make the flaps oscillate. To find the position of each detent, open the card on the Cards page and move through the detents one by one.

The physical lever is the reference. Pepit writes its detent when X-Plane connects, on every change and with the "Resync cockpit" button on the Simulator page. If X-Plane shows another detent (aircraft reloaded, lever moved with the mouse), Pepit writes it again up to three times. After that it lets it be, and the panel shows the difference.

!!! warning "Unassign the axis in X-Plane"
    As for the throttles, the axis must be set to "None" in X-Plane's joystick settings.

## IOCP cards: `iocp_sortie`, `iocp_page`, `iocp_entree` { #cartes-iocp-iocp_sortie-iocp_page-iocp_entree }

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
  choix: superieur              # page for the next weight up (or "proche": the nearest)
  variables: {page: 210, vr_18: 211, v2_18: 212}
  pages:
    38000: {vr_18: 128, v2_18: 134}
```

```yaml
boutons:
  type: iocp_entree
  entrees:
    11: [sim/radios/stby_com1_coarse_up_833, sim/radios/stby_com1_coarse_down_833]   # encoder
    13: sim/radios/com1_standy_flip                                                  # push button
```

To try the card without X-Plane, `essai:` (test) gives one value to send per variable (in the simulator's unit, before `echelle`); the "Send the profile's test values" checkbox on the Simulator page sends them (see [test patterns](../utilisation/cockpit.md#les-mires-dessai)):

```yaml
afficheur:
  type: iocp_sortie
  variables:
    201: carburant.aile_gauche
    202: carburant.aile_droite
  essai: {201: 4200, 202: 4150}     # kg
```

Only variables from `variables` can appear in it. Without `essai:`, the checkbox is greyed out. When unticked, the card goes back to the X-Plane values. `iocp_page` has nothing to declare: its checkbox sends the first page of the booklet.

A list of two commands is an encoder: the card sends the number of detents, positive clockwise (first command), negative the other way. A single command is a push button: it is sent on every non-zero value received (the press); the 0 of the release does nothing.

These three types need an IOCP card: `produit: IOCP` (Wi-Fi) or `produit: IOCP-USB` (cable). See [Arduino and ESP cards (IOCP)](../materiel/cartes-wifi.md).

## LCD screen of a Pepit Nano: `ecran_lcd` { #ecran-lcd-dun-nano-pepit-ecran_lcd }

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

Each line (`lignes`) is a template: the names in braces take their value from `valeurs` (a dataref or a dictionary name), multiplied by `echelles` (scales), with Python formatting (`{nom:7.3f}`, `{nom:05.0f}`, `{nom}`). As long as a value is unknown (X-Plane absent), it shows as dashes. Lines are cut or padded to `largeur` (width, 16 by default). The screen knows `→`, `←`, `°` and `↔`; other non-ASCII characters become "?". Only the lines that change are sent to the card. See [the Pepit Nano](../materiel/cartes-wifi.md#arduino-nano-sans-programmer-le-programme-generique-pepit).

With [modes](#modes-dune-carte-modes) on the card, the lines can depend on the mode: the screen then shows what the encoders set.

```yaml
  lignes:
    radio: ["COM1  Act  Stby", "{actif:7.3f}↔{attente:7.3f}"]
    pilote: ["VIT  CAP   ALT", "{vit:3.0f}  {cap:03.0f} {alt:5.0f}"]
```

A mode with fewer lines clears the others when you switch to it.

## Mode box: `boitier` { #boitier-a-modes-boitier }

A **shorthand** for a box with several modes (radio, autopilot…), in the manner of an Octavi: mode by mode, encoder by encoder. Step by step: the [mode box tutorial](../demarrage/tutoriel-boitier.md).

When reading the profile, Pepit translates it into ordinary controls of the detailed form: a [`modes`](#modes-dune-carte-modes) control, [encoders](#encodeurs) and push buttons (`poussoir`) that carry their `mode:`, a [screen](#ecran-lcd-dun-nano-pepit-ecran_lcd). The detailed form remains the reference: everything a box does can also be written in it, and it is what the "Assign a control…" wizard writes. A test checks that both forms give the same cockpit.

```yaml
boitier:
  type: boitier
  encodeurs:                    # two contacts, then the push button
    enc1: [2, 3, 4]
    enc2: [5, 6, 7]
    enc3: [8, 9, 10]
  modes:                        # the first one: the mode at startup
    radio:
      enc2: {tourner: radio.com1.mhz, pousser: {mode: pilote}}
      enc3: {tourner: radio.com1.khz, pousser: radio.com1.echange}
    pilote:
      enc1: {tourner: pa.vitesse.molette}
      enc2: {tourner: pa.cap.molette}
      enc3: {tourner: pa.altitude.molette, pousser: {mode: radio}}
  ecran:                        # optional: the lines, per mode
    radio: ["COM1  Act  Stby", "{act:7.3f}↔{stby:7.3f}"]
    pilote: ["VIT  CAP   ALT", "{vit:3.0f}  {cap:03.0f} {alt:5.0f}"]
  valeurs: {act: radio.com1.active, stby: radio.com1.attente,
            vit: pa.vitesse, cap: pa.cap, alt: pa.altitude}
  leds: {radio: A1, pilote: A2} # optional: one LED per mode
  transitions: 4                # changes per detent (4: KY-040 module, the default)
```

- **`tourner`** (turn): a knob from the [dictionary](dictionnaire.md) (`commande_plus` / `commande_moins`), or two X-Plane commands `[clockwise, counter-clockwise]`.
- **`pousser`** (push): a command from the dictionary or from X-Plane, a list of commands sent in order, **`{mode: pilote}`** to switch to that mode, or **`suivant`** (next) for the next mode.
- **`ecran`** (screen) and **`valeurs`** (values): as for [`ecran_lcd`](#ecran-lcd-dun-nano-pepit-ecran_lcd), with lines per mode. The scale (kHz → MHz) comes from the dictionary.
- **Turning fast speeds up** the knobs the dictionary marks `acceleration: true` (heading, altitude, speed, course, altimeter setting), not the frequencies. `acceleration: false` (or `true`) next to `tourner` changes this for one encoder.

Two example profiles, under "Examples" on the Simulator page: `exemple-nano-modes` (radio, autopilot, NAV1) and `exemple-boitier-ifr` (COM1, COM2, ILS, autopilot, in the manner of an Octavi IFR-1, with two buttons specific to autopilot mode).

The functions of the X-Plane dictionary intended for a box:

| Knob (`tourner`) | Commands (clockwise, counter-clockwise) |
|---|---|
| `pa.vitesse.molette` | `sim/autopilot/airspeed_up`, `sim/autopilot/airspeed_down` (speeds up) |
| `pa.cap.molette` | `sim/autopilot/heading_up`, `sim/autopilot/heading_down` (speeds up) |
| `pa.altitude.molette` | `sim/autopilot/altitude_up`, `sim/autopilot/altitude_down` (speeds up) |
| `pa.vitesse_verticale.molette` | `sim/autopilot/vertical_speed_up`, `sim/autopilot/vertical_speed_down` (speeds up) |
| `radio.com1.mhz` | `sim/radios/stby_com1_coarse_up_833`, `sim/radios/stby_com1_coarse_down_833` |
| `radio.com1.khz` | `sim/radios/stby_com1_fine_up_833`, `sim/radios/stby_com1_fine_down_833` |
| `radio.com2.mhz` | `sim/radios/stby_com2_coarse_up_833`, `sim/radios/stby_com2_coarse_down_833` |
| `radio.com2.khz` | `sim/radios/stby_com2_fine_up_833`, `sim/radios/stby_com2_fine_down_833` |
| `radio.nav1.mhz` | `sim/radios/stby_nav1_coarse_up`, `sim/radios/stby_nav1_coarse_down` |
| `radio.nav1.khz` | `sim/radios/stby_nav1_fine_up`, `sim/radios/stby_nav1_fine_down` |
| `nav1.course.molette` | `sim/radios/obs1_up`, `sim/radios/obs1_down` (speeds up) |
| `calage.molette` | `sim/instruments/barometer_up`, `sim/instruments/barometer_down` (speeds up) |

| Button (`pousser`) | Command |
|---|---|
| `pa.altitude_arm` | `sim/autopilot/altitude_arm` |
| `pa.deconnexion` | `sim/autopilot/servos_off_any` |
| `pa.cap.synchro` | `sim/autopilot/heading_sync` |
| `pa.engager` | `sim/autopilot/servos_toggle` |
| `radio.com1.echange` | `sim/radios/com1_standy_flip` |
| `radio.com2.echange` | `sim/radios/com2_standy_flip` |
| `radio.nav1.echange` | `sim/radios/nav1_standy_flip` |
| `calage.standard` | `sim/instruments/barometer_2992` |

| Value (`valeurs`) | Dataref |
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

More functions can be added to the dictionary, or in the `fonctions:` section of a profile: a box for a particular aircraft is written with that aircraft's commands.

**A box written for version 0.3** used short names, which are no longer accepted. Their replacements:

| 0.3 | Dictionary |
|---|---|
| `com1_mhz`, `com1_khz`, `com1_swap` | `radio.com1.mhz`, `radio.com1.khz`, `radio.com1.echange` |
| `com2_mhz`, `com2_khz`, `com2_swap` | `radio.com2.mhz`, `radio.com2.khz`, `radio.com2.echange` |
| `nav1_mhz`, `nav1_khz`, `nav1_swap`, `nav1_obs` | `radio.nav1.mhz`, `radio.nav1.khz`, `radio.nav1.echange`, `nav1.course.molette` |
| `ap_speed`, `ap_heading`, `ap_altitude`, `ap_vs` | `pa.vitesse.molette`, `pa.cap.molette`, `pa.altitude.molette`, `pa.vitesse_verticale.molette` |
| `ap_toggle`, `ap_heading_sync` | `pa.engager`, `pa.cap.synchro` |
| `baro`, `baro_std` | `calage.molette`, `calage.standard` |
| `{com1}`, `{com1_stby}`, `{ap_heading}`… in the screen | a name of your choice, linked under `valeurs`: `act: radio.com1.active`, `cap: pa.cap`… |

## Card modes: `modes` { #modes-dune-carte-modes }

The detailed form, underneath the [mode box](#boitier-a-modes-boitier): each control written one by one. Useful for mixing switches, selectors or aircraft-specific commands with the encoders. The same box can do several jobs, like an Octavi: three encoders set the frequencies in radio mode, then the autopilot speed, heading and altitude in autopilot mode. Pressing a button changes mode; the screen shows what the encoders set; one LED per mode confirms it.

```yaml
mode:
  type: modes
  modes: [radio, pilote, nav1]       # the first one: the mode at startup
  changer:                           # in each mode: input → mode to go to
    radio: {7: pilote, 4: nav1}
    pilote: {10: radio, 4: nav1}
    nav1: {4: radio}
  leds: {radio: A1, pilote: A2, nav1: A3}   # optional (generic Pepit program, version 3)
```

- **The card's other controls say which mode they work in**: `mode: pilote`, or a list `mode: [pilote, nav1]`. Without `mode`, a control works in every mode. The same input can serve different controls in different modes (encoder 2 sets the MHz in radio mode and the heading in autopilot mode); Pepit rejects two controls on the same input in the same mode.
- **Outside its mode, a control sleeps**: it receives nothing. It wakes up smoothly: an encoder turned in another mode does not jump when you come back. The press that changes mode does not also act in the new mode.
- **`changer: {4: suivant}`** (change: next, with no mode around it): input 4 goes to the next mode, in every mode.
- **The LEDs** are pins of the card running the generic program (D11, A1, GPIO12…), each with its 220 to 330 Ω resistor to the LED. They stop being inputs.
- The mode is a state inside Pepit: nothing is sent to X-Plane to change it. The Simulator page shows the current mode, with one button per mode (virtual controls).
- The [Cards page wizard](../utilisation/banc.md#assigner-une-commande-sans-yaml) asks for the mode in its step 2: put the box in the mode you want, then assign.

A complete example, radio / autopilot / NAV1 on three encoders and a screen: the `config/avions/exemple-nano-modes` profile.

## Annunciator panel: `panneau_annonces` { #panneau-dannonces-panneau_annonces }

Warning lights drawn on a PC screen (card `produit: ECRAN`) or on a Wi-Fi tablet (card `produit: WEB`, `port: 8093`: Pepit serves a page that the tablet displays), each lit according to one element of a dataref array (its brightness, from 0 to 1). The panel is described row by row, from left to right; `~` leaves a cell empty.

```yaml
annonces:
  type: panneau_annonces
  dataref: thranda/TCAS/AnnLtA     # one element per light
  premier: 1                       # index of the first light in the array
  colonnes: 4
  pas: [27.5, 11]                  # mm from one light to the next
  voyants:
    - {texte: "ENG 1 FIRE|HANDLE"}                        # white by default; |: line break
    - {texte: "ENG 1|FIRE", couleur: rouge, barres: 2}    # marks on either side
    - {texte: "ELECT", couleur: ambre, barres: 1, fleche: true}
    - ~
```

Colors: `rouge` (red), `ambre` (amber), `vert` (green), `blanc` (white), `bleu` (blue). The video output (PC screen), rotation and framing are set in the instrument's view (Simulator page) and are kept in `config/ecrans.yaml`. Complete example: the [BAe 146](../avions/bae146.md#panneau-dannonces).

## Weather radar: `radar_meteo` { #radar-meteo-radar_meteo }

Pepit asks X-Plane for the precipitation around the aircraft (UDP `RADR` packet, read-only), builds the image of a ±60° sector ahead of the aircraft from it, and sends it, line by line, to a screen connected by the USB cable (`SERIE` card, see the [BAe 146](../avions/bae146.md#radar-meteo)).

```yaml
image:
  type: radar_meteo
  niveaux: [0.25, 0.8, 0.95, 0.995]   # precipitation (0 to 1): green, yellow, red, magenta
  bouton_mode: radar.mode             # optional: the aircraft's radar knobs
  modes: {0: arret, 1: veille, 2: wx, 3: cyc, 4: carte}
  bouton_portee: radar.portee
  portees: [10, 25, 50, 100, 200, 300]   # NM, depending on the knob position
  bouton_tilt: radar.tilt
  tilt: {0: -15, 56: 15}              # knob position → degrees
  portee: 50                          # NM, without a range knob
```

Tilt (the antenna's inclination) is simulated: rain is only seen if the beam goes through its column, from the ground to the cloud tops, and the ground returns an echo when the beam's axis hits it.

## GNS 430 page: `gns430` { #page-du-gns-430-gns430 }

The same 480 × 320 screen as the radar (`SERIE` card, `arduino/radar_bae146` program) can show the NAV page of X-Plane's GNS 430, redrawn by Pepit: COM and VLOC (active and standby, the standby highlighted when the 430's knob is setting it), the CDI mode (ENR, TERM, APR…), the CDI bar and TO/FROM, DIS, DTK, BRG, GS, TRK, ETE, and the CDI source (GPS or VLOC). With the avionics off, the screen is black.

<figure markdown>
![The radar screen in GNS 430 mode: COM 2 and VLOC 2, CDI bar, DIS, DTK, BRG, GS, TRK, ETE, and below COM 1, NAV 1 and the transponder](../assets/images/ecran-radar-gns430.jpg)
<figcaption>The BAe 146 radar screen, in the C172 profile: the NAV page of GNS 430 no. 2. On the ground, X-Plane connected, no active waypoint: DIS, DTK, BRG and ETE show dashes.</figcaption>
</figure>

```yaml
page:
  type: gns430
  gps: 2              # the second 430 (COM 2, VLOC 2, GPS 2); 1 for the first
  bandeau: true       # below the page: COM and NAV of the other radio, transponder
```

It is not a copy of the image: over the USB cable, a full image would take nearly 30 seconds. Pepit sends text and rectangles, and only those that change (about 1 KB for the whole page, 200 bytes for an update in flight). The moving map, the flight plan and the waypoint name are not shown: X-Plane does not provide them as values.

The card switches between radar and page on its own, depending on what Pepit sends it: a single screen serves as the BAe 146's radar and the C172's 430, depending on the loaded profile.

## Panel: `planche` { #planche-de-bord-planche }

Dials from the [dial catalog](cadrans.md) placed on a PC screen (`ECRAN` card), a tablet (`WEB` card) or a small screen on an ESP32 ([`PEPIT-ECRAN` card](../materiel/cartes-wifi.md#un-petit-ecran-sans-programmer-la-carte-ecran-pepit)): Pepit draws them and animates them with X-Plane's values, without any X-Plane view.

```yaml
planche:
  type: planche
  taille: [270, 322]                # mm
  cadrans:
    horizon: {cadran: bae146.horizon, position: [86.5, 56]}     # top left corner, mm
    frein_haut:
      cadran: bae146.frein
      position: [216.5, 192]
      entrees: {gauche: freins.pression.gauche.1, droite: freins.pression.gauche.2}
```

Description of the dials, the drawing templates (including SVG) and the panel: [Dials and panels](cadrans.md).

## DME: `dme` { #dme-dme }

At power-up, a segment test, then the distance (NM) and the station identifier. SEL cycles ID → KT (ground speed) → MIN (time to the station); PWR switches on and off; with no signal, dashes. The channel (light 1, 2 or 3) is fixed, as on the IND-42C. HLD (long press on SEL) is not implemented: the EFDE DME's button does not report how long it is pressed.

## Simulated autopilot: `pilote_auto_rj` { #pilote-automatique-simule-pilote_auto_rj }

Avro RJ logic, until an aircraft provides it. The lateral modes (HDG, NAV, LNAV) are mutually exclusive, and so are the vertical modes (ALT, VS, LVL CHG, VNAV). APP engages both axes; pressing it again disengages. CMD A and CMD B choose NAV1 or NAV2; N1 and SPEED toggle THRUST; the DISENGAGE bar down cuts everything. A press with no effect shows a warning.
