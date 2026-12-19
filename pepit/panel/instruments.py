"""Widgets des instruments de la page Simulateur : DME, jauges, pilote automatique,
radio, clavier et écran du CDU."""

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QGridLayout, QGroupBox,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox,
                               QVBoxLayout, QWidget)

from ..langues import tr
from ..logic.gauges import format_value
from ..hw import screens

from .cdu_display import CduCanvas, CduDisplayWindow, screen_names
from ..gui.briques import FenetreAfficheur
from .outils import CadreApercu, LigneElement, _titled, case_essai, champ, deux_colonnes, en_couleur, lcd, titre, virtual_section, voyant


class DmeScreen(QWidget):
    """Écran du DME dessiné aux positions du vrai (relevées sur photos, en fraction de largeur).

    Ligne du haut : 9 colonnes de caractères, distance calée à droite sur les colonnes 1-4,
    texte sur les colonnes 6-9. Ligne du bas : voyants à leur place fixe.
    """
    TOP = [0.14, 0.21, 0.28, 0.35, None, 0.62, 0.70, 0.78, 0.86]   # centres des colonnes 1-9
    LAMPS = {"1": 0.06, "2": 0.09, "3": 0.12, "WPT": 0.23, "NM": 0.33,
             "HLD": 0.56, "KT": 0.66, "MIN": 0.76, "ID": 0.86}
    ON, OFF, BG, DARK = QColor("#ffd8cf"), QColor(255, 216, 207, 28), QColor("#b3261e"), QColor("#24110f")

    LARGEUR, HAUTEUR = 440, 120      # dessin à cette taille, agrandi ou réduit à la vue

    def __init__(self):
        super().__init__()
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
        p.scale(self.width() / self.LARGEUR, self.height() / self.HAUTEUR)
        w, h = self.LARGEUR, self.HAUTEUR
        p.setPen(QPen(QColor("#111"), 8))
        p.setBrush(self.BG if self.powered else self.DARK)
        p.drawRoundedRect(QRectF(4, 4, w - 8, h - 8), 8, 8)
        if not self.powered:
            p.end()
            return
        big = QFont("monospace")                     # en pixels : suit l'agrandissement
        big.setPixelSize(40)
        big.setBold(True)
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
        petite = QFont("sans-serif")
        petite.setPixelSize(12)
        petite.setBold(True)
        p.setFont(petite)
        for name, x in self.LAMPS.items():
            p.setPen(self.ON if name in self.lit else self.OFF)
            p.drawText(QRectF(x * w - 22, 76, 44, 22), Qt.AlignCenter, name)
        p.end()


class DmeWidget(QWidget):
    """Réplique de l'écran du DME, boutons virtuels et données simulées (en attendant X-Plane)."""

    def __init__(self, ctrl):
        super().__init__()
        self.ctrl = ctrl
        self.screen = DmeScreen()                    # l'écran à gauche, les réglages à droite
        lay = deux_colonnes(self, CadreApercu(
            self.screen, DmeScreen.LARGEUR / DmeScreen.HAUTEUR,
            definition=(DmeScreen.LARGEUR, DmeScreen.HAUTEUR)))
        nom = titre(ctrl.name, ctrl.describe())
        nom.setWordWrap(True)
        lay.addWidget(nom)

        row = QHBoxLayout()
        for text, fn, tip in (("SEL", ctrl.press_sel, "ID → KT → MIN"),
                              ("PWR", ctrl.toggle_power, tr("marche / arrêt"))):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch()
        virtual_section(lay).addLayout(row)
        self.essai = case_essai(ctrl, lambda _oui: self.show_value(None))
        lay.addWidget(self.essai)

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
        lay.addStretch()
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


