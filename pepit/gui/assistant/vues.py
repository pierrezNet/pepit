"""Les pièces de l'assistant dessinées d'après la maquette (direction A) : en-tête des
trois étapes, encadré « attention », lignes de résultats. L'affichage seulement."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QStyle, QStyledItemDelegate,
                               QWidget)

from .. import jetons, theme

ESP = jetons.ESPACES
ROLE_NOTE = Qt.UserRole + 1         # « cliquée dans le cockpit (2 fois) », « a bougé (0 → 1) »
ROLE_REFUS = Qt.UserRole + 2        # pourquoi l'élément ne convient pas (ligne grisée)
ROLE_ORIGINE = Qt.UserRole + 3      # « Pepit · fonction », à droite


def dire(label, texte, genre=""):
    """Écrit `texte` (du HTML : un texte ordinaire passe par html.escape) dans `label` avec
    le rôle de la feuille de style : "" (normal), « attention » (orange), « alerte »
    (rouge), « discret ». Toujours lu comme du HTML : sans balise, Qt le prendrait pour du
    texte et montrerait « s&#x27;enchaîne »."""
    label.setTextFormat(Qt.RichText)
    label.setText(texte)
    if label.property("role") != (genre or None):
        label.setProperty("role", genre or None)
        theme.polir(label)


class Encadre(QFrame):
    """Encadré orange (« attention ») : caché tant qu'il n'a rien à dire."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("encadre_attention")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 9, 12, 9)
        self.label = QLabel()
        self.label.setWordWrap(True)
        self.label.setTextFormat(Qt.RichText)
        lay.addWidget(self.label)
        self.hide()

    def regler(self, texte):
        self.label.setText(texte)
        self.setVisible(bool(texte))

    def text(self):
        return self.label.text()


class EnteteEtapes(QWidget):
    """« ① Actionner  ② Choisir  ③ Vérifier » : l'étape en cours en accent, soulignée."""

    def __init__(self, noms, parent=None):
        super().__init__(parent)
        self.setObjectName("etapes")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedHeight(ESP["entete_etapes"])
        lay = QHBoxLayout(self)
        lay.setContentsMargins(ESP["marge_panneau"], 0, ESP["marge_panneau"], 0)
        lay.setSpacing(ESP["entre_sections"])
        self.etapes = []
        for i, nom in enumerate(noms, 1):
            cadre = QFrame()
            cadre.setProperty("role", "etape")
            h = QHBoxLayout(cadre)
            h.setContentsMargins(8, 0, 8, 0)
            h.setSpacing(8)
            numero = QLabel(str(i))
            numero.setProperty("role", "etape_numero")
            numero.setAlignment(Qt.AlignCenter)
            texte = QLabel(nom)
            texte.setProperty("role", "etape_nom")
            h.addWidget(numero)
            h.addWidget(texte)
            lay.addWidget(cadre)
            self.etapes.append((cadre, numero, texte))
        lay.addStretch()
        self.courante = None

    def regler(self, n):
        self.courante = n
        for i, morceaux in enumerate(self.etapes):
            for w in morceaux:
                w.setProperty("actif", "true" if i == n else "false")
                theme.polir(w)
                w.updateGeometry()          # en gras, le nom s'élargit : sinon il est coupé

    def noms(self):
        return [t.text() for _c, _n, t in self.etapes]


class DelegueResultat(QStyledItemDelegate):
    """Une ligne de résultat : le nom en police mono, la note ou la description en
    secondaire, l'origine à droite ; sélection : fond_selection et barre accent de 3 px.
    Sans élément (Qt.UserRole vide) : un simple message, en texte discret."""

    def sizeHint(self, option, index):
        return QSize(0, ESP["ligne_resultat"])

    def paint(self, p, option, index):
        r = option.rect
        p.save()
        e = index.data(Qt.UserRole)
        choisi = bool(option.state & QStyle.State_Selected)
        if choisi:
            p.fillRect(r, theme.couleur("fond_selection"))
            p.fillRect(r.left(), r.top(), ESP["barre_selection"], r.height(),
                       theme.couleur("accent"))
        elif option.state & QStyle.State_MouseOver and index.flags() & Qt.ItemIsSelectable:
            p.fillRect(r, theme.couleur("fond_survol"))
        p.setPen(theme.couleur("bordure"))
        p.drawLine(r.left(), r.bottom(), r.right(), r.bottom())
        zone = r.adjusted(ESP["marge_panneau"], 0, -ESP["entre_blocs"], 0)
        if e is None:
            p.setFont(theme.police("texte"))
            p.setPen(theme.couleur("texte_discret"))
            p.drawText(zone, Qt.AlignLeft | Qt.AlignVCenter, p.fontMetrics().elidedText(
                index.data(Qt.DisplayRole) or "", Qt.ElideRight, zone.width()))
            p.restore()
            return
        refus = index.data(ROLE_REFUS) or ""
        actif = not refus and bool(index.flags() & Qt.ItemIsEnabled)
        # à droite : l'origine, ou pourquoi l'élément ne convient pas
        droite = refus or index.data(ROLE_ORIGINE) or ""
        f2 = theme.police("secondaire")
        p.setFont(f2)
        p.setPen(theme.couleur("etat_attente" if refus else "texte_secondaire"))
        largeur_d = p.fontMetrics().horizontalAdvance(droite)
        if largeur_d > zone.width() // 2:               # trop long : coupé, jamais plus de la moitié
            largeur_d = zone.width() // 2
            droite = p.fontMetrics().elidedText(droite, Qt.ElideLeft, largeur_d)
        p.drawText(zone, Qt.AlignRight | Qt.AlignVCenter, droite)
        zone.setRight(zone.right() - largeur_d - ESP["marge_panneau"])
        # à gauche : le nom en mono
        fm = theme.police("mono", mono=True)
        fm.setPixelSize(13)
        fm.setBold(bool(index.data(ROLE_NOTE)))         # ce qui a bougé : en gras
        p.setFont(fm)
        p.setPen(theme.couleur("texte" if actif else "texte_discret"))
        nom = p.fontMetrics().elidedText(e.name, Qt.ElideMiddle, zone.width())
        p.drawText(zone, Qt.AlignLeft | Qt.AlignVCenter, nom)
        # puis la note (ce qui a bougé) ou la description, s'il reste de la place
        reste = zone.adjusted(p.fontMetrics().horizontalAdvance(nom) + ESP["entre_blocs"], 0,
                              0, 0)
        apres = index.data(ROLE_NOTE) or (e.description or "")
        if apres and reste.width() > 40:
            p.setFont(f2)
            p.setPen(theme.couleur("accent" if index.data(ROLE_NOTE) else "texte_secondaire"))
            p.drawText(reste, Qt.AlignLeft | Qt.AlignVCenter,
                       p.fontMetrics().elidedText(apres, Qt.ElideRight, reste.width()))
        p.restore()

