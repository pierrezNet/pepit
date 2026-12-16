"""Briques de l'interface 0.9 (direction A) : les petits widgets communs aux trois pages.

- icone_etat(etat), Pastille, PuceEtat, LegendeEtats : l'état d'une carte, d'X-Plane,
  d'un périphérique, en pastille de couleur (connecté, piloté, lu, attente, erreur,
  débranché) ;
- DelegueLigneInstrument : les lignes à deux étages des listes de gauche (instruments,
  cartes) et leurs titres de groupe ;
- CaseEntree : une case de la grille d'entrées d'une carte ;
- FenetreAfficheur : la valeur d'un élément (chiffres jaunes sur fond toujours sombre) ;
- VueDiff : ce qu'une écriture va changer dans un fichier (lignes de logic/diff.py) ;
- SectionRepliable : « Détails techniques ▸ », un clic pour déplier ;
- EnteteDetail : le haut de la vue de droite (instrument, carte) : titre, état en un mot,
  détails techniques repliés, encadré rouge d'un problème.

Les couleurs viennent des jetons du thème dessiné (theme.couleur), lues au moment de
peindre : un changement de thème se voit sans rien reconstruire. Rien ici ne calcule
d'état : les pages disent quoi montrer.
"""

import html

from PySide6.QtCore import QEvent, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QFont, QFontMetrics, QGuiApplication, QIcon, QPainter, QPixmap,
                           QTextCharFormat, QTextFormat)
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QSizePolicy,
                               QStyle, QStyledItemDelegate, QTextEdit, QToolButton,
                               QVBoxLayout, QWidget)

from .. import langues
from ..langues import N_
from ..logic import diff
from . import jetons, theme

# état → texte de la légende (traduit à l'affichage)
ETATS = {
    "ok": N_("connecté"), "pilote": N_("piloté"), "lu": N_("lu"),
    "attente": N_("attente"), "erreur": N_("erreur"), "debranche": N_("débranché"),
}
ESP = jetons.ESPACES


def _verifier(etat):
    if etat not in ETATS:
        raise ValueError(f"état inconnu : {etat!r} (attendu : {', '.join(ETATS)})")
    return etat


def couleur_etat(etat):
    return theme.couleur(f"etat_{_verifier(etat)}")


# ---------------------------------------------------------------- pastilles
_ICONES = {}


def icone_etat(etat):
    """Pastille de 10 px au centre d'une icône de 16 px (taille des icônes de liste et de
    tableau, donc jamais mise à l'échelle). Gardée en cache par thème."""
    cle = (theme.dessine(QGuiApplication.instance()) or jetons.SOMBRE, _verifier(etat))
    if cle not in _ICONES:
        ratio = 2                                  # nette aussi sur écran HiDPI
        pix = QPixmap(16 * ratio, 16 * ratio)
        pix.setDevicePixelRatio(ratio)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(couleur_etat(etat))
        d = ESP["pastille"]
        p.drawEllipse(QRectF((16 - d) / 2, (16 - d) / 2, d, d))
        p.end()
        _ICONES[cle] = QIcon(pix)
    return _ICONES[cle]


class Pastille(QWidget):
    """Pastille d'état de 10 px, peinte aux couleurs du thème dessiné."""

    def __init__(self, etat="debranche", parent=None):
        super().__init__(parent)
        self.etat = _verifier(etat)
        d = ESP["pastille"]
        self.setFixedSize(QSize(d, d))

    def regler(self, etat):
        if _verifier(etat) != self.etat:
            self.etat = etat
            self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(couleur_etat(self.etat))
        p.drawEllipse(QRectF(self.rect()))


