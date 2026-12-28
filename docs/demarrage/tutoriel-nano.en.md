# Tutorial: a radio on an Arduino Nano { #tutoriel-une-radio-sur-arduino-nano }

This tutorial builds a COM1 radio for X-Plane 12: an LCD screen showing the active and standby frequencies, two encoders to set the MHz and the kHz, and a button to swap the two frequencies. You don't write or compile any code: Pepit uploads its generic program to the Nano by itself, and everything else is set in Pepit.

## What you need { #ce-quil-faut }

- an **Arduino Nano** (a clone is fine) and its USB cable. A **Nano R4** works too, but Pepit cannot flash it yet: at step 4, upload `arduino/pepit_nano/pepit_nano.ino` with the Arduino IDE;
- a **16 × 2 LCD screen with its I2C module** on the back (4 pins: GND, VCC, SDA, SCL);
- two or three **rotary encoders with push button**, preferably as KY-040 modules (5 pins: GND, +, SW, DT, CLK);
- Dupont wires;
- Linux (Ubuntu or Debian) and X-Plane 12.

## 1. Install Pepit { #1-installer-pepit }

Follow the [Installation](installation.md) page, without forgetting access to the cards (`pepit-installer` with `sudo`): it prepares the "Allow" button, which opens access to the Nano without a password.

## 2. Install avrdude { #2-installer-avrdude }

This is the tool that uploads a program to a Nano; Pepit uses it:

```sh
sudo apt install avrdude
```

## 3. Wiring { #3-cabler }

Each contact goes **from the Nano pin to ground** (GND): the Nano pulls its inputs up to +5 V, so there is no resistor or any other component to add.

| Part | Part pin | Nano pin |
|---|---|---|
| LCD screen (I2C module) | GND · VCC · SDA · SCL | GND · 5V · **A4** · **A5** |
| Encoder 1 (MHz) | GND · + · CLK · DT · SW | GND · 5V · **D2** · **D3** · **D4** |
| Encoder 2 (kHz) | GND · + · CLK · DT · SW | GND · 5V · **D5** · **D6** · **D7** |
| Encoder 3 (spare, optional) | GND · + · CLK · DT · SW | GND · 5V · **D8** · **D9** · **D10** |

