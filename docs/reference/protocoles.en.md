# Protocols { #protocoles }

OpenCockpits and EFDE cards are driven as raw HID (`/dev/hidraw*`), with 8-byte reports and no report number. The details and the verified cases are in `pepit/hw/` and in the tests, which replay real captures (`tests/data/`).

## "Master Card" format (EFDE IO32, IOCardUSB) { #format-master-card-efde-io32-iocardusb }

The card only sends its inputs after the initialization `3d 00 3a <number of cartes> 39 <number of axes> ff ff`. Only changes are sent:

- byte 0: bits 0 to 3 = Master Cards concerned; bits 4 to 6 = axis number; bit 7 = continuation of the previous frame;
- one axis byte, if the frame contains one;
- a mask of the groups ("slots") that have changed;
- one byte of 8 inputs for each group present in the mask;
- one "9th inputs" byte, where bit *i* belongs to the *i*-th group **present**.

An input is numbered 9 × group + bit (SIOC numbering). An operated input reads 1 on the EFDE card, 0 on the Master Card.

## OpenCockpits MCP { #mcp-opencockpits }

**Inputs.** The full state of the 64 inputs is sent about every 40 ms; input *n* is bit *n % 8* of byte *n / 8*. Each encoder uses two inputs, in Gray code (00 → 01 → 11 → 10 clockwise).

**Outputs** (this is not the Master Card format). A frame is read as 16 nibbles *n0* to *n15*: byte *k* gives *n2k* (low half) and *n2k+1* (high half). *n12* is the page number; byte 7 is the brightness, inverted (`00` = maximum).

| Page | Content |
|---|---|
| 0 | CRS1 = n2 n1 n0 · IAS = n5 n4 n3 · HDG = n8 n7 n6 · ALT (first 2 digits) = n10 n9 · n11 bit 3 = IAS decimal point |
| 1 | ALT (last 3 digits) = n2 n1 n0 · CRS2 = n5 n4 n3 · V/S = n10 … n6 |
| 2 | lights: 16 bits in bytes 0 and 1 (see `pepit/hw/mcp.py`) |

Digit codes: 0 to 9; `a` = blank digit; `b` = minus sign.

## OpenCockpits Airbus radio { #radio-opencockpits-airbus }

Same wake-up and same inputs as the MCP. For writing, there are two kinds of frames, depending on bit 7 of byte 6:

- **displays** (bit 7 at 0): 12 nibbles in bytes 0 to 5, ACTIVE = n5 … n0 and STANDBY = n11 … n6 (MCP codes); bits 0 to 5 of byte 6 light the decimal points;
- **lights** (byte 6 = `80`): one bit per light in byte 0 (VHF1, VHF2, SEL, VOR, ADF, BFO, NAV, ILS).

## OpenCockpits CDU { #cdu-opencockpits }

The card stays silent until something has been written to it. After that, each key press sends a frame whose byte 0 is the key number (1 to 88); nothing is sent on release. For writing, byte 0 is a mask of the lights: bit 0 OFST, 1 MSG, 2 EXEC, 3 DSPY, 4 FAIL. The key table is in `pepit/hw/usbfmc.py`.

## EFDE DME { #dme-efde }

Protocol provided by EFDE, verified with a webcam. The DME sends data without initialization, even when switched off; byte 0 is `01` while SEL is pressed, `02` for PWR, `0a` at rest. For writing, byte 0 selects the function:

| Function | Purpose | Parameters |
|---|---|---|
| `01` | distance on the left | bytes 1-2: tenths of NM; the tenth is shown below 200 NM |
| `02` | text on the right (identifier) | bytes 1-4: 4 ASCII characters |
| `03` | light 1, 2 or 3 | byte 7: 1 to 3, 0 = off |
| `04` | WPT or NM | byte 5: 1 = WPT, 2 = NM, 0 = off |
| `05` | HLD, KT, MIN or ID | byte 6: 1 to 4, 0 = off |
| `06` | free text | byte 1: column 1 to 9; bytes 2-5: 4 characters |
| `07` | clears the screen | |
| `08` | backlight | byte 1: 0 = photocell, 1 to 255 = fixed value |
| `09` / `0a` | off / on (segment test) | |

Pad texts with spaces: a `00` byte lights stray segments.

## EFDE gauge bus (FDBUS) { #bus-de-jauges-efde-fdbus }

