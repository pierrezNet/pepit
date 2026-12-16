"""Widgets des instruments de la page Simulateur : DME, jauges, pilote automatique,
radio, clavier et écran du CDU."""

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QGridLayout, QGroupBox,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox,
                               QVBoxLayout, QWidget)

from .. import langues
from ..langues import tr
from ..logic.gauges import format_value
from ..hw import usbfmc
from ..hw import screens

from .cdu_display import CduCanvas, CduDisplayWindow, screen_names
from .outils import LCD, POS_OFF, POS_ON, _titled, virtual_section


class DmeScreen(QWidget):
    """Écran du DME dessiné aux positions du vrai (relevées sur photos, en fraction de largeur).

    Ligne du haut : 9 colonnes de caractères, distance calée à droite sur les colonnes 1-4,
    texte sur les colonnes 6-9. Ligne du bas : voyants à leur place fixe.
    """
    TOP = [0.14, 0.21, 0.28, 0.35, None, 0.62, 0.70, 0.78, 0.86]   # centres des colonnes 1-9
    LAMPS = {"1": 0.06, "2": 0.09, "3": 0.12, "WPT": 0.23, "NM": 0.33,
             "HLD": 0.56, "KT": 0.66, "MIN": 0.76, "ID": 0.86}
    ON, OFF, BG, DARK = QColor("#ffd8cf"), QColor(255, 216, 207, 28), QColor("#b3261e"), QColor("#24110f")

    def __init__(self):
        super().__init__()
        self.setFixedSize(440, 120)
        self.cells = [""] * 9          # caractère de chaque colonne
        self.dot = None                # colonne suivie d'un point décimal
        self.lit = set()
        self.powered = True

    def show(self, cells, dot, lit, powered=True):
        self.cells, self.dot, self.lit, self.powered = cells, dot, set(lit), powered
        self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.setPen(QPen(QColor("#111"), 8))
        p.setBrush(self.BG if self.powered else self.DARK)
        p.drawRoundedRect(QRectF(4, 4, w - 8, h - 8), 8, 8)
        if not self.powered:
            return
        big = QFont("monospace", 30, QFont.Bold)
        p.setFont(big)
        p.setPen(self.ON)
        cw = 0.075 * w
        for col, ch in enumerate(self.cells):
            x = self.TOP[col]
            if x is None or not ch:
                continue
            p.drawText(QRectF(x * w - cw / 2, 12, cw, 54), Qt.AlignCenter, ch)
            if self.dot == col:
                p.drawText(QRectF(x * w + cw * 0.18, 12, cw * 0.6, 54), Qt.AlignCenter, ".")
        p.setFont(QFont("sans-serif", 9, QFont.Bold))
        for name, x in self.LAMPS.items():
            p.setPen(self.ON if name in self.lit else self.OFF)
            p.drawText(QRectF(x * w - 22, 76, 44, 22), Qt.AlignCenter, name)
        p.end()


class DmeWidget(QWidget):
    """Réplique de l'écran du DME, boutons virtuels et données simulées (en attendant X-Plane)."""

    def __init__(self, ctrl):
        super().__init__()
        self.ctrl = ctrl
        lay = QVBoxLayout(self)
        title = QLabel(f"<b>{ctrl.name}</b> <span style='color:#888'>— {ctrl.describe()}</span>")
        title.setWordWrap(True)
        lay.addWidget(title)
        self.screen = DmeScreen()
        lay.addWidget(self.screen)

        row = QHBoxLayout()
        for text, fn, tip in (("SEL", ctrl.press_sel, "ID → KT → MIN"),
                              ("PWR", ctrl.toggle_power, tr("marche / arrêt"))):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch()
        virtual_section(lay).addLayout(row)

        sim = QGroupBox(tr("Simulateur (en attendant X-Plane)"))
        self.sim_group = sim                         # grisé quand X-Plane est connecté
        g = QGridLayout(sim)
        self.signal = QCheckBox(tr("signal DME reçu"))
        self.signal.setChecked(True)
        self.dist = QDoubleSpinBox(decimals=1, maximum=999.9, singleStep=0.1, value=3.2,
                                   suffix=" NM")
        self.gs = QSpinBox(maximum=999, value=240, suffix=" kt")
        self.ident = QLineEdit("LIL")
        self.ident.setMaxLength(4)
        self.fly = QCheckBox(tr("voler vers la station"))
        self.fly.setToolTip(tr("la distance diminue selon la vitesse sol"))
        g.addWidget(self.signal, 0, 0, 1, 2)
        g.addWidget(QLabel(tr("Distance")), 1, 0)
        g.addWidget(self.dist, 1, 1)
        g.addWidget(QLabel(tr("Vitesse sol")), 2, 0)
        g.addWidget(self.gs, 2, 1)
        g.addWidget(QLabel(tr("Identifiant")), 3, 0)
        g.addWidget(self.ident, 3, 1)
        g.addWidget(self.fly, 4, 0, 1, 2)
        lay.addWidget(sim)
        for w, sig in ((self.signal, "toggled"), (self.dist, "valueChanged"),
                       (self.gs, "valueChanged"), (self.ident, "textChanged")):
            getattr(w, sig).connect(self._push)
        self._fly_timer = QTimer(self, interval=1000, timeout=self._fly_step)
        self.fly.toggled.connect(lambda on: self._fly_timer.start() if on else self._fly_timer.stop())
        self._push()

    def _push(self, *_):
        on = self.signal.isChecked()
        self.ctrl.set_sim(distance=self.dist.value() if on else None,
                          groundspeed=self.gs.value() if on else None,
                          ident=self.ident.text() if on else "")
        self.show_value(None)

    def _fly_step(self):
        self.dist.setValue(max(0.0, self.dist.value() - self.gs.value() / 3600))

    def show_value(self, _value):
        c = self.ctrl
        if not c.powered:
            self.screen.show([""] * 9, None, [], powered=False)
        elif c.testing:                              # test des segments : tout allumé
            self.screen.show(list("8888 8888"), None, DmeScreen.LAMPS)
        else:
            self.screen.show(*c.cellules())


