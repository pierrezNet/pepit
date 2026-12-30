"""L'assistant du volet, monté dans l'application : sa clé, son modèle, ses outils
(logic/claude.py, logic/outils.py).

Ses outils passent par le canal de l'instance, comme ceux du serveur MCP : c'est la fenêtre
elle-même qui répond (app/service.py), dans son fil, avec les cartes qu'elle tient déjà.
"""

from pathlib import Path

from ..langues import tr
from ..logic import claude
from ..logic.outils import Outils, OutilErreur
from .instance import au_pepit_ouvert

CLE_MODELE = "assistant/modele"
CLE_ADRESSE = "assistant/adresse"        # un autre service, compatible ; pas dans la fenêtre


class _SansCanal:
    """Le canal ne répond pas : surtout ne pas ouvrir les cartes une seconde fois."""

    def cartes(self):
        raise OutilErreur(tr("Les cartes ne répondent pas pour le moment."))

    def ecouter(self, _secondes, _annule=None):
        return self.cartes()


class Ia:
    """`reglages` : QSettings de l'application ; la clé est à côté, dans son propre fichier."""

    def __init__(self, reglages):
        self.reglages = reglages
        self.cle = claude.Cle(Path(reglages.fileName()).parent / "cle-claude")

    def modele(self):
        m = self.reglages.value(CLE_MODELE)
        return m if m in claude.MODELES else claude.MODELE

    def adresse(self):
        return str(self.reglages.value(CLE_ADRESSE) or claude.ADRESSE)

    def outils(self):
        return Outils(au_pepit_ouvert, _SansCanal(), str(self.reglages.value("profil") or ""))

    def fournisseur(self):
        """Une nouvelle conversation, ou None sans clé."""
        cle = self.cle.lire()
        return claude.Claude(self.outils, cle, self.modele(), self.adresse()) if cle else None

    def essayer(self, cle, modele):
        return claude.essayer(cle, modele, self.adresse())

    def garder(self, cle, modele):
        self.cle.garder(cle)
        self.reglages.setValue(CLE_MODELE, modele)
