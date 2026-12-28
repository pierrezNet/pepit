# Function dictionary { #dictionnaire-des-fonctions }

An aircraft profile names what it drives by the **logical name** of an aircraft function (`transpondeur.code`, `pa.mode.hdg`, `volets.angle`) rather than by an X-Plane dataref or command. The dictionary says how each function is obtained in the simulator.

This is what makes a profile reusable: changing aircraft or simulator only touches the dictionary, not the description of the hardware.

## Two levels { #deux-niveaux }

- **`config/dictionnaire/xplane.yaml`**: the standard X-Plane datarefs and commands, valid for every aircraft that uses its systems. Each entry says where it was checked (`verifie` field); an entry without `verifie` has not been tried on an aircraft yet.
- **The `fonctions:` section of the aircraft folder** adds functions (the aircraft's own buttons) or replaces them (a standard function that is obtained differently on this aircraft).

```yaml
# config/dictionnaire/xplane.yaml
fonctions:
  transpondeur.mode:
    description: mode du transpondeur
    dataref: sim/cockpit2/radios/actuators/transponder_mode
    valeurs: {"OFF": 0, STBY: 1, "ON": 2, ALT: 3}
    verifie: 2026-11-14, Boeing 737-800 Laminar

# config/avions/bae146-jf/fonctions.yaml
fonctions:
  pa.mode.hdg:
    description: mode HDG (cap affiché)
    commande: thranda/buttons/Button15
  pa.mode.hdg.voyant:
    dataref: thranda/TCAS/AnnLtA[337]
```

## Fields of an entry { #champs-dune-entree }

| Field | Role |
|---|---|
| `dataref` | value read or written in the simulator |
| `valeurs` | mapping label → number (`"ON": 2`) |
| `commande` | command triggered (button) |
| `commande_on`, `commande_off` | commands of a switch, one for each direction |
| `bascule` | single command that toggles a state |
| `etat`, `etat_on` | dataref of the state and its "ON" value, to correct a switch driven by up / down commands |
| `echelle` | factor applied to the value; a display (`ecran_lcd`) applies it automatically (kHz → MHz) |
| `commande_plus`, `commande_moins` | the two commands of a knob: clockwise, counter-clockwise (`fonction:` on an encoder: one command per detent) |
| `acceleration` | `true`: the knob speeds up when you turn it fast (heading, altitude); absent: one detent, one command (frequencies) |
| `description`, `unite`, `verifie` | documentation, ignored by the engine |

## Using a function in a profile { #citer-une-fonction-dans-un-profil }

**All the wiring of a control**, with `fonction:`: its parameters (`dataref`, `valeurs`, `commande_on`…) come from the dictionary, except those the control gives itself.

```yaml
      mode:
        type: selecteur
        positions: {"ON": 12, STBY: 13}
        fonction: transpondeur.mode
```

**Instead of a dataref or a command**, wherever one of them is expected:

```yaml
      boutons:
        type: poussoir
        entrees:
          25: pa.mode.hdg              # HDG SEL push button of the MCP
      voyants:
        type: voyant
        leds:
          HDG SEL: pa.mode.hdg.voyant
      disengage:
        type: interrupteur
        entree: 14
        commande_on: pa.deconnexion
```

A name that contains `/` is a real dataref or a real command, kept as it is: profiles written without the dictionary still work. An unknown name is rejected at load time, with the closest names ("did you mean pa.mode.hdg?").

## Browsing the dictionary { #consulter-le-dictionnaire }

```sh
pepit fonctions                                   # X-Plane base
pepit fonctions config/avions/bae146-jf           # base + the 146's functions
pepit fonctions config/avions/bae146-jf --filtre pa.mode
```

```
pa.mode.hdg
    mode HDG (cap affiché)
    commande       thranda/buttons/Button15
    source         bae146-jf/fonctions.yaml
```

**Checking the names**: with X-Plane running, `pepit fonctions --verifier` (or `pepit fonctions config/avions/c172 --verifier` for a profile) compares each command and each dataref of the dictionary with the ones X-Plane knows. Only the names are read: nothing is triggered or written. Functions specific to an aircraft are only found if that aircraft is loaded.

## Finding the names in X-Plane { #trouver-les-noms-dans-x-plane }

- The standard datarefs and commands are listed in `X-Plane 12/Resources/plugins/DataRefs.txt` and `Commands.txt`.
- An aircraft that defines its own names them in its 3D objects (`objects/*.obj`, `ATTR_manip` lines); you can also pick them up, read-only, while clicking in the 3D cockpit.
- Only add to the base dictionary wiring that has been tried on an aircraft, with the date and the aircraft in `verifie`.
