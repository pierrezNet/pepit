"""Dessin de la planche de bord (logic/planche.py) : dans la page Simulateur en
miniature, et sur l'écran physique choisi dans son onglet (config/ecrans.yaml), comme le
panneau d'annonces.

La planche donne la place de chaque cadran (mm) et son état lissé ; chaque cadran se
dessine avec panel/cadrans.py, à l'échelle de la fenêtre, proportions gardées.
"""

import time

from dataclasses import replace

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QComboBox, QGridLayout, QGroupBox, QLabel, QSlider

from .. import langues
from ..hw import screens
from ..langues import N_, tr

from .annonces import AnnoncesWidget
from ..logic.planche import MODES_LUMIERE, eclat
from .cadrans import PANNEAU, dessiner_cadran, voile

PERIODE_ECRAN = 33                     # ms : environ 30 images par seconde sur l'écran
PERIODE_MINIATURE = 200                # ms : la miniature de la page, plus calme


def dessiner(p, ctrl, zone):
    """Dessine la planche `ctrl` dans `zone` (QRectF, pixels), proportions gardées."""
    p.fillRect(zone, QColor(0, 0, 0))
    lmm, hmm = ctrl.taille
    k = min(zone.width() / lmm, zone.height() / hmm)          # pixels par mm
    ox = zone.x() + (zone.width() - lmm * k) / 2
    oy = zone.y() + (zone.height() - hmm * k) / 2
    p.setRenderHint(QPainter.Antialiasing)
    planche = QRectF(ox, oy, lmm * k, hmm * k)
    p.fillRect(planche, PANNEAU)
    etats = [(pose, e, QRectF(ox + pose.x * k, oy + pose.y * k, pose.largeur * k,
                              pose.hauteur * k)) for pose, e in ctrl.etat(time.monotonic())]
    jour, lampe = ctrl.lumiere
    reste = eclat(jour)
    # les cadrans dessinés par Pepit, puis la nuit tombe sur eux et sur la planche, que
    # les projecteurs du poste éclairent un peu…
    for pose, e, rect in etats:
        if not pose.modele.NUIT:
            dessiner_cadran(p, pose.modele, rect, e, k)
    if reste < 0.999:                               # la nuit, et les projecteurs
        p.setCompositionMode(QPainter.CompositionMode_Multiply)
        p.fillRect(planche, voile(reste, lampe))
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
    # … les cadrans SVG et les voyants s'assombrissent et s'éclairent eux-mêmes : un SVG
    # calque par calque (le verre, le cache d'un axe couvrent aussi la lueur de ce qui
    # est dessous), un voyant allumé sans perdre son éclat
    for pose, e, rect in etats:
        if pose.modele.NUIT:
            dessiner_cadran(p, pose.modele, rect, e, k, reste, lampe)


class PlancheWidget(AnnoncesWidget):
    """Dans la page Simulateur : la planche en miniature, la mire (valeurs d'essai) et le
    réglage de l'écran physique, comme le panneau d'annonces ; l'écran se redessine de
    lui-même, environ 30 fois par seconde, pour que les aiguilles glissent."""

    ECHELLE = 1.1
    DESSIN = staticmethod(dessiner)
    ESSAI = N_("Mire : valeurs d'essai (cadrage de l'écran)")

    def __init__(self, ctrl, page=None):
        super().__init__(ctrl, page)
        self._ecran = QTimer(self, interval=PERIODE_ECRAN, timeout=self._animer_ecran)
        self._ecran.start()
        self._mini = QTimer(self, interval=PERIODE_MINIATURE, timeout=self.miniature.update)
        self._mini.start()

    # ------------------------------------------------------------ lumière
    def _build_extra(self, outer):
        """La lumière de l'écran : selon X-Plane, ou jour / nuit forcés (pour régler
        l'écran dans le cockpit), et l'intensité de la lampe des instruments."""
        setup = self.setups.get(self.key, screens.ScreenSetup())
        box = QGroupBox(tr("Éclairage"))
        g = QGridLayout(box)
        self.mode_lumiere = QComboBox()
        for mode, libelle in MODES_LUMIERE.items():
            self.mode_lumiere.addItem(langues.tr(libelle), mode)
        self.mode_lumiere.setCurrentIndex(max(0, self.mode_lumiere.findData(setup.lumiere)))
        self.mode_lumiere.setToolTip(tr(
            "Selon X-Plane : lumière du jour et bouton de rétroéclairage de l'avion.\n"
            "Jour ou Nuit : forcés, même sans X-Plane (réglage de l'écran dans le cockpit)."))
        g.addWidget(QLabel(tr("Lumière")), 0, 0)
        g.addWidget(self.mode_lumiere, 0, 1, 1, 2)
        self.intensite = QSlider(Qt.Horizontal, minimum=0, maximum=100, singleStep=5,
                                 pageStep=10, value=setup.intensite)
        self.intensite.setToolTip(tr(
            "Lueur de la lampe des instruments. Nuit : la lampe elle-même ;\n"
            "selon X-Plane : le bouton de l'avion, tempéré (un écran éclaire plus qu'un cadran)."))
        self.intensite_lue = QLabel()
        self.intensite_lue.setMinimumWidth(40)
        g.addWidget(QLabel(tr("Intensité")), 1, 0)
        g.addWidget(self.intensite, 1, 1)
        g.addWidget(self.intensite_lue, 1, 2)
        outer.addWidget(box)
        self.mode_lumiere.currentIndexChanged.connect(self._lumiere_changee)
        self.intensite.valueChanged.connect(self._lumiere_changee)
        self._lumiere(save=False)

    def _lumiere_changee(self, *_):
        self._lumiere(save=True)

    def _lumiere(self, save):
        mode = self.mode_lumiere.currentData()
        pourcent = self.intensite.value()
        self.intensite_lue.setText(f"{pourcent} %")
        self.intensite.setEnabled(mode != "jour")
        self.ctrl.regler_lumiere(mode, pourcent / 100)
        if save:
            self.setups[self.key] = replace(self.setups.get(self.key, screens.ScreenSetup()),
                                            lumiere=mode, intensite=pourcent)
            screens.save_screens(self.setups)

    def _animer_ecran(self):
        if self.window.isVisible():
            self.window.panneau.update()

    def show_value(self, value):
        self._version += 1
        self.allumes.setText(str(value or "—"))
