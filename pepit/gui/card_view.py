"""Vue d'une carte : grille des entrées, axes, sorties, journal."""

import queue
import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QGridLayout, QGroupBox,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QProgressBar,
                               QPushButton, QRadioButton, QSpinBox, QVBoxLayout, QWidget)

from ..hw import dme, mastercard, mcp, nano, radio_airbus, usbfmc
from ..hw.device import Card
from . import erreurs
from .fdbus_view import FdbusView

ACTIVE = "#2e9e44"       # vert : entrée actionnée
REST = "#3a3f47"         # gris : repos
RECENT = "#f0a020"       # orange : vient de changer
BANNER = "#f0c040"       # jaune : carte pilotée (écrite) par le cockpit
READ_BANNER = "#9fd3e0"  # bleu clair : carte seulement lue par le cockpit
OUT_ON = "#d03030"
OUT_OFF = "#3a3f47"
# Délai entre deux trames écrites : le MCP ignore les trames trop rapprochées
# (10 ms : seules les dernières sont prises ; 50 ms : toutes le sont).
WRITE_GAP = 0.06



def nano_pin(i, carte="nano"):
    """Entrée i d'un Nano Pepit → nom de sa broche : 2 → « D2 », 14 → « A0 »."""
    return nano.nom_broche(i, carte)


def nano_tip(i, carte="nano"):
    if carte == "d1mini":
        nom = nano.nom_broche(i, carte)
        if i == 16:
            return "D0 (GPIO16) : pas de tirage interne, pas une entrée"
        if i == 15:
            return "D8 (GPIO15) : tirée à la masse sur la carte, pas une entrée"
        return (f"Entrée {i} = broche {nom} (GPIO{i})"
                + (" : l'écran I2C s'il y en a un" if i in (4, 5) else
                   " : pas à la masse au démarrage" if i in (0, 2) else ""))
    if i in (0, 1):
        return f"{nano_pin(i)} : port série, pas une entrée"
    if i == 13:
        return "D13 : la LED de la carte, pas une entrée"
    return f"Entrée {i} = broche {nano_pin(i)} (A4, A5 : l'écran I2C s'il y en a un)"

class Cell(QLabel):
    def __init__(self, text, size=34):
        super().__init__(text)
        self.setAlignment(Qt.AlignCenter)
        self.setFixedSize(size, size)
        self.set_colors(REST)

    def set_colors(self, bg, border=None):
        border = border or bg
        self.setStyleSheet(f"background:{bg}; color:white; font-weight:bold;"
                           f" border:3px solid {border}; border-radius:4px;")


class OutputCell(QPushButton):
    def __init__(self, number):
        super().__init__(str(number))
        self.number = number
        self.on = False
        self.setFixedSize(34, 34)
        self.refresh()

    def refresh(self):
        bg = OUT_ON if self.on else OUT_OFF
        self.setStyleSheet(f"background:{bg}; color:white; font-weight:bold; border-radius:4px;")


