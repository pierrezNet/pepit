# Dials and panels { #cadrans-et-planches-de-bord }

Pepit draws instruments itself on any screen of the cockpit: a screen behind a cut-out faceplate, a tablet, an old monitor standing in portrait. X-Plane shows no extra view, so it loses no frames per second. It only sends values, and Pepit moves the needles.

Together with the input and output cards, the EFDE physical gauges, the displays and the screens, it is **the same tool that drives the whole cockpit**, described in the same YAML files.

![The BAe 146 captain's panel, drawn by Pepit: engine vibration, airspeed indicator, attitude indicator, radio altimeter, RMI, HSI and brake pressure](../assets/images/cadrans/planche-bae146.png)

## Three layers { #trois-etages }

Each layer has its own file, and you can change it without touching the other two:

| Layer | It says | Where |
|---|---|---|
| [Function dictionary](dictionnaire.md) | where to read a value in the simulator (`vitesse.indiquee` → a dataref) | `config/dictionnaire/`, the aircraft's `fonctions:` section |
| **Dial catalog** | what an instrument looks like and what it reads | `config/cadrans/`, the aircraft's `cadrans:` section |
| **Panel** | where each dial sits on the screen | the aircraft profile (type `planche`) |

A dial is described **once**, independently of any panel. You then place it on as many panels as you like, in any cockpit. The same dial can read different functions from one panel to another: the 146 has two identical brake dials, each wired to its own wheels.

## The catalog { #le-catalogue }

```sh
python -m pepit cadrans                       # the dials shipped with Pepit
python -m pepit cadrans config/avions/bae146-jf    # plus the aircraft's own, inputs resolved
python -m pepit cadrans --images dossier/     # a PNG image of each dial (test pattern values)
```

| Dial | | Drawing |
|---|---|---|
| `bae146.anemometre` | ![airspeed indicator](../assets/images/cadrans/bae146-anemometre.png){ width="160" } | `svg`: drawn in Inkscape, striped maximum speed needle, target bug and three adjustable bugs |
| `bae146.horizon` | ![attitude indicator](../assets/images/cadrans/bae146-horizon.png){ width="200" } | `svg`: drawn in Inkscape, sphere seen through the window, flight director, glide slope, localizer, slip ball, flags |
| `bae146.hsi` | ![HSI](../assets/images/cadrans/bae146-hsi.png){ width="200" } | `svg`: drawn in Inkscape, compass card, course, deviation, TO/FROM, heading bug, RNAV needle, glide slope, MILES, GND SPEED, flags, annunciators |
| `bae146.rmi` | ![RMI](../assets/images/cadrans/bae146-rmi.png){ width="160" } | `svg`: drawn in Inkscape, two needles, DME-1 and DME-2 drum counters, VOR or ADF sources, flags, shutters |
| `bae146.radioaltimetre` | ![radio altimeter](../assets/images/cadrans/bae146-radioaltimetre.png){ width="120" } | `radioaltimetre`: height, DH, DH light |
| `bae146.frein` | ![brake](../assets/images/cadrans/bae146-frein.png){ width="110" } | `svg`: drawn in Inkscape, two needles on their own pivots, lit at night |
| `bae146.vibrations` | ![vibration](../assets/images/cadrans/bae146-vibrations.png){ width="200" } | `colonnes`: described entirely in YAML |
| `bae146.voyants` | ![lights](../assets/images/cadrans/bae146-voyants.png){ width="240" } | `voyants`: 2 rows of 10 square lights, whole or split in two, like the annunciator panel |
| `exemple.horizon` | ![attitude indicator drawn by Pepit](../assets/images/cadrans/exemple-horizon.png){ width="200" } | `horizon`: pitch, bank, flight director, glide slope, localizer, slip ball |
| `exemple.hsi` | ![HSI drawn by Pepit](../assets/images/cadrans/exemple-hsi.png){ width="200" } | `hsi`: compass card, course, deviation, TO/FROM, heading bug, MILES, GND SPEED |
| `exemple.rmi` | ![RMI drawn by Pepit](../assets/images/cadrans/exemple-rmi.png){ width="160" } | `rmi`: two needles, DME-1 and DME-2 counters |
| `exemple.anemometre` | ![airspeed indicator drawn by Pepit](../assets/images/cadrans/exemple-anemometre.png){ width="160" } | `anemometre`: two scales, Mach ring that follows altitude, target bug |
| `exemple.frein` | ![brake in YAML](../assets/images/cadrans/exemple-frein.png){ width="110" } | `cadran`: the same brake dial, described entirely in YAML |

The first dials are inspired by the BAe 146: they were measured on the Just Flight / Thranda add-on, then redrawn as vector graphics, without reusing its images. Their drawing models work for any aircraft.

## Describing a dial { #decrire-un-cadran }

```yaml
cadrans:
  bae146.radioaltimetre:
    description: radioaltimètre à chiffres (éteint au-dessus de 2500 ft), DH et son voyant
    avion: BAe 146-200
    dessin: radioaltimetre        # the drawing model
    maximum: 2500                 # a setting of the model
    pas: 100
    entrees:                      # what the dial reads
      hauteur: radioaltimetre.hauteur
      dh: radioaltimetre.dh
      allume: null
```

| Field | Role |
|---|---|
| `dessin` | the drawing model (next table) |
| `taille` | `[width, height]` in mm. Required for `cadran` and `colonnes`. For the others, it enlarges or shrinks the drawing, keeping its proportions. |
| `entrees` | each value the dial reads: a function from the [dictionary](dictionnaire.md), a dataref (with a `/`), or `null` (not connected, the needle stays at rest). Every input of the model must be listed. |
| `essai` | test pattern values ("Test pattern" checkbox of the Simulator page) |
| settings | specific to the model (`maximum`, `echelles`, `libelles`…) |
| `description`, `avion`, `auteur`, `verifie` | documentation: what it is, the aircraft it is inspired by, who drew it, where it was checked |

The name has the form `<family>.<instrument>`: `bae146.hsi`, `c172.anemometre`…

### The drawing models { #les-modeles-de-dessin }

| Model | Inputs | Settings |
|---|---|---|
| `horizon` | `assiette`, `inclinaison`, `derapage`, `fd_assiette`, `fd_inclinaison`, `fd_mode`, `glide`, `glide_affiche`, `localizer`, `localizer_affiche` | — |
| `anemometre` | `vitesse`, `consigne`, `altitude` | `echelle` (speed → angle), `butee`, `exterieure`, `interieure` (graduations, numbers), `mach` |
| `hsi` | `cap`, `route`, `consigne`, `ecart`, `ecart_affiche`, `vers`, `glide`, `glide_affiche`, `miles`, `miles_recu`, `vitesse_sol` | — |
| `rmi` | `cap`, `aiguille1`, `aiguille2`, `dme1`, `dme1_recu`, `dme2`, `dme2_recu` | `libelles` |
| `radioaltimetre` | `hauteur`, `dh`, `allume` (window blank at 0) | `maximum`, `pas` (height truncated: 100 for hundreds) |
| `cadran` | one per needle | `echelles`, `aiguilles`, `textes` |
| `colonnes` | one per column | `echelle`, `colonnes`, `titre` |
| `voyants` | one per light (or half light) | `colonnes`, `pas`, `voyants` |
| `svg` | one per movement | `svg`, `mouvements`, `eclaires`, `ombre`, `fenetres`, `dessus` |

The last four need **not a single line of code**: the whole instrument is in the YAML or in the drawing.

### A round dial, in YAML { #un-cadran-rond-en-yaml }

```yaml
  exemple.frein:
    dessin: cadran
    taille: [52, 52]
    echelles:
      gauche:
        angles: [[0, 215], [4000, 325]]       # value → angle (°, clockwise from 12 o'clock)
        graduations: [250, 1000]              # minor, major
        chiffres: {1000: "1", 2000: "2", 3000: "3", 4000: "4"}
      droite:
        angles: [[0, 145], [4000, 35]]
        graduations: [250, 1000]
        chiffres: {1000: "1", 2000: "2", 3000: "3", 4000: "4"}
    aiguilles: {gauche: gauche, droite: droite}     # input → scale
    textes:
      - {texte: BRAKE, position: [0, -0.35], taille: 2.8}   # position: -1 to 1 (radius)
    entrees: {gauche: null, droite: null}
```

A scale can have more than two points (`[[60, 5], [80, 33], [100, 61]…]`) to follow a non-linear dial, like the 146's airspeed indicator. A needle can take a color: `{echelle: gauche, couleur: rouge}` (blanc, jaune, orange, rouge, vert: white, yellow, orange, red, green).

### Annunciator lights { #des-voyants-dannonce }

A block of lights is described like the [annunciator panel](types.md), and drawn the same way. Each light comes on according to its input (0 off, 1 full brightness); it can be split into two halves, each with its own legend and input, like ATT / HDG on the 146:

```yaml
  bae146.voyants:
    dessin: voyants
    colonnes: 5
    pas: [12.5, 12.5]             # mm from one light to the next: square lights
    entourage: 0.7                # optional: metal frame around each light (mm)
    voyants:                      # row by row, from left to right
      - haut: {texte: ATT, couleur: ambre, barres: 2, entree: att}
        bas: {texte: HDG, couleur: ambre, barres: 2, entree: hdg}
      - {texte: AIR BRK, couleur: blanc, entree: aerofreins}
      - ~                         # empty slot, no light
    entrees: {att: null, hdg: null, aerofreins: null}
```

Colors, `barres` and `fleche`: as for the annunciator panel; `|` starts a new line. At night, the housing and the faces darken, but a light that is on keeps its brightness.

### A dial drawn in Inkscape (SVG) { #un-cadran-dessine-dans-inkscape-svg }

This is the way to a faithful dial: you draw it in a drawing program, name the parts that move, and Pepit animates them.

```yaml
  bae146.frein:
    dessin: svg
    svg: svg/bae146-frein.svg     # next to the catalog, or in the aircraft folder
    eclaires: [graduations, textes, aiguilles]   # optional: what the lamp lights up
    mouvements:
      - element: aiguille_gauche
        entree: gauche
        rotation: [[0, 202.2], [1000, 237.2], [2000, 272.6], [3000, 308.2], [4000, 341.6]]
        pivot: [20.15, 23.2]      # each needle on its own pivot
      - element: aiguille_droite
        entree: droite
        rotation: [[0, 157.8], [1000, 122.8], [2000, 87.4], [3000, 51.8], [4000, 18.4]]
        pivot: [31.85, 23.2]
    entrees: {gauche: null, droite: null}
```

Four kinds of movements:

| Movement | Effect |
|---|---|
| `rotation: [[value, angle], …]` + `pivot: [x, y]` | the element turns around the pivot (mm), clockwise. Add `cyclique: true` for a value that goes all the way round (heading: 359 → 0). |
| `translation: [[value, [dx, dy]], …]` | the element slides (mm): bug on a straight scale, sphere of an attitude indicator |
| `visible: [from, to]` | the element only appears if the value is within the range: light, failure flag |
| `visible: absent` | the element only appears when there is no value, X-Plane not running: ATT flag of an attitude indicator |
| `texte: "0.0"` | a text of the drawing shows the value: one `0` per digit (`"0.0"` → 12.4, `"000"` → 007, `"0"` → 245). With no value, it is empty. MILES and GND SPEED windows of an HSI. With `chiffre: 2`, it only shows the 2nd digit: one text per drum of a counter (DME of the RMI) |
| `texte: {0: VOR, 1: ADF}` | a text of the drawing shows a word according to the value: the one with the highest value reached |

An element can have several movements, applied in order. For an attitude indicator, for example, the sphere slides with pitch, then turns with bank. Two rotations around the same pivot add up: on an HSI, the course arrow turns by the course, then by minus the heading, with the compass card. With no value, X-Plane not running, a rotation or a translation takes its first point, or the `repos:` (rest) value if you give one (`repos: 0`: the attitude indicator level). A `visible: [from, to]` with no value hides the element, unless it has a `repos:`: the NAV flag of an HSI (`visible: [0, 0], repos: 0`) shows with no signal as well as without X-Plane.

The drawing is stacked in document order, as in Inkscape: the sphere of an attitude indicator, drawn below the frame, stays below it even when it moves. Two settings complete this:

| Setting | Effect |
|---|---|
| `fenetres: {boule: [63.5, 63.5, 39.5]}` | the element is only visible inside this circle `[x, y, radius]` or this rectangle `[x, y, width, height]` (mm): the sphere does not spill out of the dial when it slides |
| `dessus: verre` | raises an element above everything else, wherever it is in the document |

The 146's attitude indicator, `bae146.horizon` in `config/cadrans/bae146.yaml`, shows all of this: sphere, window, flight director bars, flags. The HSI, `bae146.hsi`, shows added rotations, texts and annunciators; the RMI, `bae146.rmi`, drum counters and words.

**In Inkscape:**

1. **Document in mm** (File > Document Properties), at the real size of the instrument, with the scale at 1 user unit per mm. The coordinates Inkscape shows are then the ones the YAML expects, pivot included.
2. **Name each moving part**: Object > Object Properties, "ID" field. For example `aiguille_gauche`, `rose`, `drapeau_att`. A part can be a group.
3. **Draw the needles pointing to 12 o'clock.** The angle in the YAML is then the angle read on the dial.
4. **Avoid filters** (blur, drop shadow): Qt does not draw them. Gradients work. For text, use an installed font, or convert it to a path (Path > Object to Path), except for a text that shows a value (`texte:`): it stays a text, centered (middle alignment) so that the digits stay in place.
5. **Organise by layers** (graduations, texts, needles, mask): `eclaires` then lists the layers that the lamp lights up at night. In a moving part, group what must glow: the sphere of an attitude indicator puts its lines and numbers in a sub-group (`boule_graduations`), listed in `eclaires`. Its sky, named `boule_ciel` and listed too, lights up, and its ground stays almost black. The glow takes the color of the drawing: white glows amber, orange glows orange, black does not glow. A hidden layer (the flags, for example) can stay hidden: Pepit shows its elements when their `visible:` asks for it.

**Starting from an existing dial:**

```sh
python -m pepit cadrans --svg dossier/ --filtre rmi
```

The command writes the dial as Pepit draws it, at its real size in mm. The 146's dials in `config/cadrans/svg/` (brake, airspeed indicator, attitude indicator) show complete dials: named layers, needles at 12 o'clock, pivots noted in the description of each part.

## Placing dials on a panel { #poser-des-cadrans-sur-une-planche }

```yaml
instruments:
  planche:
    libelle: Planche du commandant
    carte: ecran_planche               # a "produit: ECRAN" card (WEB: a tablet; PEPIT-ECRAN: an ESP32)
    commandes:
      planche:
        type: planche
        taille: [270, 322]            # mm (default: just enough room for the dials)
        cadrans:
          horizon: {cadran: bae146.horizon, position: [86.5, 56]}     # top left corner, mm
          rmi:
            cadran: exemple.rmi
            position: [1, 197]
            libelles: [VOR, ADF]          # a setting of the model, changed for this panel
            entrees: {aiguille2: adf1.gisement}
          frein_haut:
            cadran: bae146.frein
            position: [216.5, 192]
            entrees: {gauche: freins.pression.gauche.1, droite: freins.pression.gauche.2}
          frein_bas:
            cadran: bae146.frein
            position: [216.5, 246]
            entrees: {gauche: freins.pression.droite.1, droite: freins.pression.droite.2}
            essai: {gauche: 0, droite: 0}   # test pattern: this dial at 0, the catalog untouched
```

The test pattern values (`essai:`) come from the catalog. The panel can change them for one placed dial, without touching the others: two identical brake dials, only one of which is under pressure.

Pepit checks the panel when loading it:
- a dial that sticks out of the panel or overlaps another one is rejected, with the names of both;
- a mistyped dial name gets a suggestion ("did you mean bae146.rmi?");
- an unknown input is reported, with the list of the model's inputs.

### Lighting { #leclairage }

Like the 146's compass: by day, the dials keep their colors; at night, you can barely make them out, and the instrument lamp gives an amber-white glow to the lit elements of the SVG dials (`eclaires`), according to the backlighting knob. Along with it, the flood lights faintly light the whole panel: the background, the housings and their fasteners stay visible, tinted amber. They reach less of what an SVG dial puts in the shade, deep inside the instrument: `ombre: [boule]` stops them completely, `ombre: {boule: 0.2}` lets only 20 % through. The 146's attitude indicator thus keeps its dark ground, while its sky is also lit by the lamp (`eclaires`). With no power on the electrical bus, no glow. Light and glow fade in and out.

```yaml
      planche:
        type: planche
        eclairage:
          jour: exterieur.lumiere           # daylight (full daylight above 0.5)
          lampe: eclairage.planche          # backlighting knob, 0 to 1
          alimentation: electricite.barre   # optional: no glow below `seuil` volts
          seuil: 18
```

Without an `eclairage` section, the panel stays in daylight. Each layer of an SVG dial darkens and then lights up before the next one covers it: the frame of an attitude indicator also hides the glow of what lies below it. The dials drawn by Pepit (radio altimeter, vibration…) darken at night and receive the flood lights, with no glow of their own: that will come with their SVG version.

In the panel's tab, on the Simulator page, the **Lighting** frame sets the light of the screen:

| Light | Effect |
|---|---|
| Follow X-Plane | daylight and the aircraft's backlighting knob (`eclairage` section above) |
| Day | always daylight |
| Night | always night, even without X-Plane: to adjust the screen in the cockpit, lights off |

The **Intensity** slider sets the glow of the lamp. In forced night, it is the lamp itself. With Follow X-Plane, it tones down the aircraft's knob: a PC screen gives off more light than a real dial. The setting is saved in `config/ecrans.yaml`.

Video output, rotation (screen standing in portrait) and framing are set in the same tab. The "Test pattern" checkbox gives test values to fit the image into the cut-out of the faceplate. The tab's summary counts the values received ("8 dials, 36/36 values received"): a dataref missing from the aircraft shows up at once.

## Growing the catalog { #enrichir-le-catalogue }

The catalog is made to grow. A dial described for one aircraft serves everyone who has the same one. To contribute one:

- a `config/cadrans/<family>.yaml` file, and the SVGs in `config/cadrans/svg/`;
- the `avion` (the aircraft it is inspired by) and `auteur` (author) fields filled in, and a `description` that says what the instrument shows;
- a drawing of your own: measured on the real aircraft or on a photo, but **without reusing an add-on's images**;
- `python -m pepit cadrans --images` to check the rendering.

Share it on the [forum](https://avrobb.org/forum/15-pepit) (in French) or submit it on [GitHub](https://github.com/pierrezNet/pepit).
