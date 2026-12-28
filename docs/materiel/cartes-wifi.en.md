# Arduino and ESP cards (IOCP) { #cartes-arduino-et-esp-iocp }

Pepit speaks **IOCP**, the SIOC network protocol. Arduino, ESP8266 or ESP32 Wi-Fi cards originally written for SIOC therefore connect to Pepit just as they connected to SIOC. A card **without Wi-Fi** (Arduino Nano, Uno, Mega) speaks the same protocol over its **USB cable**: see [below](#une-carte-iocp-par-le-cable-usb).

For a **new build on an Arduino Nano**, the simplest option is the [generic Pepit firmware](#arduino-nano-sans-programmer-le-programme-generique-pepit): you upload it once, and everything else is set up in Pepit, without writing any code. The [tutorial](../demarrage/tutoriel-nano.md) walks through it step by step.

## How it works { #le-principe }

1. The card connects to the PC on **port 8092** and announces the variables it wants to receive:
   `Arn.Inicio:201:202:203:`
2. Pepit sends it their values (integers), on announcement and then on every change:
   `Arn.Resp:201=3961:202=4129:203=998:`
3. Pepit regularly sends `Arn.Vivo:`; the card replies `Arn.Vivo:`.

Several cards share the same server: each one only receives the variables it asked for.

## Declaring a card { #declarer-une-carte }

In `config/materiel.yaml`:

```yaml
cartes:
  arduino_carburant:
    produit: IOCP
    port: 8092
```

Then, in the aircraft profile, link its variables to the simulator. For plain values, with [`iocp_sortie`](../configuration/types.md#cartes-iocp-iocp_sortie-iocp_page-iocp_entree):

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

A value can depend on the aircraft's electrical power: with `alimentation: electricite.barre` (a voltage, in volts) and `seuil: 18` (threshold), the card receives 0 as long as the voltage stays below the threshold (a lamp on an unpowered aircraft).

For a page of a booklet chosen from a value (one page per weight), with `iocp_page`: see the speed card of the [BAe 146](../avions/bae146.md#carte-des-vitesses).

The card only displays. The values, units and choices (which page, which rounding) stay in the YAML: you correct a piece of data without reflashing the card.

## Inputs: encoders and push buttons { #les-entrees-encodeurs-et-poussoirs }

A card sends its inputs over the same line, in the other direction: `Arn.Resp:11=2:` for two encoder detents clockwise (`-2` the other way), `Arn.Resp:13=1:` for a press (`13=0` on release). The [`iocp_entree`](../configuration/types.md#cartes-iocp-iocp_sortie-iocp_page-iocp_entree) type says what each one does in the simulator:

```yaml
      boutons:
        type: iocp_entree
        entrees:
          11: [sim/radios/stby_com1_coarse_up_833, sim/radios/stby_com1_coarse_down_833]
          12: [sim/radios/stby_com1_fine_up_833, sim/radios/stby_com1_fine_down_833]
          13: sim/radios/com1_standy_flip
```

The card's program only knows numbers: changing what a button does means changing one line of YAML.

## The card programs { #les-programmes-des-cartes }

They are in the `arduino/` folder of the repository, one PlatformIO project per card:

| Folder | Card | Role |
|---|---|---|
| `arduino/carburant_bae146/` | ESP8266 + 128 × 64 OLED screen | left, right, center and total fuel quantities, in kg |
| `arduino/carte_vitesses_bae146/` | LilyGo T5 4.7" (ESP32, e-paper) | BAe 146 speed card, in portrait orientation |
| `arduino/compas_bae146/` | ESP32 + DFRobot 2.2" round screen (DFR0529, 128 × 128) | BAe 146 standby magnetic compass: a card drum that turns, banks and dips |
| `arduino/pepit_ecran/` | ESP32 + small color screen | [screen card](#un-petit-ecran-sans-programmer-la-carte-ecran-pepit): shows any dial drawn by Pepit |
| `arduino/radar_bae146/` | Arduino Mega 2560 + ST7796S 480 × 320 screen shield, **over the USB cable** | BAe 146 weather radar |
| `arduino/radio_nano_iocp/` | Arduino Nano + 16 × 2 LCD screen + three encoders with push buttons, **IOCP over the USB cable** | COM1 radio: active and standby frequencies, tuning and swap; an example for any aircraft |

To flash one (except `pepit_ecran`, which Pepit [flashes itself](#un-petit-ecran-sans-programmer-la-carte-ecran-pepit)):

1. copy `secrets.h.example` to `secrets.h` (copy, do not rename) and put the Wi-Fi name and password in it;
2. check in the program the address of the PC running Pepit, and the card's fixed address;
3. compile and upload, the first time over the USB cable:

```sh
cd arduino/carte_vitesses_bae146
~/.platformio/penv/bin/pio run -e usb -t upload
```

After that, uploads go over Wi-Fi (OTA): `pio run -e ota -t upload`, with the card's address in `platformio.ini`.

### Seeing the card's screen in Pepit { #voir-lecran-de-la-carte-dans-pepit }

These cards do their own drawing: Pepit only sends them numbers. So that it can still show their screen, it keeps a copy of their drawing code, pixel for pixel. With `programme:`, the card says which program it runs (the name of its folder in `arduino/`):

```yaml
cartes:
  arduino_carburant:
    produit: IOCP
    port: 8092
    programme: carburant_bae146
```

The instrument view, on the Simulator page, then shows the screen as the card draws it with the values sent, test pattern included, even without the card or X-Plane. Available copies: `carburant_bae146`, `carte_vitesses_bae146` and `compas_bae146`. The compass slides its drum from one value to the next; the preview shows the image where it stops.

A copy follows its program: if you change the drawing in the `.ino`, you must also change the copy (`pepit/hw/miroirs/`). The cards' fonts are carried over into it by `arduino/miroirs_polices.py`.

## A small screen without programming: the Pepit screen card { #un-petit-ecran-sans-programmer-la-carte-ecran-pepit }

With the `arduino/pepit_ecran/` program, an ESP32 and a small color screen show any [dial from the catalog](../configuration/cadrans.md). **Pepit draws and sends the image; the card only displays it.** Changing the instrument means changing one line of the profile: the card is not reprogrammed.

Supported screen: the DFRobot 2.2" round one (DFR0529, ST7687S controller, 128 × 128). Its wiring is at the top of `ecran_st7687s.h`. Another model needs a similar driver (initialize it, send it lines) and one more environment in `platformio.ini`.

**Setting it up:**

1. Connect the ESP32 over USB. **Devices** page, right-click its line → “Flash as a Pepit card…” (if access is denied, "Allow" first).
2. Choose the screen, enter the Wi-Fi name and password (an ESP32 only sees **2.4 GHz** networks), then flash the card. Pepit uploads the program, gives the card its Wi-Fi settings and tells you whether it joined the network. You can then unplug it and power it anywhere. Nothing to install or compile.
3. Declare it in `materiel.yaml`, then place a dial on it, with a [`planche`](../configuration/types.md#planche-de-bord-planche) the size of the dial:

    ```yaml
    cartes:
      ecran_rond:
        produit: PEPIT-ECRAN
        port: 8094                  # a different port for each screen card
        ecran:                      # optional: the card gives its resolution when it
          definition: [128, 128]    # connects; this is for the preview before that
          rond: true                # round screen
    ```

**A complete example**: `config/avions/exemple-ecran-esp32/`, an airspeed indicator on the round screen. The Simulator page shows the pixels sent to the card, with the test pattern, rotation and margins; it also works without the card or X-Plane.

**No IP address to set.** Your router gives the card its own, and the card looks for Pepit on the network. If the PC's address changes, the card finds it again. If your network blocks this search, enter the PC's address under "PC address"; it must then stay the same.

**Changing the Wi-Fi network, name or port**: connect the card over USB again and reopen the same window, "Send settings only". The card keeps its settings when it is reprogrammed. Its Wi-Fi password stays in its memory; Pepit does not store it and cannot read it back.

What the card's screen says (in French):

| Message | Meaning |
|---|---|
| `SANS WIFI` | not set up yet |
| `WIFI` and the card's name | it is connecting |
| `WIFI`, `RESEAU INTROUVABLE` or `MOT DE PASSE REFUSE` | network not found, or password rejected: correct the Wi-Fi settings |
| `ATTENTE`, the port, the card's address | on the Wi-Fi network, looking for Pepit |

If it stays on `ATTENTE`: check that Pepit is running with a profile that declares the card, that the port is the same on both sides, and the PC's firewall (`sudo ufw allow 8094`). When Pepit stops, the card goes back to this message instead of keeping a frozen image.

The [protocol](../reference/protocoles.md#carte-ecran-pepit) is short: you can reuse it on another card.

## Arduino Nano without programming: the generic Pepit firmware { #arduino-nano-sans-programmer-le-programme-generique-pepit }

The `arduino/pepit_nano/` program does not know what is wired to the Nano. You upload it **once**, without changing anything in it; the wiring is then set up in Pepit, as for an OpenCockpits or EFDE card.

- **All free pins are inputs**: D2 to D12 and A0 to A5. A switch, a push button or the two contacts of an encoder go **from the pin to ground** (GND); nothing else to wire, the Nano pulls its inputs up to +5 V. The input number is the pin number: D2 = 2, A0 = 14, A5 = 19.
- **A 16 × 2 LCD screen with an I2C module** (4 wires: GND, VCC, SDA on A4, SCL on A5) is found automatically, at address 0x20 to 0x27 or 0x38 to 0x3F (0x27 and 0x3F, the most common, first). A4 and A5 are then no longer inputs.
- D0 and D1 are used by the USB cable, D13 by the board's LED; A6 and A7 can only read voltages (not used).
- **A screen without an I2C module** (a 16 × 2 LCD wired directly, or a 12864 graphic screen with an ST7920 controller wired in serial mode, PSB to ground) is set up on the Cards page, in the “Screen” section: you choose its type and its pins; Pepit sends them to the card on every connection. The 12864 shows 4 lines of 16 characters.
- **LEDs** (version 3 of the program or later): Pepit can switch pins on and off, for example one LED per [mode](../configuration/types.md#modes-dune-carte-modes) of the unit (radio, autopilot).
- **Arduino Nano R4** (Renesas processor): Pepit recognizes it, but cannot flash it yet; upload `arduino/pepit_nano/pepit_nano.ino` with the Arduino IDE.
- The same program runs on a **Wemos D1 mini** (ESP8266, Wi-Fi off): input n = GPIO n, pins D3 to D7 free, I2C screen on D1 (SCL) and D2 (SDA); D3 and D4 must not be grounded at startup.

**Putting it into service:**

1. Flash it **from Pepit**: Devices page, right-click the Nano's line → “Flash as a Pepit card…” (this needs `avrdude`: `sudo apt install avrdude`). Each Pepit version ships the program already compiled; when it ships a newer one, the Cards page points it out with a “Flash this card…” button. From a git clone, PlatformIO works too, with Pepit closed (it holds the serial port):

    ```sh
    cd arduino/pepit_nano
    pio run -t upload                 # recent Nano
    pio run -e nano_ancien -t upload  # clone: "not in sync"
    ```

2. Start Pepit. A few seconds after plugging it in, the **Cards** page shows “Arduino Nano” and its pins, which light up when you operate a button (a notification bubble says so too). If the Devices page marks the Nano as inaccessible, the “Allow” button gives it access.
3. **“Assign a control…”**: turn the encoder, press the button, choose what it does in X-Plane. For an encoder, the wizard offers 4 changes per detent (KY-040 module) and, for a `…_up` command, finds the `…_down` command.
4. The screen is written in the YAML, with [`ecran_lcd`](../configuration/types.md#ecran-lcd-dun-nano-pepit-ecran_lcd): template lines filled in with values from the simulator.

**A complete example**: the COM1 radio in `config/avions/exemple-nano/` (screen, two encoders for MHz and kHz, frequency swap), with its own `materiel.yaml`. The screen is in `radio.yaml`; the encoders and the button are in `assignations.yaml`, the wizard's file, so the wizard can reassign them for different wiring. Step by step: the [tutorial](../demarrage/tutoriel-nano.md).

```sh
pepit-simulateur config/avions/exemple-nano
```

**How Pepit recognizes it.** It tries each serial port with an Arduino chip (CH340, CH9102, FTDI, genuine Arduino) once per plug-in: it opens it and waits for the “PEPIT NANO” introduction line. Opening the port resets the Arduino: any other USB-connected build therefore resets once when Pepit starts, with no other effect. A port Pepit already has open (the radar, an IOCP card over USB) is never tried.

**The protocol** (version 4), for anyone who wants to reuse it on another card: text lines at 115200 baud.

| Direction | Line | Role |
|---|---|---|
| card → Pepit | `PEPIT NANO 4 entrees=2-12,14-19 ecran=i2c:27 [carte=d1mini]` | introduction: version, pins read, screen found (`aucun`, `i2c:27`, `direct`, `st7920`), board (Nano by default) |
| card → Pepit | `E 0000C` | input state, on every change and every second: bit n = pin n grounded |
| card → Pepit | `ECRAN direct` | reply to `L` or `S` (`i2c`: I2C module present, ignored; `erreur`: impossible pin) |
| Pepit → card | `?` | introduce yourself |
| Pepit → card | `T0 texte` … `T3 texte` | one line of the screen (16 characters; 4 lines on the 12864) |
| Pepit → card | `L 4 5 14 12 13 16` | 16 × 2 LCD screen wired directly: pins RS, E, D4 to D7 |
| Pepit → card | `S 0 4 5` | 12864 screen (ST7920) in serial mode: pins RS, R/W, E |
| Pepit → card | `O 11 1` | pin 11 as an output, at 1 or 0 (a mode LED) |

The pins given in `L`, `S` and `O` are no longer inputs. It is all described at the top of `arduino/pepit_nano/pepit_nano.ino`.

## An IOCP card over the USB cable { #une-carte-iocp-par-le-cable-usb }

An Arduino without Wi-Fi (Nano, Uno, Mega) speaks IOCP on its serial port, with the same lines as over Wi-Fi: it announces its variables (`Arn.Inicio:1:2:`), receives their values, sends its inputs. Pepit finds it by the USB chip that connects it to the PC.

```yaml
cartes:
  boite_radio:
    produit: IOCP-USB
    usb: 1a86:7523      # VID:PID of its USB chip (Devices page): CH340 on clones;
                        # 0403:6001 for the FTDI chip of a genuine Nano
    port_usb: "1-14"    # its socket: only if another card has the same chip
    vitesse: 115200     # the one in the card's program
```

Opening the port resets the Arduino: Pepit sends nothing until it has announced itself, and the announcement is enough to send it everything again. The Simulator page shows “connected (/dev/ttyUSB0, variables 1, 2)” once the announcement is received.

**A complete example**: the COM1 radio on an Arduino Nano (`arduino/radio_nano_iocp/`) and its profile `config/avions/exemple-radio-usb/`. The profile has its own `materiel.yaml`, which leaves the cockpit's one untouched. At the top of the program, you choose the screen (I2C module on the back, or wired directly), the I2C address and the encoder pins:

```sh
cd arduino/radio_nano_iocp
~/.platformio/penv/bin/pio run -t upload            # recent Nano
~/.platformio/penv/bin/pio run -e nano_ancien -t upload   # clone with the old bootloader
pepit-simulateur config/avions/exemple-radio-usb
```

The program uses no library that needs installing (the screen driver is in `lcd.h`). If an encoder turns the wrong way, set `INVERSER_SENS` to `true`; if it takes two clicks for one detent, set `TRANSITIONS_PAR_CRAN` to 2 (it starts at 4, the value for KY-040 modules).

## A serial card with its own protocol: the radar { #une-carte-serie-a-protocole-propre-le-radar }

The 146's radar (Arduino Mega) does not speak IOCP: it receives an image, too heavy for lines of text. It is declared as a serial card: Pepit finds it by the USB chip that connects it to the PC, and it must introduce itself with a “PEPIT …” line at startup. Frames are sent to it one at a time, each waiting for its acknowledgement.

```yaml
cartes:
  radar:
    produit: SERIE
    usb: 1a86:7523      # VID:PID of its USB chip (Devices page)
    port_usb: "1-14"    # its socket: required if another card has the same chip
    vitesse: 115200
```

To reflash a card over the USB cable (IOCP or serial), **quit Pepit first** (“Quit Pepit”): it holds the card's port, and the upload would fail.

## Pitfalls met while taking over SIOC cards { #pieges-rencontres-en-reprenant-des-cartes-sioc }

- **Announce its variables.** A card that does not send `Arn.Inicio` receives nothing.
- **A valid IP address.** Each byte goes from 0 to 255: “192.168.1.500” does not exist, and the ESP silently turns it into 192.168.1.244.
- **The Wi-Fi password outside the program.** It goes in `secrets.h`, which git ignores: it is never published.
- **Permission on the serial port.** Uploading over the cable requires the `dialout` group. Without logging out, `sg dialout -c "…"` runs a command with that group.
- **LilyGo T5 4.7".** Its library (LilyGo-EPD47) does not compile on ESP32 with the latest platform versions: `platformio.ini` pins `espressif32@6.12.0`. If the build asks for the Python module `intelhex`, install it in PlatformIO's environment: `~/.platformio/penv/bin/python -m pip install intelhex`.
- **E-paper.**
    - Cut all its power after each drawing (`epd_poweroff_all`), otherwise a power cut can leave streaks.
    - A program that keeps rewriting the same text without clearing the screen leaves a lasting ghost. Several clearing cycles at startup wear it off.
    - Only refresh the screen when a value changes.
