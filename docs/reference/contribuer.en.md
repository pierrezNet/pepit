# Contributing { #contribuer }

## Getting in touch { #echanger }

- **Questions, builds, ideas**: on the [Pepit forum](https://avrobb.org/forum/15-pepit) (in French). It is the right place to show your cockpit or ask how to connect a card.
- **Reproducible bugs**: a [GitHub issue](https://github.com/pierrezNet/pepit/issues), with the card, the aircraft, what you expected and what happened (and, if possible, the output of `bin/pepit list`).

## Tests { #tests }

```sh
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -t .
```

The tests need neither the cards nor X-Plane: they replay real captures (`tests/data/`) and simulate the simulator. Windows are built off-screen (`offscreen`), with Qt settings in a throwaway folder: a test never touches the settings of your Pepit.

**Never real hardware or a real X-Plane in a test or a screenshot.** Opening the serial port of an Arduino restarts it; an engine that believes it is connected to X-Plane writes the cockpit position to it. `tests/test_largeurs.sans_materiel()` replaces everything that opens a port (serial, Nano, IOCP, tablet server), the Nano prober, and everything that talks to X-Plane (UDP, web API, radar): reuse it for any window that loads a real profile.

## Project structure { #structure-du-projet }

```
arduino/        programs for the Arduino / ESP cards (Wi-Fi credentials in secrets.h, not published)
bin/            launchers: pepit (command line), pepit-app (last page shown), pepit-simulateur,
                pepit-cartes, pepit-peripheriques; pepit-installer (hardware permissions, once, sudo)
config/         configuration: hardware, dictionary, one folder per aircraft
docs/           this site (MkDocs Material)
pepit/app/      the application: a single instance, four pages, top bar icon
pepit/hw/       access to the cards and protocols (hidraw, evdev, IOCP server…), hub,
                USB devices and permissions
pepit/diag/     noise, wizards to test the inputs and outputs
pepit/logic/    configuration, function dictionary, command types, engine
pepit/langues/  interface language: tr(), translations (en.po), glossary, extractor
pepit/serveur_mcp.py   MCP server ("pepit mcp"); its tools are in logic/outils.py
pepit/sim/      X-Plane link (UDP and web API), starting X-Plane
pepit/gui/      window shell, theme (tokens, style sheet), building blocks, gallery,
                assignment wizard, Cards (test bench), Devices and Profile pages
pepit/panel/    Simulator page (the cockpit, screens, previews and test patterns)
tests/          unit tests and real captures
udev/           card access rule, permission wizard and its polkit rule
```

## The architecture rule { #la-regle-darchitecture }

**The display only displays.** Protocols and calculations live in `pepit/hw/`, logic and the link to the simulator in `pepit/logic/` and the YAML. Windows (`gui/`, `panel/`) only display and call these functions. The Arduino cards follow the same rule: they draw what they are sent, the data stays in the YAML.

If a window needs a calculation, it first moves down into `hw/` or `logic/`, with a test.

## The interface: theme and building blocks { #linterface-theme-et-briques }

Colors, text sizes and spacing are **tokens** (`pepit/gui/jetons.py`), in two themes, dark and light. The style sheet (`pepit/gui/qss.py`) only refers to tokens (`@accent`, `@px_rayon`); a window never hard-codes a color, it sets a role (`setProperty("role", "principal")`, `"secondaire"`, `"alerte"`…) that the style sheet dresses. What cannot be done in the style sheet is drawn with the tokens of the current theme (`theme.couleur("accent")`): status dots, list rows, dials, before / after views of a file. These shared pieces are in `pepit/gui/briques.py`.

To see each component in its states, in dark and in light:

```sh
.venv/bin/python -m pepit.gui.galerie            # or: … galerie clair
```

The tests check the contrast of the tokens, and that the whole window fits in the reference screen, 1280 × 800, in French and in English (`tests/test_largeurs.py`).

### Screenshots { #captures-decran }

To see a change at a glance, or to redo the documentation images:

```sh
.venv/bin/python -m tests.captures                       # everything, in reports/captures/
.venv/bin/python -m tests.captures --langues en --themes clair --quoi assistant
.venv/bin/python -m tests.captures --reduire             # 256-color PNG, like the docs
.venv/bin/python -m tests.captures --doc                 # redoes the documentation images
```

In about ten seconds, with no hardware and no X-Plane, the script captures:

- **`fenetre`**: the four pages in the 1280 × 800 window, with the `bae146-jf` profile. Each page is taken with the wizard folded, then open with a sample answer;
- **`assistant`**: the three steps of the assignment wizard (push button on input 6, anti-collision beacon command).

The images are taken in French and in English, in dark and in light, and named `fenetre-en-clair-cartes-assistant.png`, `assistant-fr-sombre-2-choisir.png`, etc.

**`--doc`** redoes the documentation images in place, in `docs/assets/images/`: the window, the radar and CDU test patterns, the Cards, Devices and Profile pages, the assignment wizard step by step and the list of assignments. They are in French, in the dark theme and reduced. After an interface change, one command is enough, then `git diff --stat docs/assets/images` shows what changed.

The script writes nothing on your machine outside its output folder: throwaway Qt settings, throwaway profiles, ports and servers replaced as in the tests. It doesn't talk to an X-Plane running alongside either: no UDP packet goes out, the web API is neither read nor listened to (`tests/test_largeurs.sans_materiel()`, checked by a test). Without `--doc`, the images go to `reports/`, which git does not track. `--reduire` uses Pillow, the one in the venv or, failing that, the one of the system `python3`.

## Adding a screen or a gauge: its test pattern { #ajouter-un-ecran-ou-une-jauge-sa-mire }

Every instrument type that sends an image or values to the hardware (screen, gauge, display) has a **test pattern**: a known image or known values, sent by a checkbox in its view in the Simulator page, even without X-Plane. In the type's class (`pepit/logic/`):

- `ESSAI = N_("…")`: the checkbox label;
- `essai`: true while the test pattern is shown (a property if ticking the box must trigger something);
- `sans_essai`: the reason why the checkbox is greyed out, or `None`.

The view places the checkbox with `panel/outils.case_essai(ctrl)`. `tests/test_mires.py` fails if a new type of screen or gauge has no test pattern.

The view of a drawn screen or display always follows the same layout: the screen on the left, in `panel/outils.CadreApercu` (proportions kept, never taller than the visible page), its settings on the right, half and half, with `panel/outils.deux_colonnes`. `tests/test_cdu_essai.TestEcransEnDeuxColonnes` checks each view.

## The wizard pane { #le-volet-de-lassistant }

The right-hand panel shows what a **provider** gives it (`pepit/logic/assistant.py`, no Qt): messages, proposed changes to a file, suggestions. A proposal writes nothing without "Apply", and refuses to write if the file has changed in the meantime. A word in a message written `[[13|entree_13]]` is shown as a framed "13"; when clicked, the displayed page highlights it (`page.surligner("entree_13")`).

The real provider is `pepit/logic/claude.py`: it answers as a stream, from another thread, with the tools of `pepit/logic/outils.py` (those of the MCP server). `tests/test_claude.py` tries it against a fake service, without a key or network.

To see the panel with examples, whose proposals apply to throwaway copies (the profile is never modified):

```sh
PEPIT_ASSISTANT=factice bin/pepit-simulateur
```

## Adding a card { #ajouter-une-carte }

1. Capture its frames without sending it anything: `bin/pepit listen --port …`.
2. Write the decoding in `pepit/hw/` and replay it in a test on the capture.
3. Declare its type in `pepit/hw/cards.py` (USB name, inputs, outputs, what has been verified).
4. Write nothing to a card before you understand its protocol.

## Adding an aircraft { #ajouter-un-avion }

1. Copy a folder from `config/avions/`.
2. Note down the aircraft's own commands and datarefs (read only) and put them in its `fonctions.yaml`.
3. Refer to these functions in the instrument files.
4. Only add to the base dictionary (`config/dictionnaire/xplane.yaml`) connections that have been tried, with the date and the aircraft in `verifie`.

## Interface texts and their translations { #les-textes-de-linterface-et-leurs-traductions }

Texts are written **in French in the code** and translated when displayed
(`pepit/langues/`, gettext format, no Qt: the logic uses it too).

- `tr("Carte introuvable")` for a displayed text; with values:
  `tr("{nom} : port {port}").format(nom=…, port=…)`, never an f-string inside `tr()`;
- `trn("{n} carte", "{n} cartes", n).format(n=n)` for a singular and a plural;
- `N_("Clair")` for a module constant, translated where it is displayed
  (`langues.tr(variable)`): a `tr()` run when a module loads would stay in
  French, since the language is only chosen at startup.

These do not go through `tr()`: the log (`log.…`), YAML keys and identifiers, the
text sent to the cards or to X-Plane, avionics texts. A text that the code compares
stays in French; only its displayed copy is translated (see `Engine.etat_affiche`).

After adding or changing texts:

```sh
.venv/bin/python -m pepit.langues.extraire
```

updates `pepit/langues/en.po`. The tests fail as long as it is not up to date, a
text is not translated in it, or a translation loses a `{…}` field.

**Translating**: open the `.po` file with [Poedit](https://poedit.net/) or a text
editor and fill in the `msgstr` lines, following the glossary `pepit/langues/glossaire.md`
(Pepit's words and their translation, and the pieces to keep as they are).

**Adding a language**: add its code to `LANGUES` in `pepit/langues/__init__.py`
(`"de": "Deutsch"`), run the extractor, which creates `de.po`, then translate it. A text not
yet translated is shown in French. Qt's own buttons (Yes, Cancel…) use the
translation shipped with Qt.

## The documentation { #la-documentation }

The pages are in `docs/`, in Markdown. To view them locally:

```sh
.venv/bin/pip install -r requirements-docs.txt
.venv/bin/mkdocs serve
```

The site is published automatically by a GitHub action on every change to `docs/` on the `main` branch.

**In English**, a translated page sits next to the French one: `docs/x/page.en.md` for `docs/x/page.md` (mkdocs-static-i18n plugin). A page not yet translated is shown in French on the English site (`/en/`). To translate a page:

- keep the glossary terms (`pepit/langues/glossaire.md`) and the English interface texts (`pepit/langues/en.po`);
- leave in French what belongs to the file format: YAML keys and values, dictionary names, file names;
- give each heading the anchor of the French heading, so that links work in both languages: `## Declaring a card { #declarer-une-carte }`;
- link to `page.md`, never `page.en.md`: the site picks the right language by itself.

`tests/test_doc_en.py` checks the anchors and links. A changed French page needs the same change in its translation.

## Acknowledgements { #remerciements }

The Master Card input format and the output encoding were worked out by reading the code of [xpiocards](https://sourceforge.net/projects/xpiocards/) and [xpcockpit](https://github.com/retostockli/xpcockpit) (Reto Stöckli). Pepit is an independent rewrite: no code from these projects was copied. The DME and gauge bus protocols were provided by EFDE.

## License { #licence }

Pepit is free software, distributed under the **GNU General Public License, version 3 or any later version** (GPL-3.0-or-later), like xpcockpit, which inspired it.
