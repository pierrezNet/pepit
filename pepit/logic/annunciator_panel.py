"""Panneau d'annonces (voyants d'alarme) dessiné sur un écran du PC.

Chaque voyant suit un élément d'un tableau de datarefs (sa luminosité, 0 éteint, 1
plein feu) ; le panneau est décrit rangée par rangée, de haut en bas et de gauche à
droite, cases vides comprises :

    annonces:
      type: annunciator_panel
      dataref: thranda/TCAS/AnnLtA      # un élément par voyant
      premier: 1                        # indice du premier voyant dans le tableau
      colonnes: 4
      pas: [27.5, 11]                   # mm d'un voyant au suivant (largeur, hauteur)
      voyants:
        - {texte: "ENG 1 FIRE|HANDLE"}                          # blanc par défaut
        - {texte: "ENG 1|FIRE", couleur: rouge, barres: 2}      # | : à la ligne
        - {texte: "ELECT", couleur: ambre, barres: 1, fleche: true}
        - ~                                                     # case sans voyant

`barres` : repères d'attention de part et d'autre du texte (1 : à gauche seulement) ;
`fleche` : flèche vers le haut (voir le panneau du dessus). Couleurs : rouge, ambre,
vert, blanc, bleu.

Ce module ne dessine rien : il donne la géométrie (en mm) et l'état de chaque voyant ;
l'écran (gui/annonces.py) ne fait que les afficher.
"""

from dataclasses import dataclass

from ..langues import N_, tr
from .controls import Control

COULEURS = {                        # couleur du texte allumé (relevée sur le 146 de Thranda)
    "rouge": (255, 52, 20),
    "ambre": (255, 204, 0),
    "vert": (48, 224, 64),
    "blanc": (238, 238, 238),
    "bleu": (80, 170, 255),
}
SEUIL = 0.05                        # en dessous : éteint
PAS_LUMIERE = 0.05                  # luminosité arrondie : pas de rafraîchissement inutile
LISTE_MAX = 8                       # voyants allumés nommés dans le résumé


@dataclass(frozen=True)
class Voyant:
    lignes: tuple                   # texte, ligne par ligne
    couleur: str = "blanc"
    barres: int = 0                 # 0, 1 (à gauche) ou 2 (de part et d'autre)
    fleche: bool = False
    indice: int = 0                 # élément du tableau de datarefs

    @property
    def rvb(self):
        return COULEURS[self.couleur]


def lire_voyant(spec, indice, ou):
    if isinstance(spec, str):
        spec = {"texte": spec}
    if not isinstance(spec, dict) or not str(spec.get("texte", "")).strip():
        raise ValueError(tr("{ou} : un voyant = {{texte: …, couleur: …}} ou ~ pour une case vide")
                         .format(ou=ou))
    inconnus = set(spec) - {"texte", "couleur", "barres", "fleche"}
    if inconnus:
        raise ValueError(tr("{ou} : clés inconnues {cles}").format(ou=ou, cles=sorted(inconnus)))
    couleur = str(spec.get("couleur", "blanc"))
    if couleur not in COULEURS:
        raise ValueError(tr("{ou} : couleur {couleur} inconnue ({connues})").format(
            ou=ou, couleur=repr(couleur), connues=", ".join(COULEURS)))
    barres = int(spec.get("barres", 0))
    if barres not in (0, 1, 2):
        raise ValueError(tr("{ou} : barres = 0, 1 ou 2").format(ou=ou))
    lignes = tuple(l.strip() for l in str(spec["texte"]).split("|"))
    return Voyant(lignes, couleur, barres, bool(spec.get("fleche", False)), indice)


class AnnunciatorPanel(Control):
    ESSAI = N_("Allumer tous les voyants (réglage)")
    type = "annunciator_panel"
    quiet = True                    # pas de journal à chaque voyant
    ecran = True                    # dessiné sur un écran du PC (carte ECRAN)

    def __init__(self, name, dataref, voyants, colonnes=4, premier=0, pas=(27.5, 11.0),
                 case=None, **kw):
        super().__init__(name, [], **kw)
        self.dataref = str(dataref)
        self.colonnes = int(colonnes)
        if self.colonnes < 1:
            raise ValueError(tr("colonnes : au moins 1"))
        if not voyants:
            raise ValueError(tr("voyants : la liste est vide"))
        self.cases = [None if v is None else lire_voyant(v, int(premier) + n,
                                                         tr("voyant {n}").format(n=n + 1))
                      for n, v in enumerate(voyants)]
        self.rangees = -(-len(self.cases) // self.colonnes)
        self.pas = tuple(float(x) for x in pas)
        # la face d'un voyant : un peu plus petite que le pas (le joint entre deux voyants)
        self.case = tuple(float(x) for x in case) if case else (self.pas[0] - 1.5, self.pas[1] - 1.3)
        self.lumiere = {}           # indice -> 0..1
        self.essai = False          # tous les voyants allumés (réglage de l'écran)
        self._etat = None

    # --- géométrie (mm) : de quoi dessiner, sans rien dessiner
    @property
    def taille(self):
        """(largeur, hauteur) du panneau en mm."""
        return self.colonnes * self.pas[0], self.rangees * self.pas[1]

    def position(self, n):
        """Coin haut-gauche (mm) de la face du voyant n (ordre du panneau)."""
        rangee, colonne = divmod(n, self.colonnes)
        x = colonne * self.pas[0] + (self.pas[0] - self.case[0]) / 2
        y = rangee * self.pas[1] + (self.pas[1] - self.case[1]) / 2
        return x, y

    # --- simulateur
    def _ref(self, v):
        return f"{self.dataref}[{v.indice}]"

    def sim_datarefs(self):
        return [self._ref(v) for v in self.cases if v is not None]

    def on_sim(self, name, value, t):
        for v in self.cases:
            if v is not None and name == self._ref(v):
                self.lumiere[v.indice] = min(1.0, max(0.0, float(value)))

    def update(self, active, t):
        pass

    def etat(self):
        """Luminosité de chaque case (0..1), dans l'ordre du panneau ; None : case vide."""
        out = []
        for v in self.cases:
            if v is None:
                out.append(None)
            elif self.essai:
                out.append(1.0)
            elif not self.sim_connected:
                out.append(0.0)
            else:
                x = self.lumiere.get(v.indice, 0.0)
                out.append(0.0 if x < SEUIL else round(x / PAS_LUMIERE) * PAS_LUMIERE)
        return tuple(out)

    def allumes(self):
        return [" ".join(v.lignes) for v, x in zip(self.cases, self.etat()) if x]

    def poll(self, t):
        etat = self.etat()
        if etat == self._etat:
            return None
        self._etat = etat
        allumes = self.allumes()
        liste = ", ".join(allumes[:LISTE_MAX]) + (", …" if len(allumes) > LISTE_MAX else "")
        self.value = (tr("{n} allumé(s) : {liste}").format(n=len(allumes), liste=liste) if allumes
                      else tr("tout éteint"))
        return self.value

    def describe(self):
        n = sum(1 for v in self.cases if v is not None)
        return tr("panneau d'annonces, {n} voyants ({colonnes} colonnes)").format(
            n=n, colonnes=self.colonnes)
