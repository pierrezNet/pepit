"""Copies des écrans des cartes wifi qui dessinent elles-mêmes (programmes de arduino/,
protocole IOCP) : Pepit ne leur envoie que des nombres, et redessine ici ce que leur
programme en fait, point pour point, pour l'aperçu de la page Simulateur.

Une carte dit quel programme elle fait tourner par `programme:` dans materiel.yaml (le nom
de son dossier dans arduino/). Chaque copie donne `LARGEUR`, `HAUTEUR`, `VARIABLES` (les
variables IOCP que la carte demande) et `image(valeurs)` → (largeur, hauteur, pixels,
format), format « rvb » (3 octets par point) ou « gris » (1 octet). Une copie suit son
programme : un changement de dessin dans le .ino se reporte ici.

Sans Qt : rien que des calculs.
"""

import importlib

PROGRAMMES = ("carburant_bae146", "carte_vitesses_bae146", "compas_bae146")


def copie(programme):
    """Le module qui copie l'écran de ce programme (None si Pepit n'en a pas de copie)."""
    if programme not in PROGRAMMES:
        return None
    return importlib.import_module(f"{__name__}.{programme}")
