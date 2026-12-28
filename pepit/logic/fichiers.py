"""Les fichiers d'un profil ouverts dans l'éditeur de Pepit (sans Qt) : les lister, les lire,
les écrire sans rien perdre."""

import os
import re
import shutil
from pathlib import Path

from ..langues import tr
from . import config
from .format import FORMAT

MODELE = f"format: {FORMAT}\n\ninstruments:\n"


class Fichier:
    """Un fichier ouvert : son texte tel qu'il était sur le disque quand on l'a lu."""

    def __init__(self, chemin):
        self.chemin = os.path.abspath(chemin)
        self.nom = os.path.basename(self.chemin)
        self.base, self.fin_de_ligne = "", "\n"
        self.neuf = not os.path.exists(self.chemin)
        if self.neuf:
            self.depart = MODELE
        else:
            self.relire()
            self.depart = self.base

    def _disque(self):
        with open(self.chemin, encoding="utf-8", newline="") as f:
            return f.read()

    def relire(self):
        brut = self._disque()
        self.fin_de_ligne = "\r\n" if "\r\n" in brut else "\n"
        self.base = brut.replace("\r\n", "\n")
        self.neuf = False
        return self.base

    def modifie(self, texte):
        return self.neuf or texte != self.base

    def change_ailleurs(self):
        """Le fichier n'est plus sur le disque comme on l'a lu (autre éditeur, assistant)."""
        try:
            return self._disque().replace("\r\n", "\n") != self.base
        except FileNotFoundError:
            return not self.neuf
        except (OSError, UnicodeError):
            return False

    def enregistrer(self, texte):
        """Écrit d'un coup (jamais un fichier à moitié écrit), droits gardés."""
        cible = os.path.realpath(self.chemin)
        provisoire = cible + ".tmp"
        with open(provisoire, "w", encoding="utf-8", newline="") as f:
            f.write(texte.replace("\n", self.fin_de_ligne))
        if os.path.exists(cible):
            shutil.copymode(cible, provisoire)
        os.replace(provisoire, cible)
        self.base, self.neuf = texte, False


def du_profil(dossier):
    """(fichiers du profil, son materiel.yaml ou None), en chemins absolus."""
    dossier = os.path.abspath(dossier)
    if not os.path.isdir(dossier):
        return ([dossier] if os.path.isfile(dossier) else []), None
    fichiers = sorted(str(p) for p in Path(dossier).iterdir()
                      if p.suffix in (".yaml", ".yml") and p.is_file())
    materiel = config.find_materiel(dossier)
    return fichiers, (materiel if materiel and materiel not in fichiers else None)


def nouveau(dossier, nom):
    """Le chemin d'un nouveau fichier du profil ; ValueError si le nom ne va pas."""
    nom = re.sub(r"\.ya?ml$", "", nom.strip())
    if not re.fullmatch(r"[\w-]+", nom):
        raise ValueError(tr("Un nom de fichier sans espace ni ponctuation (radio, eclairage…)."))
    chemin = os.path.join(os.path.abspath(dossier), nom + ".yaml")
    if os.path.exists(chemin):
        raise ValueError(tr("{fichier} existe déjà.").format(fichier=nom + ".yaml"))
    return chemin