Structure provided by EFDE, sequence verified with a webcam. 8-byte frames, byte 0 = function; the modules sit at addresses 195 to 254. No position command is taken into account without the full initialization:

1. `00 00 00 …`: the card scans the bus. Replies: `03 adr` (empty address), `01 adr type` (module found), `ff` (end).
2. For each module number *i*: `07 adr 00` then `ff adr i`. The module sends back its parameters, one per frame `[function 150 to 187, i, value]` (Mini, Maxi, offset, range…).
3. `fe 00 00`: the card replies `fe`, the initialization is complete.

After that, `03 adr pos` sets the needle of output 1 (0 to 255, limited by the module's Mini and Maxi); the first command after the initialization is ignored, so Pepit sends it twice. `07 adr 00` brings the X27 motor back to its end stop. Functions 50 to 88 write the module's EEPROM: Pepit only sends function 50 (address change, `32 adr new`), and only on request.

## IOCP (Wi-Fi cards) { #iocp-cartes-wifi }

Text over TCP, port 8092, one line per message, fields separated by `:`:

| Direction | Message | Purpose |
|---|---|---|
| card → Pepit | `Arn.Inicio:201:202:` | variables wanted |
| Pepit → card | `Arn.Resp:201=3961:202=4129:` | values, on announcement then on every change |
| Pepit → card, card → Pepit | `Arn.Vivo:` | the link is alive |
| card → Pepit | `Arn.Resp:5=1:` | an input of the card |

## Pepit screen card { #carte-ecran-pepit }

Port 8094 (one per card). The card first looks for Pepit: it broadcasts `PEPIT-ECRAN? 8094` over UDP on the local network, and Pepit answers `PEPIT-ECRAN! 8094`. It then connects over TCP to the same port, at the address that answered, and introduces itself with one line of text; Pepit answers with images. Also described at the top of `pepit/hw/ecran_reseau.py` and `arduino/pepit_ecran/pepit_ecran.ino`.

| Direction | Message | Role |
|---|---|---|
| card → Pepit | `PEPIT-ECRAN version=1 ecran=st7687s largeur=128 hauteur=128 rond=1` | introduction (screen, width, height, round), ended by a line feed |
| Pepit → card | type 1 header, then pixels | one area of the image, little-endian RGB565, row by row |
| Pepit → card | type 2 header, no data | end of the image, its number in `x`; with no area before it, a simple sign of life |
| card → Pepit | `OK 12` | image 12 displayed |

The header is 17 bytes, little-endian: `PEPI`, type (1 byte), `x`, `y`, width, height (2 bytes each), data size (4 bytes). The first image is complete; the next ones only contain the areas that changed. Pepit waits for the `OK` before sending the next image: a slow card skips images without falling behind. A message is sent at least every 2 seconds; with no answer within 6 seconds, Pepit drops the connection and the card reconnects.

Over the USB cable, at 115200 baud, the card receives its settings (text fields in UTF-8 hexadecimal):

| Direction | Line | Role |
|---|---|---|
| Pepit → card | `?` | introduce yourself |
| card → Pepit | `PEPIT-ECRAN version=1 … programme=1 wifi=ok ip=192.168.1.39 pepit=1 port=8094 nom=… ssid=… hote=…` | introduction and status; `wifi`: `sans` (none), `essai` (trying), `absent` (not found), `refuse` (rejected), `ok` |
| Pepit → card | `R ssid=… cle=… nom=… port=8094 hote=…` | store these settings; without `cle`, the password is unchanged |
| card → Pepit | `REGLE` or `ERREUR` | settings stored (the card restarts), or refused |

## X-Plane { #x-plane }

- **UDP**, port 49000: `RREF` (subscription, values sent back as floats), `DREF` (write), `CMND` (command). At most 500 subscriptions per local port; a burst of more than about 1000 requests is partly lost.
- **Local web API**, port 8086 (X-Plane 12.1.1 and later): `GET /api/v2/datarefs?filter[name]=…` gives the identifier of a dataref, and the `/api/v2` WebSocket pushes its values (`dataref_subscribe_values`). It is the only way to read a whole text dataref published by a plugin: UDP only returns its first byte.

## Thrustmaster throttles (evdev) { #manettes-thrustmaster-evdev }

The kernel decodes these joysticks: Pepit reads the axis events from `/dev/input/eventN`, found from the card's hidraw node through sysfs. Nothing is written to the device.
