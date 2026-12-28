# How the configuration is organized { #organisation-de-la-configuration }

The whole configuration lives in the `config/` folder, in YAML:

```
config/
├── materiel.yaml           # the physical cards, described only once
├── fdbus.yaml              # FDBUS gauges: name, unit, calibration (written by the test bench)
├── ecrans.yaml             # physical screens (CDU screen): video output, margins (written by the cockpit)
├── dictionnaire/
│   └── xplane.yaml         # functions → standard X-Plane datarefs and commands
└── avions/
    ├── bae146-jf/          # one folder per aircraft
    ├── b738-laminar/
    └── rj85-simule/
```

## The hardware: `materiel.yaml` { #le-materiel-materielyaml }

Each card is declared there once, under a name of your choice, which the aircraft profiles then refer to:

```yaml
format: 1

cartes:
  io32:
    produit: USB32I04AD       # EFDE IO32 (transponder)
  mcp:
    produit: IOCard-MCP       # OpenCockpits MCP
  tq:
    produit: TCA Q-Eng 1&2    # Thrustmaster (throttles)
  arduino_carburant:
    produit: IOCP             # Wi-Fi card written for SIOC
    port: 8092
```

- `produit` is the USB name shown by `pepit list` (or `IOCP` for a [Wi-Fi card](../materiel/cartes-wifi.md)).
- `port_usb` (for example `"1-14"`) tells two identical cards apart: always plug them into the same sockets.
- `programme` (a Wi-Fi card that draws its own screen, for example `carburant_bae146`): Pepit shows its screen on the Simulator page ([details](../materiel/cartes-wifi.md#voir-lecran-de-la-carte-dans-pepit)).

## An aircraft is a folder { #un-avion-est-un-dossier }

Each YAML file in the folder brings one or more **instruments** (one row in the list on the Simulator page), with the card they use and their **controls**:

```yaml
format: 1

instruments:
  transpondeur:
    libelle: Transpondeur
    carte: io32
    commandes:
      code:
        type: roue_codeuse
        entrees: [[0, 1, 2], [3, 4, 5], [6, 7, 8], [9, 10, 11]]
        fonction: transpondeur.code
      mode:
        type: selecteur
        positions:
          "ON": 12
          STBY: 13
        defaut: "OFF"
        fonction: transpondeur.mode
```

`format: 1`, at the top of each file of a profile and of `materiel.yaml`, says which way it is written. If that way changes, Pepit [converts the file](migration.md) and keeps the original.

The same folder also holds:

- **`sim:`**, the link to the simulator, in one of the files (usually `sim.yaml`). Its `avion:` (aircraft) key gives the ICAO code or codes of the aircraft (`avion: B738`, or `avion: [B461, B462]`): when X-Plane loads that aircraft, the Simulator page switches to this profile;
- **`fonctions:`**, the functions specific to the aircraft, which add to the [dictionary](dictionnaire.md) (usually `fonctions.yaml`);
- **`partage:`** (sharing), optional: `auteur` (author), `licence` (license), `origine` (what the profile is based on) and `version`, for a profile you give to others. Pepit reads it but does not use it yet.

Within each group of the list, the instruments follow the alphabetical order of the files. Only the cards the aircraft uses are opened. For a new aircraft, copy an existing folder and adapt it.

The input and output numbers are the ones shown by the [test bench](../utilisation/banc.md).

!!! warning "YAML pitfalls"
    - **`ON`, `OFF`, `YES`, `NO` without quotes become booleans.** Write `"ON"` and `"OFF"` in quotes.
    - **No tabs** in the indentation, only spaces. Pepit rejects the file and gives the line.
    - **A description that contains ":"** must be in quotes.

These files can be written on Pepit's [Profile page](../utilisation/profil.md), or in the editor of your choice. A configuration error is shown in red on the Simulator page, with the file, the instrument and the control at fault. A misspelled key is refused, with the closest name: unknown “entre”; did you mean “entree”?

The names in the files are in French, the same for everyone: the [lexicon](lexique.md) gives them all in English.
