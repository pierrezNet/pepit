"""Petits outils communs aux widgets de la page Simulateur : afficheurs, voyants, titres,
ligne d'élément, section virtuelle repliable, noms de commandes lisibles.

Couleurs : celles des jetons du thème (gui/jetons.py), jamais écrites ici.
"""

import html

from PySide6.QtCore import QEvent, QPoint, QSize
from PySide6.QtWidgets import (QCheckBox, QFrame, QGroupBox, QHBoxLayout, QLabel, QScrollArea,
                               QSizePolicy, QVBoxLayout, QWidget)

ECART_COLONNES = 32      # px entre l'aperçu d'un écran et ses réglages

from .. import langues
from ..gui import jetons, theme
from ..langues import tr

_A = jetons.COULEURS[jetons.SOMBRE]          # les afficheurs sont sombres dans les deux thèmes
LCD = (f"background:{_A['fond_afficheur']}; color:{_A['afficheur_chiffres']};"
       f" font-family:'{jetons.POLICE_MONO}'; font-size:56px; font-weight:bold;"
       f" padding:6px 18px; border:1px solid {_A['bordure']}; border-radius:3px;")


def lcd(taille):
    """Feuille de style d'un afficheur de `taille` px (chiffres jaunes, fond sombre)."""
    return LCD.replace("56px", f"{taille}px")


def voyant(label, allume, alerte=False):
    """Voyant (ON / OFF, position d'un sélecteur, voyant du MCP) aux couleurs du thème."""
    etat = "alerte" if alerte else "on" if allume else "off"
    if label.property("voyant") != etat:
        label.setProperty("voyant", etat)
        theme.polir(label)


def couleur(jeton):
    """« #rrggbb » du jeton dans le thème dessiné, pour un texte riche (<span style=…>)."""
    return theme.couleur(jeton).name()


def en_couleur(texte, jeton):
    return f"<span style='color:{couleur(jeton)}'>{texte}</span>"


def virtual_section(parent_layout):
    """Section « Commandes virtuelles » repliable, fermée par défaut ; retourne son layout."""
    box = QGroupBox(tr("Commandes virtuelles (remplacent le matériel)"))
    box.setCheckable(True)
    box.setChecked(False)
    outer = QVBoxLayout(box)
    inner = QWidget()
    inner.setVisible(False)
    box.toggled.connect(inner.setVisible)
    outer.addWidget(inner)
    parent_layout.addWidget(box)
    return QVBoxLayout(inner)


def readable(command):
    """« laminar/B738/autopilot/lvl_chg_press » → « LVL CHG » ; plusieurs commandes
    (une liste) → « LANDING 01 LIGHT ON + LANDING 02 LIGHT ON »."""
    if isinstance(command, (list, tuple)):
        return " + ".join(readable(c) for c in command if c)
    name = command.rsplit("/", 1)[-1]
    for suffix in ("_press", "_toggle"):
        if name.endswith(suffix):
            name = name[:-len(suffix)]
    return name.replace("_", " ").upper()


def titre(nom, description):
    """« nom — description » : le nom en gras, la description en texte secondaire."""
    t = QLabel(f"<b>{html.escape(str(nom))}</b> "
               + en_couleur(f"— {html.escape(str(description))}", "texte_secondaire"))
    t.setWordWrap(True)                       # sinon la fenêtre s'élargit pour tout afficher
    return t


def _titled(widget, ctrl):
    lay = QVBoxLayout(widget)
    lay.setContentsMargins(0, 8, 0, 8)              # alignée sur les lignes d'éléments
    lay.addWidget(titre(ctrl.name, ctrl.describe()))
    return lay


class LigneElement(QFrame):
    """Un élément d'instrument sur une ligne : nom en gras et description à gauche, sa
    valeur à droite (afficheur, voyant…). `cibler()` : le repère posé par l'assistant."""

    def __init__(self, nom, description):
        super().__init__()
        self.setProperty("role", "element")
        self.setProperty("cible", "false")
        # sa hauteur naturelle : les ressorts internes ne doivent pas l'étirer
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 12, 0, 12)
        lay.setSpacing(24)
        self.gauche = QVBoxLayout()
        self.gauche.setSpacing(4)
        self.nom = QLabel(str(nom))
        self.nom.setProperty("role", "element_nom")
        self.description = QLabel(str(description))
        self.description.setProperty("role", "secondaire")
        self.description.setWordWrap(True)
        self.gauche.addWidget(self.nom)
        self.gauche.addWidget(self.description)
        self.gauche.addStretch()
        lay.addLayout(self.gauche, 1)
        self.droite = QVBoxLayout()
        self.droite.setSpacing(4)
        lay.addLayout(self.droite)

    def cibler(self, oui=True):
        valeur = "true" if oui else "false"
        if self.property("cible") != valeur:
            self.setProperty("cible", valeur)
            theme.polir(self)


PETIT_ECRAN = 384        # px : un petit écran est agrandi jusqu'à cette taille (côté long)


