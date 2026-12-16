"""L'icône de Pepit dans le bureau : menu des applications, dock d'Ubuntu, Alt+Tab.

Une seule entrée, « Pepit » (pepit.desktop) : elle rouvre Pepit sur la dernière page
affichée ; un clic droit sur l'icône propose les trois pages (« actions » du fichier
.desktop). Le même fichier relie la fenêtre à son icône : la fenêtre se présente comme la
classe « Pepit » (XWayland) ou l'application « pepit » (Wayland) ; sans lui, GNOME montre
une roue dentée générique.

Écrit à l'installation et à chaque mise à jour (pepit.maj.finir), et par Pepit lui-même au
lancement s'il manque ou a changé. Les anciennes entrées, une par page (jusqu'à la 0.8.0),
sont retirées. Les lanceurs pepit-simulateur, pepit-cartes… restent pour le terminal.
"""

import logging
from pathlib import Path

from .. import langues
from ..langues import N_
from ..chemins import PROGRAMME

log = logging.getLogger(__name__)

CLASSE = "Pepit"            # WM_CLASS de la fenêtre (QApplication.applicationName)
NOM = "pepit"               # setDesktopFileName : identifiant de l'application
LANCEUR = "pepit-app"       # la dernière page affichée
PAGES = {"simulateur": ("pepit-simulateur", N_("Simulateur")),     # clic droit
         "cartes": ("pepit-cartes", N_("Cartes")),
         "peripheriques": ("pepit-peripheriques", N_("Périphériques"))}
COMMENTAIRE = N_("Cockpit de simulateur de vol sous Linux")
ANCIENNES = [f"{lanceur}.desktop" for lanceur, _ in PAGES.values()]       # jusqu'à la 0.8.0


def _traductions(cle, texte):
    """« Name=Simulateur » puis « Name[en]=Simulator »… pour chaque langue traduite."""
    lignes = [f"{cle}={texte}"]
    for code in langues.LANGUES:
        po = langues.DOSSIER / f"{code}.po"
        if code != langues.SOURCE and po.is_file():
            traduit = langues.lire_po(po.read_text(encoding="utf-8"))[0].get(texte)
            if traduit:
                lignes.append(f"{cle}[{code}]={traduit}")
    return lignes


def contenu(programme=PROGRAMME, bin_dir=None):
    """Le fichier pepit.desktop, pour un clone git (bin/ du dépôt) ou une version installée
    (~/.local/bin, icône prise par le lien « courante » : elle suit les mises à jour)."""
    programme = Path(programme)
    if programme.parent.name == "versions":
        icone = programme.parent.parent / "courante" / "docs" / "assets" / "favicon.svg"
        bin_dir = Path(bin_dir) if bin_dir else Path.home() / ".local" / "bin"
    else:
        icone = programme / "docs" / "assets" / "favicon.svg"
        bin_dir = programme / "bin"
    lignes = ["[Desktop Entry]", "Type=Application", "Name=Pepit",
              *_traductions("Comment", COMMENTAIRE),
              f"Exec={bin_dir / LANCEUR}", f"Icon={icone}", "Terminal=false",
              "Categories=Game;Simulation;", f"StartupWMClass={CLASSE}",
              # pas de curseur d'attente : quand Pepit tourne déjà, le lanceur lui passe la
              # main sans ouvrir de fenêtre, et GNOME attendrait celle-ci en vain (sablier)
              "StartupNotify=false",
              "Actions=" + "".join(f"{page};" for page in PAGES)]
    for page, (lanceur, titre) in PAGES.items():
        lignes += ["", f"[Desktop Action {page}]", *_traductions("Name", titre),
                   f"Exec={bin_dir / lanceur}"]
    return "\n".join(lignes) + "\n"


def installer(dossier=None, programme=PROGRAMME, bin_dir=None):
    """Écrit ~/.local/share/applications/pepit.desktop s'il manque ou a changé, et retire
    les anciennes entrées. Rend vrai si quelque chose a changé. Aucune erreur ne remonte :
    ce n'est que l'icône."""
    dossier = Path(dossier) if dossier else Path.home() / ".local" / "share" / "applications"
    fichier = dossier / f"{NOM}.desktop"
    texte = contenu(programme, bin_dir)
    change = False
    try:
        for ancienne in ANCIENNES:
            if (dossier / ancienne).is_file():
                (dossier / ancienne).unlink()
                change = True
        if not (fichier.is_file() and fichier.read_text(encoding="utf-8") == texte):
            dossier.mkdir(parents=True, exist_ok=True)
            fichier.write_text(texte, encoding="utf-8")
            change = True
    except OSError as e:
        log.warning("icône du bureau non installée (%s)", e)
    return change
