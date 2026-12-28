# The Cards page { #la-page-cartes }

```sh
pepit-cartes
```

The Cards page, the test bench, shows the cards **as they are**, with no logic and no simulator. It is the tool for checking wiring, finding the number of an input or an output, and diagnosing a part.

The page bar holds **“Follow the card in use”**, **“View assignments…”**, **“Assign a control…”** and **“Refresh”**.

<figure markdown>
![The Cards page: the OpenCockpits Master Card connected, the “New card: what now?” box, the inputs in groups, the analog inputs and the outputs](../assets/images/cartes.png)
<figcaption>The Cards page with an OpenCockpits Master Card: inputs on the left, everything else on the right.</figcaption>
</figure>

## The card list { #la-liste-des-cartes }

**Right-clicking** a card in the list offers what you can do with it: assign a control, view its assignments, flash it (an Arduino card running the generic firmware), rename it.

**A card seen for the first time** opens with a “New card: what now?” box: try it, link it to X-Plane with the wizard, check its assignments. “Got it” closes it for good.

On the left, one line per detected card, with its USB port and a status dot:

- **green**: connected;
- **blue**: driven by the cockpit (Simulator page), which writes to its outputs or displays;
- **light blue**: read by the cockpit, for a card that is never written to (throttles);
- **red**: in error (access denied, card lost, FDBUS bus not answering). Hover over it for the details.

