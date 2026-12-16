"""Bancs propres à un équipement : clavier du CDU, radio Airbus, voyants du CDU, DME."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QGridLayout, QGroupBox, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QSpinBox, QVBoxLayout)

from ...hw import dme, radio_airbus, usbfmc
from ... import langues
from ...langues import tr

from .communs import ACTIVE, REST


class Equipements:
    def _build_keys(self):
        """Touches du CDU, groupées comme sur la façade ; une touche appuyée passe au vert."""
        box = QGroupBox(tr("Touches du CDU — vert = vient d'être appuyée (la carte n'envoie"
                           " rien au relâchement)"))
        lay = QVBoxLayout(box)
        self.key_cells, self.key_pressed_at = {}, {}
        codes = {name: code for code, name in usbfmc.KEYS.items()}
        for title, names in usbfmc.LAYOUT.items():
            lay.addWidget(QLabel(f"<b>{langues.tr(title)}</b>"))
            grid = QGridLayout()
            grid.setSpacing(4)
            per_row = 6 if title.startswith("Lignes") else 10
            for k, name in enumerate(names):
                cell = QLabel(name)
                cell.setAlignment(Qt.AlignCenter)
                cell.setMinimumSize(44, 30)
                cell.setWordWrap(True)
                cell.setToolTip(tr("{nom} : touche n° {n}").format(nom=name, n=codes[name]))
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
        box = QGroupBox(tr("Afficheurs et voyants de la radio"))
        lay = QVBoxLayout(box)
        form = QGridLayout()
        self.radio_fields = {}
        for k, (name, example) in enumerate((("ACTIVE", "118.700"), ("STANDBY", "121.500"))):
            field = QLineEdit()
            field.setPlaceholderText(tr("ex. {exemple} (6 chiffres, point après le 3e, 4e ou 5e)")
                                     .format(exemple=example))
            field.returnPressed.connect(self._send_radio_displays)
            form.addWidget(QLabel(name), k, 0)
            form.addWidget(field, k, 1)
            self.radio_fields[name] = field
        b = QPushButton(tr("Afficher"))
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
        except ValueError as e:
            self._log(tr("radio : {erreur}").format(erreur=e))
            return
        self._log(tr("radio : {valeurs}").format(valeurs="  ".join(
            f"{n}={f.text() or '-'}" for n, f in self.radio_fields.items())))

    def _send_radio_leds(self, *_):
        for name, b in self.radio_leds.items():
            self.radio_out.set_led(name, b.isChecked())
        self._write(self.radio_out.led_frame())
        lit = [n for n, b in self.radio_leds.items() if b.isChecked()]
        self._log(tr("radio voyants : {voyants}").format(voyants=", ".join(lit) or tr("aucun")))

    def _build_fmc_leds(self):
        box = QGroupBox(tr("Voyants du CDU"))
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
        self._write(usbfmc.led_frame(lit))
        self._log(tr("CDU voyants : {voyants}").format(voyants=", ".join(lit) or tr("aucun")))

    def _build_dme(self):
        """Écran et voyants du DME EFDE."""
        self.dme_out = dme.DmeOutputs()
        box = QGroupBox(tr("Écran et voyants du DME"))
        lay = QVBoxLayout(box)
        form = QGridLayout()
        self.dme_dist = QLineEdit()
        self.dme_dist.setPlaceholderText(tr("ex. 3.2 (NM)"))
        self.dme_right = QLineEdit()
        self.dme_right.setMaxLength(4)
        self.dme_right.setPlaceholderText(tr("ex. LIL (4 car.)"))
        for f in (self.dme_dist, self.dme_right):
            f.returnPressed.connect(self._send_dme_texts)
        form.addWidget(QLabel(tr("Distance (NM)")), 0, 0)
        form.addWidget(self.dme_dist, 0, 1)
        form.addWidget(QLabel(tr("Texte à droite")), 1, 0)
        form.addWidget(self.dme_right, 1, 1)
        b = QPushButton(tr("Afficher"))
        b.clicked.connect(self._send_dme_texts)
        form.addWidget(b, 0, 2, 2, 1)
        lay.addLayout(form)

        titles = {"canal": tr("Voyant"), "unite_gauche": tr("Sous la distance"),
                  "unite_droite": tr("Sous le texte")}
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
        row.addWidget(QLabel(tr("Rétroéclairage")))
        self.dme_auto = QCheckBox(tr("cellule photo"))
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
        for text, fn in ((tr("Effacer l'écran"), self._dme_clear),
                         (tr("Éteindre le DME"), lambda: self._dme_cmd(dme.OFF, tr("DME éteint"))),
                         (tr("Allumer (test des segments)"),
                          lambda: self._dme_cmd(dme.ON, tr("DME allumé")))):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)
        return box

    def _dme_send(self, frames, what):
        self._write(*frames)
        self._log(tr("DME : {quoi}").format(quoi=what))
        return True

    def _send_dme_texts(self):
        text = self.dme_dist.text().strip().replace(",", ".")
        try:
            dist = float(text) if text else None
            frames = [dme.distance(dist)] if dist is not None else []
            frames.append(dme.right_text(self.dme_right.text()))
        except ValueError as e:
            self._log(tr("DME : {erreur}").format(erreur=e))
            return
        if self._dme_send(frames, tr("distance {distance}, texte « {texte} »").format(
                distance=text or "-", texte=self.dme_right.text())):
            self.dme_out.distance, self.dme_out.right = dist, self.dme_right.text()

    def _set_dme_annunciator(self, group, label):
        for b in self.dme_groups[group]:
            b.setChecked(b.text() == label)
        if self._dme_send([dme.annunciator(group, label)], f"{group} = {label or tr('éteint')}"):
            self.dme_out.lit[group] = label

    def _send_dme_backlight(self):
        level = None if self.dme_auto.isChecked() else self.dme_level.value()
        if self._dme_send([dme.backlight(level)],
                          tr("rétroéclairage {niveau}").format(
                              niveau=tr("cellule photo") if level is None else level)):
            self.dme_out.backlight = level

    def _dme_cmd(self, function, what):
        self._dme_send([dme.command(function)], what)

    def _dme_clear(self):
        if self._dme_send([dme.command(dme.CLEAR)], tr("écran effacé")):
            self.dme_out = dme.DmeOutputs()
            for buttons in self.dme_groups.values():
                for b in buttons:
                    b.setChecked(False)
