# The Simulator page { #la-page-simulateur }

```sh
pepit-simulateur                                # the last profile used
pepit-simulateur config/avions/b738-laminar     # Laminar Boeing 737-800
pepit-simulateur config/avions/bae146-jf        # Just Flight BAe 146
pepit-simulateur config/avions/rj85-simule      # Avro RJ85, simulated logic, without X-Plane
```

The Simulator page is the cockpit: it opens the cards declared by the aircraft profile, runs the logic of each instrument, updates the displays, lights and needles, and talks to X-Plane. It keeps running even when hidden (see [The application](application.md)).

## The page { #la-page }

- **At the top**, the window bar (see [The application](application.md#la-fenetre)):
    - the aircraft **profile**. A click opens the list of folders in `config/avions/` (with the aircraft each one declares), sorted into three groups: **Aircraft (X-Plane)**, **Simulated aircraft (without X-Plane)** (a profile with no `sim` section, like the simulated RJ85, whose logic runs in Pepit alone) and **Examples** (`exemple-…`). Below, **"Follow X-Plane aircraft"** and **"New profile…"** (see below);
    - the state of **X-Plane** (with the loaded aircraft) and the number of connected **cards**; hover for card-by-card details;
    - **"Reload profile"** and **"Start X-Plane"**.
- **The page bar**: **"Resync cockpit"** (see below) and **"X-Plane settings ▾"**, to choose its executable or [the X-Plane address](#x-plane-sur-une-autre-machine).
- **On the left, the list of instruments**, sorted into three groups: Screens, Controls, Gauges and displays. The group is worked out from the instrument's controls, nothing to declare. Each row shows:
    - a **dot**, from the instrument's card: green if it is connected, orange if it is waiting (Wi-Fi card or tablet not connected yet), red if it is not found or in error;
    - the instrument's **name** (its `libelle`, without the detail in brackets);
    - below, what is wrong ("not found", "waiting") then the **hardware** ("Wi-Fi tablet", "OpenCockpits MCP"…).

    **Right-clicking** an instrument opens its file on [the Profile page](profil.md), or the profile folder.
- **On the right, the selected instrument**: its name, the state of its card in words, and **"Technical details"** (card, product, state) to expand. A card in error is explained in a red box ("Port 8093 already in use", and the reason). Below, one row per element: its name, what it does, and on the right its value as the logic sees it (displays, lights, throttles, gauges). **Screens** (CDU, radar, annunciator panel, panel) have two columns: the preview on the left, the settings on the right. The buttons that stand in for missing hardware are grouped under "Virtual controls".
- **At the bottom**, the logic log, in the window footer, collapsed: its title counts the new messages, a click expands it.

The selected instrument, the width of the list and whether the log is expanded are remembered from one session to the next.

The hardware is the reference: when X-Plane connects, Pepit sends it the position of every switch, selector, throttle and lever in the cockpit. **"Resync cockpit"** sends this again on demand, for example when X-Plane reloads the aircraft and resets its controls its own way.

A profile file changed, on [the Profile page](profil.md) or in another editor, is reloaded automatically: the profile reloads, and the log says so. **"Reload profile"** forces a reload (after fixing an error, for example). To develop Pepit itself, start it in development mode:

```sh
pepit-simulateur --dev config/avions/bae146-jf
```

It then restarts by itself every time a Python file changes, and comes back to the page that was shown. A changed YAML file only reloads the profile, without restarting Pepit: the page shown and the "Assign" wizard stay open. The files Pepit writes itself (assignments, screen settings) do not cause an extra reload.

!!! note "MCP displays"
    The OpenCockpits MCP displays only stay lit as long as a program is reading the card: that is the case as long as Pepit is running, even with the page closed.

## Test patterns { #les-mires-dessai }

Each screen and each gauge has a test checkbox in its view. When ticked, it sends a known image or known values to the hardware, **even without X-Plane**: enough to check wiring, fit a screen in its cutout or check a needle, before flying. When unticked, the instrument goes back to the X-Plane values.

| Instrument | The checkbox | What is sent to the hardware |
|---|---|---|
| Weather radar | "TEST pattern (green, yellow, red, magenta bands)" | the TEST mode pattern, like the real radar |
| GNS 430 page | "Test page (fixed values)" | fixed frequencies and distances |
| FDBUS gauges | "Sweep the calibration marks" | the needle moves from one mark to the next, back and forth |
| CDU, UFMC | "BAe 146 test page" | a page in the style of the 146 FMC: lines facing the keys, colors, two character sizes, inverse video |
| Annunciator panel | "Turn on all lights (for adjustment)" | all 76 lights on |
| Panel | "Test pattern: test values (screen alignment)" | fixed values on every dial |
| DME | "Show 188.8 and 8888 (nearly all segments)" | nearly all segments lit |
| IOCP cards (`iocp_sortie`) | "Send the profile's test values" | the values from `essai:` ([types](../configuration/types.md#cartes-iocp-iocp_sortie-iocp_page-iocp_entree)) |
| IOCP booklet (`iocp_page`) | "Send the first page of the booklet" | the first page |
| Nano LCD screen | "Fill the values with 8s (screen test pattern)" | 8s in place of every value |

<figure markdown>
![The weather radar view, "TEST pattern" ticked: the preview shows the green, yellow, red and magenta bands](../assets/images/simulateur-radar-essai.png)
<figcaption>The weather radar TEST pattern, replayed in the preview as the card draws it.</figcaption>
</figure>

The view's preview shows what is sent: the radar screen is replayed frame by frame, the way the card's program draws it; the gauge has its dial drawn, needle included (see `course` and `rotation` in the [types](../configuration/types.md#jauges-fdbus-jauge)). A missing card receives nothing.

Every new screen or gauge in Pepit comes with its test pattern: it is a project rule, checked by its tests.

## Starting X-Plane { #lancer-x-plane }

"Start X-Plane" (at the top of the window, and in the Pepit icon menu) starts X-Plane from its folder. Pepit looks for it in `~/X-Plane 12/`; otherwise, choose the executable with "X-Plane settings" → "X-Plane executable…". The button is greyed out as soon as X-Plane is running, even before it has finished loading. Quitting Pepit does not stop X-Plane.

## The profile follows the loaded aircraft { #le-profil-selon-lavion-charge }

A profile declares its aircraft in `sim.yaml` by its ICAO code:

```yaml
sim:
  type: xplane
  avion: [B461, B462, B463]   # or a single value: avion: B738
```

With **"Follow X-Plane aircraft"** ticked (profile menu, at the top of the window), when X-Plane loads an aircraft, Pepit takes the profile that declares it. It only reacts to a **change** of aircraft: a profile chosen by hand stays in place as long as the aircraft does not change. An aircraft that no profile declares is reported in the log, and the profile stays the same.

When the loaded aircraft is not the profile's, the X-Plane dot turns orange at the top of the window: "B462, not the profile's aircraft". It is the first thing to check if the cockpit does not respond.

**Creating the profile for an aircraft.** When the aircraft loaded in X-Plane has no profile, "New profile…" becomes **"Create the C172 profile…"** in the profile menu. It creates the folder `config/avions/c172` (the name can be changed), with a `sim.yaml` that declares the aircraft, and loads it. It starts empty: the cards are those of the shared `config/materiel.yaml`, and the [assignment wizard on the Cards page](banc.md#assigner-une-commande-sans-yaml) adds each assigned control to it. The wizard always writes to the loaded profile, and says so in its step 1, with a warning when it is not the profile of the aircraft loaded in X-Plane.

## X-Plane 12 { #x-plane-12 }

Once X-Plane is started and the aircraft loaded, the page shows "X-Plane: connected" as soon as the simulator answers, and reconnects by itself if it restarts. Nothing needs to be installed in X-Plane.

- **UDP (port 49000)**, open by default: reading values, writing, commands. X-Plane only serves 500 subscriptions per client and drops part of a large burst of requests: Pepit spreads its subscriptions over several local ports and resends the ones that get no answer.
- **Local web API (port 8086)**, X-Plane 12.1.1 and later, enabled by default: reading the text published by a plugin (the BAe 146 FMC screen), of which UDP only returns the first character.

On connection, the position of the physical switches (F/D, transponder…) is sent to the aircraft: the hardware is the reference.

### X-Plane starts "without networking" { #x-plane-demarre-sans-reseau }

If X-Plane reports at startup that UDP network connectivity failed to initialize ("Échec de l'initialisation de la connectivité réseau UDP" in the French version), another program was holding one of its ports (49000 to 49010): X-Plane then shuts down all its networking, and Pepit can no longer send it anything. Linux hands out these ports at random to any program (GNOME's `wsdd` service, for example). Pepit itself never keeps them. To stop Linux from giving them to anyone:

```
echo "net.ipv4.ip_local_reserved_ports = 49000-49010" | sudo tee /etc/sysctl.d/60-xplane.conf
sudo sysctl --system
```

Then restart X-Plane: it does not retry by itself. `ss -uanp | grep 49010` shows which program holds a port.

## X-Plane on another computer { #x-plane-sur-une-autre-machine }

Pepit and X-Plane can run on two computers connected over the network: X-Plane on the gaming PC (Windows or Linux), Pepit and the cards on another Linux PC or a Raspberry Pi. Nothing needs to be installed on the gaming PC.

**By default, Pepit finds X-Plane by itself.** Every running X-Plane announces itself on the network about once a second (its "beacon"). Pepit hears it, whether it runs on the same computer or another one, and connects to it. The page then shows "X-Plane: connected to PC-JEU (192.168.1.20)", and the "Start X-Plane" button becomes "X-Plane on PC-JEU (192.168.1.20)", greyed out: start it over there.

**To choose yourself**: **"X-Plane settings"** button → **"X-Plane address (another computer on the network)…"**:

- **Automatic** (recommended): the beacon, here or elsewhere; without a beacon, Pepit waits for X-Plane on this computer;
- **This computer**: always this one, even if another X-Plane announces itself on the network;
- **Another computer**: an address (`192.168.1.20`, or `192.168.1.20:49001` if the X-Plane port has been changed). The X-Planes heard on the network are listed below: a double-click fills in the address.

The setting belongs to the computer, not to the profile: it applies to all aircraft. A `adresse:` written in a profile's `sim.yaml` takes precedence over the beacon, except `127.0.0.1` (the value used in the examples).

!!! warning "The assignment wizard, remotely"
    The X-Plane web API (port 8086) only accepts connections from its own computer (checked with X-Plane 12.4.4; Laminar plans to open it to the network). Remotely, the assignment wizard on the Cards page therefore only offers the function dictionary, without the list of the aircraft's commands and datarefs, and plugin text (the BAe 146 FMC screen) is not read. Everything else goes through UDP and works: switches, encoders, lights, displays, gauges.

**If Pepit does not find X-Plane on the network:**

- both computers must be on the same local network (the beacon does not cross routers); preferably connect them **with Ethernet**;
- on Windows, the firewall must let X-Plane through: Windows asks on the first launch, answer "Allow access" for private networks;
- in the X-Plane network settings, incoming traffic must not be disabled;
- as a last resort, enter the gaming PC's address by hand (on Windows: `ipconfig` in a command prompt, "IPv4 Address" line).

## The physical CDU screen { #lecran-physique-du-cdu }

An OpenCockpits CDU can have its own screen behind the faceplate (for example a 1024 × 768 screen on a second graphics card). In the CDU view, "CDU physical screen":

- chooses the **video output** of this screen (`xrandr --listmonitors` gives their names);
- opens a window with no border and no cursor, covering that whole output, which shows the CDU screen read from X-Plane;
- sets the **margins** to fit the image into the faceplate cutout, with a **"Test pattern (frame and grid)"** to help. The "BAe 146 test page" (above) fills the screen without X-Plane.

<figure markdown>
![The CDU view, "BAe 146 test page" ticked: lines facing the keys, colors, small characters and inverse video; on the right, the video output, the margins and the test patterns](../assets/images/simulateur-cdu-essai.png)
<figcaption>The CDU test page, in the style of the 146 FMC, and the physical screen settings.</figcaption>
</figure>

The setting is kept in `config/ecrans.yaml`, and the window reopens by itself on the following launches.

!!! tip "No true full screen"
    On a second graphics card, a true full-screen window stayed frozen on its first image under GNOME. Pepit therefore places a borderless window over the whole output, which looks the same.