class GaugeWidget(QWidget):
    """Jauge FDBUS : valeur indiquée par l'aiguille, état du module, valeur d'essai."""

    def __init__(self, ctrl):
        super().__init__()
        self.ctrl = ctrl
        lay = QVBoxLayout(self)
        title = QLabel(f"<b>{ctrl.gauge}</b> <span style='color:#888'>— {ctrl.describe()}</span>")
        title.setWordWrap(True)
        lay.addWidget(title)
        self.lcd = QLabel("—")
        self.lcd.setStyleSheet(LCD.replace("56px", "34px"))
        self.lcd.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.lcd)
        self.state = QLabel()
        self.state.setWordWrap(True)
        lay.addWidget(self.state)

        sim = QGroupBox(tr("Valeur d'essai (sans X-Plane)"))
        self.sim_group = sim                         # grisé quand X-Plane est connecté
        row = QHBoxLayout(sim)
        values = sorted(ctrl.calibration.points)
        span = values[-1] - values[0]
        self.test = QDoubleSpinBox(minimum=values[0], maximum=values[-1], decimals=0,
                                   singleStep=max(1, round(span / 50)), value=ctrl.rest,
                                   suffix=f" {ctrl.unit}" if ctrl.unit else "")
        self.test.valueChanged.connect(ctrl.set_value)
        rest = QPushButton(tr("Repos"))
        rest.clicked.connect(lambda: self.test.setValue(ctrl.rest))
        row.addWidget(self.test, 1)
        row.addWidget(rest)
        lay.addWidget(sim)
        self.show_value(None)

    def show_value(self, _value):
        c = self.ctrl
        v = c.shown_value
        self.lcd.setText("—" if v is None else format_value(v, c.unit))
        if c.problem:
            self.state.setText(f"<span style='color:#e55'>{c.problem}</span>")
        else:
            self.state.setText(tr("<span style='color:#4c4'>module {adresse} (type {type})</span>"
                                  " · moteur {moteur}").format(adresse=c.address,
                                                               type=c.module.type,
                                                               moteur=c.position))