def taille_max(definition):
    """Taille maximale de l'aperçu d'un écran de cette définition (largeur, hauteur) en
    points : la définition, agrandie d'un facteur entier (les points restent nets) tant que
    le côté long ne passe pas PETIT_ECRAN ; un grand écran garde sa définition."""
    largeur, hauteur = definition
    zoom = max(1, PETIT_ECRAN // max(largeur, hauteur))
    return largeur * zoom, hauteur * zoom


class CadreApercu(QWidget):
    """Aperçu d'un écran dans sa colonne : en proportion (largeur / hauteur), centré, calé
    en haut, et jamais plus haut que ce qui reste visible de la page sous lui : l'écran se
    voit en entier sans faire défiler.

    `definition` (largeur, hauteur) : l'écran de la carte, en points ; l'aperçu ne le
    dépasse pas, agrandi d'un facteur entier pour les petits écrans (taille_max). Sans
    définition (planche, annonces, CDU) : toute la place."""

    MARGE_BAS = 16

    def __init__(self, apercu, proportion, parent=None, definition=None):
        super().__init__(parent)
        self.apercu, self.proportion = apercu, proportion
        self.taille_max = taille_max(definition) if definition else None
        apercu.setParent(self)
        politique = QSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        politique.setHeightForWidth(True)
        self.setSizePolicy(politique)
        self.setMinimumSize(200, 120)
        self._zone = None

    def _zone_defilante(self):
        w = self.parentWidget()
        while w is not None and not isinstance(w, QScrollArea):
            w = w.parentWidget()
        return w

    def showEvent(self, event):
        super().showEvent(event)
        zone = self._zone_defilante()
        if zone is not None and zone is not self._zone:
            self._zone = zone
            zone.viewport().installEventFilter(self)     # fenêtre agrandie : on se recale
        self.updateGeometry()

    def eventFilter(self, objet, event):
        if event.type() == QEvent.Resize:
            self.updateGeometry()
        return False

    def hauteur_max(self):
        """Ce qui reste visible de la page sous le haut de l'aperçu (sans défilement)."""
        zone = self._zone
        if zone is None or zone.widget() is None or not zone.widget().isAncestorOf(self):
            return 10 ** 6
        haut = self.mapTo(zone.widget(), QPoint(0, 0)).y()
        return max(self.minimumHeight(), zone.viewport().height() - haut - self.MARGE_BAS)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, largeur):
        hauteur = min(round(largeur / self.proportion), self.hauteur_max())
        if self.taille_max:
            hauteur = min(hauteur, self.taille_max[1])
        return max(1, hauteur)

    def sizeHint(self):
        return QSize(480, self.heightForWidth(480))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        largeur = self.width()
        hauteur = min(self.height(), round(largeur / self.proportion))
        if self.taille_max:
            hauteur = min(hauteur, self.taille_max[1])
        l = round(hauteur * self.proportion)
        self.apercu.setGeometry((largeur - l) // 2, 0, l, hauteur)


def case_essai(ctrl, apres=None):
    """La case de la mire d'essai d'un écran ou d'une jauge (Control.ESSAI) : cochée, la
    commande envoie sa mire au matériel, X-Plane connecté ou non. `apres(oui)` : appelé
    ensuite (redessiner l'aperçu). Grisée, avec la raison, quand la commande n'en a pas."""
    case = QCheckBox(langues.tr(ctrl.ESSAI))
    case.setObjectName("essai")
    raison = ctrl.sans_essai
    if raison:
        case.setEnabled(False)
        case.setToolTip(raison)
    else:
        case.setToolTip(tr("La mire part au matériel telle quelle, même sans X-Plane : de quoi vérifier"
                           " le branchement, le cadrage et les couleurs. Remplace ce que"
                           " le simulateur affiche tant que la case est cochée."))

    def basculer(oui):
        ctrl.essai = oui
        if apres is not None:
            apres(oui)
    case.toggled.connect(basculer)
    return case


def deux_colonnes(parent, gauche):
    """Écrans : l'aperçu `gauche` et, à droite, une colonne de réglages, moitié-moitié avec
    un écart. Rend la mise en page de la colonne de droite."""
    outer = QHBoxLayout(parent)
    outer.setContentsMargins(0, 0, 0, 0)          # aligné sur l'en-tête de la vue
    outer.setSpacing(ECART_COLONNES)
    col = QVBoxLayout()
    col.addWidget(gauche)
    col.addStretch()
    outer.addLayout(col, 1)
    droite = QVBoxLayout()
    outer.addLayout(droite, 1)
    return droite


def champ(grille, rang, col, libelle, widget, largeur=1):
    """Réglage d'un écran : le libellé au-dessus du champ (rangs `rang` et `rang` + 1), pour
    que la colonne des réglages tienne dans la moitié de la vue."""
    nom = QLabel(libelle)
    nom.setProperty("role", "secondaire")
    grille.addWidget(nom, rang, col, 1, largeur)
    grille.addWidget(widget, rang + 1, col, 1, largeur)
    return nom
