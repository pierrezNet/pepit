import sys
import time

DEBUT = time.monotonic()                  # pour le chronomètre du démarrage (lenteurs.py)

from ..devmode import run, take_flag  # noqa: E402

if take_flag(sys.argv):
    # relancé à chaque modification du code ; un YAML modifié recharge seulement le profil
    # (app/main.py), sans fermer la page ni l'assistant en cours
    sys.exit(run("pepit.app", sys.argv[1:], watch=("pepit/**/*.py",)))

from .main import main  # noqa: E402

sys.exit(main())
