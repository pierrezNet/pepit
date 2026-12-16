"""Thème de l'interface : comme le système, clair ou sombre.

Par défaut, Pepit prend les couleurs du bureau (le portail du bureau les transmet à Qt) :
fond sombre si le bureau est en mode sombre, blanc sinon. « Clair » et « Sombre » forcent
le style Fusion de Qt et une palette fixe, pour un aspect identique sur toutes les
machines, quel que soit le bureau.
"""

from PySide6.QtGui import QColor, QPalette

from ..langues import N_

CLE = "apparence/theme"
SYSTEME, CLAIR, SOMBRE = "systeme", "clair", "sombre"
CHOIX = {SYSTEME: N_("Comme le système"), CLAIR: N_("Clair"), SOMBRE: N_("Sombre")}  # tr() affiché

# palette sombre : gris neutres, accent bleu (lisible sur les deux fonds)
SOMBRE_COULEURS = {
    QPalette.Window: "#2b2b2b", QPalette.WindowText: "#e6e6e6",
    QPalette.Base: "#1f1f1f", QPalette.AlternateBase: "#262626",
    QPalette.Text: "#e6e6e6", QPalette.PlaceholderText: "#8a8a8a",
    QPalette.Button: "#3a3a3a", QPalette.ButtonText: "#e6e6e6",
    QPalette.BrightText: "#ff5c5c",
    QPalette.Highlight: "#3584e4", QPalette.HighlightedText: "#ffffff",
    QPalette.ToolTipBase: "#3a3a3a", QPalette.ToolTipText: "#e6e6e6",
    QPalette.Link: "#78aeed", QPalette.LinkVisited: "#b59ae6",
    QPalette.Light: "#4a4a4a", QPalette.Midlight: "#404040", QPalette.Mid: "#333333",
    QPalette.Dark: "#1a1a1a", QPalette.Shadow: "#000000",
}
SOMBRE_GRISE = {                     # éléments désactivés
    QPalette.WindowText: "#7a7a7a", QPalette.Text: "#7a7a7a",
    QPalette.ButtonText: "#7a7a7a", QPalette.Highlight: "#4a4a4a",
    QPalette.HighlightedText: "#9a9a9a",
}
# palette claire : écrite aussi, car celle de Qt suit le bureau (sombre s'il l'est)
CLAIR_COULEURS = {
    QPalette.Window: "#efefef", QPalette.WindowText: "#1e1e1e",
    QPalette.Base: "#ffffff", QPalette.AlternateBase: "#f5f5f5",
    QPalette.Text: "#1e1e1e", QPalette.PlaceholderText: "#7a7a7a",
    QPalette.Button: "#e6e6e6", QPalette.ButtonText: "#1e1e1e",
    QPalette.BrightText: "#c01c28",
    QPalette.Highlight: "#3584e4", QPalette.HighlightedText: "#ffffff",
    QPalette.ToolTipBase: "#ffffdc", QPalette.ToolTipText: "#1e1e1e",
    QPalette.Link: "#1a5fb4", QPalette.LinkVisited: "#613583",
    QPalette.Light: "#ffffff", QPalette.Midlight: "#f2f2f2", QPalette.Mid: "#b8b8b8",
    QPalette.Dark: "#9e9e9e", QPalette.Shadow: "#5a5a5a",
}
CLAIR_GRISE = {
    QPalette.WindowText: "#9a9a9a", QPalette.Text: "#9a9a9a",
    QPalette.ButtonText: "#9a9a9a", QPalette.Highlight: "#c8c8c8",
    QPalette.HighlightedText: "#ffffff",
}


def lire(settings):
    """Le thème enregistré ; « comme le système » si rien (ou une valeur inconnue)."""
    valeur = settings.value(CLE, SYSTEME)
    return valeur if valeur in CHOIX else SYSTEME


def palette(nom):
    """La palette fixe du thème « clair » ou « sombre »."""
    couleurs, grise = (SOMBRE_COULEURS, SOMBRE_GRISE) if nom == SOMBRE else \
        (CLAIR_COULEURS, CLAIR_GRISE)
    p = QPalette()
    for role, couleur in couleurs.items():
        p.setColor(QPalette.All, role, QColor(couleur))
    for role, couleur in grise.items():
        p.setColor(QPalette.Disabled, role, QColor(couleur))
    return p


def appliquer(app, nom):
    """Applique le thème à toute l'application, tout de suite (fenêtres déjà ouvertes
    comprises). Le premier appel retient le style et la palette du système, pour pouvoir
    y revenir sans relancer Pepit."""
    if not hasattr(app, "_pepit_systeme"):
        if nom == SYSTEME:
            return                       # rien n'a encore été changé
        app._pepit_systeme = (app.style().name(), QPalette(app.palette()))
    style, systeme = app._pepit_systeme
    if nom in (CLAIR, SOMBRE):
        app.setStyle("Fusion")
        app.setPalette(palette(nom))
    else:
        app.setStyle(style)
        app.setPalette(systeme)
