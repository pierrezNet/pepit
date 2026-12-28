"""Écran d'une carte ESP32 au programme générique (hw/ecran_reseau.py) dans la page
Simulateur : l'image est rendue ici à la définition exacte de la carte, et l'aperçu montre
ces mêmes pixels, ceux qui partent."""

from PySide6.QtCore import QRectF, QSizeF, Qt, QTimer
from PySide6.QtGui import QImage, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

PERIODE = 50             # ms : une vingtaine d'images par seconde au plus


def pixels(image):
    """Les octets RGB565 d'une QImage, sans le bourrage de fin de ligne de Qt."""
    image = image.convertToFormat(QImage.Format_RGB16)
    l, h, pas = image.width(), image.height(), image.bytesPerLine()
    data = bytes(image.constBits())
    if pas == 2 * l:
        return data
    return b"".join(data[y * pas:y * pas + 2 * l] for y in range(h))


class ApercuEcranCarte(QWidget):
    """Les pixels de la dernière image donnée à la carte. `liaison` : fonction qui rend le
    hw.ecran_reseau.EcranReseau (None tant que le moteur ne l'a pas ouvert)."""

    def __init__(self, liaison, parent=None):
        super().__init__(parent)
        self.liaison = liaison
        self._vue = None
        self._minuterie = QTimer(self, interval=PERIODE, timeout=self._regarder)
        self._minuterie.start()

    def _regarder(self):
        ecran = self.liaison()
        if ecran is not None and ecran.version != self._vue:
            self.update()

    def image(self):
        ecran = self.liaison()
        if ecran is None or not ecran.image:
            return None
        l, h = ecran.definition_image
        return QImage(ecran.image, l, h, 2 * l, QImage.Format_RGB16).copy()

    def paintEvent(self, _ev):
        img, ecran = self.image(), self.liaison()
        if img is None:
            return
        self._vue = ecran.version
        p = QPainter(self)
        if self.width() < img.width():
            p.setRenderHint(QPainter.SmoothPixmapTransform)
        taille = QSizeF(img.size()).scaled(QSizeF(self.size()), Qt.KeepAspectRatio)
        cadre = QRectF((self.width() - taille.width()) / 2, (self.height() - taille.height()) / 2,
                       taille.width(), taille.height())
        if ecran.rond:
            p.setRenderHint(QPainter.Antialiasing)
            rond = QPainterPath()
            rond.addEllipse(cadre)
            p.setClipPath(rond)
        p.drawImage(cadre, img)
        p.end()
