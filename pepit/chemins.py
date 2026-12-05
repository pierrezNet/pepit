"""Où sont le programme et les réglages de l'utilisateur.

Deux racines :
- PROGRAMME : le dossier du code (le dépôt cloné, ou la version installée par
  installer-pepit.sh dans ~/.local/share/pepit/versions/…). On y lit ce qui est fourni et
  ne change qu'avec une nouvelle version : le dictionnaire des fonctions, les profils
  d'exemple, les sources des programmes des cartes, les programmes compilés (firmware/).
- REGLAGES : le dossier de l'utilisateur, où Pepit lit et écrit ses réglages, sous
  « config/ » (profils d'avions, materiel.yaml, réglages des cartes). Dans un clone, c'est
  le dépôt lui-même (rien ne change pour qui développe) ; une fois installé, ~/Pepit. Une
  mise à jour de Pepit n'y touche jamais. PEPIT_REGLAGES le remplace (essais).

Les chemins relatifs des profils (« config/avions/bae146-jf ») se lisent depuis REGLAGES :
le programme s'y place au lancement (os.chdir).
"""

import os
import shutil
from pathlib import Path

PROGRAMME = Path(__file__).resolve().parents[1]
DEPOT = (PROGRAMME / ".git").exists()           # lancé depuis un clone git
REGLAGES = Path(os.environ.get("PEPIT_REGLAGES")
                or (PROGRAMME if DEPOT else Path.home() / "Pepit")).resolve()

CONFIG = REGLAGES / "config"                    # réglages de l'utilisateur
FOURNI = PROGRAMME / "config"                   # fourni avec le programme
# réglages propres à un poste : jamais copiés depuis le programme
PROPRES_AU_POSTE = {"fdbus.yaml", "ecrans.yaml", "nano.yaml", "pepit.yaml"}


def reglage(nom):
    """Fichier de réglages de l'utilisateur : config/<nom> sous REGLAGES."""
    return CONFIG / nom


def preparer(programme=PROGRAMME, reglages=REGLAGES):
    """Installé : crée ~/Pepit au premier lancement et y copie les profils d'exemple et le
    materiel.yaml fournis ; à chaque nouvelle version, ajoute les profils d'exemple
    nouveaux. Ne remplace jamais un fichier ou un profil qui existe. Rend la liste de ce
    qui a été copié. Dans un clone (mêmes dossiers) : rien à faire."""
    programme, reglages = Path(programme).resolve(), Path(reglages).resolve()
    if programme == reglages:
        return []
    source, cible = programme / "config", reglages / "config"
    copies = []
    (cible / "avions").mkdir(parents=True, exist_ok=True)
    for profil in sorted((source / "avions").glob("*/")):
        dest = cible / "avions" / profil.name
        if not dest.exists():
            shutil.copytree(profil, dest)
            copies.append(dest)
    for fichier in sorted(source.glob("*.yaml")):
        dest = cible / fichier.name
        if fichier.name not in PROPRES_AU_POSTE and not dest.exists():
            shutil.copy2(fichier, dest)
            copies.append(dest)
    return copies
