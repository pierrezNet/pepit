"""Cellules et petits outils de la vue d'une carte. Les couleurs viennent du thème
(gui/qss.py) : la vue ne pose que des propriétés (case, allumee, voyant, teinte)."""

from PySide6.QtWidgets import QPushButton

from ...hw import nano
from .. import theme
from ..briques import CaseEntree

# Délai entre deux trames écrites : le MCP ignore les trames trop rapprochées
# (10 ms : seules les dernières sont prises ; 50 ms : toutes le sont).
WRITE_GAP = 0.06


def nano_pin(i, carte="nano"):
    """Entrée i d'un Nano Pepit → nom de sa broche : 2 → « D2 », 14 → « A0 »."""
    return nano.nom_broche(i, carte)


def nano_tip(i, carte="nano"):
    return nano.conseil_broche(i, carte)


def case(numero, texte=None):
    """Case de la grille d'entrées n° `numero` (objectName entree_n), libellée `texte`
    (« D2 » sur un Nano) ou son numéro."""
    c = CaseEntree(numero)
    if texte is not None:
        c.setText(texte)
    return c


def voyant(bouton, teinte=None):
    """Bouton cochable d'un voyant (MCP, radio, DME, CDU) : vert une fois coché, orange
    (`teinte` « attente ») ou rouge (« erreur »)."""
    bouton.setCheckable(True)
    bouton.setProperty("role", "voyant")
    if teinte:
        bouton.setProperty("teinte", teinte)
    return bouton


class OutputCell(QPushButton):
    """Sortie SIOC n° `number` : un clic l'allume ou l'éteint."""

    def __init__(self, number):
        super().__init__(str(number))
        self.number = number
        self.on = False
        self.setProperty("role", "sortie")
        self.setFixedSize(34, 28)
        self.refresh()

    def refresh(self):
        valeur = "true" if self.on else "false"
        if self.property("allumee") != valeur:
            self.setProperty("allumee", valeur)
            theme.polir(self)