This is the wiring of the supplied example: with it, there is nothing to assign. Any free pin works too (D2 to D12, A0 to A3): you will then have to tell Pepit what each encoder does, at [step 7](#7-un-autre-cablage).

A bare encoder (without a module) has three legs on one side: the middle one goes to ground, the other two to two Nano pins; the two push-button legs, on the other side, go to one pin and to ground.

## 4. Flash the Nano { #4-programmer-le-nano }

Plug in the Nano and open the Devices page:

```sh
pepit-peripheriques
```

The Nano shows up under the name of its USB chip (often "USB2.0-Ser!", CH340). If the Access column says "denied", first click "Allow". Then **right-click its row → "Flash as a Pepit card…"**, choose "Arduino Nano" and click **Flash**.

The window first tells you what the card contains. A new card doesn't answer: that is normal. If **another program** answers (a radar, a display…), it is probably not the card you think it is: Pepit will only erase it if you tick "I want to erase this program and replace it with the generic Pepit firmware".

The upload takes about fifteen seconds. If it fails with "not in sync", Pepit retries by itself with the old bootloader used by clones. At the end, the screen shows "Pepit Nano v4" (the version of the card's program), then "en attente..." (waiting): the program is in place for good. When a new Pepit version brings a newer program, the Cards page will say so, with its "Flash this card…" button.

If you prefer PlatformIO (git clone): `cd arduino/pepit_nano && pio run -t upload`, with Pepit closed (it holds the port).

## 5. See the Nano in Pepit { #5-voir-le-nano-dans-pepit }

```sh
pepit-cartes
```

A few seconds after start-up, a notification announces "Arduino card detected (generic Pepit firmware): see the Cards page.", and the Cards page shows the Nano with its pins. Turn an encoder, press its button: the pin boxes light up (D2 and D3, then D4).

## 6. Connect to X-Plane { #6-relier-a-x-plane }

Make the example your own aircraft profile (your settings stay yours, even when Pepit is updated):

```sh
cd ~/Pepit
cp -r config/avions/exemple-nano config/avions/ma-radio
pepit-simulateur config/avions/ma-radio
```

In the profile menu (at the top of the window), **untick "Follow X-Plane aircraft"**: otherwise Pepit would switch profiles when you load an aircraft that has its own (Laminar's 737, for example).

Start X-Plane with an aircraft that has a standard COM1 radio (the Cessna 172, for example). The Nano's screen shows both frequencies; encoder 1 sets the MHz of the standby frequency, encoder 2 the kHz, and pressing either button swaps active and standby.

## 7. Different wiring { #7-un-autre-cablage }

If your encoders are on other pins, or to give encoder 3 a job, keep the `ma-radio` profile loaded in the Simulator page, then, in the Cards page, click **"Assign a control…"**:

1. **Turn the encoder** a few detents **clockwise**. Pepit writes "encoder on inputs 2 and 3". Next.
2. **Type `com1 fin`**, choose `sim/radios/stby_com1_fine_up_833`. The assignment wizard fills in the command for the other direction (`…_down_833`) and "4 (KY-040 module)" changes per detent. Next.
3. **Save.** The control works right away. "Assign another control" for the next one.

For the button: press it, choose `sim/radios/com1_standy_flip` (sic: "standy" in X-Plane), save.

The wizard writes to `~/Pepit/config/avions/ma-radio/assignations.yaml`, an ordinary file you can read. An input that is already assigned can be assigned again: the new command replaces the old one. To find another X-Plane command, the wizard searches by English keywords ("heading", "altitude", "nav1"…); see [the Cards page](../utilisation/banc.md#assigner-une-commande-sans-yaml).

## 8. Change what the screen shows { #8-changer-ce-quaffiche-lecran }

The screen is described in `~/Pepit/config/avions/ma-radio/radio.yaml`:

```yaml
        lignes:
          - "Active   Standby"
          - "{actif:7.3f}↔ {attente:7.3f}"
```

Each line (`lignes`) is a template: `{actif:7.3f}` shows the value `actif` on 7 characters with 3 decimals. The values come from X-Plane datarefs, under `valeurs` (values). After a change, Pepit rereads the file by itself. All the options: [`ecran_lcd`](../configuration/types.md#ecran-lcd-dun-nano-pepit-ecran_lcd).

## If it doesn't work { #si-ca-ne-marche-pas }

- **The Nano doesn't show up at all** (`ls /dev/ttyUSB*` shows nothing): on Ubuntu, the `brltty` package (braille displays) often grabs the CH340 chip of clones. If you don't use a braille display: `sudo apt remove brltty`, then plug the Nano back in.
- **The Nano is plugged in but the Cards page doesn't show it**: check that it is accessible (Devices page, "Allow" button), then unplug it and plug it back in: Pepit tries each port once per plug-in. The screen should show "Pepit Nano v4" (or an older number: the card then needs updating); if not, flash it again (step 4).
- **The screen stays blank, or only shows blocks**: turn the small blue screw on the I2C module (the contrast). The program looks for the screen at addresses 0x20 to 0x27 and 0x38 to 0x3F: the card's self-description says where it found it (`ecran=i2c:27`), or `ecran=aucun` (none).
- **One detent counts twice, or it takes two detents for one step**: redo the assignment and change "Changes per detent:" (2 or 4).
- **An encoder turns the wrong way**: redo the assignment, making sure to turn clockwise, or swap its CLK and DT wires.
- **An old plugin** (XPPython3…) still drives the same radio: remove it from the X-Plane plugins folder while you test.

**A multi-mode box**, like an Octavi: with three encoders, a press switches from radio mode to autopilot mode (speed, heading, altitude), the screen follows, and one LED per mode confirms it. The next part of this tutorial: [the mode box](tutoriel-boitier.md).

To go further: [the Pepit Nano in detail](../materiel/cartes-wifi.md#arduino-nano-sans-programmer-le-programme-generique-pepit), and the [Pepit forum](https://avrobb.org/forum/15-pepit) (in French) for your questions and your builds.