A card named on the [Devices page](peripheriques.md#nommer-un-peripherique) appears under that name. The selected card is shown on the right. The list scrolls however many cards there are, and the selected card is remembered from one launch to the next. With “Follow the card in use”, the card whose control you just operated is selected automatically.

A card that is plugged in or unplugged appears or disappears on its own. “Refresh” searches again on demand, and re-queries the Arduinos that did not answer (a card that was still starting up when it was plugged in).

## Cards linked by the cockpit { #les-cartes-reliees-par-le-cockpit }

Below the USB cards, the **“Linked by the cockpit”** section shows the other cards of the loaded profile: those the cockpit (Simulator page) links itself, through a serial port (the weather radar), over IOCP by Wi-Fi or by cable (the Arduino and ESP displays), a tablet (the annunciator panel) or a PC screen. The page cannot test them input by input like a USB card; its view shows:

- its **state** (linked, waiting, not found) and the matching status dot;
- its **link** and what the cockpit knows about it: the port, the card's introduction line (“PEPIT RADAR 1.0”), the frames sent and lost, the IOCP variables it asks for, the tablet's address;
- the profile **instruments** that use it;
- **“Send it everything again (test)”**: the radar image, the values of a display, sent again in one go, to check that it keeps up.

The list changes with the loaded profile.

## The card view { #la-vue-dune-carte }

- **Inputs**: a grid of all the inputs. A cell lights up when the input leaves its rest state (recorded at startup, whatever the card's polarity), and the number of the last input operated is shown in large type.
- **Axes**: the analog axes, live.
- **Outputs**. Writing to them is locked until the “Allow writing (outputs and displays)” box is ticked.

Inputs are on the left, everything else on the right; when space runs short (wizard open, small screen), the two columns stack one above the other. **“Technical details”**, under the card's name, gives its path, its port and its VID:PID.

Depending on the card, the view also offers:

| Card | What the view offers |
|---|---|
| MCP | one field per display, one button per light |
| CDU | all the keys, one button per light |
| Airbus radio | one field per display (“118.700”), one button per light |
| DME | the distance, the right-hand text, the lights, the backlight, power on |
| FDBUS | one column per gauge, with calibration (below) |
| Thrustmaster throttles | all the buttons and switches (in their position as soon as the view opens), the axes from 0 to 1 |

!!! note "Card driven by the cockpit"
    The test bench and the cockpit share the same card. When the cockpit drives it, a yellow banner says so: whatever you write from the test bench is overwritten by the cockpit's outputs. Inputs are displayed as usual. A card that the cockpit only reads carries a light blue banner.

## Assigning a control, without YAML { #assigner-une-commande-sans-yaml }

“Assign a control…” (in the page bar) links a control of the displayed card to X-Plane. The assignment is written to the loaded profile, the one shown in the bar at the top of the window; the wizard reminds you of it in step 1, in an orange box when that profile is not the one for the aircraft loaded in X-Plane. Three steps, numbered at the top of the window (**Actuate · Choose · Check**); “Back” and “Next” at the bottom right:

1. **Operate the control.** Pepit recognizes the input and its type: a switch stays flipped, a push button springs back on its own, an encoder is turned a few detents to the right, a selector is turned through its positions one by one. For a switch, say which position it is in now (ON or OFF): that sets its direction. A switch flipped and quickly flipped back looks like a push button press: if Pepit gets it wrong, correct it with “It is: a switch / a push button”. The difference matters: a push button sends its command on every press and nothing on release, a switch sends the command for each position. Pepit also warns you about an input already used by the profile.
2. **Choose what it does.** A keyword search (“landing light”, “transponder”) through the functions of the [dictionary](../configuration/dictionnaire.md) first, then through the commands and datarefs of the loaded aircraft, read from X-Plane. For a dataref, its current value is shown. Depending on the type: the command for the OFF position (offered by default), the ON and OFF values, the name and value of each position of a selector, the minimum, maximum and step of an encoder. An encoder can also send **one command per detent**: choose a command (`…_up`), and the wizard finds the one for the other direction (`…_down`, `RheostatUp09` → `RheostatDn09`). **“Changes per detent”**: 1 for the OpenCockpits MCP, 4 for a KY-040 module (offered by default on a Pepit Nano).
3. **Check and save.** Under the command's name, **“What will be written”** shows the change to `assignations.yaml` line by line, before writing it: in green what is added, in red the old assignment that the new one replaces. “Try” sends it to X-Plane. **“Save”**, at the bottom right, writes it to the aircraft folder (and the card to `config/materiel.yaml` if it is not there yet), then reloads the profile: the control works straight away. **“Assign another control”** then goes back to step 1.

<figure markdown>
![Step 1: the flipped switch is recognized (input 3), with its position](../assets/images/assistant-1-actionner.png)
<figcaption>Step 1: you flip a switch on the card; Pepit recognizes the input and its type, and asks for its position.</figcaption>
</figure>

<figure markdown>
![Step 2: the command clicked in the 3D cockpit appears at the top](../assets/images/assistant-2-clic-cockpit.png)
<figcaption>Step 2: a click on FUEL PUMP in the C172's 3D cockpit, and the command appears at the top of “What moved”, with its ON / OFF pair.</figcaption>
</figure>

<figure markdown>
![Step 3: “What will be written” shows the addition to assignations.yaml, line by line](../assets/images/assistant-3-enregistrer.png)
<figcaption>Step 3: what will be written is shown beforehand; “Try” sends it to X-Plane, “Save” writes it and the control works straight away.</figcaption>
</figure>

**Where each result comes from.** Each line gives the name (in a monospaced font), the description, and on the right its origin and kind (“X-Plane · command”). Three checkboxes filter the list (the choice is remembered):

| Label | Origin |
|---|---|
| Pepit | a function from the dictionary: its wiring has already been checked |
| aircraft | a command or dataref of the loaded aircraft (`thranda/…`, `laminar/…`, `FJCC/…`) |
| X-Plane | a generic command or dataref (`sim/…`): often has no effect on an aircraft with its own logic, such as the 146 |

Within each kind (function, command, dataref), the aircraft's entries come before X-Plane's. Below the list, the number of results: above 60, refine the search.

**A full name pasted** into the search (`thranda/electrical/StarterSel`, or `…/AnnLtA[5]`) puts it at the top. If it does not suit the cockpit control (a read-only dataref for a selector, for example), the line says so.

An input serves only one control:

- if it was already assigned by the wizard, it is flagged in step 1, with what it does (“com1_standy_flip → sim/radios/com1_standy_flip”) and a **“Delete this assignment”** button; if you carry on, the new assignment replaces the old one;
- if it is used in a hand-written profile file, the wizard says so and stops: that file is the one to edit.

**The command clicked in the 3D cockpit.** In step 2, just click the button you want **with the mouse** in the X-Plane cockpit: the command it triggers appears at the top, in the **“What moved”** box (“★ clicked in the cockpit · sim/autopilot/heading_up”), and it is selected. Nothing to type. To do this, Pepit subscribes to X-Plane's commands, read-only: it learns that a command has just been triggered, without ever triggering one itself. It needs X-Plane 12.1.4 or later. View movements (`sim/general/…`, `sim/view/…`) are left out. Commands the aircraft triggers by itself are left out too: those that fire in the first second and a half, before any click, and those that come back more than 20 times per second (the 146 fires `sim/autopilot/pitch_sync` this way on every frame). If you click several buttons, they stack up, the latest at the top, and a click in the list selects another one.

**Several commands on the same input.** One switch for both landing lights, or both wipers: choose the first command (the left landing light, for example by clicking it in the 3D cockpit), then **“Add another command”**; it is kept (with its ON / OFF pair, or both directions of an encoder) and you choose the next one (the right landing light). They are sent in order. Step 3 shows the list (`commande_on: [… landing_01_light_on, … landing_02_light_on]`), and “Try” sends them all. “Remove the added commands” goes back to a single one. This only works with commands sent as they are: not with a toggle tracked by a state dataref, a dictionary function or a written value.

**Card with modes** (radio, autopilot…: see [modes](../configuration/types.md#modes-dune-carte-modes)). Step 2 asks **“In mode:”**, offering the mode the unit is currently in: put the unit in the mode you want, then assign. The assignment then only applies in that mode (`mode: pilote`), and only replaces the one for the same mode. An input taken in another mode stays available; the wizard flags one that is already taken in the chosen mode.

**Values that move.** Some aircraft buttons have no command, only a dataref (FUEL PUMP on the C172, ENGINES START on the 146): clicking them in the 3D cockpit then triggers nothing Pepit can see. Type one or two words of the button's name, in English (“fuel pump”, “start”), then operate it **with the mouse** in the X-Plane 3D cockpit: Pepit monitors the datarefs of the search by itself, and those that move are shown in the **“What moved”** box, pinned above the results, the most recent at the top. They are marked “★ moved (0 → 1)”, or “moved, back to 0” for a spring-loaded button; a click selects one. No button to press: monitoring follows the search, and what has already moved stays displayed when you change it. During the first second and a half, whatever moves by itself (temperature, fuel…) is left out. A read-only dataref shows up there too (it helps to understand what the button does), marked “read-only”. Only the datarefs of the search are monitored, 60 at most (the aircraft's first), never the whole aircraft: reading an aircraft's values in bulk can crash it. Above 60, the status line says so: refine the search. A selected item stays selected when the list updates.

**If X-Plane does not respond** when the wizard opens (X-Plane not running, aircraft still loading), an orange box says so: only Pepit's functions are offered, and clicks in the 3D cockpit are not seen. The wizard retries on its own every 5 seconds; everything comes back as soon as X-Plane responds.

**Values taken from the 3D cockpit.** For a switch or push button that writes a dataref, and for each position of a selector, Pepit offers the values seen while monitoring rather than 0 and 1. Aircraft datarefs are not always 0 and 1: `thranda/electrical/StarterSw` is 1 at rest and 2 when operated. For a selector, values are taken in the order the 3D cockpit went through them: turn the 3D cockpit selector the same way as the one in your cockpit, in order. The **“Capture”** button on each line checks a value: put the 3D cockpit control in that position, click, and Pepit reads the dataref's current value (a single read).

For a switch linked to a command, Pepit offers the pair of ON and OFF commands that X-Plane or the aircraft provides (`…_on` / `…_off`, `…_set` / `…_release`…, or `SwitchUp49` / `SwitchDn49` on the Thranda 146). A toggle (`…_toggle`) is only used when there is no pair, and then with a state dataref: it is only sent if the aircraft is not already in the switch's position. Without that, flipping the switch there and back would toggle only once.

For a push button, **“Repeat while the button is held”** (ticked by default for a trim) resends the command after 0.4 s of pressing, ten times per second, then faster and faster: twice as fast after one second, five times as fast after 2.5 s (`repeter: 0.1`; `acceleration: false` to keep the same rate). The “Try” button then stays pressed while held, like the real button.

A push button can also **write a value while it is pressed** when the aircraft has no command for that button, only a dataref. This is the case of ENGINES START on the 146: `thranda/electrical/StartEngineSw` is 2 while pressed and 1 once released. Monitoring fills in these two values. “Try” stays pressed while held.

In the search results, the description comes first: “Rudder right” deflects the rudder, “Yaw trim right” is the trim.

On the right of the window, the assistant panel (collapsed by default) will follow the same setting as in the Pepit window: it is coming in a future version, and the ⋯ menu → “Assistant” removes it.

`assignations.yaml` remains an ordinary file, which you can open to go further; its comments are not kept when the wizard adds a command to it.

## A card's assignments { #les-assignations-dune-carte }

**“View assignments…”** lists what each input of the displayed card does in the loaded profile: the inputs (with the pin name on an Arduino), the control, its type, what it does in X-Plane (commands, datarefs, functions) and the file it comes from. Clicking a row outlines its inputs in blue on the card. For each input, the table gives its kind in plain words (push button, switch, encoder…), what it does in X-Plane (one command per line), its name and its file. To **change** an assignment, redo it with “Assign a control…” (it replaces the old one), or edit its file: **Open the file**, or double-click the row. The rows from `assignations.yaml` come from the wizard: **Delete the assignment** removes it, the input no longer does anything and becomes free again. The others are written by hand, in their file.

<figure markdown>
![The card's assignments: input, kind, what it does in X-Plane, name, file](../assets/images/assistant-assignations.png)
<figcaption>“View assignments…”: the assigned control (input 3) next to two controls written by hand in eclairage.yaml.</figcaption>
</figure>

## FDBUS bus gauges { #les-jauges-du-bus-fdbus }

The bus is initialized automatically when it is plugged in. The view then shows one column per gauge found:

- the **dial value** in its unit, a field to move the needle there and one button per mark;
- **calibration**, mark by mark: you bring the needle onto a dial mark with the slider, enter the value you read, and save. A mark that breaks the direction of the curve shows in red;
- the **name and unit** of the gauge connected to the output: nothing is hard-coded, another gauge is set up the same way;
- the module's settings, its reset and the **address change** (configuration jumper fitted; it is the only EEPROM write Pepit ever does).

The name, unit and calibration are stored in `config/fdbus.yaml`, never in the modules.

Opening the page while the cockpit is running does not restart the bus initialization, and the needles held by the cockpit are not sent back to rest.

## Development mode { #mode-developpement }

```sh
pepit-cartes --dev
```

Pepit restarts itself as soon as a Python file of the project is saved.