class CadranJauge(QWidget):
    """Le cadran de la jauge (logic/gauges.Gauge.cadran) : un chiffre par repère
    d'étalonnage, l'aiguille à la position envoyée au moteur (ou qui le serait)."""

    COTE = 180           # px

    def __init__(self, ctrl, parent=None):
        super().__init__(parent)
        self.ctrl = ctrl
        self.modele = ctrl.cadran()
        self.setFixedSize(self.COTE, self.COTE)

    def paintEvent(self, _ev):
        from .cadrans import dessiner_cadran
        from ..logic.gauges import TAILLE_CADRAN
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        dessiner_cadran(p, self.modele, QRectF(self.rect()), self.ctrl.etat_cadran(self.modele),
                        self.COTE / TAILLE_CADRAN)
        p.end()


class GaugeWidget(LigneElement):
    """Jauge FDBUS sur sa ligne : le cadran et la valeur indiquée à droite ; à gauche
    l'état du module, la valeur d'essai et le balayage des repères."""

    def __init__(self, ctrl):
        super().__init__(ctrl.gauge, ctrl.describe())
        self.ctrl = ctrl
        self.cadran = CadranJauge(ctrl)
        self.droite.addWidget(self.cadran, 0, Qt.AlignHCenter)
        self.afficheur = FenetreAfficheur()
        self.lcd = self.afficheur.valeur
        self.droite.addWidget(self.afficheur)
        self.droite.addStretch()
        self.state = QLabel()
        self.state.setWordWrap(True)
        self.gauche.insertWidget(2, self.state)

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
        self.gauche.insertWidget(3, sim)
        self.essai = case_essai(ctrl, lambda _oui: self.show_value(None))
        self.gauche.insertWidget(4, self.essai)
        self.show_value(None)

    def show_value(self, _value):
        c = self.ctrl
        p = c.position_voulue
        v = None if p is None else c.calibration.value(p)
        # l'unité sous la fenêtre : « −3 000 ft/min » n'y tient pas
        self.afficheur.afficher("" if v is None else format_value(v, ""), c.unit)
        self.cadran.update()
        if c.problem:
            self.state.setText(en_couleur(c.problem, "etat_erreur"))
        else:
            self.state.setText(en_couleur(tr("module {adresse} (type {type})").format(
                adresse=c.address, type=c.module.type), "etat_ok")
                + " · " + tr("moteur {moteur}").format(moteur=c.position))


class AutopilotWidget(QWidget):
    """Pilote automatique RJ : voyants du MCP, état des modes, boutons virtuels."""

    def __init__(self, ctrl):
        super().__init__()
        self.ctrl = ctrl
        lay = QVBoxLayout(self)
        lay.addWidget(titre(ctrl.name, ctrl.describe()))
        self.state = QLabel()
        self.state.setProperty("role", "section")
        lay.addWidget(self.state)
        self.alert = QLabel()
        voyant(self.alert, False, alerte=True)
        self.alert.hide()
        lay.addWidget(self.alert)
        self._alert_timer = QTimer(self, singleShot=True, interval=3000, timeout=self.alert.hide)
        grid = QGridLayout()
        self.lamps = {}
        for k, name in enumerate(ctrl.led_states()):
            lab = QLabel(name)
            lab.setAlignment(Qt.AlignCenter)
            voyant(lab, False)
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
            voyant(self.lamps[name], on)


class RadioWidget(QWidget):
    """Façade de la radio : afficheurs ACTIVE / STANDBY, source choisie, voyants."""

    def __init__(self, ctrl):
        super().__init__()
        from ..hw import radio_airbus
        self.ctrl = ctrl
        lay = QVBoxLayout(self)
        lay.addWidget(titre(ctrl.name, ctrl.describe()))
        face = QGridLayout()
        self.source = QLabel()
        self.source.setProperty("role", "section")
        face.addWidget(self.source, 0, 0, 1, 2)
        self.lcds = {}
        for col, name in enumerate(("ACTIVE", "STANDBY")):
            face.addWidget(QLabel(f"<b>{name}</b>"), 1, col)
            afficheur = QLabel()
            afficheur.setStyleSheet(lcd(40))
            afficheur.setAlignment(Qt.AlignCenter)
            afficheur.setMinimumHeight(72)
            face.addWidget(afficheur, 2, col)
            self.lcds[name] = afficheur
        lay.addLayout(face)
        lamps = QHBoxLayout()
        self.lamps = {}
        for name in radio_airbus.LEDS:
            lab = QLabel(name)
            lab.setAlignment(Qt.AlignCenter)
            voyant(lab, False)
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
        for name, afficheur in self.lcds.items():
            afficheur.setText(texts.get(name, "") or " ")
        for name, lab in self.lamps.items():
            voyant(lab, bool(leds.get(name)))


