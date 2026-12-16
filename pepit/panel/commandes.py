"""Widgets des commandes de la page Simulateur : voyants, modes, poussoirs, et l'affichage
de toute autre commande selon son type (ControlWidget)."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
                               QWidget)

from ..logic.controls import Encoder, OctalDigits, Selector, SpeedEncoder, Switch
from ..logic.throttle import ThrottleAxis
from ..logic.lever import LeverAxis
from ..logic.iocp_outputs import IocpOutputs
from ..logic.iocp_inputs import IocpInputs

from ..langues import tr

from .outils import LCD, POS_OFF, POS_ON, _titled, readable, virtual_section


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
            b.setToolTip(tr("En mode {mode}, changer de mode : entrée {entrees}")
                         .format(mode=m, entrees=entrees) if entrees
                         else tr("Mode {mode}").format(mode=m))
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
            b.setToolTip(tr("entrée {index} : {commandes}").format(
                index=index, commandes=cmd if isinstance(cmd, str) else tr(", puis ").join(cmd)))
            b.clicked.connect(lambda _=False, i=index: ctrl.press(i))
            grid.addWidget(b, k // 7, k % 7)
        virtual_section(lay).addLayout(grid)
        lay.addStretch()

    def show_value(self, value):
        if value:
            texte = str(value).split(" (")[0]          # « wipers_up + wipers2_up »
            self.last.setText(tr("dernier appui : {touches}").format(
                touches=" + ".join(readable(t) for t in texte.split(" + "))))


class ControlWidget(QWidget):
    """Affichage d'une commande selon son type."""

    def __init__(self, ctrl):
        super().__init__()
        self.ctrl = ctrl
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        out = " → ".join(x for x in (
            ctrl.display and tr("afficheur {nom}").format(nom=ctrl.display),
            ctrl.led and tr("voyant {nom}").format(nom=ctrl.led)) if x)
        sortie = tr(" — sortie : {sorties}").format(sorties=out) if out else ""
        title = QLabel(f"<b>{ctrl.name}</b> <span style='color:#888'>— {ctrl.describe()}"
                       f"{sortie}</span>")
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
            self.pos = {}
            for name in ctrl.ordre():                  # dans l'ordre du bouton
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
            self.lcd = QLabel(tr("rien reçu de la carte"))
            self.lcd.setStyleSheet(LCD.replace("56px", "15px"))
            self.lcd.setMinimumHeight(70)
            self.lcd.setWordWrap(True)
            lay.addWidget(self.lcd)
        elif isinstance(ctrl, (ThrottleAxis, LeverAxis)):
            self.lcd = QLabel("— %" if isinstance(ctrl, ThrottleAxis) else "—")
            self.lcd.setStyleSheet(LCD.replace("56px", "34px"))
            self.lcd.setAlignment(Qt.AlignCenter)
            lay.addWidget(self.lcd)
            self.detail = QLabel(ctrl.summary())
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
        elif isinstance(self.ctrl, (ThrottleAxis, LeverAxis)) and self.ctrl.affichage():
            grand, detail = self.ctrl.affichage()
            self.lcd.setText(grand)
            self.detail.setText(detail)
