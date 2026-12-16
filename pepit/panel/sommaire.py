"""Liste des instruments de la page Simulateur : un titre par groupe, puis une ligne par
instrument avec la pastille de sa carte, son nom, et en dessous, plus petit, le matériel.

Les lignes viennent de logic/sommaire.py ; le dessin est celui de gui/briques
(DelegueLigneInstrument).
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QListWidget, QListWidgetItem

from .. import langues
from ..langues import N_
from ..gui import briques
from ..logic import sommaire

# état d'une ligne (logic/sommaire) → état des pastilles (gui/briques.ETATS)
ETAT_BRIQUE = {sommaire.OK: "ok", sommaire.ATTENTE: "attente", sommaire.ABSENTE: "erreur"}
LEGENDE = {sommaire.OK: N_("carte connectée"), sommaire.ATTENTE: N_("en attente"),
           sommaire.ABSENTE: N_("non trouvée ou en erreur")}

ROLE_ID = Qt.UserRole            # instrument de la ligne (None : titre de groupe)
ROLE_DETAIL = briques.ROLE_DETAIL
ROLE_ETAT = briques.ROLE_ETAT


def couleur(etat):
    """Couleur « #rrggbb » de la pastille d'un état de logic/sommaire (texte riche)."""
    return briques.couleur_etat(ETAT_BRIQUE.get(etat, "debranche")).name()


class Sommaire(QListWidget):
    choisi = Signal(str)          # instrument choisi

    def __init__(self):
        super().__init__()
        self.setItemDelegate(briques.DelegueLigneInstrument(self))
        self.setMinimumWidth(180)
        self.setUniformItemSizes(False)
        self.currentItemChanged.connect(self._choix)

    def remplir(self, lignes, choix=None):
        """Recrée la liste ; garde l'instrument `choix` s'il existe encore."""
        self.blockSignals(True)
        self.clear()
        groupe = None
        for l in lignes:
            if l.groupe != groupe:
                groupe = l.groupe
                titre = QListWidgetItem(langues.tr(groupe))
                titre.setFlags(Qt.NoItemFlags)
                titre.setData(ROLE_ID, None)
                self.addItem(titre)
            item = QListWidgetItem(l.nom)
            item.setData(ROLE_ID, l.id)
            self.addItem(item)
        self.blockSignals(False)
        self.mettre_a_jour(lignes)
        rangs = [r for r in range(self.count()) if self.item(r).data(ROLE_ID) is not None]
        if rangs:
            voulu = next((r for r in rangs if self.item(r).data(ROLE_ID) == choix), rangs[0])
            self.setCurrentRow(voulu)

    def mettre_a_jour(self, lignes):
        """Pastilles et détails (l'état des cartes a changé)."""
        par_id = {l.id: l for l in lignes}
        for r in range(self.count()):
            item = self.item(r)
            l = par_id.get(item.data(ROLE_ID))
            if l is None:
                continue
            item.setData(ROLE_DETAIL, l.detail)
            item.setData(ROLE_ETAT, ETAT_BRIQUE.get(l.etat))
            item.setToolTip(l.infobulle)

    def choisir(self, inst_id):
        """Sélectionne l'instrument (signal choisi émis) ; faux s'il n'est pas dans la liste."""
        for r in range(self.count()):
            if self.item(r).data(ROLE_ID) == inst_id:
                self.setCurrentRow(r)
                return True
        return False

    def choix(self):
        item = self.currentItem()
        return item.data(ROLE_ID) if item is not None else None

    def _choix(self, item, _avant=None):
        if item is not None and item.data(ROLE_ID) is not None:
            self.choisi.emit(item.data(ROLE_ID))


def legende():
    return "<br>".join(f"<span style='color:{couleur(k)}'>●</span> {langues.tr(t)}"
                           for k, t in LEGENDE.items())
