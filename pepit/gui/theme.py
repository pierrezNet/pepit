"""Thème de l'interface : comme le système, clair ou sombre (direction A de la 0.9).

Les couleurs viennent des jetons (jetons.py) : une QPalette pour les couleurs de base, puis
la feuille de style (qss.py) par-dessus, toujours avec le style Fusion de Qt. « Comme le
système » prend le thème sombre ou clair de Pepit selon le mode du bureau, et le suit
quand il change ; « Clair » et « Sombre » le fixent.
"""

import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPalette

from ..langues import N_
from . import jetons, qss

CLE = "apparence/theme"
SYSTEME, CLAIR, SOMBRE = "systeme", jetons.CLAIR, jetons.SOMBRE
CHOIX = {SYSTEME: N_("Comme le système"), CLAIR: N_("Clair"), SOMBRE: N_("Sombre")}  # tr() affiché

# rôle de la palette Qt → jeton
ROLES = {
    QPalette.Window: "fond", QPalette.WindowText: "texte",
    QPalette.Base: "fond_panneau", QPalette.AlternateBase: "fond_survol",
    QPalette.Text: "texte", QPalette.PlaceholderText: "texte_discret",
    QPalette.Button: "fond_bouton", QPalette.ButtonText: "texte",
    QPalette.BrightText: "etat_erreur",
    QPalette.Highlight: "fond_selection", QPalette.HighlightedText: "texte",
    QPalette.ToolTipBase: "fond_bouton", QPalette.ToolTipText: "texte",
    QPalette.Link: "accent", QPalette.LinkVisited: "accent",
    QPalette.Light: "bordure_forte", QPalette.Midlight: "bordure",
    QPalette.Mid: "bordure", QPalette.Dark: "fond_rail", QPalette.Shadow: "fond_rail",
}
GRISES = {QPalette.WindowText: "texte_discret", QPalette.Text: "texte_discret",
          QPalette.ButtonText: "texte_discret"}


def lire(settings):
    """Le thème enregistré ; « comme le système » si rien (ou une valeur inconnue)."""
    valeur = settings.value(CLE, SYSTEME)
    return valeur if valeur in CHOIX else SYSTEME


def resolu(nom):
    """Le thème réellement dessiné, « clair » ou « sombre » : celui du bureau pour
    « comme le système » (clair s'il ne dit rien)."""
    if nom in (CLAIR, SOMBRE):
        return nom
    hints = QGuiApplication.styleHints()
    return SOMBRE if hints.colorScheme() == Qt.ColorScheme.Dark else CLAIR


def palette(nom):
    """La palette Qt du thème « clair » ou « sombre »."""
    couleurs = jetons.COULEURS[nom]
    p = QPalette()
    for role, jeton in ROLES.items():
        p.setColor(QPalette.All, role, QColor(couleurs[jeton]))
    for role, jeton in GRISES.items():
        p.setColor(QPalette.Disabled, role, QColor(couleurs[jeton]))
    return p


def dossier_icones():
    base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    return Path(base) / "pepit" / "theme"


def police(nom="texte", mono=False):
    """La police d'un rôle de texte des jetons (« texte », « secondaire », « groupe »…)."""
    taille, graisse = jetons.TEXTES[nom]
    f = QFont(jetons.POLICE_MONO if mono else jetons.POLICE)
    f.setPixelSize(taille)
    f.setWeight(QFont.Weight(graisse))
    return f


def couleur(nom, app=None):
    """La couleur du jeton `nom` dans le thème dessiné (sombre avant appliquer()), pour les
    widgets qui se peignent eux-mêmes : à lire au moment de peindre, pas à garder."""
    app = app or QGuiApplication.instance()
    return QColor(jetons.COULEURS[dessine(app) or SOMBRE][nom])


def taille_relative(font, facteur=1.0, points=0):
    """Copie de `font` agrandie ou réduite (`points` : 1 pt = 4/3 px), que sa taille soit en
    points ou en pixels : la police de l'application est en pixels, pointSize() y vaut -1."""
    f = QFont(font)
    if f.pixelSize() > 0:
        f.setPixelSize(max(1, round(f.pixelSize() * facteur + points * 4 / 3)))
    else:
        f.setPointSizeF(max(1.0, f.pointSizeF() * facteur + points))
    return f


def appliquer(app, nom):
    """Applique le thème à toute l'application, tout de suite (fenêtres déjà ouvertes
    comprises). En « comme le système », suit ensuite les changements du bureau."""
    app._pepit_theme = nom
    if not getattr(app, "_pepit_suit_bureau", False):
        app.styleHints().colorSchemeChanged.connect(
            lambda _schema: getattr(app, "_pepit_theme", None) == SYSTEME
            and _dessiner(app, resolu(SYSTEME)))
        app._pepit_suit_bureau = True
    _dessiner(app, resolu(nom))


def _dessiner(app, theme):
    # Noté d'abord : setPalette() prévient les widgets tout de suite, et ceux qui se
    # redessinent alors relisent couleur().
    app._pepit_dessine = theme
    if not getattr(app, "_pepit_fusion", False):
        # Une seule fois : sous feuille de style, app.style() n'a plus de nom à comparer.
        app.setStyle("Fusion")
        app._pepit_fusion = True
    app.setFont(police())
    app.setPalette(palette(theme))
    app.setStyleSheet(qss.rendre(theme, dossier_icones()))


def chemin_icone(nom, app=None):
    """Le fichier SVG de l'icône `nom` (qss.ICONES) aux couleurs du thème dessiné."""
    app = app or QGuiApplication.instance()
    return qss.icones(dessine(app) or SOMBRE, dossier_icones())[nom]


def dessine(app):
    """Le thème dessiné en ce moment (« clair » ou « sombre »), None avant appliquer()."""
    return getattr(app, "_pepit_dessine", None)


def polir(widget):
    """À appeler après avoir changé une propriété dynamique (role, case, cible) : Qt ne
    relit pas la feuille de style tout seul."""
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()