class KeypadWidget(QWidget):
    """Clavier (CDU) : la dernière touche appuyée et la commande d'X-Plane qu'elle envoie.
    Rien à cliquer ici : les touches et les voyants s'essaient dans la page Cartes."""

    def __init__(self, ctrl):
        super().__init__()
        self.ctrl = ctrl
        lay = _titled(self, ctrl)
        self.last = QLabel(tr("Appuyez sur une touche du CDU…"))
        self.last.setStyleSheet(lcd(24))
        self.last.setMinimumHeight(52)
        lay.addWidget(self.last)
        note = QLabel(tr("Pour essayer les touches et les voyants sans X-Plane : page Cartes."))
        note.setProperty("role", "discret")
        lay.addWidget(note)

    def show_value(self, value):
        if value:
            key = str(value).split(" (")[0]
            self.last.setText(f"{value}  →  {self.ctrl.keys.get(key, '')}")


class CduScreenWidget(QWidget):
    """Écran du CDU dessiné comme dans l'avion, et réglage de l'écran physique du CDU
    (sortie vidéo, cadrage), gardé dans config/ecrans.yaml."""

    LINE = 30            # hauteur d'une ligne de l'écran (px)
    WIDTH = 24 * 26      # 24 colonnes

    def __init__(self, ctrl):
        super().__init__()
        self.ctrl = ctrl
        rows = getattr(ctrl, "rows", 16)
        self.screen = CduCanvas(ctrl)
        droite = deux_colonnes(self, CadreApercu(self.screen,
                                                 (self.WIDTH + 20) / (rows * self.LINE)))
        self._build_physical(droite)
        droite.addStretch()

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
        champ(g, 0, 0, tr("Sortie vidéo"), self.output, 2)
        self.margins = []
        for k, label in enumerate((tr("Marge gauche"), tr("Marge haute"), tr("Marge droite"),
                                   tr("Marge basse"))):
            spin = QSpinBox(maximum=2000, suffix=" px", value=setup.margins[k])
            spin.setToolTip(tr("pour faire tomber l'image dans la découpe de la façade"))
            champ(g, 2 + 2 * (k // 2), k % 2, label, spin)
            self.margins.append(spin)
        self.test_card = QCheckBox(tr("Mire de réglage (cadre et grille)"))
        g.addWidget(self.test_card, 6, 0, 1, 2)
        self.essai = case_essai(self.ctrl, self._page_essai)
        g.addWidget(self.essai, 7, 0, 1, 2)
        self.state = QLabel()
        self.state.setWordWrap(True)
        g.addWidget(self.state, 8, 0, 1, 2)
        outer.addWidget(box)
        self.output.currentIndexChanged.connect(self._changed)
        for spin in self.margins:
            spin.valueChanged.connect(self._changed)
        self.test_card.toggled.connect(self.window.canvas.set_test_card)
        self._apply(save=False)

    def _page_essai(self, _oui):
        self.show_value(None)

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
            self.state.setText(en_couleur(tr("pas d'écran physique"), "texte_secondaire"))
        elif self.window.place(output):
            self.state.setText(en_couleur(tr("affiché sur {sortie}").format(sortie=output),
                                          "etat_ok"))
        else:
            self.state.setText(en_couleur(tr("sortie {sortie} absente").format(sortie=output),
                                          "etat_erreur"))

    def show_value(self, _value):
        self.screen.update()
        self.window.canvas.update()
