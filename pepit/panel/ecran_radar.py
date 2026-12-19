"""Écran du radar météo dans la page Simulateur : la copie de l'écran de la carte
(hw/radar_miroir.py), qui rejoue les trames envoyées comme le programme de la carte les
dessine. Même vue pour le radar et pour la page du GNS 430, qui partagent l'écran.

Rien n'est calculé ici : les pixels viennent de la copie ; la vue les montre à l'échelle,
proportions gardées, et se redessine quand la copie a changé.
"""

from PySide6.QtCore import QRectF, QTimer
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QLabel, QWidget

from ..hw.radar_miroir import HAUTEUR, LARGEUR
from ..langues import tr
from .outils import CadreApercu, case_essai, deux_colonnes, titre

PERIODE = 100            # ms entre deux regards sur la copie


class ApercuRadar(QWidget):
    """Les pixels de la copie de l'écran (480 x 320), agrandis ou réduits."""

    def __init__(self, ctrl, parent=None):
        super().__init__(parent)
        self.miroir = ctrl.miroir()
        self._vue = None
        self._minuterie = QTimer(self, interval=PERIODE, timeout=self._regarder)
        self._minuterie.start()

    def _regarder(self):
        if self.miroir.version != self._vue:
            self.update()

    def image(self):
        donnees = self.miroir.octets()
        return QImage(donnees, LARGEUR, HAUTEUR, LARGEUR * 2, QImage.Format_RGB16).copy()

    def paintEvent(self, _ev):
        self._vue = self.miroir.version
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(QRectF(self.rect()), self.image())
        p.end()


class RadarWidget(QWidget):
    """L'aperçu à gauche ; à droite le nom, l'état et la case de la mire d'essai."""

    def __init__(self, ctrl):
        super().__init__()
        self.ctrl = ctrl
        self.apercu = ApercuRadar(ctrl)
        droite = deux_colonnes(self, CadreApercu(self.apercu, LARGEUR / HAUTEUR,
                                                        definition=(LARGEUR, HAUTEUR)))
        nom = titre(ctrl.name, ctrl.describe())
        nom.setWordWrap(True)
        droite.addWidget(nom)
        self.etat = QLabel(ctrl.value or tr("en attente d'X-Plane (position de l'avion)"))
        self.etat.setWordWrap(True)
        droite.addWidget(self.etat)
        self.essai = case_essai(ctrl)
        droite.addWidget(self.essai)
        note = QLabel(tr("L'aperçu rejoue les trames envoyées à la carte, comme son programme"
                         " les dessine : ce qu'il montre est ce que montre l'écran."))
        note.setProperty("role", "discret")
        note.setWordWrap(True)
        droite.addWidget(note)
        droite.addStretch()

    def show_value(self, value):
        if value:
            self.etat.setText(str(value))
        self.apercu.update()
