"""Construction de la vue d'une carte : entrées, axes, sorties, afficheurs, MCP."""

from PySide6.QtWidgets import (QCheckBox, QGridLayout, QGroupBox, QHBoxLayout, QLabel,
                               QLineEdit, QProgressBar, QPushButton, QSpinBox, QVBoxLayout)

from ...hw import mastercard, mcp, nano
from ...langues import tr

from .communs import Cell, OutputCell, nano_pin, nano_tip


class Construction:
    # ------------------------------------------------------------------ construction
    def _build_entrees(self):
        """Grille des entrées : broches, boutons ou numéros SIOC selon la carte."""
        detected = self.detected
        is_evdev = detected.type.protocol == "evdev"
        is_nano = detected.type.protocol == "pepit_nano"
        carte = self.carte
        d1 = carte == "d1mini"
        keys = list(getattr(self.card.dev, "keys", ())) if is_evdev else []
        entrees = (tr("Boutons et interrupteurs") if is_evdev else
                   tr("Broches de la D1 mini (entrée n = GPIO n : D5 = 14)") if d1 else
                   tr("Broches du Nano (entrée n = broche n : D2 = 2, A0 = 14)") if is_nano else
                   tr("Entrées (numéros SIOC)"))
        box = QGroupBox(tr("{entrees} — vert = écartée du repos, orange = vient de changer")
                        .format(entrees=entrees))
        grid = QGridLayout(box)
        grid.setSpacing(4)
        self.cells = []
        # Master/EFDE : 8 groupes de 9 entrées ; MCP (bitmap) : 8 octets de 8 bits ;
        # joystick (evdev) : ses boutons, 8 par ligne, numérotés dans l'ordre des codes
        per_row, row_name = ((8, tr("octet")) if detected.type.protocol == "bitmap" else
                             (8, tr("boutons")) if is_evdev else
                             (10, tr("broches")) if is_nano else (9, tr("groupe")))
        n_inputs = (0 if detected.type.protocol == "keys" else
                    min(len(keys), mastercard.INPUTS) if is_evdev else
                    min(detected.type.inputs, mastercard.INPUTS))
        if d1:                                  # D0 à D8 sur une ligne, dans l'ordre de la carte
            grid.addWidget(QLabel(tr("D0 à D8")), 0, 0)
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
                                  tr("{debut} à {fin}").format(
                                      debut=first, fin=min(first + per_row, n_inputs) - 1)
                                  if is_evdev
                                  else (tr("D0 à D9") if row == 0 else tr("D10 à A5")) if is_nano
                                  else f"{row_name} {row}"), row, 0)
            for b in range(min(per_row, n_inputs - per_row * row)):
                i = per_row * row + b
                cell = Cell(nano_pin(i) if is_nano else str(i))
                cell.setToolTip(tr("Bouton {n} (code evdev {code}, {code:#x})").format(
                                    n=i, code=keys[i]) if is_evdev
                                else nano_tip(i) if is_nano
                                else tr("Entrée {n} ({ligne} {rang}, bit {bit})").format(
                                    n=i, ligne=row_name, rang=row, bit=b))
                grid.addWidget(cell, row, b + 1)
                self.cells.append(cell)
        if n_inputs:
            rest_btn = QPushButton(tr("Mémoriser le repos"))
            rest_btn.setToolTip(tr("Prend l'état actuel comme état de repos : une entrée passe"
                                   " au vert quand elle s'en écarte, quelle que soit sa polarité."))
            rest_btn.clicked.connect(self._memorize_rest)
            grid.addWidget(rest_btn, 9, 0, 1, 4)
        if detected.type.protocol == "dme":
            box.setTitle(tr("Boutons : entrée 0 = SEL, entrée 1 = PWR"))
        return box

    def _build_axes(self):
        """Entrées analogiques (axes), de 0 à 255 ou de 0 à 1000."""
        detected = self.detected
        is_evdev = detected.type.protocol == "evdev"
        abox = QGroupBox(tr("Entrées analogiques"))
        alay = QGridLayout(abox)
        self.axes = {}
        # Master/EFDE : axes n° 1 à N, de 0 à 255 ; joystick : axes evdev (n° 0…), de 0 à 1
        numbers = (sorted(getattr(self.card.dev, "ranges", {})) if is_evdev
                   else range(1, detected.type.axes + 1))
        for row, n in enumerate(numbers):
            bar = QProgressBar()
            bar.setRange(0, 1000 if is_evdev else 255)
            bar.setFormat("%v")
            alay.addWidget(QLabel(tr("axe {n}").format(n=n) if is_evdev else f"#{n}"), row, 0)
            alay.addWidget(bar, row, 1)
            self.axes[n] = bar
        return abox

    def _build_sorties(self):
        """Sorties SIOC, verrouillées tant qu'on n'autorise pas l'écriture."""
        detected = self.detected
        obox = QGroupBox(tr("Sorties (numéros SIOC)"))
        olay = QVBoxLayout(obox)
        self.allow = QCheckBox(tr("Autoriser l'écriture (sorties et afficheurs)"))
        self.allow.setToolTip(tr("Codage non vérifié sur votre carte : ne cochez que si des LED"
                                 " (avec résistance) sont branchées."))
        self.allow.toggled.connect(self._allow_outputs)
        olay.addWidget(self.allow)
        self.single = QCheckBox(tr("Une seule sortie à la fois (éteint les autres à chaque clic)"))
        self.single.setChecked(True)
        olay.addWidget(self.single)
        brow = QHBoxLayout()
        self.all_on = QPushButton(tr("Tout allumer"))
        self.all_off = QPushButton(tr("Tout éteindre"))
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
        return obox

    def _build_afficheurs(self):
        """Afficheurs 7 segments : retrouver quelle position est quel chiffre."""
        detected = self.detected
        dbox = QGroupBox(tr("Afficheurs — trouver quelle position correspond à quel chiffre"))
        dlay = QVBoxLayout(dbox)
        help_ = QLabel(tr("1) Effacer tout  2) Motif « unités » : notez les chiffres lus"
                          "  3) Motif « dizaines » : notez à nouveau.\nPosition d'un chiffre ="
                          " dizaines × 10 + unités."))
        help_.setWordWrap(True)
        dlay.addWidget(help_)
        row = QHBoxLayout()
        self.disp_btns = []
        n = detected.type.displays
        for text, fn in ((tr("Effacer tout"), lambda: {p: mastercard.BLANK for p in range(n)}),
                         (tr("Motif unités"), lambda: {p: p % 10 for p in range(n)}),
                         (tr("Motif dizaines"), lambda: {p: p // 10 for p in range(n)}),
                         (tr("Tout à 8"), lambda: {p: 8 for p in range(n)})):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, fn=fn, text=text: self._send_digits(fn(), text))
            row.addWidget(b)
            self.disp_btns.append(b)
        dlay.addLayout(row)
        one = QHBoxLayout()
        one.addWidget(QLabel(tr("Position")))
        self.disp_pos = QSpinBox()
        self.disp_pos.setRange(0, max(n - 1, 0))
        one.addWidget(self.disp_pos)
        one.addWidget(QLabel(tr("valeur")))
        self.disp_val = QSpinBox()
        self.disp_val.setRange(0, 10)
        self.disp_val.setSpecialValueText("")
        self.disp_val.setToolTip(tr("0-9 ; 10 = éteint"))
        one.addWidget(self.disp_val)
        b = QPushButton(tr("Envoyer ce chiffre"))
        b.clicked.connect(lambda: self._send_digits(
            {self.disp_pos.value(): self.disp_val.value()},
            tr("position {position} = {valeur}").format(position=self.disp_pos.value(),
                                                         valeur=self.disp_val.value())))
        one.addWidget(b)
        self.disp_btns.append(b)
        one.addStretch()
        dlay.addLayout(one)
        for b in self.disp_btns:
            b.setEnabled(False)
        return dbox

    def _build_mcp(self):
        """Afficheurs et voyants nommés du MCP OpenCockpits."""
        self.mcp_out = mcp.McpOutputs()
        mbox = QGroupBox(tr("Afficheurs et voyants du MCP"))
        mlay = QVBoxLayout(mbox)
        dgrid = QGridLayout()
        self.mcp_fields = {}
        for k, name in enumerate(mcp.DISPLAYS):
            field = QLineEdit()
            field.setPlaceholderText(tr("{n} chiffres max").format(n=len(mcp.DISPLAYS[name])))
            field.setMaxLength(len(mcp.DISPLAYS[name]))
            field.returnPressed.connect(self._send_mcp_displays)
            dgrid.addWidget(QLabel(name), k // 3 * 2, k % 3)
            dgrid.addWidget(field, k // 3 * 2 + 1, k % 3)
            self.mcp_fields[name] = field
        mlay.addLayout(dgrid)
        b = QPushButton(tr("Afficher (ou touche Entrée dans un champ)"))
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
        for text, on in ((tr("Toutes les LED"), True), (tr("Aucune LED"), False)):
            bb = QPushButton(text)
            bb.clicked.connect(lambda _=False, on=on: self._all_mcp_leds(on))
            row.addWidget(bb)
        row.addStretch()
        mlay.addLayout(row)
        note = QLabel(tr("Les afficheurs ne restent allumés que tant que Pepit lit la carte"
                         " (fenêtre fermée comprise, jusqu'à « Quitter Pepit »)."))
        note.setStyleSheet("color:#999;")
        mlay.addWidget(note)
        return mbox
