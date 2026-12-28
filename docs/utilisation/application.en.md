# The Pepit application { #lapplication-pepit }

Pepit is **a single application** that runs in the background, with four pages in a single window. In the Ubuntu menu there is a single icon, **"Pepit"**: it opens the last page shown, and a **right-click** on the icon offers Simulator, Cards and Devices.

From the command line, each launcher opens one page:

```sh
pepit-simulateur      # the cockpit, linked to X-Plane
pepit-cartes          # the card test bench
pepit-peripheriques   # USB devices, their access and their history
pepit-app             # the last page shown (this is the menu icon)
```

The four pages share **a single window**. If Pepit is already running, the launcher does not start a second program: it shows its page in the Pepit window, then exits.

| Page | What it shows | Details |
|---|---|---|
| **Simulator** | the cockpit: the logic of each instrument, the link with X-Plane, the "Start X-Plane" button | [The Simulator page](cockpit.md) |
| **Cards** | each card as it is: inputs, axes, outputs, gauges | [The Cards page](banc.md) |
| **Devices** | everything plugged in over USB, Pepit's access, the history, the "Allow" button | [The Devices page](peripheriques.md) |
| **Profile** | the files of the profile, to write in Pepit: mistakes underlined, names suggested | [The Profile page](profil.md) |

## The window { #la-fenetre }

```
┌───────┬──────────────────────────────────────────────────────────────┐
│ rail  │ top bar: profile · X-Plane · Cards          Reload  Start  ⋯ │
│       ├──────────────────────────────────────────────────┬───────────┤
│ Sim   │ page bar                                         │           │
│ Cards │ the page                                         │ assistant │
│ Dev.  │                                                  │           │
│ Prof. │                                                  │           │
│       ├──────────────────────────────────────────────────┴───────────┤
│       │ ▸ Log (3)                             ● connected ● driven … │
└───────┴──────────────────────────────────────────────────────────────┘
```

<figure markdown>
![The Pepit window: the rail on the left, the top bar with the bae146-jf profile, the Simulator page with the captain's panel, the assistant tab on the right, the log and the legend at the bottom](../assets/images/fenetre.png)
<figcaption>The BAe 146 Simulator page, with no hardware plugged in: the missing cards are red, the panel (a PC screen) is green.</figcaption>
</figure>

- **On the left, the rail**: Simulator, Cards, Devices, Profile. A click changes page; from the keyboard, **Ctrl+1** to **Ctrl+4**. Pepit reopens the last page shown.
- **The top bar**, the same on all four pages:
    - the loaded **profile**, with the aircraft it declares ("Profile bae146-jf (B461, B462, B463)"): a click opens the list of profiles, "Follow X-Plane aircraft" and "New profile…" (see [the Simulator page](cockpit.md#le-profil-selon-lavion-charge));
    - the state of **X-Plane** (waiting, connected) and of the **Cards** (connected out of declared, "9 / 11"); hover for details;
    - **"Reload profile"**, **"Start X-Plane"**;
    - the **⋯** menu: updates, theme, language, assistant, diagnostic report, "Quit Pepit".
- **The page bar**, just below, holds what belongs to the page ("Resync cockpit", "Assign a control…", "Columns"…).
- **The footer**: on the left, **"Log"**, the Pepit log, collapsed; its title counts the new messages, a click expands it. On the right, the legend of the status dots, the same everywhere:

| Dot | Meaning |
|---|---|
| green | connected, accessible |
| blue | driven by the cockpit (Pepit writes to its outputs) |
| light blue | read by the cockpit (nothing is written to it: throttles) |
| orange | waiting (Wi-Fi card not connected yet), partial access |
| red | error, not found, access denied |
| gray | unplugged |

- **On the right, the assistant**, collapsed into a vertical tab. It is coming in a future version: it will answer questions about the cockpit and suggest fixes to the profile, never written without "Apply". In the meantime, you can [connect your own AI](ia.md) to Pepit. To remove the panel completely: ⋯ menu → untick **"Assistant"**; the window stays complete without it.

A banner at the top of the window announces a new version (blue) or an error (red, with "Details…" and, for a profile with an error, "Open" for the file at fault), whatever the page.

The reference screen is 1280 × 800: at this size nothing is cut off, in French as in English, with the assistant open or collapsed. On a narrow screen, the Cards page stacks its two columns one above the other.

## Closing is not quitting { #fermer-ce-nest-pas-quitter }

Pepit also puts an icon in the top bar of the screen. The window's close button only hides it: the cockpit keeps running, linked to the cards and to X-Plane. A click on the icon reopens the window; its menu lists the four pages, starts X-Plane, and repeats the ⋯ menu. **"Quit Pepit"** (⋯ menu or icon menu) stops everything.

Without an icon bar (some desktops), closing the window stops Pepit.

## Light or dark { #clair-ou-sombre }

⋯ menu → **"Theme"**:

- **Same as system** (default): Pepit takes the desktop colors, a dark background if the desktop is in dark mode, light otherwise;
- **Light** or **Dark**: the same look on every computer, whatever the desktop.

The change applies immediately, without restarting Pepit.

## French or English { #francais-ou-anglais }

⋯ menu → **"Language"**:

- **Same as system** (default): Pepit is in French if the desktop is in French, in English for any other language;
- **Français** or **English**: the chosen language, whatever the desktop.

Pepit offers to restart to apply the change. The command line (`bin/pepit`) follows the same setting.

What stays in French in every language:

- **the profiles**: YAML file names and keys (`fonction:`, `entrees:`…), and the function dictionary. This is the file format, the same for everyone; the labels you write in your profiles are shown as they are;
- **the technical log** (`pepit.log`) and the diagnostic report, read by the maintainer.

## Shared cards { #les-cartes-partagees }

Each card is opened only once, for all pages: you can look at the test bench while the cockpit is running, without one disturbing the other. On the Cards page, a card driven by the cockpit has a blue dot and a banner says so; a card it only reads (throttles) has a light blue dot.

## Starting without a window { #demarrer-sans-fenetre }

```sh
pepit-simulateur --fond
```

Pepit then starts with only its icon in the top bar of the screen: the cockpit runs, the pages open on demand. To have it start with your session, create the file `~/.config/autostart/pepit.desktop` (replacing `vous` with your user name; from a git clone, use the path of `bin/pepit-simulateur`):

```ini
[Desktop Entry]
Type=Application
Name=Pepit
Exec=/home/vous/.local/bin/pepit-simulateur --fond
X-GNOME-Autostart-enabled=true
```

## Development mode { #mode-developpement }

```sh
pepit-simulateur --dev config/avions/bae146-jf
```

Pepit restarts by itself each time a Python file of the project changes; first save what you are writing on the Profile page. If it crashes, it is restarted at the next fix.

This mode is only for changing Pepit itself. A YAML file of the profile is reloaded as soon as it changes, with or without `--dev`, and without restarting Pepit.

!!! note "Old launchers"
    `pepit-banc` and `pepit-cockpit` still exist: they open the Cards page and the Simulator page.
