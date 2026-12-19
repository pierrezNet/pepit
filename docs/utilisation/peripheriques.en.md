# The Devices page { #la-page-peripheriques }

```sh
pepit-peripheriques
```

The Devices page shows everything plugged in over USB or connected over Wi-Fi: where, since when, and whether Pepit can use it. It helps you understand why a card does not show up, and lets you open access to it with one click.

The page bar holds:

- two tabs side by side, **USB (n)** and **Wi-Fi (n)**, and a summary ("3 plugged in · live monitoring");
- **"Sim hardware only"**: only the simulation hardware (cockpit cards, joysticks, throttles); everything else (keyboard, mouse, webcam…) is hidden;
- **"Unplugged"**: also shows the devices already seen that are unplugged, greyed out;
- **"Columns: 8 / 11"**: a checkbox menu to show or hide columns. No data is lost: a hidden column is one click away. The choice is remembered, for each tab;
- **"Refresh"**: the list updates by itself every time something is plugged in; the button rebuilds it on demand.

<figure markdown>
![The Devices page: USB and Wi-Fi tabs, "Sim hardware only", "Unplugged", "Columns", and the list of devices](../assets/images/peripheriques.png)
<figcaption>The USB tab: a hub and a serial adapter, with their access and their history.</figcaption>
</figure>

## The USB tab { #longlet-usb }

One row per device already seen, plugged-in ones first (simulation hardware first):

| Column | Content |
|---|---|
| dot | **green** accessible, **orange** partial access, **red** access denied, **gray** plugged in with no useful node (hub, webcam), or unplugged (the row is then greyed out) |
| Device | manufacturer and product, as the device reports them |
| Access | "open", "allowed" (by the button below), or the **Allow** button |
| For Pepit | what Pepit does with it: "OpenCockpits MCP", "joystick (X-Plane, or Pepit: Cards page)", "USB hub"… |
| VID:PID, Port | USB identifiers and socket (`1-4.4`: socket 4 of the hub plugged into socket 4) |
| Speed, Current | USB speed and requested current: a power-hungry device behind an unpowered hub may misbehave (hidden by default) |
| Plugged in, First time, Last time | the history ("First time" hidden by default) |

The device's `/dev` files (`hidraw3 ✓`, `event23 ✓`, `ttyUSB0 ✗`) are shown when you hover over the Access column.

Access only covers the nodes Pepit uses: a Thrustmaster throttle is read through its joystick node (`event`), even if its `hidraw` node is closed. Any joystick, throttle or rudder pedals counts as simulation hardware, whatever its manufacturer.

Right-clicking an unplugged device offers **"Forget this device"**: it disappears from the history, and will come back if it is plugged in again.

The Pepit **log**, in the window footer, records every plug-in, unplug and access change.

## The Wi-Fi tab { #longlet-wi-fi }

One row per [Wi-Fi card](../materiel/cartes-wifi.md) that has already connected to the cockpit:

| Column | Content |
|---|---|
| dot | **green** connected and declared by the loaded profile, **orange** connected but the profile does not declare it, **gray** disconnected |
| Card, Serves (loaded profile) | the profile card(s) it serves (`ecran_vitesses`), recognized by the variables it asks for |
| IOCP variables | the variables the card asked for when it connected ("210 to 223") |
| IP address | given by your router: it can change from one day to the next |
| MAC address, Manufacturer | the card's stable identity, read from the PC's network table; `40:f5:20…` means Espressif (ESP8266, ESP32) ("Manufacturer" hidden by default) |
| Connected, First time, Last time | the history ("First time" hidden by default) |

An IOCP card reports neither a name nor a serial number: Pepit recognizes it by its MAC address. Wi-Fi cards connect to the IOCP server that the Simulator page opens for the cards declared by the profile: if the loaded profile declares none, no server is opened and the tab says so.

## Naming a device { #nommer-un-peripherique }

**Without doing anything**, a card that Pepit recognizes already has a meaningful name rather than that of its USB chip ("USB2.0-Serial"): the profile card that uses it ("radar"), or what the card said about itself when probed ("Wemos D1 mini (Pepit)"). This name is found again every time: it follows the card, whatever socket it is plugged into.

**To choose a name yourself**: double-click the name, or right-click then "Rename…": the chosen name (for example "Speed screen (LilyGo)" instead of "Silicon Labs CP2104 USB to UART Bridge Controller") is shown in bold, here and on the [Cards page](banc.md). The name reported by the device stays visible on hover; "Use the reported name again" clears the chosen name.

Chosen names are kept in `~/.config/pepit/noms.yaml`, by device identity: serial number, or socket for a card that has none (USB), MAC address (Wi-Fi). Without a serial number (CH340 chip, most Arduino clones), the name therefore belongs to the socket: the page shows it as "D1 mini (name of socket 1-14)", and another card of the same model plugged in there will get it too. The same card plugged in over USB and connected over Wi-Fi (a LilyGo, for example) has two identities: name it in both tabs.

## In the background { #en-fond }

Pepit follows plug-ins live, whether the page is open or not (through kernel events, with no special rights). When a cockpit card is plugged in:

- the Cards page updates;
- if Pepit has no access to it, a notification bubble in the top bar says so.

The history is kept in `~/.local/state/pepit/peripheriques.yaml`: first and last time, successive ports (or IP addresses), number of plug-ins. A card without a serial number (the case of OpenCockpits and EFDE cards) is recognized there by its socket: plugged in elsewhere, it counts as another card.

## Allowing a device { #autoriser-un-peripherique }

On Linux, many devices are only accessible to `root`. The **Allow** button opens access to a device model (its VID:PID) for the user sitting at the PC, with no password and no need to replug.

It needs a **one-time installation** (see [Installation](../demarrage/installation.md#lacces-aux-cartes)): until it is done, a yellow banner reminds you and the buttons are greyed out.

- The button only appears on rows where a useful node is closed, and only opens those nodes.
- For a device that is not simulation hardware, Pepit asks for confirmation: an allowed keyboard could be read by any program in your session.
- The result is written to the log, and the dot turns green.

Allowed models are stored in `/etc/udev/rules.d/70-pepit-autorises.rules`, one line per model and per node type. To remove one:

```sh
pkexec /usr/local/libexec/pepit-autoriser retirer VID PID     # e.g. retirer 10c4 ea60
```

The removal takes effect the next time the device is plugged in.
