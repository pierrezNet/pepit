# Installation { #installation }

Pepit runs on Linux. It is tested on **Ubuntu** with **X-Plane 12**.

## Installing Pepit { #installer-pepit }

A single command installs the latest released version, with no git and no `sudo`. Read the script first: its header says everything it does.

```sh
sudo apt install python3-venv
wget https://github.com/pierrezNet/pepit/releases/latest/download/installer-pepit.sh
less installer-pepit.sh                 # read the script (press q to quit)
bash installer-pepit.sh
```

Pepit shows up in the Ubuntu menu, with a single "Pepit" icon (right-click: Simulator, Cards, Devices), and on the command line: `pepit-simulateur`, `pepit-cartes`, `pepit-peripheriques`, `pepit-app`, `pepit`. If these commands are not found right after installing, log out and log back in: Ubuntu only adds `~/.local/bin` to the command path when the session opens.

| Where | What |
|---|---|
| `~/Pepit` | **your settings**: aircraft profiles (`config/avions/`), `config/materiel.yaml`, card settings. Created on first start with the example profiles. An update never touches it. |
| `~/.local/share/pepit` | the program: one version per folder (`versions/`), the active version (`courante`), the Python environment (`venv`, with PySide6, PyYAML and esptool) |
| `~/.local/bin`, `~/.local/share/applications` | the commands and the menu entries |

## Updates { #les-mises-a-jour }

On first start, Pepit asks whether it may check, at most once a day, that a new version has been released. It is a single request to GitHub, which sends nothing about you or your cockpit. When a version comes out, a blue banner announces it at the top of the Pepit window, on every page ("Pepit 0.4.1 is available"). Its button, like "Update Pepit" in the ⋯ menu (top right of the window) or the one in the icon menu, shows what's new, installs the version, then restarts Pepit. The first time the new version starts, a "What's new" window recaps what has changed since yours. You can also check by hand ("Check for updates" in the same menu), or run `bash installer-pepit.sh` again.

**You answered "No" and never see the banner?** ⋯ menu → tick **"Look for new versions at startup"**: Pepit checks right away, then at every start (at most once a day). Unticking the same box stops the check.

The previous version is kept. To go back to it:

```sh
cd ~/.local/share/pepit && ls versions        # for example 0.1.0 and 0.2.0
ln -sfn versions/0.1.0 courante
```

## Access to the cards { #lacces-aux-cartes }

OpenCockpits and EFDE cards are HID devices that Linux reserves for `root`. A one-time install, with `sudo`, sets up access to the known cards and prepares the "Allow" button of the [Devices page](../utilisation/peripheriques.md), which then opens access to any other device without a password.

Read the script first, then run it:

```sh
less ~/.local/share/pepit/courante/bin/pepit-installer    # press q to quit
sudo ~/.local/share/pepit/courante/bin/pepit-installer
```

It installs:

| File | Role |
|---|---|
| `/etc/udev/rules.d/99-pepit.rules` | access to OpenCockpits and EFDE cards for the `plugdev` group |
| `/usr/local/libexec/pepit-autoriser` | the helper behind the "Allow" button, owned by `root`; Pepit never calls a writable copy |
| `/usr/share/polkit-1/actions/org.pepit.autoriser.policy` | the polkit rule: the helper runs without a password for the user sitting at the PC, never for a remote session |
| `/etc/udev/rules.d/70-pepit-autorises.rules` | the models allowed through the button, empty at first |

Unplug the cards and plug them back in. Check that you are in the `plugdev` group with the `id` command; if not, add yourself with `sudo usermod -aG plugdev $USER`, then log out and log back in.

The same script with `--desinstaller` removes the helper and the polkit rule.

Thrustmaster throttles and other joysticks need nothing: Pepit reads them through the Linux joystick interface, which the session user can already access.

## Flashing an Arduino from Pepit { #programmer-un-arduino-depuis-pepit }

The generic Pepit program is uploaded from Pepit itself ("Flash this card…", see the [tutorial](tutoriel-nano.md)), with nothing to compile: every Pepit version ships the program already compiled.

- **Arduino Nano**: you need the `avrdude` tool, once: `sudo apt install avrdude`.
- **Wemos D1 mini** (ESP8266) and [screen card](../materiel/cartes-wifi.md#un-petit-ecran-sans-programmer-la-carte-ecran-pepit) (ESP32): nothing to install, the tool (esptool) comes with Pepit.

The card must be accessible: "Allow" button of the [Devices page](../utilisation/peripheriques.md), or the `dialout` group (`sudo usermod -aG dialout $USER`, then log out and log back in).

PlatformIO is only useful for [Wi-Fi cards](../materiel/cartes-wifi.md) with a custom program, or to modify the generic program.

## Windows under GNOME Wayland { #les-fenetres-sous-gnome-wayland }

Pepit's windows remember their size. To also remember their position and their screen (for example the CDU screen), they go through XWayland, which needs these libraries:

```sh
sudo apt install libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1 libxcb-xkb1 libxkbcommon-x11-0
```

## Checking { #verifier }

```sh
pepit list
```

The command lists the cockpit cards plugged in, their type and their USB port. If a card is missing, open the Devices page (`pepit-peripheriques`): it shows each device plugged in and whether Pepit can access it.

## Uninstalling { #desinstaller }

```sh
rm -r ~/.local/share/pepit ~/.local/bin/pepit*  ~/.local/share/applications/pepit-*.desktop
```

Your settings (`~/Pepit`) stay; delete them by hand if you want. Access to the cards is removed with `pepit-installer --desinstaller` (before deleting the program).

## From git (for development) { #depuis-git-pour-developper }

To follow the code day by day or to contribute:

```sh
sudo apt install python3-venv git
git clone https://github.com/pierrezNet/pepit.git && cd pepit
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

The commands are then in `bin/` (`bin/pepit-cartes`, `sudo bin/pepit-installer`…), and the settings stay in the clone's `config/` folder. You update with `git pull`. The "Flash this card…" button compiles the generic program with PlatformIO if it is installed.

Releasing a version (maintainer): update `__version__` in `pepit/__init__.py` and add its section to `CHANGELOG.md`, then `git tag vX.Y.Z && git push origin vX.Y.Z`. GitHub Actions runs the tests, compiles the card programs and publishes the archive with `installer-pepit.sh`.