class CardView(QWidget):
    # une commande de la carte vient d'être actionnée (entrée ou touche ; pas les axes)
    activity = Signal()
    # l'état de la carte a changé (voir health()) : pastille de la liste des cartes
    health_changed = Signal()
    refaire = Signal()          # la carte s'est présentée autrement (D1 mini) : vue à refaire
    # une entrée a changé (n°, valeur, instant) : assistant « Assigner »
    input_seen = Signal(int, int, float)

    def __init__(self, detected, hub, parent=None):
        super().__init__(parent)
        self.detected = detected
        self.hub = hub
        self.events = None        # abonnement à la carte (partagée avec le cockpit)
        self._drivers = None
        self.problem = None       # texte de l'erreur en cours (ouverture, carte perdue, bus)
        try:                      # la carte est ouverte par le concentrateur, une seule fois
            self.card, self.open_error = hub.open(detected), None
        except OSError as e:      # PermissionError comprise : affichée par start()
            self.card, self.open_error = Card(detected.info, detected.type), e
        self.state = [None] * mastercard.INPUTS
        self.rest = None          # état de repos mémorisé : « actionnée » = différente du repos
        self.changed_at = [0.0] * mastercard.INPUTS
        self.counts = [0] * mastercard.INPUTS
        self.out_bits = {}  # segment -> octet
        self.cells, self.out_cells = [], []
        self._last_raw, self._raw_count = None, 0

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._poll)
        if not detected.known:
            self._build_passive()
            return
        if detected.type.protocol == "fdbus":
            self._build_fdbus()
            return

        root = QVBoxLayout(self)

        self.last = QLabel("Appuyez sur une touche…" if detected.type.protocol == "keys"
                           else "Actionnez un bouton du panneau…")
        self.last.setAlignment(Qt.AlignCenter)
        self.last.setStyleSheet("font-size:22px; font-weight:bold; padding:8px;")
        root.addWidget(self.last)

        top = QHBoxLayout()
        root.addLayout(top, 1)

        # --- entrées
        is_evdev = detected.type.protocol == "evdev"
        is_nano = detected.type.protocol == "pepit_nano"
        # Nano ou D1 mini : selon la présentation reçue par la carte, sinon par le sondeur
        self.carte = carte = (((getattr(self.card, "nano", None) or {}).get("carte")
                               or nano.carte_de(detected.info.hid_name)) if is_nano else None)
        d1 = carte == "d1mini"
        keys = list(getattr(self.card.dev, "keys", ())) if is_evdev else []
        box = QGroupBox(("Boutons et interrupteurs" if is_evdev else
                         "Broches de la D1 mini (entrée n = GPIO n : D5 = 14)" if d1 else
                         "Broches du Nano (entrée n = broche n : D2 = 2, A0 = 14)" if is_nano else
                         "Entrées (numéros SIOC)")
                        + " — vert = écartée du repos, orange = vient de changer")
        grid = QGridLayout(box)
        grid.setSpacing(4)
        self.cells = []
        # Master/EFDE : 8 groupes de 9 entrées ; MCP (bitmap) : 8 octets de 8 bits ;
        # joystick (evdev) : ses boutons, 8 par ligne, numérotés dans l'ordre des codes
        per_row, row_name = ((8, "octet") if detected.type.protocol == "bitmap" else
                             (8, "boutons") if is_evdev else
                             (10, "broches") if is_nano else (9, "groupe"))
        n_inputs = (0 if detected.type.protocol == "keys" else
                    min(len(keys), mastercard.INPUTS) if is_evdev else
                    min(detected.type.inputs, mastercard.INPUTS))
        if d1:                                  # D0 à D8 sur une ligne, dans l'ordre de la carte
            grid.addWidget(QLabel("D0 à D8"), 0, 0)
            ordre = list(nano.BROCHES_D1MINI)
            for i in range(n_inputs):
                cell = Cell(nano_pin(i, carte))
                cell.setToolTip(nano_tip(i, carte))
                if i in ordre:
                    grid.addWidget(cell, 0, ordre.index(i) + 1)
                else:
                    cell.setParent(box)
                    cell.hide()
                self.cells.append(cell)
        for row in range(0 if d1 else -(-n_inputs // per_row)):
            is_dme = detected.type.protocol == "dme"
            first = per_row * row
            grid.addWidget(QLabel("SEL, PWR" if is_dme else
                                  f"{first} à {min(first + per_row, n_inputs) - 1}" if is_evdev
                                  else ("D0 à D9" if row == 0 else "D10 à A5") if is_nano
                                  else f"{row_name} {row}"), row, 0)
            for b in range(min(per_row, n_inputs - per_row * row)):
                i = per_row * row + b
                cell = Cell(nano_pin(i) if is_nano else str(i))
                cell.setToolTip(f"Bouton {i} (code evdev {keys[i]}, {keys[i]:#x})" if is_evdev
                                else nano_tip(i) if is_nano
                                else f"Entrée {i} ({row_name} {row}, bit {b})")
                grid.addWidget(cell, row, b + 1)
                self.cells.append(cell)
        if n_inputs:
            rest_btn = QPushButton("Mémoriser le repos")
            rest_btn.setToolTip("Prend l'état actuel comme état de repos : une entrée passe au vert"
                                " quand elle s'en écarte, quelle que soit sa polarité.")
            rest_btn.clicked.connect(self._memorize_rest)
            grid.addWidget(rest_btn, 9, 0, 1, 4)
        if detected.type.protocol == "dme":
            box.setTitle("Boutons : entrée 0 = SEL, entrée 1 = PWR")
        if detected.type.protocol == "keys":
            box = self._build_keys()
        top.addWidget(box)

        side = QVBoxLayout()
        top.addLayout(side)

        # --- axes
        abox = QGroupBox("Entrées analogiques")
        alay = QGridLayout(abox)
        self.axes = {}
        # Master/EFDE : axes n° 1 à N, de 0 à 255 ; joystick : axes evdev (n° 0…), de 0 à 1
        numbers = (sorted(getattr(self.card.dev, "ranges", {})) if is_evdev
                   else range(1, detected.type.axes + 1))
        for row, n in enumerate(numbers):
            bar = QProgressBar()
            bar.setRange(0, 1000 if is_evdev else 255)
            bar.setFormat("%v")
            alay.addWidget(QLabel(f"axe {n}" if is_evdev else f"#{n}"), row, 0)
            alay.addWidget(bar, row, 1)
            self.axes[n] = bar
        side.addWidget(abox)
        abox.setVisible(bool(self.axes))

        if is_nano:
            side.addWidget(self._build_programme())
            side.addWidget(self._build_ecran())
            side.addWidget(self._build_console())

        # --- sorties (verrouillées)
        obox = QGroupBox("Sorties (numéros SIOC)")
        olay = QVBoxLayout(obox)
        self.allow = QCheckBox("Autoriser l'écriture (sorties et afficheurs)")
        self.allow.setToolTip("Codage non vérifié sur votre carte : ne cochez que si des LED"
                              " (avec résistance) sont branchées.")
        self.allow.toggled.connect(self._allow_outputs)
        olay.addWidget(self.allow)
        self.single = QCheckBox("Une seule sortie à la fois (éteint les autres à chaque clic)")
        self.single.setChecked(True)
        olay.addWidget(self.single)
        brow = QHBoxLayout()
        self.all_on = QPushButton("Tout allumer")
        self.all_off = QPushButton("Tout éteindre")
        for btn, on in ((self.all_on, True), (self.all_off, False)):
            btn.setEnabled(False)
            btn.clicked.connect(lambda _=False, on=on: self._set_all(on))
            brow.addWidget(btn)
        brow.addStretch()
        olay.addLayout(brow)
        og = QGridLayout()
        self.out_cells = []
        for k in range(detected.type.outputs):
            n = mastercard.FIRST_OUTPUT + k
            c = OutputCell(n)
            c.setEnabled(False)
            c.clicked.connect(lambda _=False, c=c: self._toggle_output(c))
            og.addWidget(c, k // 8, k % 8)
            self.out_cells.append(c)
        olay.addLayout(og)
        side.addWidget(obox)
        obox.setVisible(detected.type.outputs > 0)

        # --- afficheurs 7 segments (exploration)
        dbox = QGroupBox("Afficheurs — trouver quelle position correspond à quel chiffre")
        dlay = QVBoxLayout(dbox)
        help_ = QLabel("1) Effacer tout  2) Motif « unités » : notez les chiffres lus"
                       "  3) Motif « dizaines » : notez à nouveau.\nPosition d'un chiffre ="
                       " dizaines × 10 + unités.")
        help_.setWordWrap(True)
        dlay.addWidget(help_)
        row = QHBoxLayout()
        self.disp_btns = []
        n = detected.type.displays
        for text, fn in (("Effacer tout", lambda: {p: mastercard.BLANK for p in range(n)}),
                         ("Motif unités", lambda: {p: p % 10 for p in range(n)}),
                         ("Motif dizaines", lambda: {p: p // 10 for p in range(n)}),
                         ("Tout à 8", lambda: {p: 8 for p in range(n)})):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, fn=fn, text=text: self._send_digits(fn(), text))
            row.addWidget(b)
            self.disp_btns.append(b)
        dlay.addLayout(row)
        one = QHBoxLayout()
        one.addWidget(QLabel("Position"))
        self.disp_pos = QSpinBox()
        self.disp_pos.setRange(0, max(n - 1, 0))
        one.addWidget(self.disp_pos)
        one.addWidget(QLabel("valeur"))
        self.disp_val = QSpinBox()
        self.disp_val.setRange(0, 10)
        self.disp_val.setSpecialValueText("")
        self.disp_val.setToolTip("0-9 ; 10 = éteint")
        one.addWidget(self.disp_val)
        b = QPushButton("Envoyer ce chiffre")
        b.clicked.connect(lambda: self._send_digits(
            {self.disp_pos.value(): self.disp_val.value()},
            f"position {self.disp_pos.value()} = {self.disp_val.value()}"))
        one.addWidget(b)
        self.disp_btns.append(b)
        one.addStretch()
        dlay.addLayout(one)
        for b in self.disp_btns:
            b.setEnabled(False)
        side.addWidget(dbox)
        dbox.setVisible(n > 0)

        # --- sorties spécifiques du MCP OpenCockpits (afficheurs + LED nommés)
        self.mcp_out = None
        if detected.type.out_protocol == "mcp":
            self.mcp_out = mcp.McpOutputs()
            mbox = QGroupBox("Afficheurs et voyants du MCP")
            mlay = QVBoxLayout(mbox)
            dgrid = QGridLayout()
            self.mcp_fields = {}
            for k, name in enumerate(mcp.DISPLAYS):
                field = QLineEdit()
                field.setPlaceholderText(f"{len(mcp.DISPLAYS[name])} chiffres max")
                field.setMaxLength(len(mcp.DISPLAYS[name]))
                field.returnPressed.connect(self._send_mcp_displays)
                dgrid.addWidget(QLabel(name), k // 3 * 2, k % 3)
                dgrid.addWidget(field, k // 3 * 2 + 1, k % 3)
                self.mcp_fields[name] = field
            mlay.addLayout(dgrid)
            b = QPushButton("Afficher (ou touche Entrée dans un champ)")
            b.clicked.connect(self._send_mcp_displays)
            mlay.addWidget(b)
            lgrid = QGridLayout()
            self.mcp_leds = {}
            for k, name in enumerate(mcp.LEDS):
                lb = QPushButton(name)
                lb.setCheckable(True)
                lb.setStyleSheet("QPushButton:checked { background:#2e9e44; color:white;"
                                 " font-weight:bold; }")
                lb.toggled.connect(lambda on, name=name: self._toggle_mcp_led(name, on))
                lgrid.addWidget(lb, k // 5, k % 5)
                self.mcp_leds[name] = lb
            mlay.addLayout(lgrid)
            row = QHBoxLayout()
            for text, on in (("Toutes les LED", True), ("Aucune LED", False)):
                bb = QPushButton(text)
                bb.clicked.connect(lambda _=False, on=on: self._all_mcp_leds(on))
                row.addWidget(bb)
            row.addStretch()
            mlay.addLayout(row)
            note = QLabel("Les afficheurs ne restent allumés que tant que Pepit lit la carte"
                          " (fenêtre fermée comprise, jusqu'à « Quitter Pepit »).")
            note.setStyleSheet("color:#999;")
            mlay.addWidget(note)
            side.addWidget(mbox)

        if detected.type.out_protocol == "dme":
            side.addWidget(self._build_dme())
        if detected.type.out_protocol == "usbfmc":
            side.addWidget(self._build_fmc_leds())
        if detected.type.out_protocol == "radio_airbus":
            side.addWidget(self._build_radio())

        # --- journal
        side.addWidget(QLabel("Journal"))
        self.log = QListWidget()
        side.addWidget(self.log, 1)

        self.status = QLabel()
        root.addWidget(self.status)

    def _build_keys(self):
        """Touches du CDU, groupées comme sur la façade ; une touche appuyée passe au vert."""
        box = QGroupBox("Touches du CDU — vert = vient d'être appuyée (la carte n'envoie"
                        " rien au relâchement)")
        lay = QVBoxLayout(box)
        self.key_cells, self.key_pressed_at = {}, {}
        codes = {name: code for code, name in usbfmc.KEYS.items()}
        for title, names in usbfmc.LAYOUT.items():
            lay.addWidget(QLabel(f"<b>{title}</b>"))
            grid = QGridLayout()
            grid.setSpacing(4)
            per_row = 6 if title.startswith("Lignes") else 10
            for k, name in enumerate(names):
                cell = QLabel(name)
                cell.setAlignment(Qt.AlignCenter)
                cell.setMinimumSize(44, 30)
                cell.setWordWrap(True)
                cell.setToolTip(f"{name} : touche n° {codes[name]}")
                grid.addWidget(cell, k // per_row, k % per_row)
                self.key_cells[codes[name]] = cell
                self._paint_key(codes[name], False)
            lay.addLayout(grid)
        lay.addStretch()
        return box

    def _paint_key(self, code, pressed):
        bg = ACTIVE if pressed else REST
        self.key_cells[code].setStyleSheet(f"background:{bg}; color:white; font-weight:bold;"
                                           " border-radius:4px; font-size:11px;")

    def _build_radio(self):
        """Afficheurs ACTIVE / STANDBY et voyants de la radio Airbus."""
        self.radio_out = radio_airbus.RadioOutputs()
        box = QGroupBox("Afficheurs et voyants de la radio")
        lay = QVBoxLayout(box)
        form = QGridLayout()
        self.radio_fields = {}
        for k, (name, example) in enumerate((("ACTIVE", "118.700"), ("STANDBY", "121.500"))):
            field = QLineEdit()
            field.setPlaceholderText(f"ex. {example} (6 chiffres, point après le 3e, 4e ou 5e)")
            field.returnPressed.connect(self._send_radio_displays)
            form.addWidget(QLabel(name), k, 0)
            form.addWidget(field, k, 1)
            self.radio_fields[name] = field
        b = QPushButton("Afficher")
        b.clicked.connect(self._send_radio_displays)
        form.addWidget(b, 0, 2, 2, 1)
        lay.addLayout(form)
        grid = QGridLayout()
        self.radio_leds = {}
        for k, name in enumerate(radio_airbus.LEDS):
            lb = QPushButton(name)
            lb.setCheckable(True)
            lb.setStyleSheet("QPushButton:checked { background:#2e9e44; color:white; font-weight:bold; }")
            lb.toggled.connect(self._send_radio_leds)
            grid.addWidget(lb, k // 4, k % 4)
            self.radio_leds[name] = lb
        lay.addLayout(grid)
        return box

    def _send_radio_displays(self):
        try:
            for name, field in self.radio_fields.items():
                self.radio_out.set_display(name, field.text().strip())
            self._write(self.radio_out.display_frame())
        except (ValueError, OSError) as e:
            self._log(f"radio : {e}")
            return
        self._log("radio : " + "  ".join(f"{n}={f.text() or '-'}" for n, f in self.radio_fields.items()))

    def _send_radio_leds(self, *_):
        for name, b in self.radio_leds.items():
            self.radio_out.set_led(name, b.isChecked())
        try:
            self._write(self.radio_out.led_frame())
        except OSError as e:
            self._erreur(f"écriture impossible : {e}")
            return
        lit = [n for n, b in self.radio_leds.items() if b.isChecked()]
        self._log(f"radio voyants : {', '.join(lit) or 'aucun'}")

    def _build_fmc_leds(self):
        box = QGroupBox("Voyants du CDU")
        lay = QHBoxLayout(box)
        self.fmc_leds = {}
        colors = {"EXEC": "#2e9e44", "DSPY": "#c62828", "FAIL": "#c62828"}
        for name in usbfmc.LEDS:
            b = QPushButton(name)
            b.setCheckable(True)
            b.setStyleSheet(f"QPushButton:checked {{ background:{colors.get(name, '#e0a020')};"
                            " color:white; font-weight:bold; }")
            b.toggled.connect(self._send_fmc_leds)
            lay.addWidget(b)
            self.fmc_leds[name] = b
        lay.addStretch()
        return box

    def _send_fmc_leds(self, *_):
        lit = [n for n, b in self.fmc_leds.items() if b.isChecked()]
        try:
            self._write(usbfmc.led_frame(lit))
        except OSError as e:
            self._erreur(f"écriture impossible : {e}")
            return
        self._log(f"CDU voyants : {', '.join(lit) or 'aucun'}")

    def _build_dme(self):
        """Écran et voyants du DME EFDE."""
        self.dme_out = dme.DmeOutputs()
        box = QGroupBox("Écran et voyants du DME")
        lay = QVBoxLayout(box)
        form = QGridLayout()
        self.dme_dist = QLineEdit()
        self.dme_dist.setPlaceholderText("ex. 3.2 (NM)")
        self.dme_right = QLineEdit()
        self.dme_right.setMaxLength(4)
        self.dme_right.setPlaceholderText("ex. LIL (4 car.)")
        for f in (self.dme_dist, self.dme_right):
            f.returnPressed.connect(self._send_dme_texts)
        form.addWidget(QLabel("Distance (NM)"), 0, 0)
        form.addWidget(self.dme_dist, 0, 1)
        form.addWidget(QLabel("Texte à droite"), 1, 0)
        form.addWidget(self.dme_right, 1, 1)
        b = QPushButton("Afficher")
        b.clicked.connect(self._send_dme_texts)
        form.addWidget(b, 0, 2, 2, 1)
        lay.addLayout(form)

        titles = {"canal": "Voyant", "unite_gauche": "Sous la distance",
                  "unite_droite": "Sous le texte"}
        self.dme_groups = {}
        for group, (_, _, values) in dme.ANNUNCIATORS.items():
            row = QHBoxLayout()
            row.addWidget(QLabel(titles[group]))
            buttons = []
            for label in values:
                lb = QPushButton(label)
                lb.setCheckable(True)
                lb.setStyleSheet("QPushButton:checked { background:#2e9e44; color:white;"
                                 " font-weight:bold; }")
                lb.clicked.connect(lambda on, g=group, l=label: self._set_dme_annunciator(
                    g, l if on else None))
                row.addWidget(lb)
                buttons.append(lb)
            row.addStretch()
            lay.addLayout(row)
            self.dme_groups[group] = buttons

        row = QHBoxLayout()
        row.addWidget(QLabel("Rétroéclairage"))
        self.dme_auto = QCheckBox("cellule photo")
        self.dme_auto.setChecked(True)
        self.dme_level = QSpinBox()
        self.dme_level.setRange(1, 255)
        self.dme_level.setValue(255)
        self.dme_level.setEnabled(False)
        self.dme_auto.toggled.connect(lambda on: (self.dme_level.setEnabled(not on),
                                                  self._send_dme_backlight()))
        self.dme_level.valueChanged.connect(self._send_dme_backlight)
        row.addWidget(self.dme_auto)
        row.addWidget(self.dme_level)
        row.addStretch()
        lay.addLayout(row)

        row = QHBoxLayout()
        for text, fn in (("Effacer l'écran", self._dme_clear),
                         ("Éteindre le DME", lambda: self._dme_cmd(dme.OFF, "DME éteint")),
                         ("Allumer (test des segments)",
                          lambda: self._dme_cmd(dme.ON, "DME allumé"))):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)
        return box

    def _dme_send(self, frames, what):
        try:
            for f in frames:
                self._write(f)
        except (OSError, ValueError) as e:
            self._log(f"DME : {e}")
            return False
        self._log(f"DME : {what}")
        return True

    def _send_dme_texts(self):
        text = self.dme_dist.text().strip().replace(",", ".")
        try:
            dist = float(text) if text else None
            frames = [dme.distance(dist)] if dist is not None else []
            frames.append(dme.right_text(self.dme_right.text()))
        except ValueError as e:
            self._log(f"DME : {e}")
            return
        if self._dme_send(frames, f"distance {text or '-'}, texte « {self.dme_right.text()} »"):
            self.dme_out.distance, self.dme_out.right = dist, self.dme_right.text()

    def _set_dme_annunciator(self, group, label):
        for b in self.dme_groups[group]:
            b.setChecked(b.text() == label)
        if self._dme_send([dme.annunciator(group, label)], f"{group} = {label or 'éteint'}"):
            self.dme_out.lit[group] = label

    def _send_dme_backlight(self):
        level = None if self.dme_auto.isChecked() else self.dme_level.value()
        if self._dme_send([dme.backlight(level)],
                          f"rétroéclairage {'cellule photo' if level is None else level}"):
            self.dme_out.backlight = level

    def _dme_cmd(self, function, what):
        self._dme_send([dme.command(function)], what)

    def _dme_clear(self):
        if self._dme_send([dme.command(dme.CLEAR)], "écran effacé"):
            self.dme_out = dme.DmeOutputs()
            for buttons in self.dme_groups.values():
                for b in buttons:
                    b.setChecked(False)

    # ------------------------------------------------------------------ FDBUS (jauges EFDE)
    def _build_fdbus(self):
        """Bus des jauges : tout l'onglet est dans gui/fdbus_view.py."""
        root = QVBoxLayout(self)
        self.fd_view = FdbusView(self.card, self)
        self.fd_view.driven = self.driven
        root.addWidget(self.fd_view)
        self.last, self.log, self.status = self.fd_view.last, self.fd_view.log, self.fd_view.status

    def _build_passive(self):
        """Carte d'un fabricant connu mais modèle non pris en charge : trames brutes seulement."""
        root = QVBoxLayout(self)
        info = self.detected.info
        msg = QLabel(
            f"<h3>{self.detected.label}</h3>"
            f"<p>Produit « {info.product} » de {info.manufacturer}, port {info.usb_port},"
            f" {info.path}.</p><p>Ce modèle n'est pas encore pris en charge : la carte est"
            f" ouverte en <b>écoute seule</b>, rien ne lui est envoyé. Les trames qu'elle émet"
            f" d'elle-même s'affichent ci-dessous (les répétitions identiques sont regroupées).</p>")
        msg.setWordWrap(True)
        root.addWidget(msg)
        self.last = QLabel("En attente de trames…")
        self.last.setStyleSheet("font-size:18px; font-weight:bold; padding:6px;")
        root.addWidget(self.last)
        self.log = QListWidget()
        root.addWidget(self.log, 1)
        self.status = QLabel()
        root.addWidget(self.status)

    # ------------------------------------------------------------------ première fois
    def montrer_accueil(self, texte, actions, compris):
        """Encadré « Nouvelle carte : et maintenant ? » en haut de la vue : le texte, des
        boutons [(libellé, action)], et « Compris » qui le ferme pour de bon (`compris`)."""
        cadre = QGroupBox("Nouvelle carte : et maintenant ?")
        cadre.setStyleSheet("QGroupBox { border:2px solid #3b82f6; border-radius:6px;"
                            " margin-top:10px; padding:8px; }")
        lay = QVBoxLayout(cadre)
        aide = QLabel(texte)
        aide.setWordWrap(True)
        aide.setTextFormat(Qt.RichText)
        lay.addWidget(aide)
        ligne = QHBoxLayout()
        for libelle, action in actions:
            b = QPushButton(libelle)
            b.clicked.connect(action)
            ligne.addWidget(b)
        ligne.addStretch()
        ok = QPushButton("Compris")

        def fermer():
            cadre.hide()
            compris()
        ok.clicked.connect(fermer)
        ligne.addWidget(ok)
        lay.addLayout(ligne)
        self.layout().insertWidget(0, cadre)
        self.accueil = cadre

    # ------------------------------------------------------------------ cycle de vie
    def start(self):
        self.banner = QLabel()
        self.banner.setWordWrap(True)
        self.banner.setStyleSheet(f"background:{BANNER}; color:#111; padding:6px;"
                                  " font-weight:bold;")
        self.banner.hide()
        self.layout().insertWidget(0, self.banner)
        try:
            if self.open_error is not None:
                raise self.open_error
        except PermissionError:
            self._set_problem("accès refusé (règle udev manquante)")
            self.status.setText(
                f"Accès refusé à {self.detected.info.path} : installez la règle udev"
                " (voir udev/99-pepit.rules) puis débranchez/rebranchez la carte.")
            self.status.setStyleSheet("color:#e55; font-weight:bold;")
            if not self.detected.known:
                self.last.setText("Accès refusé (règle udev manquante)")
            return
        except OSError as e:
            self.status.setText(f"Impossible d'ouvrir {self.detected.info.path} : {e}")
            self._set_problem(f"impossible d'ouvrir : {e}")
            return
        self.status.setText(f"{self.card.name} — {self.detected.info.path} — en attente de l'état…")
        self.events = self.card.listen()      # l'état courant arrive en premier
        self._show_drivers()
        self.timer.start(20)

    def stop(self):
        """Se désabonne ; la carte reste ouverte pour le cockpit (le concentrateur la ferme)."""
        self.timer.stop()
        if hasattr(self, "fd_view"):
            self.fd_view.stop()
        if self.events is not None:
            self.card.unlisten(self.events)
            self.events = None

    def driven(self):
        """Le cockpit pilote-t-il cette carte ? (ses sorties, ses afficheurs)"""
        return "cockpit" in self.hub.drivers(self.card)

    def health(self):
        """(état, détail) : « erreur », « pilotée » (écrite par le cockpit), « lue » (par le
        cockpit, carte à laquelle rien n'est écrit) ou « connectée »."""
        if self.problem:
            return "erreur", self.problem
        if self._drivers and "cockpit" in self._drivers:
            if self.card.type.send_init:
                return "pilotée", "pilotée par le cockpit"
            return "lue", "lue par le cockpit"
        return "connectée", "connectée"

    def _set_problem(self, text):
        if text != self.problem:
            self.problem = text
            self.health_changed.emit()

    def _show_drivers(self):
        drivers = self.hub.drivers(self.card)
        if drivers == self._drivers:
            return
        self._drivers = drivers
        self.health_changed.emit()
        if "cockpit" in drivers and self.card.type.send_init:
            self.banner.setText("Carte pilotée par le cockpit (page Simulateur) : ce que vous"
                                " écrivez ici sera remplacé par ses propres sorties.")
            self.banner.setStyleSheet(f"background:{BANNER}; color:#111; padding:6px;"
                                      " font-weight:bold;")
            self.banner.show()
        elif "cockpit" in drivers:            # rien n'est écrit à cette carte : simple rappel
            self.banner.setText("Carte lue par le cockpit (page Simulateur) : il voit les"
                                " mêmes boutons et axes qu'ici.")
            self.banner.setStyleSheet(f"background:{READ_BANNER}; color:#111; padding:6px;")
            self.banner.show()
        else:
            self.banner.hide()

    # ------------------------------------------------------------------ événements
    def _poll(self):
        now = time.monotonic() - self.card.t0
        self._show_drivers()
        while True:
            try:
                ev = self.events.get_nowait()
            except queue.Empty:
                break
            self.handle(ev)
        for code, t in list(getattr(self, "key_pressed_at", {}).items()):   # touche : 0,6 s en vert
            if now - t > 0.6:
                del self.key_pressed_at[code]
                self._paint_key(code, False)
        for i, cell in enumerate(self.cells):  # estompe l'orange après 1 s
            if self.changed_at[i] and now - self.changed_at[i] > 1.0:
                self.changed_at[i] = 0.0
                self._paint(i)

    def handle(self, ev):
        if ev.kind == "error":
            self._set_problem(f"carte perdue : {ev.value}")
        elif ev.kind == "init_failed":
            self._set_problem(f"bus : {ev.value}")
        elif ev.kind == "ready":
            self._set_problem(None)
        if self.detected.type.protocol == "fdbus":
            self.fd_view.handle(ev)
            return
        if ev.kind == "raw":
            hexa = ev.value.hex(" ")
            self._raw_count += 1
            self.last.setText(f"{self._raw_count} trame(s) reçue(s) — dernière : {hexa}")
            if hexa == self._last_raw and self.log.count():
                n = getattr(self, "_repeat", 1) + 1
                self._repeat = n
                self.log.item(0).setText(f"{ev.t:8.3f} s   RX {hexa}   (×{n})")
            else:
                self._last_raw, self._repeat = hexa, 1
                self._log(f"{ev.t:8.3f} s   RX {hexa}")
            return
        if ev.kind == "key":
            self.activity.emit()
            self.last.setText(f"Touche {ev.value}  (n° {ev.index})")
            self._log(f"{ev.t:8.2f} s   touche {ev.value} (n° {ev.index})")
            if ev.index in self.key_cells:
                self.key_pressed_at[ev.index] = ev.t
                self._paint_key(ev.index, True)
            return
        if ev.kind == "ligne":
            if hasattr(self, "console"):
                self._console_recue(ev.value)
            return
        if ev.kind == "ecran" and hasattr(self, "ecran_etat"):
            self.ecran_etat.setText({
                "direct": "L'écran a reçu ses broches : il doit afficher « Pepit : ecran OK ».",
                "st7920": "L'écran a reçu ses broches : il doit afficher « Pepit : ecran OK ».",
                "i2c": "La carte a un module I2C : le câblage en direct est ignoré.",
                "erreur": "La carte refuse une de ces broches."}.get(ev.value, ev.value))
            self._log(f"{ev.t:8.2f} s   écran : {ev.value}")
            return
        if ev.kind == "ready":
            self.state = list(ev.value)
            self._memorize_rest()
            carte = (getattr(self.card, "nano", None) or {}).get("carte")
            if self.detected.type.protocol == "pepit_nano" and carte and carte != self.carte:
                self.refaire.emit()                # Nano ou D1 mini : la carte l'a dit
                return
            if hasattr(self, "ecran_etat"):
                self._ecran_presentation()
            if hasattr(self, "programme_etat"):
                self._programme_version()
        elif ev.kind == "input":
            self.activity.emit()
            self.input_seen.emit(ev.index, ev.value, ev.t)
            self.state[ev.index] = ev.value
            self.changed_at[ev.index] = ev.t
            active = self._is_actuated(ev.index)
            if active:
                self.counts[ev.index] += 1
            self._paint(ev.index)
            verb = "ACTIONNÉE" if active else "relâchée"
            broche = (f" ({nano_pin(ev.index, self.carte)})"
                      if self.detected.type.protocol == "pepit_nano" else "")
            self.last.setText(f"Entrée {ev.index}{broche} {verb}")
            self._log(f"{ev.t:8.2f} s   entrée {ev.index:2d}{broche} {verb}")
        elif ev.kind == "axis" and ev.index in self.axes:
            bar = self.axes[ev.index]
            if isinstance(ev.value, float):        # joystick : 0..1, trois décimales
                bar.setValue(round(ev.value * 1000))
                bar.setFormat(f"{ev.value:.3f}")
            else:
                bar.setValue(ev.value)
        elif ev.kind == "error":
            self.timer.stop()
            self.status.setText(f"Carte perdue ({ev.value}). Rebranchez puis « Rechercher ».")
            self._erreur(f"carte perdue : {ev.value}")

    def _memorize_rest(self):
        """L'état actuel devient l'état de repos (au démarrage, puis à la demande)."""
        self.rest = list(self.state)
        for i in range(len(self.cells)):
            self._paint(i)
        high = [i for i in range(len(self.cells)) if self.rest[i]]
        self.status.setText(f"{self.card.name} — {self.detected.info.path} — prête. Repos mémorisé ;"
                            f" entrées à 1 au repos : {high or 'aucune'}")

    def _is_actuated(self, i):
        v = self.state[i]
        if v is None or self.rest is None:
            return False
        return v != self.rest[i]

    def _paint(self, i):
        bg = ACTIVE if self._is_actuated(i) else REST
        self.cells[i].set_colors(bg, RECENT if self.changed_at[i] else None)
        rest = "?" if self.rest is None else self.rest[i]
        self.cells[i].setToolTip(f"Entrée {i} — valeur {self.state[i]}, repos {rest} —"
                                 f" actionnée {self.counts[i]} fois")

    def surligner(self, entrees, duree=2500):
        """Encadre en bleu les cases de ces entrées quelques secondes (liste des
        assignations : où est branchée cette commande)."""
        bleu = "#3b82f6"
        for i in entrees:
            if 0 <= i < len(self.cells):
                bg = ACTIVE if self._is_actuated(i) else REST
                self.cells[i].set_colors(bg, bleu)
        QTimer.singleShot(duree, lambda: [self._paint(i) for i in entrees
                                          if 0 <= i < len(self.cells)])

    def nom_entree(self, i):
        """« 14 (D5) » sur un Nano Pepit, « 14 » ailleurs."""
        if self.detected.type.protocol == "pepit_nano":
            return f"{i} ({nano_pin(i, self.carte)})"
        return str(i)

    def _log(self, text):
        self.log.insertItem(0, text)
        if self.log.count() > 300:
            self.log.takeItem(300)

    def _erreur(self, texte):
        """Une erreur de la carte : au journal de la page, et dans le bandeau de Pepit."""
        nom = getattr(self.card, "name", None) or "carte"
        self._log(f"ERREUR {texte}")
        erreurs.signaler(texte, titre=nom)

    # ------------------------------------------------------------------ programme du Nano
    def _build_programme(self):
        box = QGroupBox("Programme de la carte")
        lay = QHBoxLayout(box)
        self.programme_etat = QLabel()
        self.programme_etat.setWordWrap(True)
        lay.addWidget(self.programme_etat, 1)
        bouton = QPushButton("Programmer cette carte…")
        bouton.setToolTip("Téléverse le programme générique Pepit fourni avec cette version")
        bouton.clicked.connect(self._programmer)
        lay.addWidget(bouton)
        self._programme_version()
        return box

    def _programme_version(self):
        from ..hw import programmer
        accueil = getattr(self.card, "nano", None) or {}
        carte, fournie = accueil.get("version"), programmer.version_fournie()
        if carte is None:
            texte = "Version du programme : en attente de la présentation de la carte."
        elif programmer.plus_ancienne(carte, fournie):
            texte = (f"<b>Version {carte}</b> : Pepit fournit la version {fournie}."
                     " Mettez la carte à jour.")
        else:
            texte = f"Version {carte} : à jour."
        self.programme_etat.setText(texte)

    def _programmer(self):
        from .programmer_dialog import ProgrammerDialog
        accueil = getattr(self.card, "nano", None) or {}
        dialogue = ProgrammerDialog(self.detected.info.path, self.hub, self.carte,
                                    accueil.get("version"), self,
                                    vid_pid=self.detected.info.vid_pid)
        dialogue.exec()

    # ------------------------------------------------------------------ console série
    def _build_console(self):
        """Lignes échangées avec la carte (programme générique), et une ligne à lui envoyer :
        pour comprendre ce qu'elle dit (« ? » : se présenter)."""
        box = QGroupBox("Console série")
        lay = QVBoxLayout(box)
        self.console = QListWidget()
        self.console.setMaximumHeight(140)
        self.console.setStyleSheet("font-family: monospace;")
        lay.addWidget(self.console)
        ligne = QHBoxLayout()
        self.console_etat = QCheckBox("Montrer chaque « E » (état des entrées)")
        self.console_etat.setToolTip("Sans cette case, seuls les « E » qui changent s'affichent")
        ligne.addWidget(self.console_etat)
        ligne.addStretch()
        lay.addLayout(ligne)
        envoi = QHBoxLayout()
        self.console_saisie = QLineEdit()
        self.console_saisie.setPlaceholderText("ligne à envoyer (« ? » : se présenter)")
        self.console_saisie.returnPressed.connect(self._console_envoyer)
        envoi.addWidget(self.console_saisie, 1)
        bouton = QPushButton("Envoyer")
        bouton.clicked.connect(self._console_envoyer)
        envoi.addWidget(bouton)
        lay.addLayout(envoi)
        self._console_dernier_e = None
        return box

    def _console_ajouter(self, texte):
        self.console.addItem(f"{time.strftime('%H:%M:%S')}  {texte}")
        if self.console.count() > 200:
            self.console.takeItem(0)
        self.console.scrollToBottom()

    def _console_recue(self, ligne):
        if ligne.startswith("E ") and not self.console_etat.isChecked():
            if ligne == self._console_dernier_e:
                return                               # « E » répété chaque seconde
            self._console_dernier_e = ligne
        self._console_ajouter(f"← {ligne}")

    def _console_envoyer(self):
        texte = self.console_saisie.text()
        if not texte:
            return
        try:
            self._write(texte.encode("ascii", "replace") + b"\n")
        except OSError as e:
            self._console_ajouter(f"envoi impossible : {e}")
            return
        self._console_ajouter(f"→ {texte}")
        self.console_saisie.clear()

    # ------------------------------------------------------------------ écran du Nano
    # écrans pilotés en direct : broches nommées comme sur l'écran (et leur rôle)
    NOMS_BROCHES = {"hd44780": {"rs": "RS (4)", "e": "E (6)", "d4": "DB4 (11)", "d5": "DB5 (12)",
                                "d6": "DB6 (13)", "d7": "DB7 (14)"},
                    "st7920": {"rs": "RS (4) : sélection", "rw": "R/W (5) : données",
                               "e": "E (6) : horloge"}}

    def _build_ecran(self):
        """Écran d'un Nano Pepit : LCD 16 × 2 à module I2C (trouvé tout seul), LCD 16 × 2
        en direct (RS, E, DB4 à DB7) ou 12864 en série (RS, R/W, E ; PSB à la masse). Les
        broches choisies ici sont gardées dans config/nano.yaml pour cette prise USB."""
        box = QGroupBox("Écran")
        lay = QVBoxLayout(box)
        self.ecran_etat = QLabel()
        self.ecran_etat.setWordWrap(True)
        lay.addWidget(self.ecran_etat)
        port = self.detected.info.usb_port
        enregistre = nano.charger_ecrans().get(port)
        sorties = nano.SORTIES.get(self.carte, nano.SORTIES["nano"])
        ordre = (list(nano.BROCHES_D1MINI) if self.carte == "d1mini" else sorted(sorties))
        self.ecran_modes = {
            "i2c": QRadioButton("LCD 16 × 2 à module I2C au dos (4 fils : trouvé tout seul)"),
            "hd44780": QRadioButton("LCD 16 × 2 en direct, 16 broches (R/W à la masse)"),
            "st7920": QRadioButton("Graphique 12864 (ST7920), 20 broches, en série"
                                   " (PSB à la masse)")}
        groupe = QButtonGroup(box)
        self.ecran_choix, self.ecran_grilles = {}, {}
        for mode, bouton in self.ecran_modes.items():
            groupe.addButton(bouton)
            lay.addWidget(bouton)
            if mode == "i2c":
                continue
            defaut = (nano.ST7920_DEFAUT if mode == "st7920" else nano.ECRAN_DEFAUT)
            valeurs = (enregistre if enregistre and nano.type_ecran(enregistre) == mode
                       else defaut.get(self.carte, defaut["nano"]))
            cadre = QWidget()
            grille = QGridLayout(cadre)
            grille.setContentsMargins(24, 0, 0, 0)
            self.ecran_choix[mode] = {}
            for k, cle in enumerate(nano.TYPES_ECRAN[mode]):
                combo = QComboBox()
                for n in ordre:
                    if n in sorties:
                        combo.addItem(nano.nom_broche(n, self.carte), n)
                try:
                    combo.setCurrentIndex(combo.findData(nano.numero_broche(valeurs[cle],
                                                                            self.carte)))
                except (KeyError, ValueError):
                    pass
                grille.addWidget(QLabel(self.NOMS_BROCHES[mode][cle]), k // 3 * 2, k % 3)
                grille.addWidget(combo, k // 3 * 2 + 1, k % 3)
                self.ecran_choix[mode][cle] = combo
            lay.addWidget(cadre)
            self.ecran_grilles[mode] = cadre
            bouton.toggled.connect(lambda _on=False: self._ecran_mode())
        self.ecran_bouton = QPushButton("Essayer et enregistrer")
        self.ecran_bouton.setToolTip("Envoie ce câblage à la carte, qui écrit un essai sur l'écran,"
                                     f" et le garde pour la carte de la prise {port}"
                                     " (config/nano.yaml), pour tous les profils.")
        self.ecran_bouton.clicked.connect(self._appliquer_ecran)
        lay.addWidget(self.ecran_bouton)
        sans_i2c = (getattr(self.card, "nano", None) or {}).get("ecran") == "aucun"
        mode = (nano.type_ecran(enregistre) if enregistre else
                "hd44780" if sans_i2c else "i2c")
        self.ecran_modes[mode].setChecked(True)
        self._ecran_mode()
        self._ecran_presentation()
        return box

    def _mode_ecran(self):
        return next(m for m, b in self.ecran_modes.items() if b.isChecked())

    def _ecran_presentation(self):
        accueil = getattr(self.card, "nano", None) or {}
        ecran = accueil.get("ecran", "")
        if ecran.startswith("i2c:"):
            texte = f"Module I2C trouvé (adresse 0x{ecran[4:].upper()})."
        elif ecran in ("direct", "st7920"):
            texte = "Écran piloté en direct, broches reçues."
        elif accueil:
            texte = ("Aucun module I2C trouvé (SDA sur "
                     + ("D2, SCL sur D1" if self.carte == "d1mini" else "A4, SCL sur A5")
                     + "). Choisissez le type de l'écran et ses broches.")
        else:
            texte = "En attente de la présentation de la carte…"
        self.ecran_etat.setText(texte)

    def _ecran_mode(self):
        mode = self._mode_ecran()
        for m, cadre in self.ecran_grilles.items():
            cadre.setVisible(m == mode)

    def _appliquer_ecran(self):
        port = self.detected.info.usb_port
        mode = self._mode_ecran()
        if mode == "i2c":
            nano.enregistrer_ecran(port, None)
            self.ecran_etat.setText("Module I2C : plus d'écran en direct pour cette carte."
                                    " Débranchez et rebranchez-la pour libérer les broches.")
            return
        spec = {cle: combo.currentText() for cle, combo in self.ecran_choix[mode].items()}
        if mode != "hd44780":
            spec["type"] = mode
        try:
            trame = nano.trame_ecran(spec, self.carte)
            nano.enregistrer_ecran(port, spec)
        except (ValueError, OSError) as e:
            self.ecran_etat.setText(f"Impossible : {e}")
            return
        self._write(trame)
        essai = ["Pepit : ecran OK", " ".join(f"{k.upper()} {v}" for k, v in spec.items()
                                               if k != "type")[:16]]
        if mode == "st7920":
            essai += ["ligne 3", "ligne 4"]
        for n, texte in enumerate(essai):
            self._write(nano.trame_ligne(n, texte))
        self.ecran_etat.setText("Envoyé… l'écran doit afficher « Pepit : ecran OK ».")
        self._log(f"écran {mode} : " + ", ".join(f"{k.upper()} {v}" for k, v in spec.items()
                                                  if k != "type"))

    # ------------------------------------------------------------------ sorties
    def _allow_outputs(self, on):
        for c in self.out_cells + [self.all_on, self.all_off] + self.disp_btns:
            c.setEnabled(on)

    def _write(self, report):
        """Écrit une trame en respectant WRITE_GAP depuis la précédente."""
        wait = getattr(self, "_last_write", 0.0) + WRITE_GAP - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self.card.write(report)
        self._last_write = time.monotonic()

    def _send_mcp_displays(self):
        try:
            for name, field in self.mcp_fields.items():
                text = field.text().strip()
                value = int(text) if text.lstrip("-").isdigit() else (text or None)
                self.mcp_out.set_display(name, value)
        except ValueError as e:
            self._log(f"afficheur : {e}")
            return
        try:
            for f in self.mcp_out.display_frames():
                self._write(f)
        except OSError as e:
            self._erreur(f"écriture impossible : {e}")
            return
        self._log("MCP afficheurs : " + "  ".join(
            f"{n}={f.text() or '-'}" for n, f in self.mcp_fields.items()))

    def _toggle_mcp_led(self, name, on):
        self.mcp_out.set_led(name, on)
        try:
            self._write(self.mcp_out.led_frame())
        except OSError as e:
            self._erreur(f"écriture impossible : {e}")
            return
        self._log(f"MCP voyant {name} -> {'allumé' if on else 'éteint'}")

    def _all_mcp_leds(self, on):
        for name, b in self.mcp_leds.items():
            b.blockSignals(True)
            b.setChecked(on)
            b.blockSignals(False)
            self.mcp_out.set_led(name, on)
        try:
            self._write(self.mcp_out.led_frame())
        except OSError as e:
            self._erreur(f"écriture impossible : {e}")
        self._log(f"MCP : toutes les LED {'allumées' if on else 'éteintes'}")

    def _send_digits(self, digits, what):
        try:
            for rep in mastercard.display_reports(digits, ndisplays=self.detected.type.displays):
                self._write(rep)
        except OSError as e:
            self._erreur(f"écriture impossible : {e}")
            return
        self._log(f"afficheurs : {what}")

    def _set_all(self, on, quiet=False):
        """Met toutes les sorties de la carte à 1 (on) ou à 0, un rapport par segment."""
        segments = {}
        for c in self.out_cells:
            c.on = on
            c.refresh()
            seg, bit = mastercard.output_location(c.number)
            segments[seg] = segments.get(seg, 0) | ((1 << bit) if on else 0)
        for seg, bits in sorted(segments.items()):
            self.out_bits[seg] = bits
            try:
                self._write(mastercard.output_report(seg, bits))
            except OSError as e:
                self._erreur(f"écriture impossible : {e}")
                return
        if not quiet:
            self._log(f"toutes les sorties -> {int(on)}  (segments {sorted(segments)})")

    def _toggle_output(self, cell):
        seg, bit = mastercard.output_location(cell.number)
        turn_on = not cell.on
        if self.single.isChecked():
            self._set_all(False, quiet=True)   # repart de tout éteint
        cell.on = turn_on
        bits = self.out_bits.get(seg, 0)
        bits = bits | (1 << bit) if cell.on else bits & ~(1 << bit)
        self.out_bits[seg] = bits
        try:
            self._write(mastercard.output_report(seg, bits))
        except OSError as e:
            self._erreur(f"écriture impossible : {e}")
        cell.refresh()
        self._log(f"sortie {cell.number} -> {int(cell.on)}  (segment {seg} = {bits:08b})")