class PuceEtat(QWidget):
    """Pastille + libellé + valeur, sur une ligne : « ● X-Plane  connecté »."""

    def __init__(self, libelle, etat="debranche", valeur="", parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.pastille = Pastille(etat)
        self.libelle = QLabel(libelle)
        self.libelle.setProperty("role", "secondaire")
        self.valeur = QLabel(valeur)
        lay.addWidget(self.pastille)
        lay.addWidget(self.libelle)
        lay.addWidget(self.valeur)

    @property
    def etat(self):
        return self.pastille.etat

    def regler(self, etat, valeur=None, infobulle=None):
        self.pastille.regler(etat)
        if valeur is not None:
            self.valeur.setText(valeur)
        if infobulle is not None:
            self.setToolTip(infobulle)


class LegendeEtats(QWidget):
    """La légende unique des pastilles (pied de fenêtre) : les six états, ou ceux donnés."""

    def __init__(self, etats=None, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.textes = {}
        for i, etat in enumerate(etats or ETATS):
            if i:
                lay.addSpacing(8)
            lay.addWidget(Pastille(etat))
            t = QLabel(langues.tr(ETATS[etat]))
            t.setProperty("role", "secondaire")
            lay.addWidget(t)
            self.textes[etat] = t


# ---------------------------------------------------------------- listes de gauche
ROLE_DETAIL = Qt.UserRole + 1         # deuxième ligne (matériel, carte), texte secondaire
ROLE_ETAT = Qt.UserRole + 2           # clé de ETATS, ou None : pas de pastille


def _hauteur(police):
    return QFontMetrics(police).height()


class DelegueLigneInstrument(QStyledItemDelegate):
    """Dessine les lignes des listes de gauche (instruments, cartes).

    Ligne : pastille (ROLE_ETAT), nom en texte 14 px, détail (ROLE_DETAIL) en secondaire
    12 px, coupés par « … » ; 44 px de haut. Survol : fond_survol ; sélection :
    fond_selection et barre accent de 3 px à gauche. Un item non sélectionnable est un
    titre de groupe : capitales 11 px, texte discret, 12 px d'air au-dessus ; son
    ROLE_DETAIL (un compte) s'écrit à droite.
    """

    @staticmethod
    def est_groupe(index):
        return not (index.flags() & Qt.ItemIsSelectable)

    def sizeHint(self, option, index):
        if self.est_groupe(index):
            h = _hauteur(theme.police("groupe"))
            return QSize(0, ESP["groupe_dessus"] + h + ESP["groupe_dessous"])
        return QSize(0, ESP["ligne_liste"])

    def paint(self, p, option, index):
        r = option.rect
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        nom = index.data(Qt.DisplayRole) or ""
        if self.est_groupe(index):
            f = theme.police("groupe")
            f.setLetterSpacing(QFont.PercentageSpacing, 108)
            p.setFont(f)
            p.setPen(theme.couleur("texte_discret"))
            zone = r.adjusted(ESP["liste_gauche"], 0, -ESP["liste_marge"], -ESP["groupe_dessous"])
            compte = str(index.data(ROLE_DETAIL) or "")       # « 3 » cartes, à droite
            if compte:
                p.drawText(zone, Qt.AlignRight | Qt.AlignBottom, compte)
                zone.setRight(zone.right() - p.fontMetrics().horizontalAdvance(compte) - 8)
            p.drawText(zone, Qt.AlignLeft | Qt.AlignBottom,
                       p.fontMetrics().elidedText(nom.upper(), Qt.ElideRight, zone.width()))
            p.restore()
            return

        choisi = bool(option.state & QStyle.State_Selected)
        if choisi:
            p.fillRect(r, theme.couleur("fond_selection"))
            p.fillRect(r.left(), r.top(), ESP["barre_selection"], r.height(),
                       theme.couleur("accent"))
        elif option.state & QStyle.State_MouseOver:
            p.fillRect(r, theme.couleur("fond_survol"))

        x = r.left() + ESP["liste_gauche"]
        f_nom, f_detail = theme.police("texte"), theme.police("secondaire")
        h_nom, h_detail = _hauteur(f_nom), _hauteur(f_detail)
        detail = index.data(ROLE_DETAIL) or ""
        bloc = h_nom + (h_detail if detail else 0)
        y = r.top() + (r.height() - bloc) // 2
        etat = index.data(ROLE_ETAT)
        if etat in ETATS:
            d = ESP["pastille"]
            p.setPen(Qt.NoPen)
            p.setBrush(couleur_etat(etat))
            p.drawEllipse(QRectF(x, y + (h_nom - d) / 2, d, d))
            x += d + 10
        largeur = r.right() - ESP["liste_marge"] - x
        actif = bool(option.state & QStyle.State_Enabled)
        p.setFont(f_nom)
        p.setPen(theme.couleur("texte" if actif else "texte_discret"))
        p.drawText(x, y, largeur, h_nom, Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(nom, Qt.ElideRight, largeur))
        if detail:
            p.setFont(f_detail)
            p.setPen(theme.couleur("texte_secondaire"))
            p.drawText(x, y + h_nom, largeur, h_detail, Qt.AlignLeft | Qt.AlignVCenter,
                       p.fontMetrics().elidedText(detail, Qt.ElideRight, largeur))
        p.restore()


# ---------------------------------------------------------------- grille d'entrées
class CaseEntree(QLabel):
    """Case de la grille d'entrées, 30 × 28 px : « repos », « active » (hors repos),
    « change » (vient de changer) ; `cibler()` pose le contour accent de l'assistant."""

    def __init__(self, numero, etat="repos", parent=None):
        super().__init__(str(numero), parent)
        self.numero = numero
        self.setObjectName(f"entree_{numero}")       # pour page.surligner()
        self.setProperty("case", self._verifier(etat))
        self.setProperty("cible", "false")
        self.setFixedSize(ESP["case_largeur"], ESP["case_hauteur"])

    @staticmethod
    def _verifier(etat):
        if etat not in jetons.ETATS_CASE:
            raise ValueError(f"état de case inconnu : {etat!r}")
        return etat

    @property
    def etat(self):
        return self.property("case")

    def regler(self, etat):
        if self._verifier(etat) != self.etat:
            self.setProperty("case", etat)
            theme.polir(self)

    def cibler(self, oui=True):
        valeur = "true" if oui else "false"
        if self.property("cible") != valeur:
            self.setProperty("cible", valeur)
            theme.polir(self)


# ---------------------------------------------------------------- afficheurs
class FenetreAfficheur(QWidget):
    """Valeur d'un élément (« 62 % ») dans sa fenêtre sombre, 170 px, légende dessous."""

    VIDE = "—"

    def __init__(self, valeur=VIDE, legende="", parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.valeur = QLabel()
        self.valeur.setProperty("role", "afficheur")
        self.valeur.setAlignment(Qt.AlignCenter)
        self.valeur.setFixedWidth(ESP["afficheur"])
        self.valeur.setMinimumHeight(54)
        self.legende = QLabel()
        self.legende.setProperty("role", "discret")
        self.legende.setFixedWidth(ESP["afficheur"])
        lay.addWidget(self.valeur)
        lay.addWidget(self.legende)
        self.afficher(valeur, legende)

    def afficher(self, valeur, legende=None):
        self.valeur.setText(valeur if valeur not in (None, "") else self.VIDE)
        if legende is not None:
            self.legende.setText(legende)
            self.legende.setHidden(not legende)


# ---------------------------------------------------------------- avant / après
class VueDiff(QFrame):
    """Ce qu'une écriture va changer : un titre (« Ajout dans commandes.yaml ») puis les
    lignes, + sur fond vert, − sur fond rouge, inchangées sans fond. Lecture seule."""

    SIGNES = {diff.AJOUT: "+ ", diff.RETRAIT: "− ", diff.PAREIL: "  "}
    LIGNES_MAX = 14                       # au-delà, la vue défile

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setProperty("role", "diff")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(1, 1, 1, 1)
        lay.setSpacing(0)
        self.titre = QLabel()
        self.titre.setProperty("role", "diff_tete")
        self.titre.setTextFormat(Qt.RichText)
        self.texte = QPlainTextEdit()
        self.texte.setProperty("role", "diff")
        self.texte.setReadOnly(True)
        self.texte.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.texte.setFrameShape(QFrame.NoFrame)
        self.texte.setFont(theme.police("mono", mono=True))
        # hauteur fixée par _ajuster : sans « Fixed », le cadre se croit extensible et prend
        # la place libre d'un fil (volet de l'assistant), que le titre remplit de vide
        self.texte.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        lay.addWidget(self.titre)
        lay.addWidget(self.texte)
        self._lignes = []
        self.montrer([])

    def montrer(self, lignes, action="", fichier=""):
        """`lignes` : [(signe, texte)] (logic/diff.py). Titre : « <action> <fichier> »,
        le fichier en police mono ; pas de titre si les deux sont vides."""
        self._lignes = list(lignes)
        self.titre.setText(
            f"{html.escape(action)} <span style=\"font-family:'{jetons.POLICE_MONO}'\">"
            f"{html.escape(fichier)}</span>" if (action or fichier) else "")
        self.titre.setHidden(not (action or fichier))
        self.texte.setPlainText("\n".join(self.SIGNES.get(s, "  ") + t for s, t in self._lignes))
        self._colorer()
        self._ajuster()

    def _ajuster(self):
        """Hauteur : toutes les lignes jusqu'à LIGNES_MAX (avec la police de la feuille
        de style, d'où ensurePolished)."""
        self.texte.ensurePolished()
        n = min(max(len(self._lignes), 1), self.LIGNES_MAX)
        marges = self.texte.contentsMargins()
        # la hauteur d'une ligne telle que QPlainTextEdit la pose (un pixel de plus que
        # lineSpacing avec Ubuntu Mono) : sinon la dernière ligne est coupée
        ligne = self.texte.blockBoundingRect(self.texte.document().firstBlock()).height() \
            or self.texte.fontMetrics().lineSpacing() + 1
        hauteur = (n * ligne
                   + 2 * self.texte.document().documentMargin()
                   + marges.top() + marges.bottom() + 2)
        self.texte.setFixedHeight(round(hauteur))
        self.texte.setVerticalScrollBarPolicy(
            Qt.ScrollBarAsNeeded if len(self._lignes) > self.LIGNES_MAX
            else Qt.ScrollBarAlwaysOff)

    def lignes(self):
        return list(self._lignes)

    def _colorer(self):
        couleurs = {diff.AJOUT: ("diff_ajout_fond", "diff_ajout_texte"),
                    diff.RETRAIT: ("diff_retrait_fond", "diff_retrait_texte")}
        selections = []
        bloc = self.texte.document().firstBlock()
        for signe, _t in self._lignes:
            if signe in couleurs:
                fond, encre = couleurs[signe]
                s = QTextEdit.ExtraSelection()
                fmt = QTextCharFormat()
                fmt.setBackground(theme.couleur(fond))
                fmt.setForeground(theme.couleur(encre))
                fmt.setProperty(QTextFormat.FullWidthSelection, True)
                s.format = fmt
                s.cursor = self.texte.textCursor()
                s.cursor.setPosition(bloc.position())
                selections.append(s)
            bloc = bloc.next()
        self.texte.setExtraSelections(selections)

    def changeEvent(self, event):
        if event.type() in (QEvent.PaletteChange, QEvent.StyleChange):
            self._colorer()                     # le thème a changé
            self._ajuster()
        super().changeEvent(event)


# ---------------------------------------------------------------- section repliable
class SectionRepliable(QWidget):
    """« ▸ Détails techniques : port, VID:PID, entrées » : un clic déplie le contenu."""

    basculee = Signal(bool)

    def __init__(self, titre, contenu, ouverte=False, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.bouton = QToolButton()
        self.bouton.setProperty("role", "repli")
        self.bouton.setCheckable(True)
        self.bouton.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.bouton.setIconSize(QSize(8, 8))
        self.bouton.setText(titre)
        self.bouton.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.contenu = contenu
        lay.addWidget(self.bouton)
        lay.addWidget(contenu)
        self.bouton.toggled.connect(self._basculer)
        self.bouton.setChecked(ouverte)
        self._basculer(ouverte, signaler=False)

    def ouverte(self):
        return self.bouton.isChecked()

    def ouvrir(self, oui=True):
        self.bouton.setChecked(oui)

    def _basculer(self, oui, signaler=True):
        self.bouton.setArrowType(Qt.DownArrow if oui else Qt.RightArrow)
        self.contenu.setHidden(not oui)
        if signaler:
            self.basculee.emit(oui)


class EnteteDetail(QWidget):
    """Haut de la vue de droite d'une page (instrument, carte) : le titre, une ligne
    « ● mot · précision », les détails techniques repliés (`titre_details`), et l'encadré
    rouge quand quelque chose ne marche pas. La page dit quoi écrire (regler)."""

    def __init__(self, titre_details, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.titre = QLabel()
        self.titre.setProperty("role", "page")
        self.titre.setWordWrap(True)
        lay.addWidget(self.titre)

        ligne = QHBoxLayout()
        ligne.setSpacing(8)
        self.pastille = Pastille("debranche")
        self.mot = QLabel()
        self.precision = QLabel()
        self.precision.setProperty("role", "secondaire")
        self.precision.setWordWrap(True)
        ligne.addWidget(self.pastille)
        ligne.addWidget(self.mot)
        ligne.addWidget(self.precision, 1)
        lay.addLayout(ligne)

        boite = QWidget()
        self.boite_details = QVBoxLayout(boite)
        self.boite_details.setContentsMargins(14, 0, 0, 0)
        self.boite_details.setSpacing(4)
        self.details = QLabel()
        self.details.setProperty("role", "mono")
        self.details.setWordWrap(True)
        self.details.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.boite_details.addWidget(self.details)
        self.repli = SectionRepliable(titre_details, boite)
        lay.addWidget(self.repli)

        self.encadre = QFrame()
        self.encadre.setObjectName("encadre_erreur")
        self.encadre.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        e = QHBoxLayout(self.encadre)
        e.setContentsMargins(14, 10, 14, 10)
        e.setSpacing(10)
        self.encadre_pastille = Pastille("erreur")
        texte = QVBoxLayout()
        texte.setSpacing(2)
        self.probleme = QLabel()
        self.probleme.setProperty("role", "erreur_titre")
        self.probleme.setWordWrap(True)
        self.probleme_detail = QLabel()
        self.probleme_detail.setProperty("role", "secondaire")
        self.probleme_detail.setWordWrap(True)
        self.probleme_detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        texte.addWidget(self.probleme)
        texte.addWidget(self.probleme_detail)
        col = QVBoxLayout()                          # pastille en face de la 1re ligne
        col.setContentsMargins(0, 5, 0, 0)
        col.addWidget(self.encadre_pastille)
        col.addStretch()
        e.addLayout(col)
        e.addLayout(texte, 1)
        self.encadre.hide()
        lay.addWidget(self.encadre)

    def ajouter_detail(self, widget):
        """Un widget de plus dans les détails techniques (sous le texte)."""
        self.boite_details.addWidget(widget)

    def regler(self, titre, etat, mot, precision="", details="", probleme=None):
        """`etat` : une clé d'ETATS ; `precision` s'écrit après « · » ; `probleme` :
        (titre court, détail) pour l'encadré rouge, ou None."""
        self.titre.setText(titre)
        self.pastille.regler(etat)
        self.mot.setText(mot)
        self.precision.setText(f"· {precision}" if precision else "")
        self.precision.setVisible(bool(precision))
        self.details.setText(details)
        self.details.setVisible(bool(details))
        self.encadre.setVisible(probleme is not None)
        if probleme is not None:
            self.probleme.setText(probleme[0])
            self.probleme_detail.setText(probleme[1])
            self.probleme_detail.setVisible(bool(probleme[1]))


__all__ = ["ETATS", "icone_etat", "couleur_etat", "Pastille", "PuceEtat", "LegendeEtats",
           "ROLE_DETAIL", "ROLE_ETAT", "DelegueLigneInstrument", "CaseEntree",
           "FenetreAfficheur", "VueDiff", "SectionRepliable", "EnteteDetail"]
