"""Écran d'une carte wifi qui dessine elle-même (afficheur carburant, carte des vitesses,
compas) dans la page Simulateur : la copie de son programme (hw/miroirs) redessine ce que
la carte affiche avec les valeurs que Pepit lui envoie.

Rien n'est calculé ici : les valeurs viennent des commandes IOCP de la carte, les pixels
de la copie ; la vue les montre à l'échelle, proportions gardées, point pour point quand
elle agrandit, et se redessine quand une valeur change.
"""

from PySide6.QtCore import QRectF, QTimer
from PySide6.QtGui import QImage, QPainter, QPainterPath
from PySide6.QtWidgets import QLabel, QWidget

from ..langues import tr
from .outils import CadreApercu, deux_colonnes, titre

PERIODE = 200            # ms entre deux regards sur les valeurs envoyées


def valeurs_envoyees(commandes):
    """{variable: entier} : ce que les commandes IOCP de la carte lui ont envoyé."""
    out = {}
    for c in commandes:
        out.update(c.values)
    return out


class ApercuCarteWifi(QWidget):
    """Les pixels de la copie de l'écran, agrandis ou réduits."""

    def __init__(self, copie, commandes, parent=None):
        super().__init__(parent)
        self.copie, self.commandes = copie, list(commandes)
        self._valeurs = None
        self._image = None
        self._minuterie = QTimer(self, interval=PERIODE, timeout=self._regarder)
        self._minuterie.start()

    def valeurs(self):
        return valeurs_envoyees(self.commandes)

    def _regarder(self):
        if self.isVisible() and self.valeurs() != self._valeurs:
            self.update()

    def image(self):
        valeurs = self.valeurs()
        if self._image is None or valeurs != self._valeurs:
            largeur, hauteur, pixels, fmt = self.copie.image(valeurs)
            if fmt == "gris":
                img = QImage(pixels, largeur, hauteur, largeur, QImage.Format_Grayscale8)
            else:
                img = QImage(pixels, largeur, hauteur, 3 * largeur, QImage.Format_RGB888)
            self._image, self._valeurs = img.copy(), valeurs
        return self._image

    def paintEvent(self, _ev):
        img = self.image()
        p = QPainter(self)
        if self.width() < img.width():               # réduit : lissé ; agrandi : les points
            p.setRenderHint(QPainter.SmoothPixmapTransform)
        cadre = QRectF(self.rect())
        if getattr(self.copie, "ROND", False):       # écran rond : le reste ne se voit pas
            p.setRenderHint(QPainter.Antialiasing)
            rond = QPainterPath()
            rond.addEllipse(cadre)
            p.setClipPath(rond)
        p.drawImage(cadre, img)
        p.end()


class EcranWifiWidget(QWidget):
    """L'aperçu à gauche ; à droite le programme de la carte et ce qu'il reçoit."""

    def __init__(self, copie, programme, commandes):
        super().__init__()
        self.apercu = ApercuCarteWifi(copie, commandes)
        droite = deux_colonnes(self, CadreApercu(
            self.apercu, copie.LARGEUR / copie.HAUTEUR, definition=(copie.LARGEUR, copie.HAUTEUR)))
        nom = titre(tr("Écran de la carte"),
                    tr("programme arduino/{programme}, {largeur} × {hauteur} points").format(
                        programme=programme, largeur=copie.LARGEUR, hauteur=copie.HAUTEUR))
        nom.setWordWrap(True)
        droite.addWidget(nom)
        note = QLabel(tr("La carte dessine elle-même avec les valeurs que Pepit lui envoie ;"
                         " l'aperçu refait son dessin, comme son programme : ce qu'il montre"
                         " est ce que montre l'écran une fois la carte connectée."))
        note.setProperty("role", "discret")
        note.setWordWrap(True)
        droite.addWidget(note)
        droite.addStretch()
