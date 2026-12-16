"""Widgets des commandes de la page Simulateur : voyants, modes, poussoirs, et l'affichage
de toute autre commande selon son type (ControlWidget)."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QWidget

from ..logic.controls import Encoder, OctalDigits, Selector, SpeedEncoder, Switch
from ..logic.throttle import ThrottleAxis
from ..logic.lever import LeverAxis
from ..logic.iocp_outputs import IocpOutputs
from ..logic.iocp_inputs import IocpInputs
from ..logic.iocp_lookup import IocpLookup

from ..gui.briques import FenetreAfficheur
from ..langues import tr

from .outils import LigneElement, _titled, case_essai, readable, virtual_section, voyant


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
            voyant(self.lamps[name], on)


class ModesWidget(QWidget):
    """Modes d'une carte : le mode en cours, et un bouton par mode (essai sans le boîtier)."""

    def __init__(self, ctrl):
        super().__init__()
        self.ctrl = ctrl
        lay = _titled(self, ctrl)
        self.actuel = QLabel(ctrl.value)
        self.actuel.setProperty("role", "section")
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
        self.last.setProperty("role", "section")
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


class ControlWidget(LigneElement):
    """Un élément sur sa ligne : nom et description à gauche, à droite sa valeur selon son
    type (afficheur, voyant ON / OFF, positions d'un sélecteur)."""

    def __init__(self, ctrl):
        out = " → ".join(x for x in (
            ctrl.display and tr("afficheur {nom}").format(nom=ctrl.display),
            ctrl.led and tr("voyant {nom}").format(nom=ctrl.led)) if x)
        sortie = tr(" — sortie : {sorties}").format(sorties=out) if out else ""
        super().__init__(ctrl.name, f"{ctrl.describe()}{sortie}")
        self.ctrl = ctrl
        self.afficheur = None
        if isinstance(ctrl, (OctalDigits, Encoder)):
            self._afficheur("----")
        elif isinstance(ctrl, Selector):
            row = QHBoxLayout()
            row.setSpacing(4)
            self.pos = {}
            for name in ctrl.ordre():                  # dans l'ordre du bouton
                lab = QLabel(name)
                voyant(lab, False)
                row.addWidget(lab)
                self.pos[name] = lab
            self.droite.addLayout(row)
            self.droite.addStretch()
        elif isinstance(ctrl, Switch):
            self.ind = QLabel("—")
            self.ind.setMinimumWidth(64)
            voyant(self.ind, False)
            self.droite.addWidget(self.ind, 0, Qt.AlignRight)
            self.droite.addStretch()
        elif isinstance(ctrl, (IocpOutputs, IocpLookup)):
            self._afficheur(ctrl.summary(), petit=True)
        if ctrl.ESSAI is not None:                     # afficheur ou jauge : sa mire
            self.essai = case_essai(ctrl)
            self.gauche.insertWidget(2, self.essai)
        elif isinstance(ctrl, IocpInputs):              # la dernière entrée reçue
            self._afficheur(tr("rien reçu de la carte"), petit=True)
        elif isinstance(ctrl, (ThrottleAxis, LeverAxis)):
            self._afficheur("— %" if isinstance(ctrl, ThrottleAxis) else "—", ctrl.summary())

    def _afficheur(self, valeur, legende="", petit=False):
        self.afficheur = FenetreAfficheur(valeur, legende)
        self.lcd = self.afficheur.valeur             # (nom d'avant, gardé)
        if petit:                                    # du texte plutôt que des chiffres
            self.lcd.setStyleSheet("font-size:14px; font-weight:normal;")
            self.lcd.setWordWrap(True)
        self.droite.addWidget(self.afficheur)
        self.droite.addStretch()

    def show_value(self, value):
        a = self.afficheur
        if isinstance(self.ctrl, SpeedEncoder):
            a.afficher(f"IAS {value}" if self.ctrl.mode == "IAS" else f"M .{value:02d}")
        elif isinstance(self.ctrl, Encoder):
            shown, _ = self.ctrl.shown(value)        # min_digits, blank_when, blank_unless
            width = len(str(self.ctrl.max)) if self.ctrl.leading_zeros else 0
            if shown is None:
                self.lcd.setText("")                 # afficheur éteint (blank_when)
            elif isinstance(shown, int) and width:
                a.afficher(f"{shown:0{width}d}")
            else:
                a.afficher(str(shown))
        elif isinstance(self.ctrl, OctalDigits):
            a.afficher(value)
        elif isinstance(self.ctrl, Selector):
            for name, lab in self.pos.items():
                voyant(lab, name == value)
        elif isinstance(self.ctrl, Switch):
            self.ind.setText("ON" if value else "OFF")
            voyant(self.ind, bool(value))
        elif isinstance(self.ctrl, (IocpOutputs, IocpLookup)):
            a.afficher(self.ctrl.summary())
        elif isinstance(self.ctrl, IocpInputs):
            a.afficher(str(value))
        elif isinstance(self.ctrl, (ThrottleAxis, LeverAxis)) and self.ctrl.affichage():
            grand, detail = self.ctrl.affichage()
            a.afficher(grand, detail)
