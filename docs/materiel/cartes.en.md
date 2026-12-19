# USB cards { #cartes-usb }

| Card | USB name | Inputs | Outputs |
|---|---|---|---|
| EFDE IO32 | `USB32I04AD` | ✅ 32 inputs, 4 axes | ✅ 32 outputs (tested on a single one) |
| OpenCockpits MCP (737 autopilot) | `IOCard-MCP` | ✅ buttons, switches, 6 encoders | ✅ 6 displays, 15 lights, decimal point |
| OpenCockpits Airbus radio | `IOCard-RadioAirb` | ✅ 8 push buttons, ON/OFF, dual rotary | ✅ 2 six-digit displays, decimal points, 8 lights |
| OpenCockpits 737 CDU | `USBFMC V1.0` | ✅ 70 keys | ✅ 5 lights (OFST, MSG, EXEC, DSPY, FAIL) |
| EFDE DME (Collins IND-42 replica) | `DME USB` | ✅ SEL and PWR buttons | ✅ distance, text, 9 lights, backlight |
| EFDE FDBUS (gauge bus) | `FDBUS` | — | ✅ X27 motor and 12 V analog modules |
| Thrustmaster TCA Q-Eng 1&2 | `TCA Q-Eng 1&2` | ✅ 2 throttle levers (axes) | — |
| Any other joystick or USB button box (Thrustmaster MFD Cougar…) | `JOYSTICK` + `usb: VID:PID` (recognized automatically) | ✅ buttons, axes | — |
| OpenCockpits USB Expansion + Master Card | `IOCardUSB` | ✅ 72 inputs | ⚠️ encoding known, not tested |
| Wi-Fi cards written for SIOC | `IOCP` | ✅ encoders, push buttons | ✅ see [Arduino and ESP cards](cartes-wifi.md) |
| Arduino Nano or Wemos D1 mini running the generic Pepit program | `PEPIT-GENERIQUE` (recognized automatically; the old name `PEPIT-NANO` is still accepted) | ✅ 17 pins: switches, push buttons, encoders | ✅ 16 × 2 LCD screen (I2C module, or wired directly), 12864 graphic screen, LEDs (one per [mode](../configuration/types.md#modes-dune-carte-modes)); see [Pepit Nano](cartes-wifi.md#arduino-nano-sans-programmer-le-programme-generique-pepit) |
| Arduino without Wi-Fi (Nano, Uno, Mega), IOCP through the USB cable | `IOCP-USB` | ✅ encoders, push buttons | ✅ see [Arduino and ESP cards](cartes-wifi.md#une-carte-iocp-par-le-cable-usb) |

An OpenCockpits or EFDE card whose model is unknown is still detected. It is opened **listening only**: nothing is sent to it, and `pepit listen` shows its frames.

## Specifics { #particularites }

**EFDE IO32.** An operated input reads 1 (on the OpenCockpits Master Card it is the opposite: 1 at rest). Inputs are numbered as in SIOC (9 × group + bit).

**OpenCockpits MCP.** The full state of the 64 inputs arrives about every 40 ms. Each encoder uses two inputs, in Gray code. The displays go dark if no program reads the card any more.

**OpenCockpits CDU.** The card stays silent until something is written to it; Pepit wakes it up when it opens it. Each key press sends the key number (nothing on release). Its screen is a separate computer screen: see [the physical CDU screen](../utilisation/cockpit.md#lecran-physique-du-cdu).

**Airbus radio.** Same wake-up and same inputs as the MCP; displays and lights are sent in two kinds of frames.

**EFDE DME.** Sends data without initialization, even when switched off. Protocol provided by EFDE and verified.

**FDBUS gauge bus.** A USB card and modules on an RS485 bus (addresses 195 to 254): X27 stepper motor (IVSI…), 12 V analog module (flaps…).

- **Two modules shipped with the same address** answer over each other: only one shows up, unreadable. Renumber one of them on the test bench (configuration jumper in place), then cut the bus power.
- **Without the bus 5 V supply**, the X27 module reports type 0.
- **Calibration** is done on the [test bench](../utilisation/banc.md#les-jauges-du-bus-fdbus) and stays on the PC.

**Thrustmaster TCA Q-Eng 1&2.** Read through the Linux joystick interface (evdev), with no udev rule, and never written to. Left lever = axis 0, right lever = axis 1; 0 = full throttle (all the way forward), 1 = full reverse; the reverse detent falls around 0.72. Flap lever = axis 2, five detents at 0, 0.257, 0.493, 0.744 and 1 ([`lever_axis`](../configuration/types.md#leviers-a-crans-lever_axis) type). See the [`throttle_axis`](../configuration/types.md#manettes-des-gaz-throttle_axis) type to spread two throttle levers over four engines.

**USB game controller (`JOYSTICK`).** Any joystick Pepit does not know by name (a pair of Thrustmaster MFDs, a button box, rudder pedals) shows up in the Cards page under its real name, followed by "(USB game controller)". Its buttons are assigned like the inputs of any card ("Assign a control…"); they are numbered from 0, in the order the kernel declares them. Like the TCA, it is read through evdev, with no udev rule, and never written to. The assignment wizard adds it to the aircraft profile under its name, recognized by its USB chip and its socket:

```yaml
cards:
  thrustmaster_f16_mfd_2:
    product: JOYSTICK
    usb: 044f:b352          # Thrustmaster F16 MFD 2
    usb_port: "1-3.2"
```

The USB chip (`usb:`) tells two different controllers apart (the two MFDs don't have the same one); the socket (`usb_port:`) tells two identical controllers apart.

!!! warning "A controller read by both Pepit and X-Plane"
    Pepit does not take the controller away from X-Plane. If X-Plane runs **on the same computer**, it sees the buttons too: assign each button to only one of the two (in X-Plane's joystick settings, leave the buttons Pepit handles with no function), otherwise one press would do two things. If X-Plane runs **on another computer**, it does not see the controller: Pepit connects it, over the network.

## USB power { #alimentation-usb }

Some cards draw a lot of current (the Saitek B.I.P. needs 450 mA). Behind a hub that doesn't supply enough, the card answers on USB but its lights or motors stay off. If in doubt, plug it straight into the PC.

## Not supported { #non-pris-en-charge }

**Saitek Pro Flight B.I.P.** (panel of 24 lights). The card is recognized and accepts the commands of its known open-source driver (checked on the USB bus), but its lights don't react. The udev rule gives access to it, in case someone picks it up later.
