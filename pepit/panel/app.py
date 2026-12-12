"""Application « panneau virtuel » : lit la configuration, connecte les cartes, affiche les instruments.

Lancement : .venv/bin/python -m pepit.panel [config/avions/rj85-simule | dossier d'avion | fichier .yaml]
"""

import html
import logging
import os
import sys
import time

from PySide6.QtCore import QRectF, QSettings, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog,
                               QGridLayout, QGroupBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
                               QMainWindow,
                               QMenu, QPushButton, QScrollArea, QSpinBox, QSplitter,
                               QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from ..gui import erreurs
from ..logic import config
from ..hw import dme as dme_hw
from ..logic.controls import Encoder, OctalDigits, Selector, SpeedEncoder, Switch
from ..logic.dme_indicator import DmeIndicator
from ..logic.gauges import Gauge
from ..logic.throttle import ThrottleAxis
from ..logic.iocp_outputs import IocpOutputs
from ..logic.iocp_inputs import IocpInputs
from ..gui.fdbus_view import format_value
from ..hw import usbfmc
from ..logic.radio_panel import RadioPanel
from ..logic.sim_controls import Commands, Keypad, SimLeds
from ..logic.cdu_screen import CduScreen
from ..logic.ufmc_screen import UfmcScreen
from ..hw import screens
from .cdu_display import CduCanvas, CduDisplayWindow, screen_names
from .annonces import AnnoncesWidget
from .planche import PlancheWidget
from .sommaire import COULEURS, Sommaire, legende
from ..logic import sommaire
from ..logic.annunciator_panel import AnnunciatorPanel
from ..logic.planche import Planche
from ..logic.rj_autopilot import RjAutopilot
from ..gui.qtenv import prepare
from ..gui.winstate import remember
from ..logic.engine import Engine
from ..logic import profiles
from ..sim import adresse, launcher
from ..sim.balise import Balise
from .liaison import CLE as CLE_ADRESSE, LiaisonDialog

LCD = ("background:#111; color:#ffb000; font-family:monospace; font-size:56px;"
       " font-weight:bold; padding:6px 18px; border:2px solid #444; border-radius:6px;")
POS_ON = "background:#2e9e44; color:white; font-weight:bold; padding:6px 14px; border-radius:4px;"
POS_OFF = "background:#3a3f47; color:#9aa; padding:6px 14px; border-radius:4px;"

log = logging.getLogger(__name__)
PROFIL_INVALIDE = "Profil invalide"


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


def dme_cells(ctrl):
    """État de l'indicateur → (9 caractères, colonne du point, voyants allumés)."""
    left, right, lit = ctrl.fields()
    cells, dot = [""] * 9, None
    if left is None:
        cells[1:4] = list("---")
    else:
        if left < dme_hw.TENTHS_BELOW_NM:            # dixième affiché, point après l'unité
            digits = str(round(left * 10))
            digits = digits.rjust(2, "0")
            dot = 3 - 1
        else:                                        # entier tronqué au-delà de 200 NM
            digits = str(int(left))
        digits = digits[-4:]
        cells[4 - len(digits):4] = list(digits)
    if right is None:
        cells[6:9] = list("---")
    else:
        text = right.ljust(4) if ctrl.mode == "ID" else right.rjust(4)
        cells[5:9] = list(text[:4])
    return cells, dot, [x for x in lit.values() if x]


def virtual_section(parent_layout):
    """Section « Commandes virtuelles » repliable, fermée par défaut ; retourne son layout."""
    box = QGroupBox("Commandes virtuelles (remplacent le matériel)")
    box.setCheckable(True)
    box.setChecked(False)
    outer = QVBoxLayout(box)
    inner = QWidget()
    inner.setVisible(False)
    box.toggled.connect(inner.setVisible)
    outer.addWidget(inner)
    parent_layout.addWidget(box)
    return QVBoxLayout(inner)


def readable(command):
    """« laminar/B738/autopilot/lvl_chg_press » → « LVL CHG » ; plusieurs commandes
    (une liste) → « LANDING 01 LIGHT ON + LANDING 02 LIGHT ON »."""
    if isinstance(command, (list, tuple)):
        return " + ".join(readable(c) for c in command if c)
    name = command.rsplit("/", 1)[-1]
    for suffix in ("_press", "_toggle"):
        if name.endswith(suffix):
            name = name[:-len(suffix)]
    return name.replace("_", " ").upper()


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
                              ("PWR", ctrl.toggle_power, "marche / arrêt")):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch()
        virtual_section(lay).addLayout(row)

        sim = QGroupBox("Simulateur (en attendant X-Plane)")
        self.sim_group = sim                         # grisé quand X-Plane est connecté
        g = QGridLayout(sim)
        self.signal = QCheckBox("signal DME reçu")
        self.signal.setChecked(True)
        self.dist = QDoubleSpinBox(decimals=1, maximum=999.9, singleStep=0.1, value=3.2,
                                   suffix=" NM")
        self.gs = QSpinBox(maximum=999, value=240, suffix=" kt")
        self.ident = QLineEdit("LIL")
        self.ident.setMaxLength(4)
        self.fly = QCheckBox("voler vers la station")
        self.fly.setToolTip("la distance diminue selon la vitesse sol")
        g.addWidget(self.signal, 0, 0, 1, 2)
        g.addWidget(QLabel("Distance"), 1, 0)
        g.addWidget(self.dist, 1, 1)
        g.addWidget(QLabel("Vitesse sol"), 2, 0)
        g.addWidget(self.gs, 2, 1)
        g.addWidget(QLabel("Identifiant"), 3, 0)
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
            self.screen.show(*dme_cells(c))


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

        sim = QGroupBox("Valeur d'essai (sans X-Plane)")
        self.sim_group = sim                         # grisé quand X-Plane est connecté
        row = QHBoxLayout(sim)
        values = sorted(ctrl.calibration.points)
        span = values[-1] - values[0]
        self.test = QDoubleSpinBox(minimum=values[0], maximum=values[-1], decimals=0,
                                   singleStep=max(1, round(span / 50)), value=ctrl.rest,
                                   suffix=f" {ctrl.unit}" if ctrl.unit else "")
        self.test.valueChanged.connect(ctrl.set_value)
        rest = QPushButton("Repos")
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
            self.state.setText(f"<span style='color:#4c4'>module {c.address} (type {c.module.type})"
                               f"</span> · moteur {c.position}")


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
        lay.addWidget(QLabel("Voyants du MCP"))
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
        b = QPushButton("⇄ transfert")
        b.setMinimumHeight(30)
        b.clicked.connect(ctrl.swap)
        row.addWidget(b)
        row.addStretch()
        virtual_section(lay).addLayout(row)
        self.show_value(None)

    def show_value(self, _value):
        texts, leds = self.ctrl.radio_display()
        self.source.setText(self.ctrl.selected.name if self.ctrl.powered else "radio éteinte")
        for name, lcd in self.lcds.items():
            lcd.setText(texts.get(name, "") or " ")
        for name, lab in self.lamps.items():
            lab.setStyleSheet(POS_ON if leds.get(name) else POS_OFF)


