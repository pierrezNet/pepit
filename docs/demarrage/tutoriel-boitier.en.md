# Tutorial: a mode box (radio, autopilot) { #tutoriel-un-boitier-a-modes-radio-pilote }

Three encoders with push buttons and a screen, and a single box for several jobs, like an Octavi: in **radio** mode, the encoders set the COM1 frequency; one press, and the box switches to **autopilot** mode (`pilote`), where the same encoders set the autopilot speed, heading and altitude. The screen always shows what the encoders are setting, and one LED per mode confirms it.

This tutorial starts from a card with the generic Pepit firmware that already works: first do the [radio on an Arduino Nano tutorial](tutoriel-nano.md), until you see the pin boxes light up in the Cards page.

## 1. Start from the example { #1-partir-de-lexemple }

```sh
cd ~/Pepit
cp -r config/avions/exemple-nano-modes config/avions/mon-boitier
pepit-simulateur config/avions/mon-boitier
```

Everything is described in a single file, `config/avions/mon-boitier/boitier.yaml`. Pepit rereads it by itself every time you save it: you can edit it while Pepit is running.

## 2. Declare the encoders { #2-declarer-les-encodeurs }

Each encoder gets a name, with its two contacts and then its push button (the card's pin numbers: D2 = 2, A0 = 14 on a Nano):

```yaml
encodeurs:
  enc1: [2, 3, 4]
  enc2: [5, 6, 7]
  enc3: [8, 9, 10]
```

If your wiring is different, this is the only place to change. The Cards page shows which pins light up when you turn an encoder or press it.

## 3. Say what each encoder does, mode by mode { #3-dire-ce-que-fait-chaque-encodeur-mode-par-mode }

```yaml
modes:
  radio:
    enc2: {tourner: radio.com1.mhz, pousser: {mode: pilote}}
    enc3: {tourner: radio.com1.khz, pousser: radio.com1.echange}
  pilote:
    enc1: {tourner: pa.vitesse.molette}
    enc2: {tourner: pa.cap.molette}
    enc3: {tourner: pa.altitude.molette, pousser: {mode: radio}}
```

For each mode, each encoder in use says what it does when you **turn** it (`tourner`) and when you **press** it (`pousser`). An encoder missing from a mode does nothing in that mode (enc1 in radio mode).

The names (`radio.com1.mhz`, `pa.cap.molette`…) come from the [function dictionary](../configuration/dictionnaire.md), the same vocabulary as everywhere else in Pepit: knobs (`molette`) for the COM1, COM2 and NAV1 frequencies, the NAV1 course, the autopilot speed, heading, altitude and vertical speed, and the altimeter setting; [the list](../configuration/types.md#boitier-a-modes-boitier). `pepit fonctions --filtre molette` lists them too. For anything else, write the X-Plane commands themselves:

```yaml
    enc1: {tourner: [sim/radios/obs2_up, sim/radios/obs2_down],
           pousser: sim/autopilot/heading_sync}
```

`tourner` takes two commands (clockwise, then counter-clockwise); `pousser` takes one command, or a list of commands sent in order.

**Turning fast speeds things up** for heading, altitude, speed, course and altimeter setting: when the detents come in quick succession, each one sends the command 3 times, then 10 times (from 3,000 to 10,000 ft in a few turns). Frequencies always move one step per detent. To change this on one encoder: `enc2: {tourner: ap_heading, acceleration: false}`.

## 4. Switch from one mode to another { #4-passer-dun-mode-a-lautre }

This is the heart of the box:

- **`pousser: {mode: pilote}`**: pressing this push button switches to the `pilote` mode. In the example, enc2's push button goes from radio to autopilot, and enc3's goes back from autopilot to radio.
- **`pousser: suivant`** (next): goes to the next mode, in the order of the list, and back to the first one after the last. With `pousser: suivant` on the same push button in every mode, a single button cycles through the modes.
- **The first mode in the list is the start-up mode.**
- A push button that changes mode does nothing else in that mode. The same push button can have another job in another mode: enc3's swaps the frequencies in radio mode, and goes back to radio from autopilot mode.
- **When the mode changes**, the encoders of the mode you leave go quiet, and those of the new mode take over. An encoder turned while it wasn't in use doesn't jump when it comes back.
- **To try it without the box**, the Simulator page shows the current mode, with one button per mode (under "Virtual controls").

Adding a third mode means adding a block under `modes:` and a `pousser: {mode: …}` to get there (and one to come back); the example has a `nav1` mode.

**Another, more complete example**: the `exemple-boitier-ifr` profile, in the style of an Octavi IFR-1. Four modes (COM1, COM2, ILS, autopilot), encoder 1's push button cycles through them (`pousser: suivant`), encoder 1 also sets the ILS course or the autopilot speed, two HDG and APR buttons only work in autopilot mode, and there is one LED per mode. It is in the profile list of the Simulator page, under "Examples".

## 5. The screen follows the mode { #5-lecran-suit-le-mode }

```yaml
ecran:
  radio: ["COM1  Act  Stby", "{act:7.3f}↔{stby:7.3f}"]
  pilote: ["VIT  CAP   ALT", "{vit:3.0f}  {cap:03.0f} {alt:5.0f}"]
valeurs:
  act: radio.com1.active
  stby: radio.com1.attente
  vit: pa.vitesse
  cap: pa.cap
  alt: pa.altitude
```

For each mode, the lines to show. Each name in braces is linked, under `valeurs` (values), to an X-Plane value from the dictionary (active frequency, selected heading…). Its format follows: `{act:7.3f}` shows the frequency on 7 characters with 3 decimals, `{cap:03.0f}` the heading on three digits (045). Frequencies are converted to MHz automatically. Until X-Plane has answered, dashes are shown.

## 6. One LED per mode { #6-une-led-par-mode }

```yaml
leds: {radio: A1, pilote: A2}
```

The LED of the current mode lights up, the others go off. This needs version 3 (or newer) of the generic firmware: the Cards page offers the update ("Flash this card…").

## 7. Assign something else with the wizard { #7-assigner-autre-chose-avec-lassistant }

The "Assign a control…" wizard of the Cards page can also add a command to a single mode: put the box in the mode you want (one press), then assign; step 2 asks "In mode:" and suggests the mode the box is in. It refuses an input already taken in that mode. "View assignments…" lists everything, mode by mode.

## If it doesn't work { #si-ca-ne-marche-pas }

- **"boitier.modes.radio.enc9: unknown encoder"**: the name doesn't match any encoder declared under `encodeurs`.
- **"function “pa.cap.molete” not in the dictionary (did you mean pa.cap.molette?)"**: a typo, or a function that doesn't exist; in that case, write the two X-Plane commands.
- **"input 7 already used … in mode radio"**: two jobs for the same push button in the same mode.
- **An encoder counts twice, or it takes two detents for one step**: `transitions: 2` (or 1) under the box; 4 suits KY-040 modules.

Every option in detail: [the mode box](../configuration/types.md#boitier-a-modes-boitier), and [modes](../configuration/types.md#modes-dune-carte-modes) to go further (a command used in two modes, a switch specific to one mode).
