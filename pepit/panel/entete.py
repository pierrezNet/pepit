"""En-tête de la vue d'un instrument (page Simulateur) : son nom, l'état de sa carte en un
mot, les détails techniques repliés, et l'encadré rouge quand la carte ne marche pas.

Ce qu'il faut écrire vient de logic/sommaire.entete ; la mise en page est la brique
commune gui/briques.EnteteDetail (la page Cartes a la même).
"""

from ..gui.briques import EnteteDetail
from ..langues import tr
from ..logic import sommaire
from .sommaire import ETAT_BRIQUE


class EnteteInstrument(EnteteDetail):
    def __init__(self, parent=None):
        super().__init__(tr("Détails techniques : carte, produit, état"), parent)

    def regler(self, entete: sommaire.Entete):
        super().regler(entete.titre, ETAT_BRIQUE[entete.etat], entete.mot, entete.carte,
                       entete.details, entete.probleme)