def _titled(widget, ctrl):
    lay = QVBoxLayout(widget)
    title = QLabel(f"<b>{ctrl.name}</b> <span style='color:#888'>— {ctrl.describe()}</span>")
    title.setWordWrap(True)
    lay.addWidget(title)
    return lay


class KeypadWidget(QWidget):
    """Clavier (CDU) : dernière touche appuyée et clavier virtuel cliquable."""

    def __init__(self, ctrl, show_lsk=True):
        super().__init__()
        self.ctrl = ctrl
        lay = _titled(self, ctrl)
        self.last = QLabel("Appuyez sur une touche du CDU…")
        self.last.setStyleSheet(LCD.replace("56px", "24px"))
        self.last.setMinimumHeight(52)
        lay.addWidget(self.last)
        keys_lay = virtual_section(lay)
        for title, names in usbfmc.LAYOUT.items():
            names = [n for n in names if n in ctrl.keys]
            if not names or (title.startswith("Lignes") and not show_lsk):
                continue
            keys_lay.addWidget(QLabel(f"<i>{title}</i>"))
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
        box = QGroupBox("Écran physique du CDU")
        g = QGridLayout(box)
        self.output = QComboBox()
        self.output.addItem("aucun", "")
        for name, label in screen_names():
            self.output.addItem(label, name)
        if setup.output and self.output.findData(setup.output) < 0:
            self.output.addItem(f"{setup.output} (absent)", setup.output)
        self.output.setCurrentIndex(max(0, self.output.findData(setup.output)))
        g.addWidget(QLabel("Sortie vidéo"), 0, 0)
        g.addWidget(self.output, 0, 1, 1, 3)
        self.margins = []
        for k, label in enumerate(("Marge gauche", "Marge haute", "Marge droite", "Marge basse")):
            spin = QSpinBox(maximum=2000, suffix=" px", value=setup.margins[k])
            spin.setToolTip("pour faire tomber l'image dans la découpe de la façade")
            g.addWidget(QLabel(label), 1 + k // 2, (k % 2) * 2)
            g.addWidget(spin, 1 + k // 2, (k % 2) * 2 + 1)
            self.margins.append(spin)
        self.test_card = QCheckBox("Mire de réglage (cadre et grille)")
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
            self.state.setText("<span style='color:#888'>pas d'écran physique</span>")
        elif self.window.place(output):
            self.state.setText(f"<span style='color:#4c4'>affiché sur {output}</span>")
        else:
            self.state.setText(f"<span style='color:#e55'>sortie {output} absente</span>")

    def show_value(self, _value):
        self.screen.update()
        self.window.canvas.update()


class SimLedsWidget(QWidget):
    """Voyants qui suivent des datarefs X-Plane."""

    def __init__(self, ctrl):
        super().__init__()
        self.ctrl = ctrl
        lay = _titled(self, ctrl)
        grid = QGridLayout()
        self.lamps = {}
        for k, name in enumerate(ctrl.leds):
            lab = QLabel(name)
            lab.setAlignment(Qt.AlignCenter)
            lab.setMinimumHeight(32)
            lab.setToolTip(ctrl.leds[name])
            grid.addWidget(lab, k // 8, k % 8)
            self.lamps[name] = lab
        lay.addLayout(grid)
        lay.addStretch()
        self.show_value(None)

    def show_value(self, _value):
        for name, on in self.ctrl.led_states().items():
            self.lamps[name].setStyleSheet(POS_ON if on else POS_OFF)


class ModesWidget(QWidget):
    """Modes d'une carte : le mode en cours, et un bouton par mode (essai sans le boîtier)."""

    def __init__(self, ctrl):
        super().__init__()
        self.ctrl = ctrl
        lay = _titled(self, ctrl)
        self.actuel = QLabel(ctrl.value)
        self.actuel.setStyleSheet("font-size:22px; font-weight:bold; padding:4px;")
        lay.addWidget(self.actuel)
        ligne = QHBoxLayout()
        self.boutons = {}
        for m in ctrl.modes:
            b = QPushButton(m)
            b.setCheckable(True)
            b.setChecked(m == ctrl.value)
            b.clicked.connect(lambda _=False, m=m: ctrl.aller(m))
            entrees = ", ".join(f"{i} → {c}" for i, c in ctrl.regles.get(m, {}).items())
            b.setToolTip(f"En mode {m}, changer de mode : entrée {entrees}" if entrees
                         else f"Mode {m}")
            ligne.addWidget(b)
            self.boutons[m] = b
        virtual_section(lay).addLayout(ligne)
        lay.addStretch()

    def show_value(self, value):
        self.actuel.setText(str(value))
        for m, b in self.boutons.items():
            b.setChecked(m == value)


class CommandsWidget(QWidget):
    """Poussoirs reliés à des commandes : dernier appui et boutons virtuels."""

    def __init__(self, ctrl):
        super().__init__()
        self.ctrl = ctrl
        lay = _titled(self, ctrl)
        self.last = QLabel("—")
        self.last.setStyleSheet("font-size:18px; font-weight:bold; padding:4px;")
        lay.addWidget(self.last)
        grid = QGridLayout()
        for k, (index, cmd) in enumerate(ctrl.commands.items()):
            b = QPushButton(readable(cmd))
            b.setMinimumHeight(30)
            b.setToolTip(f"entrée {index} : "
                         + (cmd if isinstance(cmd, str) else ", puis ".join(cmd)))
            b.clicked.connect(lambda _=False, i=index: ctrl.press(i))
            grid.addWidget(b, k // 7, k % 7)
        virtual_section(lay).addLayout(grid)
        lay.addStretch()

    def show_value(self, value):
        if value:
            texte = str(value).split(" (")[0]          # « wipers_up + wipers2_up »
            self.last.setText("dernier appui : " + " + ".join(readable(t) for t in texte.split(" + ")))


class ControlWidget(QWidget):
    """Affichage d'une commande selon son type."""

    def __init__(self, ctrl):
        super().__init__()
        self.ctrl = ctrl
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        out = " → ".join(x for x in (ctrl.display and f"afficheur {ctrl.display}",
                                      ctrl.led and f"voyant {ctrl.led}") if x)
        title = QLabel(f"<b>{ctrl.name}</b> <span style='color:#888'>— {ctrl.describe()}"
                       + (f" — sortie : {out}" if out else "") + "</span>")
        title.setWordWrap(True)               # sinon la fenêtre s'élargit pour tout afficher
        lay.addWidget(title)
        if isinstance(ctrl, (OctalDigits, Encoder)):
            self.lcd = QLabel("----")
            self.lcd.setStyleSheet(LCD if isinstance(ctrl, OctalDigits)
                                   else LCD.replace("56px", "34px"))
            self.lcd.setAlignment(Qt.AlignCenter)
            lay.addWidget(self.lcd)
        elif isinstance(ctrl, Selector):
            row = QHBoxLayout()
            # affichage dans l'ordre physique habituel : défaut à gauche
            self.pos = {}
            for name in [ctrl.default] + list(reversed(list(ctrl.positions))):
                lab = QLabel(name)
                lab.setStyleSheet(POS_OFF)
                row.addWidget(lab)
                self.pos[name] = lab
            row.addStretch()
            lay.addLayout(row)
        elif isinstance(ctrl, Switch):
            self.ind = QLabel("—")
            self.ind.setStyleSheet(POS_OFF)
            lay.addWidget(self.ind)
        elif isinstance(ctrl, IocpOutputs):
            self.lcd = QLabel(ctrl.summary())
            self.lcd.setStyleSheet(LCD.replace("56px", "22px"))
            self.lcd.setWordWrap(True)
            lay.addWidget(self.lcd)
        elif isinstance(ctrl, IocpInputs):              # la dernière entrée reçue
            self.lcd = QLabel("rien reçu de la carte")
            self.lcd.setStyleSheet(LCD.replace("56px", "15px"))
            self.lcd.setMinimumHeight(70)
            self.lcd.setWordWrap(True)
            lay.addWidget(self.lcd)
        elif isinstance(ctrl, ThrottleAxis):
            self.lcd = QLabel("— %")
            self.lcd.setStyleSheet(LCD.replace("56px", "34px"))
            self.lcd.setAlignment(Qt.AlignCenter)
            lay.addWidget(self.lcd)
            self.detail = QLabel("manette pas encore lue")
            lay.addWidget(self.detail)

    def show_value(self, value):
        if isinstance(self.ctrl, SpeedEncoder):
            self.lcd.setText(f"IAS {value}" if self.ctrl.mode == "IAS" else f"M .{value:02d}")
        elif isinstance(self.ctrl, Encoder):
            shown, _ = self.ctrl.shown(value)        # min_digits, blank_when, blank_unless
            width = len(str(self.ctrl.max)) if self.ctrl.leading_zeros else 0
            if shown is None:
                self.lcd.setText("")
            elif isinstance(shown, int) and width:
                self.lcd.setText(f"{shown:0{width}d}")
            else:
                self.lcd.setText(str(shown))
        elif isinstance(self.ctrl, OctalDigits):
            self.lcd.setText(value)
        elif isinstance(self.ctrl, Selector):
            for name, lab in self.pos.items():
                lab.setStyleSheet(POS_ON if name == value else POS_OFF)
        elif isinstance(self.ctrl, Switch):
            self.ind.setText("ON" if value else "OFF")
            self.ind.setStyleSheet(POS_ON if value else POS_OFF)
        elif isinstance(self.ctrl, IocpOutputs):
            self.lcd.setText(self.ctrl.summary())
        elif isinstance(self.ctrl, IocpInputs):
            self.lcd.setText(str(value))
        elif isinstance(self.ctrl, ThrottleAxis) and self.ctrl.ratio is not None:
            c = self.ctrl
            self.lcd.setText(f"{c.ratio * 100:.0f} %")
            zone = ("OFF : carburant coupé" if c.cutoff
                    else "derrière le cran (ralenti)" if (c.position - c.idle) * (c.full - c.idle) < 0
                    else "plein gaz" if c.ratio >= 1 else "")
            if c.cutoff:
                self.lcd.setText("OFF")
            self.detail.setText(f"position {c.position:.3f}  (ralenti {c.idle:g},"
                                f" plein gaz {c.full:g})  {zone}")


class _ListeProfils(QComboBox):
    """Liste des profils relue à chaque ouverture : un dossier créé, renommé ou supprimé à
    la main dans config/avions/ y apparaît sans relancer Pepit."""

    def __init__(self, relire):
        super().__init__()
        self._relire = relire

    def showPopup(self):
        self._relire()
        super().showPopup()


class PanelWindow(QMainWindow):
    # profil changé (choix dans la liste, avion chargé, autre lanceur) : chemin du dossier
    profile_changed = Signal(str)

    def __init__(self, path, hub=None):
        super().__init__()
        self.path = path
        self.hub = hub            # cartes partagées avec le banc (None : le moteur ouvre les siennes)
        self.engine = None
        self.widgets = {}
        self.settings = QSettings("pepit", "app")
        self._aircraft = ""       # dernier avion vu dans X-Plane (choix automatique du profil)
        self._xplane = None       # X-Plane lancé par Pepit (processus)
        self.balise = Balise()    # X-Plane qui s'annoncent sur le réseau (ou sur cette machine)
        self.annonces = []
        self.choix = None         # où joindre X-Plane (sim/adresse.Choix)
        self._profil_sim = (adresse.LOCALE, adresse.PORT)   # host et port écrits dans le profil
        self.setWindowTitle(f"Pepit — simulateur ({path})")
        remember(self, "cockpit_virtuel", (1200, 700))   # position et taille mémorisées

        central = QWidget()
        self.root = QVBoxLayout(central)
        tools = QHBoxLayout()
        tools.addWidget(QLabel("Profil :"))
        self.profile_box = _ListeProfils(self._fill_profiles)
        self.profile_box.setToolTip("Dossier de config/avions/ : cartes, instruments et liaison"
                                    " de cet avion")
        self.profile_box.activated.connect(self._profile_chosen)
        tools.addWidget(self.profile_box)
        self.auto = QCheckBox("Changer de profil avec l'avion d'X-Plane")
        self.auto.setToolTip("Coché : quand X-Plane charge un autre avion, Pepit passe tout seul"
                             " au profil de cet avion (celui dont le sim.yaml dit « avion: C172 »)."
                             "\nDécoché : le profil choisi dans la liste reste, quel que soit"
                             " l'avion.")
        self.auto.setChecked(self.settings.value("simulateur/profil_auto", True, bool))
        self.auto.toggled.connect(lambda on: self.settings.setValue("simulateur/profil_auto", on))
        tools.addWidget(self.auto)
        self.nouveau_btn = QPushButton("Nouveau profil…")
        self.nouveau_btn.setToolTip("Crée le profil de l'avion chargé dans X-Plane : l'assistant"
                                    " de la page Cartes y mettra ses commandes")
        self.nouveau_btn.clicked.connect(self.nouveau_profil)
        tools.addWidget(self.nouveau_btn)
        tools.addStretch()
        self.xplane_btn = QPushButton("Lancer X-Plane")
        self.xplane_btn.clicked.connect(self.launch_xplane)
        tools.addWidget(self.xplane_btn)
        pick = QToolButton()
        pick.setText("Réglages X-Plane")
        pick.setPopupMode(QToolButton.InstantPopup)
        pick.setToolTip("Où est X-Plane : son exécutable, ou la machine du réseau qui le fait"
                        " tourner")
        menu = QMenu(pick)
        menu.addAction("Exécutable d'X-Plane…", self._pick_xplane)
        menu.addAction("Adresse d'X-Plane (autre machine du réseau)…", self.regler_adresse)
        pick.setMenu(menu)
        tools.addWidget(pick)
        reload_btn = QPushButton("Relire le profil")
        reload_btn.setToolTip("Pepit relit déjà tout seul un fichier du profil modifié dans un"
                              " éditeur. Ce bouton force la relecture (après avoir corrigé une"
                              " erreur, par exemple) et rouvre les cartes.")
        reload_btn.clicked.connect(self.load)
        tools.addWidget(reload_btn)
        self.root.addLayout(tools)
        self.cards_label = QLabel()
        self.cards_label.setTextFormat(Qt.RichText)
        self.cards_label.setWordWrap(True)
        self.root.addWidget(self.cards_label)

        # les instruments : une liste à gauche (elle défile, quel que soit leur nombre),
        # la vue de l'instrument choisi à droite
        self.pages = {}                   # instrument -> sa vue
        self.sommaire = Sommaire()
        self.sommaire.choisi.connect(self._choisir)
        self.sommaire.setContextMenuPolicy(Qt.CustomContextMenu)
        self.sommaire.customContextMenuRequested.connect(self._menu_instrument)
        self.stack = QStackedWidget()
        side = QWidget()
        side_lay = QVBoxLayout(side)
        side_lay.setContentsMargins(0, 0, 0, 0)
        side_lay.addWidget(self.sommaire, 1)
        legend = QLabel(legende())
        legend.setWordWrap(True)
        legend.setStyleSheet("padding:2px 4px;")
        side_lay.addWidget(legend)
        self.split = QSplitter(Qt.Horizontal)
        self.split.addWidget(side)
        self.split.addWidget(self.stack)
        self.split.setStretchFactor(1, 1)
        self.split.setSizes([240, 960])
        state = self.settings.value("simulateur/separateur")
        if state is not None:
            self.split.restoreState(state)
        self.split.splitterMoved.connect(
            lambda *_: self.settings.setValue("simulateur/separateur", self.split.saveState()))
        self.root.addWidget(self.split, 1)

        # le journal, replié par défaut : la hauteur va aux instruments
        self.log_btn = QToolButton()
        self.log_btn.setCheckable(True)
        self.log_btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.log_btn.setAutoRaise(True)
        self.log = QListWidget()
        self.log.setMaximumHeight(160)
        self._unseen = 0                  # messages arrivés journal replié
        self.log_btn.toggled.connect(self._show_log)
        self.root.addWidget(self.log_btn)
        self.root.addWidget(self.log)
        self.log_btn.setChecked(self.settings.value("simulateur/journal", False, bool))
        self._show_log(self.log_btn.isChecked())
        self.setCentralWidget(central)

        self.tick = QTimer(self, interval=20, timeout=self._step)
        self.retry = QTimer(self, interval=2000, timeout=self._connect)
        self.watch = QTimer(self, interval=2000, timeout=self._watch_xplane)
        self._fill_profiles()
        self._watch_xplane()
        self.watch.start()
        self.load()

    # ------------------------------------------------------------ profils
    def _fill_profiles(self):
        """Trois rubriques titrées : vos avions d'X-Plane, les avions simulés par Pepit seul
        (RJ85), les exemples fournis."""
        tous = profiles.list_profiles()
        self.profiles = [p for r in profiles.RUBRIQUES for p in tous if profiles.rubrique(p) == r]
        self.profile_box.clear()
        modele = self.profile_box.model()
        for r in profiles.RUBRIQUES:
            membres = [p for p in self.profiles if profiles.rubrique(p) == r]
            if not membres:
                continue
            self.profile_box.addItem(r.upper())                  # titre : pas choisissable
            titre = modele.item(self.profile_box.count() - 1)
            titre.setEnabled(False)
            f = titre.font()
            f.setBold(True)
            titre.setFont(f)
            for p in membres:
                planes = f"  ({', '.join(p.aircraft)})" if p.aircraft else ""
                self.profile_box.addItem(p.name + planes, p.path)
        self._sync_box()

    def _sync_box(self):
        for i in range(self.profile_box.count()):
            path = self.profile_box.itemData(i)
            if path and profiles.same(path, self.path):
                self.profile_box.setCurrentIndex(i)
                return
        absent = not os.path.isdir(self.path if os.path.isabs(self.path)
                                   else os.path.join(profiles.ROOT, self.path))
        self.profile_box.addItem(self.path + ("  — dossier introuvable" if absent else ""),
                                 self.path)              # dossier hors de config/avions, ou parti
        self.profile_box.setCurrentIndex(self.profile_box.count() - 1)

    def _profile_chosen(self, index):
        path = self.profile_box.itemData(index)
        if path and not profiles.same(path, self.path):
            self.set_profile(path)

    def set_profile(self, path):
        """Change de profil d'avion (dossier de config/avions/) et le recharge."""
        self.path = path
        self.setWindowTitle(f"Pepit — simulateur ({path})")
        self._sync_box()
        self.load()
        self.profile_changed.emit(path)

    def _follow_aircraft(self):
        """X-Plane a chargé un autre avion : prendre son profil, s'il y en a un.
        Vrai si le profil a changé."""
        plane = self.engine.aircraft if self.engine else ""
        if not plane or plane == self._aircraft:
            return False              # rien de reçu (moteur rechargé, X-Plane absent) ou inchangé
        self._aircraft = plane
        self._nouveau_texte()
        if not self.auto.isChecked():
            return False
        target = profiles.profile_for(plane, self.profiles)
        if target is None:
            self._log(f"avion {plane} : aucun profil ne le déclare (sim.yaml, « avion: »),"
                      " profil inchangé ; « Créer le profil du " + plane + " » en haut")
        elif not profiles.same(target.path, self.path):
            self._log(f"avion {plane} chargé dans X-Plane : profil {target.name}")
            self.set_profile(target.path)
            return True
        return False

    def _nouveau_texte(self):
        """« Créer le profil du C172… » quand l'avion chargé n'a pas encore de profil."""
        plane = self._aircraft
        manque = bool(plane) and profiles.profile_for(plane, self.profiles) is None
        self.nouveau_btn.setText(f"Créer le profil du {plane}…" if manque else "Nouveau profil…")
        self.nouveau_btn.setStyleSheet("font-weight:bold; color:#f0c040;" if manque else "")

    def nouveau_profil(self):
        """Crée le profil de l'avion chargé dans X-Plane (ou d'un code OACI saisi) et le
        charge : l'assistant de la page Cartes y écrira ses commandes."""
        plane = self._aircraft or (self.engine.aircraft if self.engine else "")
        if not plane:
            plane, ok = QInputDialog.getText(
                self, "Nouveau profil", "X-Plane ne dit pas quel avion est chargé.\n"
                "Code OACI de l'avion (C172, B738, B462…) :")
            if not ok:
                return
        nom, ok = QInputDialog.getText(
            self, "Nouveau profil",
            f"Profil de l'avion {plane.upper()}. Nom du dossier (config/avions/…) :",
            text=plane.strip().lower())
        if not ok:
            return
        try:
            path = profiles.creer(plane, nom)
        except (ValueError, OSError) as e:
            erreurs.signaler(str(e), titre="Nouveau profil")
            return
        self._log(f"profil créé : {path} (avion {plane.upper()})")
        self._fill_profiles()
        self.set_profile(path)
        self._nouveau_texte()

    # ------------------------------------------------------------ X-Plane
    def xplane_path(self):
        return self.settings.value("xplane", "") or launcher.find()

    def reglage_adresse(self):
        return str(self.settings.value(CLE_ADRESSE, adresse.AUTO) or adresse.AUTO)

    def _choisir_adresse(self):
        """Où joindre X-Plane, d'après le réglage, les balises entendues et le profil."""
        self.annonces = self.balise.poll()
        self.choix = adresse.choisir(self.reglage_adresse(), self.annonces, self._profil_sim)
        return self.choix

    def _suivre_adresse(self):
        """X-Plane trouvé ailleurs, ou réglage changé : la liaison suit, sans relire le profil."""
        choix = self._choisir_adresse()
        if self.engine and self.engine.changer_adresse(*choix.cle):
            self._log(f"X-Plane : {choix} ({choix.pourquoi})")
            self._show_status()

    def regler_adresse(self):
        d = LiaisonDialog(self, self.reglage_adresse(), lambda: self.balise.poll())
        if d.exec():
            self.settings.setValue(CLE_ADRESSE, d.reglage())
            self._suivre_adresse()
            self._watch_xplane()

    def _watch_xplane(self):
        if self._xplane is not None and self._xplane.poll() is not None:
            self._xplane = None                    # X-Plane lancé par Pepit puis quitté
        self._suivre_adresse()
        path = self.xplane_path()
        if self.choix is not None and not self.choix.local:      # X-Plane sur un autre PC
            self.xplane_btn.setText(f"X-Plane sur {self.choix}")
            self.xplane_btn.setEnabled(False)
            self.xplane_btn.setToolTip(f"X-Plane tourne sur une autre machine ({self.choix.pourquoi}) :"
                                       " lancez-le là-bas. Réglage : bouton « Réglages X-Plane ».")
        elif launcher.running(path) or (self.engine and self.engine.sim_connected):
            self.xplane_btn.setText("X-Plane est lancé")
            self.xplane_btn.setEnabled(False)
            self.xplane_btn.setToolTip(path)
        elif not launcher.usable(path):
            self.xplane_btn.setText("Lancer X-Plane")
            self.xplane_btn.setEnabled(False)
            self.xplane_btn.setToolTip("X-Plane introuvable : choisissez son exécutable (bouton « Réglages X-Plane »)")
        else:
            self.xplane_btn.setText("Lancer X-Plane")
            self.xplane_btn.setEnabled(True)
            self.xplane_btn.setToolTip(path)

    def launch_xplane(self):
        path = self.xplane_path()
        if launcher.running(path):
            self._log("X-Plane tourne déjà")
            return
        try:
            self._xplane = launcher.launch(path)
        except OSError as e:
            self._log(f"X-Plane : impossible de le lancer ({e})")
            return
        self._log(f"X-Plane lancé ({path}) ; la liaison se fera quand il aura fini de charger")
        self._watch_xplane()

    def _pick_xplane(self):
        start = self.xplane_path() or launcher.CANDIDATES[0]
        path, _ = QFileDialog.getOpenFileName(self, "Exécutable d'X-Plane",
                                              os.path.expanduser(start))
        if path:
            if not launcher.usable(path):
                self._log(f"{path} n'est pas un exécutable")
                return
            self.settings.setValue("xplane", path)
            self._log(f"X-Plane : {path}")
            self._watch_xplane()

    def _clear_body(self):
        """Retire les vues des instruments ; rend l'instrument affiché (pour le retrouver)."""
        current = self.sommaire.choix() or self.settings.value("simulateur/instrument")
        self.sommaire.remplir([])
        for w in self.pages.values():
            self.stack.removeWidget(w)
            w.deleteLater()
        self.pages.clear()
        return current

    def _menu_instrument(self, pos):
        """Clic droit sur un instrument de la liste : son fichier, relire le profil."""
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtWidgets import QMenu
        from .sommaire import ROLE_ID
        item = self.sommaire.itemAt(pos)
        iid = item.data(ROLE_ID) if item is not None else None
        menu = QMenu(self)
        dossier = self.path if os.path.isabs(self.path) else os.path.join(profiles.ROOT, self.path)
        if iid:
            fichier = profiles.fichier_instrument(dossier, iid)
            a = menu.addAction(f"Ouvrir son fichier ({os.path.basename(fichier)})" if fichier
                               else "Ouvrir son fichier",
                               lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(fichier)))
            a.setEnabled(fichier is not None)
        menu.addAction("Ouvrir le dossier du profil",
                       lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(dossier)))
        menu.addAction("Relire le profil", self.load)
        menu.exec(self.sommaire.viewport().mapToGlobal(pos))

    def _choisir(self, inst_id):
        page = self.pages.get(inst_id)
        if page is not None:
            self.stack.setCurrentWidget(page)
            self.settings.setValue("simulateur/instrument", inst_id)

    def load(self):
        self.loaded_at = time.time()     # un YAML plus ancien est déjà pris en compte
        self.tick.stop()
        self.retry.stop()
        if self.engine:
            self.engine.close()
        previous = self._clear_body()
        self.widgets.clear()
        self._entetes = {}
        self.erreur = None               # dernière erreur de chargement (rapport de diagnostic)
        try:
            cockpit = config.load(self.path)
        except Exception as e:                    # YAML invalide inclus
            # l'erreur elle-même est dans le bandeau rouge (une seule façon de la montrer)
            self.cards_label.setText("Profil non chargé : corrigez l'erreur signalée en haut de"
                                     " la fenêtre, il sera relu tout seul.")
            self.erreur = str(e)
            fichier, ligne = getattr(e, "fichier", None), getattr(e, "ligne", None)
            ou = os.path.basename(str(self.path))
            if fichier and os.path.basename(fichier) not in str(e):    # pas déjà dans le message
                ou += f"/{os.path.basename(fichier)}" + (f", ligne {ligne}" if ligne else "")
            erreurs.signaler(f"{ou} : {e}", titre=PROFIL_INVALIDE, fichier=fichier,
                             journal=not isinstance(e, (OSError, config.ConfigError)))
            self.engine = None
            return
        erreurs.effacer(PROFIL_INVALIDE)           # corrigé : le bandeau l'oublie
        if cockpit.sim:                            # où est X-Plane : réglage de la machine
            self._profil_sim = (cockpit.sim["host"], cockpit.sim["port"])
            choix = self._choisir_adresse()
            cockpit.sim["host"], cockpit.sim["port"] = choix.cle
        self.engine = Engine(cockpit, self.hub)
        for inst in cockpit.instruments.values():
            page = QWidget()
            scroll = QScrollArea()                 # défilement si la fenêtre est trop petite
            scroll.setWidgetResizable(True)
            scroll.setWidget(page)
            keypad = next((c for c in inst.controls.values() if isinstance(c, Keypad)), None)
            has_screen = any(isinstance(c, (CduScreen, UfmcScreen)) for c in inst.controls.values())
            outer = QVBoxLayout(page)
            entete = QLabel()                      # nom, carte et son état (_show_status)
            entete.setTextFormat(Qt.RichText)
            entete.setWordWrap(True)
            outer.addWidget(entete)
            self._entetes[inst.id] = (entete, inst)
            lay = QGridLayout()
            g = 0                    # rang parmi les commandes rangées en trois colonnes
            for k, (name, ctrl) in enumerate(inst.controls.items()):
                try:
                    if isinstance(ctrl, RjAutopilot):          # sur toute la largeur, sous les afficheurs
                        w = AutopilotWidget(ctrl)
                        lay.addWidget(w, 100, 0, 1, 3)
                    elif isinstance(ctrl, RadioPanel):
                        w = RadioWidget(ctrl)
                        lay.addWidget(w, k // 3, 0, 1, 3)
                    elif isinstance(ctrl, (CduScreen, UfmcScreen)):   # façade : LSK de part et d'autre
                        w = CduScreenWidget(ctrl, keypad)
                        lay.addWidget(w, 40, 0, 1, 3, Qt.AlignHCenter)
                    elif isinstance(ctrl, Keypad):
                        w = KeypadWidget(ctrl, show_lsk=not has_screen)
                        lay.addWidget(w, 50 + k, 0, 1, 3)
                    elif isinstance(ctrl, Planche):             # sur toute la largeur
                        web = cockpit.cards[inst.card].product == "WEB"
                        w = PlancheWidget(ctrl, (lambda cid=inst.card: self.engine and
                                                 self.engine.web_page(cid)) if web else None)
                        lay.addWidget(w, 50 + k, 0, 1, 3)
                    elif isinstance(ctrl, AnnunciatorPanel):    # sur toute la largeur
                        web = cockpit.cards[inst.card].product == "WEB"     # tablette en réseau
                        w = AnnoncesWidget(ctrl, (lambda cid=inst.card: self.engine and
                                                  self.engine.web_page(cid)) if web else None)
                        lay.addWidget(w, 50 + k, 0, 1, 3)
                    elif isinstance(ctrl, (SimLeds, Commands)):  # sur toute la largeur
                        w = {SimLeds: SimLedsWidget, Commands: CommandsWidget}[type(ctrl)](ctrl)
                        lay.addWidget(w, 50 + k, 0, 1, 3)
                    elif ctrl.type == "modes":               # sur toute la largeur
                        w = ModesWidget(ctrl)
                        lay.addWidget(w, 30, 0, 1, 3)
                    else:
                        w = (DmeWidget(ctrl) if isinstance(ctrl, DmeIndicator)
                             else GaugeWidget(ctrl) if isinstance(ctrl, Gauge) else ControlWidget(ctrl))
                        lay.addWidget(w, g // 3, g % 3)   # les commandes sur toute la largeur
                        g += 1                             # ne comptent pas (sinon : trous)
                except Exception as e:                    # une vue en défaut n'empêche pas
                    w = None                               # les autres de s'afficher
                    erreur = QLabel(f"⚠ {name} : affichage impossible ({type(e).__name__} : {e})")
                    erreur.setStyleSheet("color:#e55;")
                    erreur.setWordWrap(True)
                    lay.addWidget(erreur, 90 + k, 0, 1, 3)
                    self._log(f"⚠ {inst.id}.{name} : affichage impossible ({e})")
                    log.exception("%s.%s : affichage impossible", inst.id, name)
                if w is None:
                    continue
                self.widgets[(inst.id, name)] = w
            outer.addLayout(lay)
            outer.addStretch()
            self.stack.addWidget(scroll)
            self.pages[inst.id] = scroll
        self.sommaire.remplir(sommaire.lignes(cockpit, self.engine.status), previous)
        self._log("configuration chargée : " + ", ".join(cockpit.instruments))
        self._connect()
        self.tick.start()
        self.retry.start()

    def _connect(self):
        if not self.engine:
            return
        before = dict(self.engine.status)
        status = self.engine.connect()
        for cid, st in status.items():
            if st != before.get(cid):
                self._log(f"carte {cid} : {st}")
        self._show_status(status)

    def _show_status(self, status=None):
        status = status or self.engine.status
        cockpit = self.engine.cockpit
        # X-Plane d'abord, puis le compte des cartes ; le détail est dans la liste à gauche
        parts = []
        if cockpit.sim:
            plane = self.engine.aircraft
            choix = self.choix
            ou = "" if choix is None or choix.local else f" sur {html.escape(str(choix))}"
            if choix is None or choix.local and self.reglage_adresse() == adresse.AUTO:
                attente = "en attente (lancez X-Plane, ici ou sur un PC du réseau)"
            elif choix.local:
                attente = "en attente (lancez X-Plane)"
            else:
                attente = f"en attente de X-Plane{ou}"
            parts.append(f"<span style='color:{COULEURS[sommaire.OK]}'>●</span> <b>X-Plane</b> :"
                         f" connecté{ou}{' — avion ' + plane if plane else ''}"
                         if self.engine.sim_connected else
                         f"<span style='color:{COULEURS[sommaire.ABSENTE]}'>●</span> <b>X-Plane</b> :"
                         f" {attente}")
        ok, n = sommaire.resume_cartes(status)
        couleur = COULEURS[sommaire.OK if ok == n else sommaire.ATTENTE if ok else sommaire.ABSENTE]
        parts.append(f"<span style='color:{couleur}'>●</span> <b>Cartes</b> : {ok} / {n} connectée(s)")
        self.cards_label.setText(" &nbsp;&nbsp;&nbsp; ".join(parts))
        self.cards_label.setToolTip("\n".join(f"{cid} ({cockpit.cards[cid].product}) : {st}"
                                              for cid, st in status.items())
                                    + "\n\nDétail des périphériques : page Périphériques")
        self.sommaire.mettre_a_jour(sommaire.lignes(cockpit, status))
        for entete, inst in self._entetes.values():
            st = status.get(inst.card, "non trouvée")
            couleur = COULEURS[sommaire.etat(st)]
            entete.setText(f"<span style='font-size:large'><b>{html.escape(inst.label)}</b></span><br>"
                           f"<span style='color:{couleur}'>●</span> carte « {html.escape(inst.card)} »"
                           f" ({html.escape(sommaire.materiel(cockpit.cards[inst.card].product))})"
                           f" : {html.escape(st)}")

    def _step(self):
        if not self.engine:
            return
        was = self.engine.sim_connected
        changes = self.engine.step()
        if self.engine.sim_connected != was:
            self._log("X-Plane " + ("connecté" if self.engine.sim_connected else "perdu"))
            self._show_status()
            self._watch_xplane()
            for w in self.widgets.values():           # données simulées inutiles avec X-Plane
                if hasattr(w, "sim_group"):
                    w.sim_group.setEnabled(not self.engine.sim_connected)
        if self.engine.sim_connected and self._follow_aircraft():
            return                                    # profil changé : moteur et vues recréés
        for ch in changes:
            w = self.widgets.get((ch.instrument, ch.control))
            alert = getattr(getattr(w, "ctrl", None), "alert", None)
            if alert:
                self._log(f"⚠ {ch.instrument}.{ch.control} : {alert}")
            if w:
                w.show_value(ch.value)
            if getattr(getattr(w, "ctrl", None), "quiet", False):
                continue                              # valeur continue (jauge) : pas de journal
            self._log(f"{ch.instrument}.{ch.control} = {ch.value}")

    def _log(self, text):
        self.log.insertItem(0, time.strftime("%H:%M:%S  ") + text)
        if self.log.count() > 300:
            self.log.takeItem(300)
        if not self.log_btn.isChecked():
            self._unseen += 1
            self._log_title()

    def _show_log(self, shown):
        self.log.setVisible(shown)
        self.log_btn.setArrowType(Qt.DownArrow if shown else Qt.RightArrow)
        self.settings.setValue("simulateur/journal", shown)
        if shown:
            self._unseen = 0
        self._log_title()

    def _log_title(self):
        new = f" ({self._unseen} nouveau{'x' if self._unseen > 1 else ''})" if self._unseen else ""
        self.log_btn.setText("Journal de la logique métier" + new)

    def closeEvent(self, event):
        if self.engine:
            self.engine.close()
        self.balise.close()
        super().closeEvent(event)


def main():
    prepare()
    app = QApplication(sys.argv)
    from ..gui import theme
    theme.appliquer(app, theme.lire(QSettings("pepit", "app")))
    path = sys.argv[1] if len(sys.argv) > 1 else "config/avions/rj85-simule"
    win = PanelWindow(path)
    win.show()
    return app.exec()
