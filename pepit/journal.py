"""Le journal de Pepit : ~/.local/state/pepit/pepit.log.

Ce qui s'est passé, pour comprendre un problème après coup : démarrage, cartes, profils,
et surtout les erreurs, avec leur pile. Le rapport de diagnostic en joint la fin.

`installer()` (au lancement de l'application) branche le module `logging` sur ce fichier
(1 Mo au plus, deux anciens gardés) et rattrape les erreurs imprévues : celles du fil
principal (`sys.excepthook`, y compris dans un slot Qt) et celles des autres fils
(`threading.excepthook`). Une erreur imprévue est écrite au journal, puis annoncée aux
fonctions inscrites par `avertir()` (la fenêtre de Pepit l'affiche). Sans Qt : testable.

Chaque module écrit par `logging.getLogger(__name__)` : tous ses messages arrivent ici.
"""

import logging
import logging.handlers
import os
import sys
import threading
import traceback
from pathlib import Path

from .langues import tr

ETAT = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "pepit"
FICHIER = ETAT / "pepit.log"
TAILLE_MAX = 1_000_000           # octets par fichier ; deux anciens gardés (pepit.log.1, .2)
FORMAT = "%(asctime)s %(levelname)s [%(threadName)s] %(name)s : %(message)s"

log = logging.getLogger("pepit")
_avertis = []                    # fonctions (titre, texte, details) : une erreur imprévue
_installe = None                 # le fichier du journal, une fois installé


def installer(fichier=FICHIER, console=True):
    """Branche le journal sur `fichier` et rattrape les erreurs imprévues. Sans effet la
    seconde fois. Rend le chemin du journal (None s'il n'a pas pu être ouvert : Pepit
    marche quand même, sans journal)."""
    global _installe
    if _installe is not None:
        return _installe
    log.setLevel(logging.INFO)
    log.propagate = False
    fichier = Path(fichier)
    try:
        fichier.parent.mkdir(parents=True, exist_ok=True)
        h = logging.handlers.RotatingFileHandler(fichier, maxBytes=TAILLE_MAX, backupCount=2,
                                                 encoding="utf-8")
    except OSError as e:
        print(f"Pepit : journal impossible à ouvrir ({e})", file=sys.stderr)
        fichier = None
    else:
        h.setFormatter(logging.Formatter(FORMAT))
        log.addHandler(h)
    if console:                  # lancé depuis un terminal : les avertissements y passent aussi
        c = logging.StreamHandler(sys.stderr)
        c.setLevel(logging.WARNING)
        c.setFormatter(logging.Formatter("Pepit %(levelname)s : %(message)s"))
        log.addHandler(c)
    sys.excepthook = _exception_principale
    threading.excepthook = _exception_fil
    _installe = fichier or False
    return fichier


def avertir(fonction):
    """Inscrit `fonction(titre, texte, details)`, appelée à chaque erreur imprévue (depuis
    n'importe quel fil : à elle de repasser dans celui de l'interface)."""
    _avertis.append(fonction)
    return fonction


def imprevue(exc_type, exc, tb, ou="le fil principal"):
    """Une erreur que rien n'a rattrapée : au journal, puis aux fonctions inscrites."""
    if issubclass(exc_type, KeyboardInterrupt):          # Ctrl+C dans le terminal
        sys.__excepthook__(exc_type, exc, tb)
        return
    log.error("erreur imprévue dans %s", ou, exc_info=(exc_type, exc, tb))
    details = "".join(traceback.format_exception(exc_type, exc, tb))
    texte = f"{exc_type.__name__} : {exc}" if str(exc) else exc_type.__name__
    for f in list(_avertis):
        try:
            f(tr("Erreur imprévue"), texte, details)
        except Exception:                            # l'affichage ne doit pas boucler
            log.exception("affichage d'une erreur impossible")


def _exception_principale(exc_type, exc, tb):
    imprevue(exc_type, exc, tb)


def _exception_fil(args):
    if args.exc_type is SystemExit:
        return
    nom = args.thread.name if args.thread is not None else "?"
    imprevue(args.exc_type, args.exc_value, args.exc_traceback, f"le fil « {nom} »")


def chemin():
    """Le fichier du journal s'il est ouvert, sinon son emplacement habituel."""
    return _installe or FICHIER


def fin(n=60, fichier=None):
    """Les `n` dernières lignes du journal (« » s'il n'existe pas)."""
    fichier = Path(fichier or chemin())
    try:
        lignes = fichier.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    return "\n".join(lignes[-n:])
