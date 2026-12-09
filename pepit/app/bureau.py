"""L'icône de Pepit dans le bureau (dock d'Ubuntu, Alt+Tab).

GNOME relie une fenêtre à son icône par un fichier .desktop. La fenêtre de Pepit se
présente comme la classe « Pepit » (XWayland) ou l'application « pepit » (Wayland) : sans
fichier pepit.desktop qui l'annonce, GNOME montre une roue dentée générique. Pepit écrit
donc ce fichier lui-même, caché du menu (NoDisplay) : il ne sert qu'à l'icône. Les entrées
du menu (« Pepit — Cartes »…) sont celles de l'installation (pepit.maj).
"""

import logging
from pathlib import Path

from ..chemins import DEPOT, PROGRAMME

log = logging.getLogger(__name__)

CLASSE = "Pepit"            # WM_CLASS de la fenêtre (QApplication.applicationName)
NOM = "pepit"               # setDesktopFileName : identifiant de l'application


def contenu(programme=PROGRAMME, depot=DEPOT):
    icone = Path(programme) / "docs" / "assets" / "favicon.svg"
    installee = Path(programme).parent.name == "versions"
    if installee:                     # le lien « courante » : l'icône suit les mises à jour
        icone = Path(programme).parent.parent / "courante" / "docs" / "assets" / "favicon.svg"
        lancer = Path.home() / ".local" / "bin" / "pepit-simulateur"
    else:
        lancer = Path(programme) / "bin" / "pepit-simulateur"
    return ("[Desktop Entry]\nType=Application\nName=Pepit\n"
            "Comment=Pepit : cockpit de simulateur sous Linux\n"
            f"Exec={lancer}\nIcon={icone}\nTerminal=false\nNoDisplay=true\n"
            f"StartupWMClass={CLASSE}\nStartupNotify=false\n")


def installer(dossier=None, programme=PROGRAMME):
    """Écrit ~/.local/share/applications/pepit.desktop s'il manque ou a changé. Rend vrai
    s'il a été écrit. Aucune erreur ne remonte : ce n'est que l'icône."""
    dossier = Path(dossier) if dossier else Path.home() / ".local" / "share" / "applications"
    fichier = dossier / f"{NOM}.desktop"
    texte = contenu(programme)
    try:
        if fichier.is_file() and fichier.read_text(encoding="utf-8") == texte:
            return False
        dossier.mkdir(parents=True, exist_ok=True)
        fichier.write_text(texte, encoding="utf-8")
        return True
    except OSError as e:
        log.warning("icône du bureau non installée (%s)", e)
        return False
