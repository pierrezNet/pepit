"""Couleurs, cellules et petits outils de la vue d'une carte."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QPushButton

from ...hw import nano

ACTIVE = "#2e9e44"       # vert : entrée actionnée
REST = "#3a3f47"         # gris : repos
RECENT = "#f0a020"       # orange : vient de changer
BANNER = "#f0c040"       # jaune : carte pilotée (écrite) par le cockpit
READ_BANNER = "#9fd3e0"  # bleu clair : carte seulement lue par le cockpit
OUT_ON = "#d03030"
OUT_OFF = "#3a3f47"
# Délai entre deux trames écrites : le MCP ignore les trames trop rapprochées
# (10 ms : seules les dernières sont prises ; 50 ms : toutes le sont).
WRITE_GAP = 0.06



def nano_pin(i, carte="nano"):
    """Entrée i d'un Nano Pepit → nom de sa broche : 2 → « D2 », 14 → « A0 »."""
    return nano.nom_broche(i, carte)


def nano_tip(i, carte="nano"):
    return nano.conseil_broche(i, carte)


class Cell(QLabel):
    def __init__(self, text, size=34):
        super().__init__(text)
        self.setAlignment(Qt.AlignCenter)
        self.setFixedSize(size, size)
        self.set_colors(REST)

    def set_colors(self, bg, border=None):
        border = border or bg
        self.setStyleSheet(f"background:{bg}; color:white; font-weight:bold;"
                           f" border:3px solid {border}; border-radius:4px;")


class OutputCell(QPushButton):
    def __init__(self, number):
        super().__init__(str(number))
        self.number = number
        self.on = False
        self.setFixedSize(34, 34)
        self.refresh()

    def refresh(self):
        bg = OUT_ON if self.on else OUT_OFF
        self.setStyleSheet(f"background:{bg}; color:white; font-weight:bold; border-radius:4px;")
