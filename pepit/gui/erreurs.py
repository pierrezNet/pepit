"""Une seule façon d'afficher une erreur : le bandeau rouge en haut de la fenêtre de Pepit.

Toute page (ou tout fil) appelle `signaler(texte, details)` : l'erreur est écrite au
journal, puis montrée par la fenêtre de Pepit, sur la page où l'on se trouve, quelle
qu'elle soit. Les erreurs imprévues (journal.avertir) passent par le même chemin.
Appelable depuis n'importe quel fil : le signal Qt repasse dans celui de l'interface.

Hors de l'application (une page ouverte seule, un test), personne n'écoute : l'erreur
reste au journal.
"""

import logging

from PySide6.QtCore import QObject, Signal

from ..langues import N_

log = logging.getLogger(__name__)


class _Erreurs(QObject):
    signalee = Signal(str, str, str, str)   # titre, texte, détails, fichier en cause (ou « »)
    effacee = Signal(str)                   # titre : ces erreurs-là sont réglées


_hub = None


def hub():
    """L'objet dont la fenêtre écoute `signalee` (créé au premier appel, dans le fil de
    l'interface : celui de l'application)."""
    global _hub
    if _hub is None:
        _hub = _Erreurs()
    return _hub


def signaler(texte, details="", titre=N_("Erreur"), journal=True, fichier=None):
    """Montre une erreur dans le bandeau de la fenêtre de Pepit (et l'écrit au journal).
    `fichier` : le fichier en cause, que le bandeau propose d'ouvrir."""
    if journal:
        log.error("%s : %s%s", titre, texte, f"\n{details}" if details else "")
    hub().signalee.emit(titre, str(texte), details or "", str(fichier or ""))


def effacer(titre):
    """Les erreurs de ce titre sont réglées (un profil corrigé) : le bandeau les oublie."""
    hub().effacee.emit(titre)
