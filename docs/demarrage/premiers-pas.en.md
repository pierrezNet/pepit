# First steps { #premiers-pas }

This tutorial connects a switch and a light wired to an EFDE IO32 card, first without a simulator, then to X-Plane. The same approach works for any other part: check the hardware, describe the logic, then connect it to the simulator.

## 1. See the card { #1-voir-la-carte }

Plug in the card and run:

```sh
pepit list
```

```
/dev/hidraw4   port 1-14     EFDE USB32I04AD
               → EFDE IO32: 32 inputs, 32 outputs, 4 axes, active at 1
```

The **USB port** (here `1-14`) identifies the card. These cards have no serial number: if you have two identical ones, always plug them into the same sockets.

## 2. Find the switch number { #2-trouver-le-numero-de-linterrupteur }

```sh
pepit-cartes
```

The Cards page shows all of the card's inputs. Flip the switch: its box lights up and its number is shown in large type. Write it down, for example **12**.

For the light, open the "Outputs" section, tick "Allow writing (outputs and displays)" and turn the outputs on one by one until you find yours, for example **42**.

## 3. Declare the card { #3-declarer-la-carte }

In `config/materiel.yaml`, each card is described only once, under a name of your choice:

```yaml
format: 1

cartes:
  io32:
    produit: USB32I04AD     # USB name shown by "pepit list"
```

## 4. Describe the part { #4-decrire-la-piece }

Create an aircraft folder, for example `config/avions/essai/`, and a file `essai.yaml`:

```yaml
format: 1

instruments:
  essai:
    libelle: Essai
    carte: io32
    commandes:
      batterie:
        type: interrupteur
        entree: 12
```

Start the cockpit on this folder:

```sh
pepit-simulateur --dev config/avions/essai
```

The "Essai" instrument, in the list on the left, shows the switch state, and the log records each flip. With `--dev`, Pepit reloads the aircraft profile every time a YAML file changes.

## 5. Connect to the simulator { #5-relier-au-simulateur }

Add the X-Plane link in a `sim.yaml` file in the same folder:

```yaml
format: 1

sim:
  type: xplane
  adresse: 127.0.0.1
  port: 49000
  avion: C172      # optional: ICAO code, so that Pepit picks this profile on its own
```

Then say what the switch does in X-Plane:

```yaml
      batterie:
        type: interrupteur
        entree: 12
        commande_on: sim/electrical/battery_1_on
        commande_off: sim/electrical/battery_1_off
```

Start X-Plane and load an aircraft: the Simulator page switches to "X-Plane connected", and the switch controls the battery.

!!! tip "Logical names"
    Rather than writing the X-Plane commands in every file, you can name a function from the [function dictionary](../configuration/dictionnaire.md): `fonction: transpondeur.mode`. The profile then stays valid for other aircraft.

## Going further { #pour-aller-plus-loin }

- The [control types](../configuration/types.md): selectors, encoders, displays, gauges, throttles.
- The complete aircraft profiles of the [BAe 146](../avions/bae146.md) and the [737](../avions/b737.md), to copy and adapt.
