"""Dessin de la planche de bord (logic/planche.py) : dans la page Simulateur en
miniature, et sur l'écran physique choisi dans son onglet (config/ecrans.yaml), comme le
panneau d'annonces.

La planche donne la place de chaque cadran (mm) et son état lissé ; chaque cadran se
dessine avec panel/cadrans.py, à l'échelle de la fenêtre, proportions gardées.
"""

import time

from PySide6.QtCore import QRectF, QTimer
from PySide6.QtGui import QColor, QPainter

from .annonces import AnnoncesWidget
from .cadrans import PANNEAU, dessiner_cadran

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
    p.fillRect(QRectF(ox, oy, lmm * k, hmm * k), PANNEAU)
    for pose, e in ctrl.etat(time.monotonic()):
        rect = QRectF(ox + pose.x * k, oy + pose.y * k, pose.largeur * k, pose.hauteur * k)
        dessiner_cadran(p, pose.modele, rect, e, k)


class PlancheWidget(AnnoncesWidget):
    """Dans la page Simulateur : la planche en miniature, la mire (valeurs d'essai) et le
    réglage de l'écran physique, comme le panneau d'annonces ; l'écran se redessine de
    lui-même, environ 30 fois par seconde, pour que les aiguilles glissent."""

    ECHELLE = 1.1
    DESSIN = staticmethod(dessiner)
    ESSAI = "Mire : valeurs d'essai (cadrage de l'écran)"

    def __init__(self, ctrl, page=None):
        super().__init__(ctrl, page)
        self._ecran = QTimer(self, interval=PERIODE_ECRAN, timeout=self._animer_ecran)
        self._ecran.start()
        self._mini = QTimer(self, interval=PERIODE_MINIATURE, timeout=self.miniature.update)
        self._mini.start()

    def _animer_ecran(self):
        if self.window.isVisible():
            self.window.panneau.update()

    def show_value(self, value):
        self._version += 1
        self.allumes.setText(str(value or "—"))