class AutopilotWidget(QWidget):
    """Pilote automatique RJ : voyants du MCP, état des modes, boutons virtuels."""

    def __init__(self, ctrl):
        super().__init__()
        self.ctrl = ctrl
        lay = QVBoxLayout(self)
        title = QLabel(f"<b>{ctrl.name}</b> <span style='color:#888'>— {ctrl.describe()}</span>")
        title.setWordWrap(True)
        lay.addWidget(title)
        self.state = QLabel()
        self.state.setStyleSheet("font-size:20px; font-weight:bold; padding:4px;")
        lay.addWidget(self.state)
        self.alert = QLabel()
        self.alert.setStyleSheet("background:#f0a020; color:#1c1600; font-weight:bold;"
                                 " padding:6px 10px; border-radius:4px;")
        self.alert.hide()
        lay.addWidget(self.alert)
        self._alert_timer = QTimer(self, singleShot=True, interval=3000, timeout=self.alert.hide)
        grid = QGridLayout()
        self.lamps = {}
        for k, name in enumerate(ctrl.led_states()):
            lab = QLabel(name)
            lab.setAlignment(Qt.AlignCenter)
            lab.setMinimumHeight(32)             # sinon le texte est rogné par le padding
            lab.setStyleSheet(POS_OFF)
            grid.addWidget(lab, k // 8, k % 8)
            self.lamps[name] = lab
        lay.addWidget(QLabel(tr("Voyants du MCP")))
        lay.addLayout(grid)
        bgrid = QGridLayout()
        for k, name in enumerate(ctrl.buttons):
            b = QPushButton(name)
            b.setMinimumHeight(30)
            b.clicked.connect(lambda _=False, n=name: ctrl.press(n))
            bgrid.addWidget(b, k // 8, k % 8)
        virtual_section(lay).addLayout(bgrid)
        self.show_value(None)

    def show_value(self, _value):
        if self.ctrl.alert:                         # alerte : bandeau orange pendant 3 s
            self.alert.setText("⚠ " + self.ctrl.alert)
            self.alert.show()
            self._alert_timer.start()
            self.ctrl.alert = None
        self.state.setText(self.ctrl.summary())
        for name, on in self.ctrl.led_states().items():
            self.lamps[name].setStyleSheet(POS_ON if on else POS_OFF)


class RadioWidget(QWidget):
    """Façade de la radio : afficheurs ACTIVE / STANDBY, source choisie, voyants."""

    def __init__(self, ctrl):
        super().__init__()
        from ..hw import radio_airbus
        self.ctrl = ctrl
        lay = QVBoxLayout(self)
        title = QLabel(f"<b>{ctrl.name}</b> <span style='color:#888'>— {ctrl.describe()}</span>")
        title.setWordWrap(True)
        lay.addWidget(title)
        face = QGridLayout()
        self.source = QLabel()
        self.source.setStyleSheet("font-size:20px; font-weight:bold;")
        face.addWidget(self.source, 0, 0, 1, 2)
        self.lcds = {}
        for col, name in enumerate(("ACTIVE", "STANDBY")):
            face.addWidget(QLabel(f"<b>{name}</b>"), 1, col)
            lcd = QLabel()
            lcd.setStyleSheet(LCD.replace("56px", "40px"))
            lcd.setAlignment(Qt.AlignCenter)
            lcd.setMinimumHeight(72)
            face.addWidget(lcd, 2, col)
            self.lcds[name] = lcd
        lay.addLayout(face)
        lamps = QHBoxLayout()
        self.lamps = {}
        for name in radio_airbus.LEDS:
            lab = QLabel(name)
            lab.setAlignment(Qt.AlignCenter)
            lab.setMinimumHeight(32)
            lamps.addWidget(lab)
            self.lamps[name] = lab
        lay.addLayout(lamps)
        row = QHBoxLayout()
        for src in ctrl.sources:
            b = QPushButton(src.name)
            b.setMinimumHeight(30)
            b.clicked.connect(lambda _=False, n=src.name: ctrl.select(n))
            row.addWidget(b)
        b = QPushButton(tr("⇄ transfert"))
        b.setMinimumHeight(30)
        b.clicked.connect(ctrl.swap)
        row.addWidget(b)
        row.addStretch()
        virtual_section(lay).addLayout(row)
        self.show_value(None)

    def show_value(self, _value):
        texts, leds = self.ctrl.radio_display()
        self.source.setText(self.ctrl.selected.name if self.ctrl.powered else tr("radio éteinte"))
        for name, lcd in self.lcds.items():
            lcd.setText(texts.get(name, "") or " ")
        for name, lab in self.lamps.items():
            lab.setStyleSheet(POS_ON if leds.get(name) else POS_OFF)


class KeypadWidget(QWidget):
    """Clavier (CDU) : dernière touche appuyée et clavier virtuel cliquable."""

    def __init__(self, ctrl, show_lsk=True):
        super().__init__()
        self.ctrl = ctrl
        lay = _titled(self, ctrl)
        self.last = QLabel(tr("Appuyez sur une touche du CDU…"))
        self.last.setStyleSheet(LCD.replace("56px", "24px"))
        self.last.setMinimumHeight(52)
        lay.addWidget(self.last)
        keys_lay = virtual_section(lay)
        for title, names in usbfmc.LAYOUT.items():
            names = [n for n in names if n in ctrl.keys]
            if not names or (title.startswith("Lignes") and not show_lsk):
                continue
            keys_lay.addWidget(QLabel(f"<i>{langues.tr(title)}</i>"))
            grid = QGridLayout()
            grid.setSpacing(3)
            per_row = 6 if title.startswith("Lignes") else 15
            for k, name in enumerate(names):
                b = QPushButton(name)
                b.setMinimumHeight(30)
                b.setToolTip(ctrl.keys[name])
                b.clicked.connect(lambda _=False, n=name: ctrl.press(n))
                grid.addWidget(b, k // per_row, k % per_row)
            keys_lay.addLayout(grid)

    def show_value(self, value):
        if value:
            key = str(value).split(" (")[0]
            self.last.setText(f"{value}  →  {self.ctrl.keys.get(key, '')}")


class CduScreenWidget(QWidget):
    """Écran du CDU dessiné comme dans l'avion, et réglage de l'écran physique du CDU
    (sortie vidéo, cadrage), gardé dans config/ecrans.yaml."""

    LINE = 30            # hauteur d'une ligne de l'écran (px)
    WIDTH = 24 * 26      # 24 colonnes

    def __init__(self, ctrl, keypad=None):
        """Avec `keypad`, les 12 touches LSK sont placées de part et d'autre de l'écran,
        alignées sur les lignes de données (lignes 2, 4 … 12)."""
        super().__init__()
        self.ctrl = ctrl
        outer = QVBoxLayout(self)
        grid = QGridLayout()
        grid.setVerticalSpacing(0)
        grid.setHorizontalSpacing(10)
        rows = getattr(ctrl, "rows", 16)
        self.screen = CduCanvas(ctrl)
        self.screen.setFixedSize(self.WIDTH + 20, rows * self.LINE)
        grid.addWidget(self.screen, 0, 1, rows, 1)
        for row in range(rows):
            grid.setRowMinimumHeight(row, self.LINE)
        if keypad is not None:
            for n in range(1, 7):
                for side, col in (("L", 0), ("R", 2)):
                    name = f"LSK{n}{side}"
                    if name not in keypad.keys:
                        continue
                    b = QPushButton("—")
                    b.setFixedSize(64, self.LINE - 2)
                    b.setToolTip(f"{name} : {keypad.keys[name]}")
                    b.clicked.connect(lambda _=False, k=name: keypad.press(k))
                    grid.addWidget(b, 2 * n, col)
        grid.setColumnStretch(3, 1)
        outer.addLayout(grid)
        self._build_physical(outer)

    # ------------------------------------------------------------ écran physique
    def _build_physical(self, outer):
        self.key = f"cdu{self.ctrl.side}"
        self.setups = screens.load_screens()
        setup = self.setups.get(self.key, screens.ScreenSetup())
        self.window = CduDisplayWindow(self.ctrl, self)
        box = QGroupBox(tr("Écran physique du CDU"))
        g = QGridLayout(box)
        self.output = QComboBox()
        self.output.addItem(tr("aucun"), "")
        for name, label in screen_names():
            self.output.addItem(label, name)
        if setup.output and self.output.findData(setup.output) < 0:
            self.output.addItem(tr("{sortie} (absent)").format(sortie=setup.output), setup.output)
        self.output.setCurrentIndex(max(0, self.output.findData(setup.output)))
        g.addWidget(QLabel(tr("Sortie vidéo")), 0, 0)
        g.addWidget(self.output, 0, 1, 1, 3)
        self.margins = []
        for k, label in enumerate((tr("Marge gauche"), tr("Marge haute"), tr("Marge droite"),
                                   tr("Marge basse"))):
            spin = QSpinBox(maximum=2000, suffix=" px", value=setup.margins[k])
            spin.setToolTip(tr("pour faire tomber l'image dans la découpe de la façade"))
            g.addWidget(QLabel(label), 1 + k // 2, (k % 2) * 2)
            g.addWidget(spin, 1 + k // 2, (k % 2) * 2 + 1)
            self.margins.append(spin)
        self.test_card = QCheckBox(tr("Mire de réglage (cadre et grille)"))
        g.addWidget(self.test_card, 3, 0, 1, 4)
        self.state = QLabel()
        g.addWidget(self.state, 4, 0, 1, 4)
        outer.addWidget(box)
        self.output.currentIndexChanged.connect(self._changed)
        for spin in self.margins:
            spin.valueChanged.connect(self._changed)
        self.test_card.toggled.connect(self.window.canvas.set_test_card)
        self._apply(save=False)

    def _changed(self, *_):
        self._apply(save=True)

    def _apply(self, save):
        output = self.output.currentData() or ""
        margins = [s.value() for s in self.margins]
        self.window.canvas.set_margins(margins)
        if save:
            self.setups[self.key] = screens.ScreenSetup(output, margins)
            screens.save_screens(self.setups)
        if not output:
            self.window.hide()
            self.state.setText(tr("<span style='color:#888'>pas d'écran physique</span>"))
        elif self.window.place(output):
            self.state.setText(tr("<span style='color:#4c4'>affiché sur {sortie}</span>")
                               .format(sortie=output))
        else:
            self.state.setText(tr("<span style='color:#e55'>sortie {sortie} absente</span>")
                               .format(sortie=output))

    def show_value(self, _value):
        self.screen.update()
        self.window.canvas.update()
